import asyncio
import re
from dataclasses import dataclass
from typing import Optional, Tuple, Dict, Sequence, Union, Any, List, Callable
import omni.kit.app as kit_app
import omni.usd
from ...scripts.navmesh_shortest_path import (
    calculate_path_points,
    draw_path_curve,
    resolve_position,
    remove_path_curve,
    path_length_cm,
    estimate_walk_time_seconds,
)
from younite.messaging_core_extension.message_utils import dispatch_to_events2

# Default camera area traffic costs: light=1.0, medium=5, heavy=10+
# Higher cost = pathfinder prefers avoiding that area
DEFAULT_CAMERA_AREA_COSTS = {"cctv1_navmesh_area": 1.0}  # Mock: light traffic for cctv1

# Default walk speed (m/s) for estimated time. Used for base and actual; evacuation/exit can override later.
DEFAULT_WALK_SPEED_M_PER_S = 1.4

Vec3Ref = Union[str, Sequence[float]]


def _safe_prim_name(value: str) -> str:
    """Turn an arbitrary id into a safe USD prim name fragment."""
    s = re.sub(r"[^A-Za-z0-9_]+", "_", str(value))
    s = re.sub(r"_+", "_", s).strip("_")
    return s or "route"


@dataclass
class RouteConfig:
    route_id: str
    start_ref: Vec3Ref
    end_ref: Vec3Ref
    start_use_ground: bool = True
    draw_path: bool = True
    path_prim: str = "/World/ShortestPathCurve"
    curve_width: float = 10.0
    enable_periodic_recalc: bool = True
    recalc_interval: float = 5.0
    position_recalc_threshold: float = 10.0


@dataclass
class RouteMeasure:
    """Distance and estimated time for a route (base = no crowd costs, actual = with crowd/costs)."""
    distance_meters_base: float = 0.0
    estimated_time_seconds_base: float = 0.0
    distance_meters_actual: Optional[float] = None  # None when same as base or not computed
    estimated_time_seconds_actual: Optional[float] = None


