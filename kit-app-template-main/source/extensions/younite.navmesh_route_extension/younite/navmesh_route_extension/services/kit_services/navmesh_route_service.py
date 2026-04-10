import asyncio
import functools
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
)
from .route_measure_service import (
    RouteMeasure,
    compute_route_measure,
    compute_routes_to_exits as compute_routes_to_exits_impl,
    DEFAULT_WALK_SPEED_M_PER_S,
)
from younite.messaging_core_extension.message_utils import dispatch_to_events2

# Routes that get a turn-by-turn guide for the web UI (same IDs as seat/exit/POI navigation).
_NAV_GUIDE_ROUTE_IDS = frozenset({"seat_nav", "exit_nav", "restroom_nav", "quiet_zone_nav"})
_NAV_GUIDE_DESTINATION_KIND = {
    "seat_nav": "seat",
    "exit_nav": "exit",
    "restroom_nav": "restroom",
    "quiet_zone_nav": "quiet_zone",
}

# Default camera area traffic costs: light=1.0, medium=5, heavy=10+
DEFAULT_CAMERA_AREA_COSTS = {"cctv1_navmesh_area": 1.0}

# Via-point within this distance (cm) is considered "reached" during pruning.
VIA_POINT_REACHED_CM = 300.0

# Safety cap: abandon wait for player pathfind after this many seconds.
# The native query keeps running on its thread but we stop caring about it.
PLAYER_PATH_CALC_TIMEOUT_SEC = 1.0

# Between full recalcs, emit lightweight remaining-distance updates at this interval.
# Only active for non-player routes with route measure enabled.
# 0.1s = high-rate UI test (more WebRTC traffic); production was 1.5s.
LIGHTWEIGHT_MEASURE_INTERVAL_SEC = 0.5

# Remaining path length (cm) along the route polyline for lightweight arrival (POI routes).
ROUTE_ARRIVAL_THRESHOLD_CM = 100.0
# seat_nav with autoMove off: user walks with point-and-click — use a larger radius so arrival
# (CU celebration) fires in the aisle / approach, not only when standing on the seat.
ROUTE_SEAT_MANUAL_NEAR_THRESHOLD_CM = 250.0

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
    via_points: List[Tuple[float, float, float]] = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.via_points is None:
            self.via_points = []


