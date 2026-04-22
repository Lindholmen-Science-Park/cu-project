"""
Route calculation engine — per-route state machine and configuration.

Contains RouteConfig (dataclass) and _RouteInstance (async lifecycle, pathfinding,
via-point pruning, measurement, arrival detection).  Used by NavMeshRouteService
which manages multiple RouteInstances keyed by route_id.
"""
from __future__ import annotations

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
    DEFAULT_WALK_SPEED_M_PER_S,
)
from younite.messaging_core_extension.message_utils import dispatch_to_events2

# Via-point within this distance (cm) is considered "reached" during pruning.
VIA_POINT_REACHED_CM = 300.0

# Safety cap: abandon wait for player pathfind after this many seconds.
PLAYER_PATH_CALC_TIMEOUT_SEC = 1.0

# Between full recalcs, emit lightweight remaining-distance updates at this interval.
LIGHTWEIGHT_MEASURE_INTERVAL_SEC = 0.5

# Remaining path length (cm) along the route polyline for lightweight arrival (POI routes).
ROUTE_ARRIVAL_THRESHOLD_CM = 100.0
# seat_nav with autoMove off: user walks with point-and-click — use a larger radius so arrival
# (CU celebration) fires in the aisle / approach, not only when standing on the seat.
ROUTE_SEAT_MANUAL_NEAR_THRESHOLD_CM = 250.0
# Maximum vertical (Y, up-axis) separation between the player and the projected point on
# the route polyline that still counts as "arrived". The horizontal projection in
# `_remaining_distance_along_path` ignores Y entirely, so a user walking in a corridor a
# few meters below a stair-top seat could otherwise land near the polyline endpoint in XZ
# and trigger a false manual arrival. Set to ~2 m to comfortably allow head clearance and
# stair half-steps while rejecting being on a different floor level.
ROUTE_ARRIVAL_VERTICAL_TOLERANCE_CM = 200.0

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
    # Callable returning the INavMesh handle this route should query (or None
    # for "use Kit's active navmesh"). Supplied by NavMeshRouteService so
    # wheelchair/walking POI meshes can be selected instantly per mode.
    get_navmesh_override: Optional[Callable[[], Optional[object]]] = None
    # Callable returning the active mode name ('walking' | 'wheelchair') for
    # logging only. Returns None if the mode cache isn't wired up.
    get_navmesh_mode: Optional[Callable[[], Optional[str]]] = None

    # ── Preset polyline (non-NavMesh source) ────────────────────────────
    # When ``preset_polyline`` is set, the engine treats the route as
    # pre-computed and skips NavMesh pathfinding entirely. Used by the
    # bird-eye directions composer to publish hybrid NavMesh+OSM routes
    # through the exact same pipeline (dispatch_waypoints, draw_path,
    # lightweight arrival detection) as NavMesh-only routes so the web
    # UI and auto-mover behaviour stay identical.
    #
    # ``preset_segment_speeds`` is a per-segment speed multiplier list
    # of length ``len(polyline) - 1``; the auto-mover uses it to speed
    # up OSM legs relative to NavMesh legs. ``preset_distance_meters``
    # and ``preset_estimated_time_seconds`` feed the web "distance /
    # ETA" badge via ``navmeshRouteMeasure``.
    preset_polyline: Optional[List[Tuple[float, float, float]]] = None
    preset_segment_speeds: Optional[List[float]] = None
    preset_distance_meters: Optional[float] = None
    preset_estimated_time_seconds: Optional[float] = None

    def __post_init__(self):
        if self.via_points is None:
            self.via_points = []

    @property
    def has_preset(self) -> bool:
        return bool(self.preset_polyline) and len(self.preset_polyline) >= 2