class _RouteInstance:
    def __init__(
        self,
        *,
        config: RouteConfig,
        get_camera_area_costs: Callable[[], Dict[str, float]],
        get_route_measure_enabled: Callable[[], bool],
        dispatch_waypoints: Callable[
            [str, bool, List[Tuple[float, float, float]], Optional[str], Optional[RouteMeasure]],
            None,
        ],
    ):
        self._cfg = config
        self._get_camera_area_costs = get_camera_area_costs
        self._get_route_measure_enabled = get_route_measure_enabled
        self._dispatch_waypoints = dispatch_waypoints

        self._is_active = False
        self._dirty = True
        self._last_path_points: List[Tuple[float, float, float]] = []
        self._last_start_pos: Optional[Tuple[float, float, float]] = None
        self._last_end_pos: Optional[Tuple[float, float, float]] = None
        self._initial_task = None
        self._recalculation_task = None

    @property
    def route_id(self) -> str:
        return self._cfg.route_id

    def update_config(self, *, cfg: RouteConfig) -> None:
        # If path prim changes, remove old curve to avoid leaving ghosts.
        if cfg.path_prim and cfg.path_prim != self._cfg.path_prim:
            try:
                remove_path_curve(self._cfg.path_prim)
            except Exception:
                pass
        # If drawing is disabled, remove current curve immediately.
        if self._cfg.draw_path and not cfg.draw_path:
            try:
                remove_path_curve(cfg.path_prim)
            except Exception:
                pass
        was_periodic = self._cfg.enable_periodic_recalc
        self._cfg = cfg
        self._dirty = True
        # Restart periodic loop when re-enabled (e.g. after spot auto-move stops)
        if not was_periodic and cfg.enable_periodic_recalc and self._is_active:
            if self._recalculation_task is None or self._recalculation_task.done():
                self._recalculation_task = asyncio.ensure_future(self._periodic_loop())

    def get_last_path_points(self) -> List[Tuple[float, float, float]]:
        return list(self._last_path_points)

    async def _wait_for_navmesh_ready(self, max_wait_frames: int = 300) -> bool:
        try:
            import omni.anim.navigation.core as nav_module
            inav = nav_module.acquire_interface()
            if not inav:
                return True

            # If a bake is already in progress, wait for it to finish
            if hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking():
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⏳ NavMesh bake already in progress, waiting...")
                for frame in range(max_wait_frames):
                    await kit_app.get_app().next_update_async()
                    if not inav.is_navmesh_baking():
                        print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ✓ NavMesh bake completed")
                        return True
                    if frame % 60 == 0 and frame > 0:
                        print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⏳ Waiting for navmesh bake... ({frame/60:.1f}s)")
                return False

            # No navmesh available and no bake in progress -> trigger bake automatically
            navmesh = inav.get_navmesh()
            if not navmesh:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] 🔧 No baked NavMesh found — triggering auto-bake...")
                try:
                    if hasattr(inav, "start_navmesh_baking"):
                        inav.start_navmesh_baking()
                    elif hasattr(inav, "bake"):
                        inav.bake()
                    elif hasattr(inav, "bake_navmesh"):
                        inav.bake_navmesh()
                    else:
                        print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ No bake API found on navigation interface")
                        return True
                except Exception as e:
                    print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ Auto-bake trigger failed: {e}")
                    return True

                # Wait a few frames for baking to start
                for _ in range(10):
                    await kit_app.get_app().next_update_async()

                # Wait for baking to complete
                for frame in range(max_wait_frames):
                    await kit_app.get_app().next_update_async()
                    is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
                    if not is_baking:
                        # Verify navmesh is now available
                        nm = inav.get_navmesh()
                        if nm:
                            print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ✓ NavMesh auto-bake completed successfully")
                            return True
                        # Bake may not have started yet, give it more time
                        if frame < 30:
                            continue
                        print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ Bake finished but no navmesh available")
                        return False
                    if frame % 60 == 0 and frame > 0:
                        print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⏳ Auto-bake in progress... ({frame/60:.1f}s)")
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ Auto-bake timed out")
                return False

            return True
        except Exception as e:
            print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ _wait_for_navmesh_ready exception: {e}")
            return True

    @staticmethod
    def _is_prim_path(ref: Any) -> bool:
        return isinstance(ref, str)

    def _cache_positions(self) -> None:
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if not stage:
                return
            start_pos = resolve_position(stage, self._cfg.start_ref, use_ground=self._cfg.start_use_ground)
            end_pos = resolve_position(stage, self._cfg.end_ref, use_ground=False)
            self._last_start_pos = (float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))
            self._last_end_pos = (float(end_pos[0]), float(end_pos[1]), float(end_pos[2]))
        except Exception:
            pass

    def _should_recalculate_positions(self) -> bool:
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if not stage:
                return True

            # For static A->B (explicit positions), only recalc when marked dirty.
            if not self._is_prim_path(self._cfg.start_ref) and not self._is_prim_path(self._cfg.end_ref):
                return False

            start_pos = resolve_position(stage, self._cfg.start_ref, use_ground=self._cfg.start_use_ground)
            end_pos = resolve_position(stage, self._cfg.end_ref, use_ground=False)
            current_start = (float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))
            current_end = (float(end_pos[0]), float(end_pos[1]), float(end_pos[2]))

            if self._last_start_pos is None or self._last_end_pos is None:
                self._last_start_pos = current_start
                self._last_end_pos = current_end
                return True

            def _dist(a, b):
                return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5

            return (
                _dist(current_start, self._last_start_pos) > self._cfg.position_recalc_threshold
                or _dist(current_end, self._last_end_pos) > self._cfg.position_recalc_threshold
            )
        except Exception:
            return True

    def _compute_and_optionally_draw(self) -> Tuple[bool, List[Tuple[float, float, float]], Optional[str], Optional[RouteMeasure]]:
        costs = self._get_camera_area_costs() or {}
        speed = DEFAULT_WALK_SPEED_M_PER_S
        # Measure only for non-player routes and when route measure is enabled ("move to x", not point-and-click)
        do_measure = (self._cfg.route_id != "player") and self._get_route_measure_enabled()
        measure: Optional[RouteMeasure] = RouteMeasure() if do_measure else None

        if do_measure:
            # Base path: no crowd/cost overrides — for "base" distance/time
            success_base, points_base_gf, _ = calculate_path_points(
                self._cfg.start_ref,
                self._cfg.end_ref,
                start_use_ground=self._cfg.start_use_ground,
                camera_area_costs=None,
            )
            if success_base and points_base_gf and measure is not None:
                len_cm_base = path_length_cm(points_base_gf)
                measure.distance_meters_base = len_cm_base / 100.0
                measure.estimated_time_seconds_base = estimate_walk_time_seconds(len_cm_base, speed)

        # Actual path: with camera area costs (crowd) — used for drawing and waypoints
        success, points_gf, error = calculate_path_points(
            self._cfg.start_ref,
            self._cfg.end_ref,
            start_use_ground=self._cfg.start_use_ground,
            camera_area_costs=costs if costs else None,
        )
        if not success:
            return False, [], error, (measure if do_measure and measure else None)

        points = [(float(p[0]), float(p[1]), float(p[2])) for p in points_gf]
        if do_measure and measure is not None and points_gf:
            len_cm_actual = path_length_cm(points_gf)
            measure.distance_meters_actual = len_cm_actual / 100.0
            measure.estimated_time_seconds_actual = estimate_walk_time_seconds(len_cm_actual, speed)
            if measure.distance_meters_base == 0 and measure.distance_meters_actual:
                measure.distance_meters_base = measure.distance_meters_actual
                measure.estimated_time_seconds_base = measure.estimated_time_seconds_actual or 0.0

        if self._cfg.draw_path:
            ok, draw_err = draw_path_curve(points_gf, path_prim=self._cfg.path_prim, curve_width=self._cfg.curve_width)
            if not ok:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ Draw failed: {draw_err}")

        self._last_path_points = points
        self._cache_positions()
        self._dirty = False
        return True, points, None, measure

    def recalc_now(self) -> None:
        if not self._is_active:
            return
        ok, points, err, measure = self._compute_and_optionally_draw()
        self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)

    async def _initial_calc(self) -> None:
        try:
            if not await self._wait_for_navmesh_ready():
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ Timeout waiting for navmesh bake; attempting anyway...")
            ok, points, err, measure = self._compute_and_optionally_draw()
            self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)
            if ok:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ✅ Path calculated: {len(points)} waypoints (draw={self._cfg.draw_path})")
            else:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ❌ Initial calc failed: {err}")
        except Exception as e:
            self._dispatch_waypoints(self._cfg.route_id, False, [], str(e), None)

    async def _periodic_loop(self) -> None:
        try:
            while self._is_active and self._cfg.enable_periodic_recalc:
                await asyncio.sleep(self._cfg.recalc_interval)
                if not self._is_active or not self._cfg.enable_periodic_recalc:
                    break
                should = bool(self._dirty or self._should_recalculate_positions())
                if not should:
                    continue
                ok, points, err, measure = self._compute_and_optionally_draw()
                self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)
        except Exception:
            pass

    def start(self) -> None:
        # Stop any prior tasks
        self.stop()
        self._dirty = True
        self._last_path_points = []
        self._last_start_pos = None
        self._last_end_pos = None

        self._is_active = True
        self._initial_task = asyncio.ensure_future(self._initial_calc())
        if self._cfg.enable_periodic_recalc:
            self._recalculation_task = asyncio.ensure_future(self._periodic_loop())

    def stop(self) -> None:
        was_active = self._is_active
        self._is_active = False
        try:
            if self._initial_task and not self._initial_task.done():
                self._initial_task.cancel()
        except Exception:
            pass
        self._initial_task = None
        try:
            if self._recalculation_task and not self._recalculation_task.done():
                self._recalculation_task.cancel()
        except Exception:
            pass
        self._recalculation_task = None

        try:
            remove_path_curve(self._cfg.path_prim)
        except Exception:
            pass

        self._last_path_points = []
        self._dirty = True
        if was_active:
            self._dispatch_waypoints(self._cfg.route_id, False, [], "stopped", None)