class _RouteInstance:
    def __init__(
        self,
        *,
        config: RouteConfig,
        get_camera_area_costs: Callable[[], Dict[str, float]],
        get_sound_area_costs: Callable[[], Dict[str, float]],
        get_route_measure_enabled: Callable[[], bool],
        dispatch_waypoints: Callable[
            [str, bool, List[Tuple[float, float, float]], Optional[str], Optional[RouteMeasure]],
            None,
        ],
    ):
        self._cfg = config
        self._get_camera_area_costs = get_camera_area_costs
        self._get_sound_area_costs = get_sound_area_costs
        self._get_route_measure_enabled = get_route_measure_enabled
        self._dispatch_waypoints = dispatch_waypoints

        self._is_active = False
        self._dirty = True
        self._auto_move_active = False
        self._last_path_points: List[Tuple[float, float, float]] = []
        self._last_start_pos: Optional[Tuple[float, float, float]] = None
        self._last_end_pos: Optional[Tuple[float, float, float]] = None
        self._initial_task = None
        self._recalculation_task = None
        # Point-and-click: monotonic gen per click. After a frame yield the gen is re-checked;
        # if a newer click arrived during the yield the old one is skipped.
        self._player_calc_gen: int = 0

        # Turn-by-turn guide (navigation_guide.py); cleared when route recalculates or stops.
        self._nav_milestones: List[Dict[str, Any]] = []
        self._nav_total_cm: float = 0.0
        self._nav_guide_public: Optional[Dict[str, Any]] = None
        # seat_nav + auto_move: log once within ROUTE_ARRIVAL_THRESHOLD_CM; route stays until polyline end.
        self._seat_proximity_toast_sent: bool = False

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

    def clear_navigation_runtime(self) -> None:
        self._nav_milestones = []
        self._nav_total_cm = 0.0
        self._nav_guide_public = None

    def set_navigation_runtime(self, guide: Dict[str, Any]) -> None:
        self._nav_milestones = list(guide.get("milestones") or [])
        self._nav_total_cm = float(guide.get("totalCm") or 0.0)
        self._nav_guide_public = {
            "destinationKind": guide.get("destinationKind") or "unknown",
            "steps": list(guide.get("steps") or []),
            "totalDistanceMeters": guide.get("totalDistanceMeters"),
        }

    def navigation_measure_extras(self) -> Dict[str, Any]:
        """Live distance/action to next maneuver for navmeshRouteMeasure."""
        if not self._nav_milestones or len(self._last_path_points) < 2:
            return {}
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if not stage:
                return {}
            start_pos = resolve_position(stage, self._cfg.start_ref, use_ground=self._cfg.start_use_ground)
            player_pos = (float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))
            from .navigation_guide import next_maneuver_from_player

            nxt = next_maneuver_from_player(player_pos, self._last_path_points, self._nav_milestones)
            if nxt:
                return {
                    "navigationNextMeters": round(float(nxt["meters"]), 1),
                    "navigationNextAction": str(nxt["action"]),
                }
        except Exception:
            pass
        return {}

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

    def _wants_validated_straighten(self) -> bool:
        """Validated XZ straightening for walking routes (player, seat, exit, restroom, etc.)."""
        return True

    def _next_player_calc_gen(self) -> int:
        self._player_calc_gen += 1
        return self._player_calc_gen

    def _player_compute_in_thread(
        self,
        my_gen: int,
        start_ref: Vec3Ref,
        end_ref: Vec3Ref,
        start_use_ground: bool,
        all_costs: Dict[str, float],
    ) -> Tuple[bool, List[Tuple[float, float, float]], Optional[str], Optional[RouteMeasure]]:
        """Run on a worker thread. Checks gen before the expensive native call."""
        try:
            if my_gen != self._player_calc_gen:
                return False, [], "superseded", None
            success, points_gf, error = calculate_path_points(
                start_ref,
                end_ref,
                start_use_ground=start_use_ground,
                camera_area_costs=all_costs if all_costs else None,
                apply_navmesh_validated_straighten=True,
                is_stale=lambda: my_gen != self._player_calc_gen,
            )
            if my_gen != self._player_calc_gen:
                return False, [], "superseded", None
            points = [(float(p[0]), float(p[1]), float(p[2])) for p in points_gf] if success and points_gf else []
            if not success:
                return False, [], error, None
            if points:
                from ...scripts.navmesh_shortest_path import smooth_path_xz
                points = smooth_path_xz(points)
            return True, points, None, None
        except Exception as e:
            return False, [], str(e), None

    def _apply_player_compute_result(
        self,
        ok: bool,
        points: List[Tuple[float, float, float]],
        err: Optional[str],
        measure: Optional[RouteMeasure],
    ) -> None:
        if not self._is_active:
            return
        if not ok:
            self._dirty = False
            self._dispatch_waypoints(self._cfg.route_id, False, [], err or "Path calculation failed", measure)
            print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ❌ Initial calc failed: {err}")
            return
        if self._cfg.draw_path and points:
            from pxr import Gf
            pts_gf = [Gf.Vec3f(float(p[0]), float(p[1]), float(p[2])) for p in points]
            d_ok, draw_err = draw_path_curve(pts_gf, path_prim=self._cfg.path_prim, curve_width=self._cfg.curve_width)
            if not d_ok:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ Draw failed: {draw_err}")
        self._last_path_points = points
        self._cache_positions()
        self._dirty = False
        self._dispatch_waypoints(self._cfg.route_id, True, points, None, measure)
        print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ✅ Path calculated: {len(points)} waypoints (draw={self._cfg.draw_path})")

    async def _do_player_compute_for_gen(self, my_gen: int) -> None:
        """Run pathfind in a thread with a 1s timeout safety cap."""
        if not self._is_active or str(self._cfg.route_id) != "player":
            return
        await kit_app.get_app().next_update_async()
        if not self._is_active or my_gen != self._player_calc_gen:
            return
        merged: Dict[str, float] = {}
        cc = self._get_camera_area_costs() or {}
        sc = self._get_sound_area_costs() or {}
        if cc:
            merged.update(cc)
        if sc:
            merged.update(sc)
        loop = asyncio.get_running_loop()
        thread_call = functools.partial(
            self._player_compute_in_thread,
            my_gen,
            self._cfg.start_ref,
            self._cfg.end_ref,
            bool(self._cfg.start_use_ground),
            merged,
        )
        try:
            result = await asyncio.wait_for(
                loop.run_in_executor(None, thread_call),
                PLAYER_PATH_CALC_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            if not self._is_active or my_gen != self._player_calc_gen:
                return
            self._apply_player_compute_result(
                False, [],
                f"Path calculation timed out ({PLAYER_PATH_CALC_TIMEOUT_SEC}s). Try a nearby walkable spot.",
                None,
            )
            return
        except asyncio.CancelledError:
            raise
        except Exception as e:
            if not self._is_active or my_gen != self._player_calc_gen:
                return
            self._apply_player_compute_result(False, [], str(e), None)
            return
        if not self._is_active or my_gen != self._player_calc_gen:
            return
        ok, points, err, measure = result
        if err == "superseded":
            return
        self._apply_player_compute_result(ok, points, err, measure)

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

    @staticmethod
    def _dist_xz(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
        dx = a[0] - b[0]
        dz = a[2] - b[2]
        return (dx * dx + dz * dz) ** 0.5

    def _prune_passed_via_points(
        self,
        player_pos: Tuple[float, float, float],
        via_points: List[Tuple[float, float, float]],
        end_pos: Optional[Tuple[float, float, float]] = None,
    ) -> List[Tuple[float, float, float]]:
        """
        Remove via_points the player has already passed so recalculation
        doesn't route backwards.

        Iterates from the front of the list and checks each waypoint with
        a **dot-product direction test**: if the player is "ahead" of
        ``wp[i]`` along the route direction (``wp[i] → successor``), the
        waypoint is behind the player and is pruned.  Stops at the first
        waypoint the player has not yet passed.

        For the **last** via_point, ``end_pos`` (the final destination,
        e.g. the seat) is used as the successor so that even the last
        waypoint can be pruned when the player is already past it.

        If the player is within ``VIA_POINT_REACHED_CM`` of the current
        head waypoint after directional pruning, that waypoint is also
        dropped (already reached).
        """
        if not via_points:
            return []

        n = len(via_points)
        prune_to = 0

        successors = list(via_points[1:])
        if end_pos is not None:
            successors.append(end_pos)

        for i in range(len(successors)):
            wp_curr = via_points[i]
            wp_next = successors[i]
            rdx = wp_next[0] - wp_curr[0]
            rdz = wp_next[2] - wp_curr[2]
            pdx = player_pos[0] - wp_curr[0]
            pdz = player_pos[2] - wp_curr[2]
            dot = rdx * pdx + rdz * pdz
            if dot > 0:
                prune_to = i + 1
            else:
                break

        if prune_to < n:
            if self._dist_xz(player_pos, via_points[prune_to]) < VIA_POINT_REACHED_CM:
                prune_to += 1

        pruned = via_points[prune_to:]
        if prune_to > 0:
            print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Pruned {prune_to} passed via-points, {len(pruned)} remaining")
        return pruned

    def _compute_multi_segment(
        self,
        all_costs: Dict[str, float],
    ) -> Tuple[bool, List[Tuple[float, float, float]], Optional[str]]:
        """Compute a multi-segment path through via_points and concatenate."""
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if stage:
                start_pos = resolve_position(stage, self._cfg.start_ref, use_ground=self._cfg.start_use_ground)
                player_pos = (float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))
                end_gf = resolve_position(stage, self._cfg.end_ref, use_ground=False)
                end_pos = (float(end_gf[0]), float(end_gf[1]), float(end_gf[2]))
                vps = self._prune_passed_via_points(player_pos, self._cfg.via_points, end_pos)
            else:
                vps = list(self._cfg.via_points)
        except Exception:
            vps = list(self._cfg.via_points)

        if not vps:
            ok, pts_gf, err = calculate_path_points(
                self._cfg.start_ref,
                self._cfg.end_ref,
                start_use_ground=self._cfg.start_use_ground,
                camera_area_costs=all_costs if all_costs else None,
                apply_navmesh_validated_straighten=False,
            )
            if not ok:
                return False, [], err
            return True, [(float(p[0]), float(p[1]), float(p[2])) for p in pts_gf], None

        legs: List[Tuple[Any, Any, bool]] = []
        legs.append((self._cfg.start_ref, vps[0], True))
        for i in range(len(vps) - 1):
            legs.append((vps[i], vps[i + 1], False))
        legs.append((vps[-1], self._cfg.end_ref, False))

        all_points: List[Tuple[float, float, float]] = []

        for seg_idx, (seg_start, seg_end, use_ground) in enumerate(legs):
            ok, pts_gf, err = calculate_path_points(
                seg_start,
                seg_end,
                start_use_ground=use_ground,
                camera_area_costs=all_costs if all_costs else None,
                apply_navmesh_validated_straighten=False,
            )
            if not ok:
                return False, [], f"Segment {seg_idx} failed: {err}"

            seg_pts = [(float(p[0]), float(p[1]), float(p[2])) for p in pts_gf]
            if all_points and seg_pts:
                seg_pts = seg_pts[1:]
            all_points.extend(seg_pts)

        if len(all_points) < 2:
            return False, [], "Multi-segment path too short after concatenation"
        return True, all_points, None

    def _compute_and_optionally_draw(self) -> Tuple[bool, List[Tuple[float, float, float]], Optional[str], Optional[RouteMeasure]]:
        cam_costs = self._get_camera_area_costs() or {}
        snd_costs = self._get_sound_area_costs() or {}
        all_costs: Dict[str, float] = {}
        if cam_costs:
            all_costs.update(cam_costs)
        if snd_costs:
            all_costs.update(snd_costs)
        do_measure = (self._cfg.route_id != "player") and self._get_route_measure_enabled()

        has_via = bool(self._cfg.via_points)

        if has_via:
            success, points, error = self._compute_multi_segment(all_costs)
            measure = None
            if success and do_measure and points:
                from ...scripts.navmesh_shortest_path import path_length_cm, estimate_walk_time_seconds
                len_cm = path_length_cm(points)
                dist_m = len_cm / 100.0
                time_s = estimate_walk_time_seconds(len_cm, DEFAULT_WALK_SPEED_M_PER_S)
                measure = RouteMeasure(
                    distance_meters_base=dist_m,
                    estimated_time_seconds_base=time_s,
                    distance_meters_actual=dist_m,
                    estimated_time_seconds_actual=time_s,
                )
        elif do_measure:
            success, points, measure, error = compute_route_measure(
                self._cfg.start_ref,
                self._cfg.end_ref,
                start_use_ground=self._cfg.start_use_ground,
                camera_area_costs=cam_costs if cam_costs else None,
                sound_area_costs=snd_costs if snd_costs else None,
                include_base=True,
                speed_m_per_s=DEFAULT_WALK_SPEED_M_PER_S,
            )
        else:
            success, points_gf, error = calculate_path_points(
                self._cfg.start_ref,
                self._cfg.end_ref,
                start_use_ground=self._cfg.start_use_ground,
                camera_area_costs=all_costs if all_costs else None,
                apply_navmesh_validated_straighten=self._wants_validated_straighten(),
            )
            points = [(float(p[0]), float(p[1]), float(p[2])) for p in points_gf] if success and points_gf else []
            measure = None

        if not success:
            return False, [], error, (measure if do_measure else None)

        if points:
            from ...scripts.navmesh_shortest_path import smooth_path_xz
            points = smooth_path_xz(points)

        if self._cfg.draw_path and points:
            from pxr import Gf
            pts_gf = [Gf.Vec3f(float(p[0]), float(p[1]), float(p[2])) for p in points]
            ok, draw_err = draw_path_curve(pts_gf, path_prim=self._cfg.path_prim, curve_width=self._cfg.curve_width)
            if not ok:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ Draw failed: {draw_err}")

        self._last_path_points = points
        self._cache_positions()
        self._dirty = False
        return True, points, None, measure

    @staticmethod
    def _remaining_distance_along_path(
        player_pos: Tuple[float, float, float],
        path_points: List[Tuple[float, float, float]],
    ) -> float:
        """Compute remaining distance (cm) from the player's projection on the polyline to the end.

        Uses XZ projection to find the nearest segment (robust against slight Y drift),
        then sums 3D segment lengths for the remaining path.
        """
        if len(path_points) < 2:
            return 0.0

        px, pz = player_pos[0], player_pos[2]
        best_seg = 0
        best_dist_sq = float("inf")
        best_t = 0.0

        for i in range(len(path_points) - 1):
            ax, az = path_points[i][0], path_points[i][2]
            bx, bz = path_points[i + 1][0], path_points[i + 1][2]
            dx, dz = bx - ax, bz - az
            seg_len_sq = dx * dx + dz * dz
            if seg_len_sq < 1e-12:
                t = 0.0
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / seg_len_sq))
            proj_x = ax + t * dx
            proj_z = az + t * dz
            d_sq = (px - proj_x) ** 2 + (pz - proj_z) ** 2
            if d_sq < best_dist_sq:
                best_dist_sq = d_sq
                best_seg = i
                best_t = t

        remaining = 0.0
        a = path_points[best_seg]
        b = path_points[best_seg + 1]
        seg_len = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** 0.5
        remaining += seg_len * (1.0 - best_t)

        for i in range(best_seg + 1, len(path_points) - 1):
            a = path_points[i]
            b = path_points[i + 1]
            remaining += ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** 0.5

        return remaining

    def _emit_lightweight_measure(self) -> bool:
        """Emit a remaining-distance update using the stored path polyline (no NavMesh re-query).

        Returns True if the player has arrived at the destination (route stopped).
        """
        if self._cfg.route_id in ("player", "default"):
            return False
        if not self._get_route_measure_enabled():
            return False
        if not self._last_path_points or len(self._last_path_points) < 2:
            return False
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if not stage:
                return False
            start_pos = resolve_position(stage, self._cfg.start_ref, use_ground=self._cfg.start_use_ground)
            player_pos = (float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))

            remaining_cm = self._remaining_distance_along_path(player_pos, self._last_path_points)

            rid = str(self._cfg.route_id)

            # seat_nav + directions only: wider threshold + arrival (same CU as auto-walk on web).
            if rid == "seat_nav" and not self._auto_move_active:
                if remaining_cm < ROUTE_SEAT_MANUAL_NEAR_THRESHOLD_CM:
                    print(
                        f"[NAVMESH_ROUTE:{rid}] ✅ Near seat ({remaining_cm:.0f} cm < "
                        f"{ROUTE_SEAT_MANUAL_NEAR_THRESHOLD_CM:.0f} cm), auto-move off — manual arrival"
                    )
                    dispatch_to_events2(
                        "navmeshRouteArrival",
                        {"routeId": rid, "manualNearDestination": True},
                    )
                    self.stop(waypoint_error="lightweight_arrival")
                    return True

            if remaining_cm < ROUTE_ARRIVAL_THRESHOLD_CM:
                # seat_nav + auto-walk: keep route until polyline end → snap → autoMoveStatus.
                if rid == "seat_nav":
                    if self._auto_move_active:
                        if not self._seat_proximity_toast_sent:
                            self._seat_proximity_toast_sent = True
                            print(
                                f"[NAVMESH_ROUTE:{rid}] 📍 Within threshold ({remaining_cm:.0f} cm), auto-move on — "
                                f"continuing to path end; UI uses measures until autoMoveStatus arrived"
                            )
                else:
                    print(
                        f"[NAVMESH_ROUTE:{rid}] ✅ Arrival detected ({remaining_cm:.0f} cm remaining "
                        f"< {ROUTE_ARRIVAL_THRESHOLD_CM:.0f})"
                    )
                    dispatch_to_events2("navmeshRouteArrival", {"routeId": rid})
                    self.stop(waypoint_error="lightweight_arrival")
                    return True

            remaining_m = remaining_cm / 100.0
            remaining_s = remaining_m / DEFAULT_WALK_SPEED_M_PER_S if DEFAULT_WALK_SPEED_M_PER_S > 0 else 0.0

            measure_payload: Dict[str, Any] = {
                "routeId": self._cfg.route_id,
                "success": True,
                "distanceMetersBase": remaining_m,
                "estimatedTimeSecondsBase": remaining_s,
                "distanceMetersActual": remaining_m,
                "estimatedTimeSecondsActual": remaining_s,
            }
            measure_payload.update(self.navigation_measure_extras())
            dispatch_to_events2("navmeshRouteMeasure", measure_payload)
        except Exception:
            pass
        return False

    def recalc_now(self) -> None:
        if not self._is_active:
            return
        if self._cfg.route_id == "player":
            # Immediately stop any in-progress auto-move so the user sees their
            # click registered — the auto-mover clears on success=false.
            self._dispatch_waypoints(self._cfg.route_id, False, [], "recalculating", None)
            g = self._next_player_calc_gen()
            asyncio.ensure_future(self._do_player_compute_for_gen(g))
            return
        ok, points, err, measure = self._compute_and_optionally_draw()
        self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)

    async def _initial_calc(self) -> None:
        try:
            if not await self._wait_for_navmesh_ready():
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ⚠️ Timeout waiting for navmesh bake; attempting anyway...")
            if self._cfg.route_id == "player":
                g = self._next_player_calc_gen()
                await self._do_player_compute_for_gen(g)
                return
            ok, points, err, measure = self._compute_and_optionally_draw()
            self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)
            if ok:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ✅ Path calculated: {len(points)} waypoints (draw={self._cfg.draw_path})")
            else:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] ❌ Initial calc failed: {err}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self._dispatch_waypoints(self._cfg.route_id, False, [], str(e), None)

    def _needs_full_recalc(self) -> bool:
        """Full recalc is needed when the route is dirty, or the player moved
        significantly while NOT in auto-move.  During auto-move the player
        follows the stored polyline, so lightweight remaining-distance updates
        suffice and expensive NavMesh re-queries are skipped."""
        if self._dirty:
            return True
        if self._auto_move_active:
            return False
        if self._should_recalculate_positions():
            return True
        return False

    async def _periodic_loop(self) -> None:
        full_recalc_elapsed = 0.0
        try:
            while self._is_active and self._cfg.enable_periodic_recalc:
                await asyncio.sleep(LIGHTWEIGHT_MEASURE_INTERVAL_SEC)
                if not self._is_active or not self._cfg.enable_periodic_recalc:
                    break

                full_recalc_elapsed += LIGHTWEIGHT_MEASURE_INTERVAL_SEC

                if full_recalc_elapsed >= self._cfg.recalc_interval:
                    full_recalc_elapsed = 0.0
                    if not self._needs_full_recalc():
                        if self._emit_lightweight_measure():
                            break
                        continue
                    if self._cfg.route_id == "player":
                        g = self._next_player_calc_gen()
                        await self._do_player_compute_for_gen(g)
                    else:
                        ok, points, err, measure = self._compute_and_optionally_draw()
                        self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)
                    continue

                if self._emit_lightweight_measure():
                    break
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

    def stop(self, waypoint_error: Optional[str] = None) -> None:
        was_active = self._is_active
        self._is_active = False
        try:
            if self._initial_task and not self._initial_task.done():
                self._initial_task.cancel()
        except Exception:
            pass
        self._initial_task = None
        try:
            if str(self._cfg.route_id) == "player":
                self._next_player_calc_gen()
        except Exception:
            pass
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
            err = waypoint_error if waypoint_error is not None else "stopped"
            self._dispatch_waypoints(self._cfg.route_id, False, [], err, None)