class RouteInstance:
    """Per-route state machine: async lifecycle, pathfinding, measurement, arrival."""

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
        # Per-segment speed multipliers for the last dispatched path. Only
        # populated for preset routes (composer output); NavMesh-only routes
        # leave this empty so the auto-mover falls back to a single
        # constant speed.
        self._last_segment_speeds: List[float] = []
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
        if cfg.path_prim and cfg.path_prim != self._cfg.path_prim:
            try:
                remove_path_curve(self._cfg.path_prim)
            except Exception:
                pass
        if self._cfg.draw_path and not cfg.draw_path:
            try:
                remove_path_curve(cfg.path_prim)
            except Exception:
                pass
        was_periodic = self._cfg.enable_periodic_recalc
        self._cfg = cfg
        self._dirty = True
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

    @staticmethod
    def _is_prim_path(ref: Any) -> bool:
        return isinstance(ref, str)

    def _resolve_navmesh_override(self) -> Optional[object]:
        """Return the cached ``INavMesh`` handle this route should query, or None."""
        cb = self._cfg.get_navmesh_override
        if cb is None:
            return None
        try:
            return cb()
        except Exception:
            return None

    def _mode_log_tag(self) -> str:
        """Return a short ' mesh=<mode>' suffix for log lines, or '' if unknown."""
        cb = self._cfg.get_navmesh_mode
        if cb is None:
            return ""
        try:
            mode = cb()
        except Exception:
            return ""
        if not mode:
            return ""
        return f" mesh={mode}"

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
        navmesh_override: Optional[object] = None,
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
                navmesh_override=navmesh_override,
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
            print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Initial calc failed: {err}{self._mode_log_tag()}")
            return
        if self._cfg.draw_path and points:
            from pxr import Gf
            pts_gf = [Gf.Vec3f(float(p[0]), float(p[1]), float(p[2])) for p in points]
            d_ok, draw_err = draw_path_curve(pts_gf, path_prim=self._cfg.path_prim, curve_width=self._cfg.curve_width)
            if not d_ok:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Draw failed: {draw_err}")
        self._last_path_points = points
        self._cache_positions()
        self._dirty = False
        self._dispatch_waypoints(self._cfg.route_id, True, points, None, measure)
        print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Path calculated: {len(points)} waypoints (draw={self._cfg.draw_path}){self._mode_log_tag()}")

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
        override = self._resolve_navmesh_override()
        thread_call = functools.partial(
            self._player_compute_in_thread,
            my_gen,
            self._cfg.start_ref,
            self._cfg.end_ref,
            bool(self._cfg.start_use_ground),
            merged,
            override,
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
        """Remove via_points the player has already passed so recalculation
        doesn't route backwards.

        Uses a dot-product direction test: if the player is "ahead" of
        ``wp[i]`` along the route direction, the waypoint is pruned.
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
        navmesh_override: Optional[object] = None,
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
                navmesh_override=navmesh_override,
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
                navmesh_override=navmesh_override,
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
        # Non-preset paths never ship segment speeds; clear here so an
        # older preset lingering on the instance doesn't leak into a new
        # NavMesh-only recalc (e.g. if the caller swaps modes mid-life).
        if not self._cfg.has_preset:
            self._last_segment_speeds = []
        # Preset fast-path. The composer (or any other caller) has handed
        # us a pre-built polyline plus measure — skip NavMesh query, just
        # draw and forward. Keeps the dispatch_waypoints/measure/arrival
        # pipeline identical for callers regardless of how the path was
        # produced.
        if self._cfg.has_preset:
            points = [
                (float(p[0]), float(p[1]), float(p[2]))
                for p in (self._cfg.preset_polyline or [])
            ]
            if self._cfg.draw_path and points:
                from pxr import Gf
                pts_gf = [Gf.Vec3f(float(p[0]), float(p[1]), float(p[2])) for p in points]
                ok, draw_err = draw_path_curve(
                    pts_gf,
                    path_prim=self._cfg.path_prim,
                    curve_width=self._cfg.curve_width,
                )
                if not ok:
                    print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Draw failed: {draw_err}")

            measure: Optional[RouteMeasure] = None
            if self._cfg.preset_distance_meters is not None:
                dist_m = float(self._cfg.preset_distance_meters)
                time_s = float(self._cfg.preset_estimated_time_seconds or 0.0)
                measure = RouteMeasure(
                    distance_meters_base=dist_m,
                    estimated_time_seconds_base=time_s,
                    distance_meters_actual=dist_m,
                    estimated_time_seconds_actual=time_s,
                )

            self._last_path_points = points
            # Speeds are copied out so the service layer can attach them to
            # the outgoing navmeshRouteWaypoints payload. Length is
            # validated in the service (must match ``len(points) - 1``).
            self._last_segment_speeds = list(self._cfg.preset_segment_speeds or [])
            # Refresh position cache from the live stage refs (typically
            # /World/PlayerCharacter + end-of-polyline tuple) so
            # ``_emit_lightweight_measure`` tracks actual player motion
            # rather than the static polyline start.
            self._cache_positions()
            self._dirty = False
            return True, points, None, measure

        cam_costs = self._get_camera_area_costs() or {}
        snd_costs = self._get_sound_area_costs() or {}
        all_costs: Dict[str, float] = {}
        if cam_costs:
            all_costs.update(cam_costs)
        if snd_costs:
            all_costs.update(snd_costs)
        do_measure = (self._cfg.route_id != "player") and self._get_route_measure_enabled()
        override = self._resolve_navmesh_override()

        has_via = bool(self._cfg.via_points)

        if has_via:
            success, points, error = self._compute_multi_segment(all_costs, navmesh_override=override)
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
                navmesh_override=override,
            )
        else:
            success, points_gf, error = calculate_path_points(
                self._cfg.start_ref,
                self._cfg.end_ref,
                start_use_ground=self._cfg.start_use_ground,
                camera_area_costs=all_costs if all_costs else None,
                apply_navmesh_validated_straighten=self._wants_validated_straighten(),
                navmesh_override=override,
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
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Draw failed: {draw_err}")

        self._last_path_points = points
        self._cache_positions()
        self._dirty = False
        return True, points, None, measure

    @staticmethod
    def _remaining_distance_along_path(
        player_pos: Tuple[float, float, float],
        path_points: List[Tuple[float, float, float]],
    ) -> Tuple[float, float]:
        """Compute remaining distance (cm) along the polyline plus vertical offset from the projection.

        Returns ``(remaining_cm, vertical_offset_cm)`` where ``vertical_offset_cm`` is the
        absolute difference between the player's Y (up-axis) and the Y of the player's
        horizontally-projected point on the chosen polyline segment. Callers gate arrival
        on this so a user on a different floor level (e.g. corridor below a stair-top seat)
        is not declared "arrived" just because they line up in XZ.
        """
        if len(path_points) < 2:
            return 0.0, 0.0

        px, py, pz = player_pos[0], player_pos[1], player_pos[2]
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

        a = path_points[best_seg]
        b = path_points[best_seg + 1]
        proj_y = a[1] + best_t * (b[1] - a[1])
        vertical_offset = abs(py - proj_y)

        remaining = 0.0
        seg_len = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** 0.5
        remaining += seg_len * (1.0 - best_t)

        for i in range(best_seg + 1, len(path_points) - 1):
            a = path_points[i]
            b = path_points[i + 1]
            remaining += ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** 0.5

        return remaining, vertical_offset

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

            remaining_cm, vertical_offset_cm = self._remaining_distance_along_path(
                player_pos, self._last_path_points
            )

            rid = str(self._cfg.route_id)
            on_same_level = vertical_offset_cm <= ROUTE_ARRIVAL_VERTICAL_TOLERANCE_CM

            if rid == "seat_nav" and not self._auto_move_active:
                if remaining_cm < ROUTE_SEAT_MANUAL_NEAR_THRESHOLD_CM:
                    if not on_same_level:
                        print(
                            f"[NAVMESH_ROUTE:{rid}] Near seat in XZ ({remaining_cm:.0f} cm) but "
                            f"vertical offset {vertical_offset_cm:.0f} cm > "
                            f"{ROUTE_ARRIVAL_VERTICAL_TOLERANCE_CM:.0f} cm — suppressing manual arrival"
                        )
                    else:
                        print(
                            f"[NAVMESH_ROUTE:{rid}] Near seat ({remaining_cm:.0f} cm < "
                            f"{ROUTE_SEAT_MANUAL_NEAR_THRESHOLD_CM:.0f} cm), auto-move off — manual arrival"
                        )
                        dispatch_to_events2(
                            "navmeshRouteArrival",
                            {"routeId": rid, "manualNearDestination": True},
                        )
                        self.stop(waypoint_error="lightweight_arrival")
                        return True

            if remaining_cm < ROUTE_ARRIVAL_THRESHOLD_CM:
                if rid == "seat_nav":
                    if self._auto_move_active:
                        if not self._seat_proximity_toast_sent:
                            self._seat_proximity_toast_sent = True
                            print(
                                f"[NAVMESH_ROUTE:{rid}] Within threshold ({remaining_cm:.0f} cm), auto-move on — "
                                f"continuing to path end; UI uses measures until autoMoveStatus arrived"
                            )
                elif on_same_level:
                    print(
                        f"[NAVMESH_ROUTE:{rid}] Arrival detected ({remaining_cm:.0f} cm remaining "
                        f"< {ROUTE_ARRIVAL_THRESHOLD_CM:.0f})"
                    )
                    dispatch_to_events2("navmeshRouteArrival", {"routeId": rid})
                    self.stop(waypoint_error="lightweight_arrival")
                    return True
                else:
                    print(
                        f"[NAVMESH_ROUTE:{rid}] In-range XZ ({remaining_cm:.0f} cm) but "
                        f"vertical offset {vertical_offset_cm:.0f} cm > "
                        f"{ROUTE_ARRIVAL_VERTICAL_TOLERANCE_CM:.0f} cm — suppressing arrival"
                    )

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
            self._dispatch_waypoints(self._cfg.route_id, False, [], "recalculating", None)
            g = self._next_player_calc_gen()
            asyncio.ensure_future(self._do_player_compute_for_gen(g))
            return
        ok, points, err, measure = self._compute_and_optionally_draw()
        self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)

    async def _initial_calc(self) -> None:
        try:
            # Preset routes (composer output) don't query NavMesh at all,
            # so skip the bake wait — the polyline is already authored.
            if not self._cfg.has_preset:
                from .navmesh_bake_utils import wait_for_navmesh_ready

                # If the mode cache already has a handle for this route, skip the
                # blocking wait entirely — the cached mesh is valid even if a
                # concurrent orchestrator rebake is in flight for the "active"
                # NavMesh; routing continues on the existing cached meshes.
                if self._resolve_navmesh_override() is None:
                    if not await wait_for_navmesh_ready(log_prefix=f"NAVMESH_ROUTE:{self._cfg.route_id}"):
                        print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Timeout waiting for navmesh bake; attempting anyway...")
            if self._cfg.route_id == "player":
                g = self._next_player_calc_gen()
                await self._do_player_compute_for_gen(g)
                return
            ok, points, err, measure = self._compute_and_optionally_draw()
            self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)
            if ok:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Path calculated: {len(points)} waypoints (draw={self._cfg.draw_path}){self._mode_log_tag()}")
            else:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Initial calc failed: {err}{self._mode_log_tag()}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self._dispatch_waypoints(self._cfg.route_id, False, [], str(e), None)

    def _needs_full_recalc(self) -> bool:
        """Full recalc is needed when the route is dirty, or the player moved
        significantly while NOT in auto-move."""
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