class NavMeshRouteService:
    """Manager for multiple NavMesh routes (routeId keyed)."""

    def __init__(self):
        self._routes: Dict[str, _RouteInstance] = {}
        self._camera_area_costs: Dict[str, float] = dict(DEFAULT_CAMERA_AREA_COSTS)
        self._navmesh_prebake_task = None
        self._route_measure_enabled: bool = True

    def set_route_measure_enabled(self, enabled: bool) -> None:
        """Toggle route measure calculation (for 'move to x' only; point-and-click never measured)."""
        self._route_measure_enabled = bool(enabled)

    def get_route_measure_enabled(self) -> bool:
        return self._route_measure_enabled

    async def ensure_navmesh_ready(self, max_wait_frames: int = 300) -> bool:
        """
        Proactively check/bake the navmesh so it's ready before the first click.
        Called when player is ready and point-and-click is the default mode.
        Reuses the same logic as _RouteInstance._wait_for_navmesh_ready().
        """
        try:
            import omni.anim.navigation.core as nav_module
            inav = nav_module.acquire_interface()
            if not inav:
                print("[NAVMESH_ROUTE] ⚠️ No navigation interface for pre-bake")
                return True

            if hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking():
                print("[NAVMESH_ROUTE] ⏳ NavMesh bake already in progress, waiting...")
                for frame in range(max_wait_frames):
                    await kit_app.get_app().next_update_async()
                    if not inav.is_navmesh_baking():
                        print("[NAVMESH_ROUTE] ✓ NavMesh bake completed (pre-bake wait)")
                        return True
                    if frame % 60 == 0 and frame > 0:
                        print(f"[NAVMESH_ROUTE] ⏳ Waiting for navmesh bake... ({frame / 60:.1f}s)")
                return False

            navmesh = inav.get_navmesh()
            if navmesh:
                print("[NAVMESH_ROUTE] ✓ NavMesh already available (pre-bake check)")
                return True

            print("[NAVMESH_ROUTE] 🔧 No baked NavMesh found — triggering pre-bake for point-and-click...")
            try:
                if hasattr(inav, "start_navmesh_baking"):
                    inav.start_navmesh_baking()
                elif hasattr(inav, "bake"):
                    inav.bake()
                elif hasattr(inav, "bake_navmesh"):
                    inav.bake_navmesh()
                else:
                    print("[NAVMESH_ROUTE] ⚠️ No bake API found on navigation interface")
                    return True
            except Exception as e:
                print(f"[NAVMESH_ROUTE] ⚠️ Pre-bake trigger failed: {e}")
                return True

            for _ in range(10):
                await kit_app.get_app().next_update_async()

            for frame in range(max_wait_frames):
                await kit_app.get_app().next_update_async()
                is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
                if not is_baking:
                    nm = inav.get_navmesh()
                    if nm:
                        print("[NAVMESH_ROUTE] ✓ NavMesh pre-bake completed successfully")
                        return True
                    if frame < 30:
                        continue
                    print("[NAVMESH_ROUTE] ⚠️ Pre-bake finished but no navmesh available")
                    return False
                if frame % 60 == 0 and frame > 0:
                    print(f"[NAVMESH_ROUTE] ⏳ Pre-bake in progress... ({frame / 60:.1f}s)")
            print("[NAVMESH_ROUTE] ⚠️ Pre-bake timed out")
            return False
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ⚠️ ensure_navmesh_ready exception: {e}")
            return True

    # --------- NavMesh agent settings + rebake ---------

    async def change_step_height_and_rebake(self, step_height: float) -> bool:
        """
        Update agentMaxStepHeight via carb settings (which the baker reads)
        and in stage customLayerData (for persistence), then rebake.
        Returns True on success.
        """
        try:
            import carb.settings
            import omni.usd
            import omni.anim.navigation.core as nav_module

            settings = carb.settings.get_settings()
            _CFG = "/exts/omni.anim.navigation.core/navMesh/config"
            old_val = settings.get(f"{_CFG}/agentMaxStepHeight")

            settings.set(f"{_CFG}/agentMaxStepHeight", float(step_height))
            settings.set(f"/persistent{_CFG}/agentMaxStepHeight", float(step_height))
            print(f"[NAVMESH_ROUTE] agentMaxStepHeight: {old_val} -> {step_height} (carb settings)")

            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if stage:
                try:
                    root_layer = stage.GetRootLayer()
                    custom_data = dict(root_layer.customLayerData)
                    nav_settings = dict(custom_data.get("navmeshSettings", {}))
                    nav_settings["agentMaxStepHeight"] = float(step_height)
                    custom_data["navmeshSettings"] = nav_settings
                    root_layer.customLayerData = custom_data
                except Exception as e:
                    print(f"[NAVMESH_ROUTE] ⚠️ customLayerData update failed (non-fatal): {e}")

            inav = nav_module.acquire_interface()
            if not inav:
                print("[NAVMESH_ROUTE] ⚠️ No navigation interface for rebake")
                return False

            if hasattr(inav, "clear_cache_dir"):
                try:
                    inav.clear_cache_dir()
                except Exception:
                    pass

            if hasattr(inav, "start_navmesh_baking"):
                inav.start_navmesh_baking()
            elif hasattr(inav, "bake"):
                inav.bake()
            elif hasattr(inav, "bake_navmesh"):
                inav.bake_navmesh()
            else:
                print("[NAVMESH_ROUTE] ⚠️ No bake API found")
                return False

            for _ in range(10):
                await kit_app.get_app().next_update_async()

            for frame in range(600):
                await kit_app.get_app().next_update_async()
                is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
                if not is_baking:
                    nm = inav.get_navmesh()
                    if nm:
                        actual = nm.get_agent_max_step_height() if hasattr(nm, "get_agent_max_step_height") else "?"
                        print(f"[NAVMESH_ROUTE] ✓ Rebake completed (requested={step_height}, baked={actual})")
                        for r in list(self._routes.values()):
                            try:
                                r.recalc_now()
                            except Exception:
                                pass
                        return True
                    if frame < 30:
                        continue
                    print("[NAVMESH_ROUTE] ⚠️ Rebake finished but no navmesh available")
                    return False
                if frame % 60 == 0 and frame > 0:
                    print(f"[NAVMESH_ROUTE] ⏳ Rebake in progress... ({frame / 60:.1f}s)")
            print("[NAVMESH_ROUTE] ⚠️ Rebake timed out")
            return False
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ⚠️ change_step_height_and_rebake error: {e}")
            return False

    async def rebake_navmesh(self) -> bool:
        """Trigger a NavMesh rebake without changing agent settings."""
        try:
            import omni.anim.navigation.core as nav_module

            inav = nav_module.acquire_interface()
            if not inav:
                print("[NAVMESH_ROUTE] No navigation interface for rebake")
                return False

            if hasattr(inav, "clear_cache_dir"):
                try:
                    inav.clear_cache_dir()
                except Exception:
                    pass

            if hasattr(inav, "start_navmesh_baking"):
                inav.start_navmesh_baking()
            elif hasattr(inav, "bake"):
                inav.bake()
            elif hasattr(inav, "bake_navmesh"):
                inav.bake_navmesh()
            else:
                print("[NAVMESH_ROUTE] No bake API found")
                return False

            for _ in range(10):
                await kit_app.get_app().next_update_async()

            for frame in range(600):
                await kit_app.get_app().next_update_async()
                is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
                if not is_baking:
                    nm = inav.get_navmesh()
                    if nm:
                        print(f"[NAVMESH_ROUTE] Rebake completed")
                        for r in list(self._routes.values()):
                            try:
                                r.recalc_now()
                            except Exception:
                                pass
                        return True
                    if frame < 30:
                        continue
                    print("[NAVMESH_ROUTE] Rebake finished but no navmesh available")
                    return False
                if frame % 60 == 0 and frame > 0:
                    print(f"[NAVMESH_ROUTE] Rebake in progress... ({frame / 60:.1f}s)")
            print("[NAVMESH_ROUTE] Rebake timed out")
            return False
        except Exception as e:
            print(f"[NAVMESH_ROUTE] rebake_navmesh error: {e}")
            return False

    # --------- Backward compatible single-route API (uses routeId="default") ---------

    def start_route_calculation(self, startpoint_path: str, endpoint_path: str,
                               path_prim: Optional[str] = None,
                               curve_width: Optional[float] = None,
                               enable_periodic_recalc: bool = True) -> bool:
        return self.set_route_for_id(
            "default",
            startpoint_path,
            endpoint_path,
            path_prim=path_prim,
            curve_width=curve_width,
            enable_periodic_recalc=enable_periodic_recalc,
            start_use_ground=True,
            draw_path=True,
            recalc_now_if_active=True,
        )

    @staticmethod
    def _is_prim_path(ref: Any) -> bool:
        return isinstance(ref, str)

    @staticmethod
    def _normalize_vec3_ref(ref: Any) -> Vec3Ref:
        # Accept "/World/PrimPath"
        if isinstance(ref, str):
            return ref
        # Accept (x,y,z) / [x,y,z]
        if isinstance(ref, (list, tuple)) and len(ref) >= 3:
            return (float(ref[0]), float(ref[1]), float(ref[2]))
        raise TypeError(f"Unsupported start/end reference type: {type(ref)}")

    def set_route(
        self,
        start_ref: Any,
        end_ref: Any,
        *,
        path_prim: Optional[str] = None,
        curve_width: Optional[float] = None,
        enable_periodic_recalc: bool = True,
        start_use_ground: Optional[bool] = None,
        draw_path: Optional[bool] = None,
        recalc_now_if_active: bool = True,
    ) -> bool:
        """Backward compatible: set default route."""
        return self.set_route_for_id(
            "default",
            start_ref,
            end_ref,
            path_prim=path_prim,
            curve_width=curve_width,
            enable_periodic_recalc=enable_periodic_recalc,
            start_use_ground=start_use_ground,
            draw_path=draw_path,
            recalc_now_if_active=recalc_now_if_active,
        )

    # --------- Multi-route API ---------

    def set_route_for_id(
        self,
        route_id: str,
        start_ref: Any,
        end_ref: Any,
        *,
        path_prim: Optional[str] = None,
        curve_width: Optional[float] = None,
        enable_periodic_recalc: bool = True,
        start_use_ground: Optional[bool] = None,
        draw_path: Optional[bool] = None,
        recalc_now_if_active: bool = True,
        recalc_interval: Optional[float] = None,
        position_recalc_threshold: Optional[float] = None,
    ) -> bool:
        """
        Create/update a route identified by route_id.

        start_ref/end_ref can be:
        - USD prim paths (str), or
        - world positions (x,y,z) sequences.
        """
        try:
            rid = str(route_id or "default")
            new_start = self._normalize_vec3_ref(start_ref)
            new_end = self._normalize_vec3_ref(end_ref)

            # Default path prim:
            # - Keep old default prim for the legacy/default route
            # - Otherwise, derive a unique curve path per routeId
            if not path_prim:
                if rid == "default":
                    path_prim = "/World/ShortestPathCurve"
                else:
                    path_prim = f"/World/NavmeshRoutes/{_safe_prim_name(rid)}"

            cfg = RouteConfig(
                route_id=rid,
                start_ref=new_start,
                end_ref=new_end,
                start_use_ground=bool(start_use_ground) if start_use_ground is not None else True,
                draw_path=bool(draw_path) if draw_path is not None else True,
                path_prim=str(path_prim),
                curve_width=float(curve_width) if curve_width is not None else 10.0,
                enable_periodic_recalc=bool(enable_periodic_recalc),
                recalc_interval=float(recalc_interval) if recalc_interval is not None else 5.0,
                position_recalc_threshold=float(position_recalc_threshold) if position_recalc_threshold is not None else 10.0,
            )

            route = self._routes.get(rid)
            if route is None:
                route = _RouteInstance(
                    config=cfg,
                    get_camera_area_costs=lambda: dict(self._camera_area_costs),
                    get_route_measure_enabled=lambda: self._route_measure_enabled,
                    dispatch_waypoints=self._dispatch_waypoints,
                )
                self._routes[rid] = route
                route.start()
                dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": True})
                return True

            # Update existing route
            route.update_config(cfg=cfg)
            if recalc_now_if_active:
                route.recalc_now()
            dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": True})
            return True
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ❌ set_route_for_id error: {e}")
            return False

    def _dispatch_waypoints(
        self,
        route_id: str,
        success: bool,
        points: List[Tuple[float, float, float]],
        error: Optional[str],
        measure: Optional[RouteMeasure] = None,
    ) -> None:
        """Publish waypoints to Events2 so other extensions (NPC AI) can consume them; also emit measure for web UI."""
        payload: Dict[str, Any] = {
            "routeId": route_id,
            "success": bool(success),
            "points": [[p[0], p[1], p[2]] for p in (points or [])],
        }
        if error:
            payload["error"] = str(error)
        if measure is not None:
            payload["distanceMetersBase"] = measure.distance_meters_base
            payload["estimatedTimeSecondsBase"] = measure.estimated_time_seconds_base
            if measure.distance_meters_actual is not None:
                payload["distanceMetersActual"] = measure.distance_meters_actual
            if measure.estimated_time_seconds_actual is not None:
                payload["estimatedTimeSecondsActual"] = measure.estimated_time_seconds_actual
        try:
            dispatch_to_events2("navmeshRouteWaypoints", payload)
        except Exception:
            pass
        # Lightweight measure event for web UI (only when we have measure data; not for player/point-and-click)
        if measure is not None:
            try:
                measure_payload: Dict[str, Any] = {
                    "routeId": route_id,
                    "success": bool(success),
                    "distanceMetersBase": measure.distance_meters_base,
                    "estimatedTimeSecondsBase": measure.estimated_time_seconds_base,
                }
                if error:
                    measure_payload["error"] = str(error)
                if measure.distance_meters_actual is not None:
                    measure_payload["distanceMetersActual"] = measure.distance_meters_actual
                if measure.estimated_time_seconds_actual is not None:
                    measure_payload["estimatedTimeSecondsActual"] = measure.estimated_time_seconds_actual
                dispatch_to_events2("navmeshRouteMeasure", measure_payload)
            except Exception:
                pass

    def update_camera_area_costs(self, area_name: str, cost: float) -> None:
        """Update the cost for a camera area (e.g. cctv1_navmesh_area). Higher cost = avoid area."""
        self._camera_area_costs[area_name] = float(cost)
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

    def update_camera_area_costs_batch(self, costs: Dict[str, float]) -> None:
        """Update multiple camera area costs at once."""
        self._camera_area_costs.update({k: float(v) for k, v in costs.items()})
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

    def stop_route_calculation(self) -> None:
        """Backward compatible: stop default route."""
        self.stop_route("default")

    def stop_route(self, route_id: str) -> None:
        rid = str(route_id or "default")
        route = self._routes.pop(rid, None)
        if not route:
            return
        try:
            route.stop()
        finally:
            dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": False})

    def stop_all_routes(self) -> None:
        for rid in list(self._routes.keys()):
            try:
                self.stop_route(rid)
            except Exception:
                pass

    def get_last_path_points(self, route_id: str = "default") -> List[Tuple[float, float, float]]:
        """Return last computed path points for a routeId."""
        route = self._routes.get(str(route_id or "default"))
        if not route:
            return []
        return route.get_last_path_points()

    def compute_routes_to_exits(
        self,
        exit_refs: List[Union[str, Tuple[float, float, float]]],
        player_ref: Any = "/World/PlayerCharacter",
    ) -> List[Dict[str, Any]]:
        """
        Compute path from player to each exit; returns list of measure results sorted by best time (actual, then base).
        Does not create or draw routes; one-shot calculation for exit widget.
        """
        results: List[Dict[str, Any]] = []
        costs = dict(self._camera_area_costs)
        speed = DEFAULT_WALK_SPEED_M_PER_S

        for i, end_ref in enumerate(exit_refs):
            exit_id = str(end_ref) if isinstance(end_ref, str) else f"exit_{i}"
            entry: Dict[str, Any] = {
                "exitRef": end_ref if isinstance(end_ref, str) else (list(end_ref) if isinstance(end_ref, (list, tuple)) else str(end_ref)),
                "exitId": exit_id,
                "success": False,
                "distanceMetersBase": 0.0,
                "estimatedTimeSecondsBase": 0.0,
                "distanceMetersActual": 0.0,
                "estimatedTimeSecondsActual": 0.0,
            }
            try:
                success_base, points_base, _ = calculate_path_points(
                    player_ref,
                    end_ref,
                    start_use_ground=True,
                    camera_area_costs=None,
                )
                success_actual, points_actual, err = calculate_path_points(
                    player_ref,
                    end_ref,
                    start_use_ground=True,
                    camera_area_costs=costs if costs else None,
                )
                if success_actual and points_actual:
                    len_cm = path_length_cm(points_actual)
                    entry["distanceMetersActual"] = len_cm / 100.0
                    entry["estimatedTimeSecondsActual"] = estimate_walk_time_seconds(len_cm, speed)
                    entry["success"] = True
                if success_base and points_base:
                    len_cm_b = path_length_cm(points_base)
                    entry["distanceMetersBase"] = len_cm_b / 100.0
                    entry["estimatedTimeSecondsBase"] = estimate_walk_time_seconds(len_cm_b, speed)
                if not success_actual and err:
                    entry["error"] = str(err)
            except Exception as e:
                entry["error"] = str(e)
            results.append(entry)

        # Sort by estimated time (actual first, then base); best on top
        def sort_key(r: Dict[str, Any]) -> Tuple[float, float]:
            t_actual = r.get("estimatedTimeSecondsActual")
            t_base = r.get("estimatedTimeSecondsBase", 0.0) or 0.0
            if t_actual is not None and t_actual > 0:
                return (t_actual, t_base)
            return (float("inf"), t_base)

        results.sort(key=sort_key)
        return results