class NavMeshRouteService:
    """Manager for multiple NavMesh routes (routeId keyed)."""

    def __init__(self):
        self._routes: Dict[str, _RouteInstance] = {}
        self._camera_area_costs: Dict[str, float] = dict(DEFAULT_CAMERA_AREA_COSTS)
        self._sound_area_costs: Dict[str, float] = {}
        self._navmesh_prebake_task = None
        self._route_measure_enabled: bool = True
        self._crowd_costs_active: bool = False
        self._sound_costs_active: bool = False
        self._player_costs_active: bool = False
        self._face_pending_routes: set = set()

    def _get_all_area_costs(self) -> Dict[str, float]:
        merged: Dict[str, float] = {}
        if self._crowd_costs_active:
            merged.update(self._camera_area_costs)
        if self._sound_costs_active:
            merged.update(self._sound_area_costs)
        return merged

    def set_route_measure_enabled(self, enabled: bool) -> None:
        """Toggle route measure calculation (for 'move to x' only; point-and-click never measured)."""
        self._route_measure_enabled = bool(enabled)

    def get_route_measure_enabled(self) -> bool:
        return self._route_measure_enabled

    def set_cost_category_active(self, category: str, active: bool) -> None:
        """Toggle whether a cost category (crowd/sound) is included in pathfinding.

        When inactive, costs for that category are treated as 1.0 (default/no effect).
        Slider values remain stored and are used when re-activated.
        """
        changed = False
        if category == "crowd":
            changed = self._crowd_costs_active != active
            self._crowd_costs_active = active
        elif category == "sound":
            changed = self._sound_costs_active != active
            self._sound_costs_active = active
        elif category == "player":
            changed = self._player_costs_active != active
            self._player_costs_active = active
        else:
            print(f"[NAVMESH_ROUTE] Unknown cost category: {category}")
            return
        if changed:
            print(f"[NAVMESH_ROUTE] Cost category '{category}' active: {active}")
            for r in list(self._routes.values()):
                try:
                    r.recalc_now()
                except Exception:
                    pass

    _NAVMESH_BAKE_TIMEOUT_SEC = 30.0

    async def ensure_navmesh_ready(self) -> bool:
        """
        Ensure a baked NavMesh is available, triggering a bake if needed.
        All waits are predicate-driven with a wall-clock deadline — no fixed frame counts.
        """
        import time

        try:
            import omni.anim.navigation.core as nav_module
            inav = nav_module.acquire_interface()
            if not inav:
                print("[NAVMESH_ROUTE] No navigation interface for pre-bake")
                return True

            deadline = time.monotonic() + self._NAVMESH_BAKE_TIMEOUT_SEC

            if hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking():
                print("[NAVMESH_ROUTE] NavMesh bake already in progress, waiting...")
                while time.monotonic() < deadline:
                    await kit_app.get_app().next_update_async()
                    if not inav.is_navmesh_baking():
                        print("[NAVMESH_ROUTE] NavMesh bake completed (pre-bake wait)")
                        return True
                print("[NAVMESH_ROUTE] NavMesh bake timed out (already-in-progress)")
                return False

            navmesh = inav.get_navmesh()
            if navmesh:
                print("[NAVMESH_ROUTE] NavMesh already available (pre-bake check)")
                return True

            print("[NAVMESH_ROUTE] No baked NavMesh found — triggering pre-bake...")
            try:
                if hasattr(inav, "start_navmesh_baking"):
                    inav.start_navmesh_baking()
                elif hasattr(inav, "bake"):
                    inav.bake()
                elif hasattr(inav, "bake_navmesh"):
                    inav.bake_navmesh()
                else:
                    print("[NAVMESH_ROUTE] No bake API found on navigation interface")
                    return True
            except Exception as e:
                print(f"[NAVMESH_ROUTE] Pre-bake trigger failed: {e}")
                return True

            while time.monotonic() < deadline:
                await kit_app.get_app().next_update_async()
                is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
                if not is_baking:
                    nm = inav.get_navmesh()
                    if nm:
                        print("[NAVMESH_ROUTE] NavMesh pre-bake completed successfully")
                        return True
                    # Baking API returned but navmesh still None — keep polling until deadline.
            print("[NAVMESH_ROUTE] Pre-bake timed out")
            return False
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ensure_navmesh_ready exception: {e}")
            return True

    # --------- NavMesh agent settings + rebake ---------

    async def change_agent_settings_and_rebake(self, agent_settings: dict) -> bool:
        """
        Update navmesh agent settings via carb settings (which the baker reads)
        and in stage customLayerData (for persistence), then rebake.
        ``agent_settings`` maps setting names (e.g. "agentMaxStepHeight") to values.
        Returns True on success.
        """
        try:
            import carb.settings
            import omni.usd
            import omni.anim.navigation.core as nav_module

            settings = carb.settings.get_settings()
            _CFG = "/exts/omni.anim.navigation.core/navMesh/config"

            for key, value in agent_settings.items():
                old_val = settings.get(f"{_CFG}/{key}")
                settings.set(f"{_CFG}/{key}", float(value))
                settings.set(f"/persistent{_CFG}/{key}", float(value))
                print(f"[NAVMESH_ROUTE] {key}: {old_val} -> {value} (carb settings)")

            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if stage:
                try:
                    root_layer = stage.GetRootLayer()
                    custom_data = dict(root_layer.customLayerData)
                    nav_settings = dict(custom_data.get("navmeshSettings", {}))
                    for key, value in agent_settings.items():
                        nav_settings[key] = float(value)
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

            step_height = agent_settings.get("agentMaxStepHeight")
            for frame in range(600):
                await kit_app.get_app().next_update_async()
                is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
                if not is_baking:
                    nm = inav.get_navmesh()
                    if nm:
                        actual = nm.get_agent_max_step_height() if hasattr(nm, "get_agent_max_step_height") else "?"
                        print(f"[NAVMESH_ROUTE] ✓ Rebake completed (stepHeight requested={step_height}, baked={actual})")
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
            print(f"[NAVMESH_ROUTE] ⚠️ change_agent_settings_and_rebake error: {e}")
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

    def recalc_all_routes(self) -> None:
        """Recalculate all active routes (called by the orchestrator after a bake)."""
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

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
            draw_path=False,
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

    def set_auto_move(self, route_id: str, active: bool) -> None:
        """Toggle the auto-move flag on a route instance."""
        route = self._routes.get(route_id)
        if route is not None:
            route._auto_move_active = active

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
        face_direction: bool = False,
        via_points: Optional[List[Tuple[float, float, float]]] = None,
        auto_move: bool = False,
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

            if face_direction:
                self._face_pending_routes.add(rid)

            # Default path prim:
            # - Keep old default prim for the legacy/default route
            # - Otherwise, derive a unique curve path per routeId
            if not path_prim:
                if rid == "default":
                    path_prim = "/World/ShortestPathCurve"
                else:
                    path_prim = f"/World/NavmeshRoutes/{_safe_prim_name(rid)}"

            # Resolve via_points: None = inherit from existing route, [] = clear
            existing_route = self._routes.get(rid)
            if via_points is not None:
                resolved_via = list(via_points)
            elif existing_route is not None:
                resolved_via = list(existing_route._cfg.via_points)
            else:
                resolved_via = []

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
                via_points=resolved_via,
            )

            route = existing_route
            is_player_route = rid in ("player", "default")
            if route is None:
                route = _RouteInstance(
                    config=cfg,
                    get_camera_area_costs=lambda _p=is_player_route: dict(self._camera_area_costs) if (self._player_costs_active if _p else self._crowd_costs_active) else {},
                    get_sound_area_costs=lambda _p=is_player_route: dict(self._sound_area_costs) if (self._player_costs_active if _p else self._sound_costs_active) else {},
                    get_route_measure_enabled=lambda: self._route_measure_enabled,
                    dispatch_waypoints=self._dispatch_waypoints,
                )
                route._auto_move_active = auto_move
                self._routes[rid] = route
                route.start()
                dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": True})
                return True

            # Update existing route
            route._auto_move_active = auto_move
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
        rid = str(route_id)
        pts = points or []
        route_inst = self._routes.get(rid)
        if route_inst is not None:
            if rid == "seat_nav" and success and len(pts) >= 2:
                route_inst._seat_proximity_toast_sent = False
            route_inst.clear_navigation_runtime()
            if success and len(pts) >= 2 and rid in _NAV_GUIDE_ROUTE_IDS:
                try:
                    from .navigation_guide import build_navigation_guide

                    dest = _NAV_GUIDE_DESTINATION_KIND.get(rid, "unknown")
                    guide = build_navigation_guide(pts, dest)
                    if guide:
                        route_inst.set_navigation_runtime(guide)
                except Exception:
                    pass

        payload: Dict[str, Any] = {
            "routeId": route_id,
            "success": bool(success),
            "points": [[p[0], p[1], p[2]] for p in pts],
        }
        if error:
            payload["error"] = str(error)
        if success and route_id in self._face_pending_routes:
            self._face_pending_routes.discard(route_id)
            payload["faceDirection"] = True
        elif not success:
            self._face_pending_routes.discard(route_id)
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

        if route_inst is not None and route_inst._nav_guide_public and success:
            try:
                guide_payload: Dict[str, Any] = {
                    "routeId": route_id,
                    "success": True,
                    **route_inst._nav_guide_public,
                }
                dispatch_to_events2("navmeshRouteGuide", guide_payload)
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
                if measure.distance_meters_crowd_delta is not None:
                    measure_payload["distanceMetersCrowdDelta"] = measure.distance_meters_crowd_delta
                if measure.estimated_time_seconds_crowd_delta is not None:
                    measure_payload["estimatedTimeSecondsCrowdDelta"] = measure.estimated_time_seconds_crowd_delta
                if measure.distance_meters_sound_delta is not None:
                    measure_payload["distanceMetersSoundDelta"] = measure.distance_meters_sound_delta
                if measure.estimated_time_seconds_sound_delta is not None:
                    measure_payload["estimatedTimeSecondsSoundDelta"] = measure.estimated_time_seconds_sound_delta
                if route_inst is not None:
                    measure_payload.update(route_inst.navigation_measure_extras())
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

    def update_sound_area_costs(self, area_name: str, cost: float) -> None:
        """Update the cost for a sound area. Higher cost = avoid area."""
        self._sound_area_costs[area_name] = float(cost)
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

    def update_sound_area_costs_batch(self, costs: Dict[str, float]) -> None:
        """Update multiple sound area costs at once."""
        self._sound_area_costs.update({k: float(v) for k, v in costs.items()})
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
        use_waypoints: bool = False,
    ) -> List[Dict[str, Any]]:
        """Delegate to route measure service; one-shot player→exits for exit widget."""
        return compute_routes_to_exits_impl(
            player_ref,
            exit_refs,
            camera_area_costs=dict(self._camera_area_costs) if self._crowd_costs_active else {},
            sound_area_costs=dict(self._sound_area_costs) if self._sound_costs_active else {},
            speed_m_per_s=DEFAULT_WALK_SPEED_M_PER_S,
            use_waypoints=use_waypoints,
        )

