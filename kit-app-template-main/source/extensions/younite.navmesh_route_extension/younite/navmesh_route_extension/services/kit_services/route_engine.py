"""
Route calculation engine — per-route state machine and configuration.

Contains :class:`RouteConfig` and :class:`RouteInstance` (async lifecycle,
pathfinding, via-point pruning, measurement, arrival detection). Used by
:class:`NavMeshRouteService` which manages multiple ``RouteInstance``
objects keyed by ``route_id``.

Single pathfinder for every route type
--------------------------------------

All routes — ``player``, ``default``, ``seat_nav``, ``find_my_seat``,
``find_toilets``, ``quiet_zone_nav``, ``poi_nav`` (bird-eye), etc. —
build their polyline through :class:`route_composer.RouteComposer`.
The composer transparently handles same-island NavMesh, multi-leg
corridor routing (when ``via_points`` are supplied), NavMesh ↔ OSM
bridges, and cross-island routes; the engine just wires the right
options for each route's behavioural needs.

There is *no* separate "raw NavMesh" or "multi-segment" branch: those
behaviours are now selected by passing ``via_points``,
``camera_area_costs`` / ``sound_area_costs``, and the
``enable_corridor_routing`` flag to :meth:`RouteComposer.compose`. The
single engine entry point is :meth:`_compute_path` (sync) plus
:meth:`_player_compute_in_thread` (threaded, with stale-gen
cancellation) for point-and-click follow-ups.
"""
from __future__ import annotations

import asyncio
import functools
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

import omni.kit.app as kit_app
import omni.usd

from younite.messaging_core_extension.message_utils import dispatch_to_events2

from ...scripts.navmesh_shortest_path import (
    draw_path_curve,
    remove_path_curve,
    resolve_position,
    smooth_path_xz,
)
from .route_composer import compose_with_measure, get_route_composer
from .route_measure_service import (
    DEFAULT_WALK_SPEED_M_PER_S,
    RouteMeasure,
)

# Safety cap: abandon wait for player pathfind after this many seconds.
PLAYER_PATH_CALC_TIMEOUT_SEC = 1.0

# Between full recalcs, emit lightweight remaining-distance updates at this interval.
LIGHTWEIGHT_MEASURE_INTERVAL_SEC = 0.5

# seat_nav + auto_move: log once when remaining polyline length drops below this (route
# continues until auto-mover / snap completes).
ROUTE_ARRIVAL_THRESHOLD_CM = 100.0
# Along-polyline remaining distance must be <= this for AABB arrival to count (cm), so a
# teleported overlap with the destination volume far from the active route does not fire.
ARRIVAL_PATH_GUARD_MAX_REMAINING_CM = 1200.0
# World-space axis-aligned box at the polyline endpoint (stage units = cm). Half-extents
# from the last vertex; inclusion test is min/max only (no PhysX, no per-frame USD bounds).
ARRIVAL_AABB_HALF_XZ_CM = 100.0
ARRIVAL_AABB_HALF_Y_CM = 160.0
# seat_nav manual walk: wider horizontal box so CU celebration can fire in the aisle.
ARRIVAL_SEAT_MANUAL_AABB_HALF_XZ_CM = 180.0
ARRIVAL_SEAT_MANUAL_AABB_HALF_Y_CM = 160.0

# Master switch for the validated XZ straightening stage on calculated /
# guided routes (``seat_nav`` / ``find_my_seat`` / ``find_toilets`` /
# ``quiet_zone_nav`` / ``poi_nav`` / ``default``, single- or multi-leg).
# Player point-and-click is *unaffected* by this flag — that route lives
# in ``_player_compute_in_thread`` and always straightens.
#
# False (default) — straightening is OFF for every calculated route.
#   ``_straighten_path``'s XZ-only snap validation can accept a chord
#   that crosses a low wall when the NavMesh detour around it is short
#   (<10% longer than the chord) and the nearest NavMesh point at each
#   interior probe sits on the aisle/tier on the other side of the
#   wall — the rendered polyline then clips through the wall. Most
#   visible on ``seat_nav``'s final near-seat leg, after
#   ``_prune_passed_via_points`` (or ``plan_route``'s start-side
#   shortcut) has emptied the corridor list.
#
# True — restores the legacy behaviour:
#   * single-leg routes (``via_points`` empty) → straightening ON
#   * multi-leg corridor routes (``via_points`` set) → straightening
#     OFF (the composer's per-leg context still hard-codes False inside
#     ``_build_multi_segment_navmesh_route`` for the same wall-clip
#     reasons + O(n²) sub-query cost).
#
# Flip this to True if a future ``_straighten_path`` rework lifts the
# wall-clip hazard (e.g. by adding 3D-distance / Y-coherence to the
# snap validation, or by sampling the chord at finer intervals — see
# the discussion in the topic file ``navmesh-path-refinement.mdc``).
ENABLE_VALIDATED_STRAIGHTEN_CALCULATED_ROUTES = False

Vec3Ref = Union[str, Sequence[float]]
Vec3 = Tuple[float, float, float]


def _point_in_world_aabb(
    p: Tuple[float, float, float],
    mn: Tuple[float, float, float],
    mx: Tuple[float, float, float],
) -> bool:
    return bool(
        mn[0] <= p[0] <= mx[0]
        and mn[1] <= p[1] <= mx[1]
        and mn[2] <= p[2] <= mx[2]
    )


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

    # When True the composer auto-picks corridor via-points for
    # intra-island routes (via ``waypoint_router.plan_route_to_position``)
    # when the caller doesn't supply ``via_points`` explicitly. Used by
    # bird-eye / ``poi_nav`` flows so a within-arena pin still walks
    # the entrance + ring corridor instead of cutting straight across
    # the bowl. Player / default routes leave this False so a click on
    # the floor produces the closest direct path. The orchestrator sets
    # this from the ``useComposer`` payload flag dispatched by
    # :mod:`feature_commands_service`.
    use_composer: bool = False

    # When True the composer runs the shortcut pre-pass (Dijkstra over
    # NavMesh + ``shortcuts.json`` graph) and may return a 3-leg route
    # (walk-to-entrance → shortcut hop → walk-from-exit). The
    # ``shortcut_traversal_service`` intercepts the resulting
    # ``"shortcut"`` path-class transition and runs a fade+teleport on
    # the player. Set per-route by ``NavMeshRouteService`` from the
    # ``_shortcuts_active`` flag (only guided routes — seat_nav,
    # exit_nav, poi_nav, quiet_zone_nav — opt in; player click/drag is
    # always direct walking).
    use_shortcuts: bool = False
    # When True (and ``use_shortcuts`` is True) the shortcut router
    # returns the cheapest **valid** hop regardless of direct walk
    # length — vertical filters still gate validity so basement-dip /
    # wrong-way hops are rejected. Wired from
    # ``NavMeshRouteService._prefer_shortcuts`` which the dev "Prefer
    # elevators" toggle sets. No effect when ``use_shortcuts`` is False.
    prefer_shortcuts: bool = False
    # Seat letter for ``waypoint_router.plan_route`` when rebuilding
    # corridor chains (shortcut outer legs, post-elevator resume with
    # empty ``via_points``). POI / exit routes leave this unset.
    corridor_section: Optional[str] = None

    def __post_init__(self):
        if self.via_points is None:
            self.via_points = []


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
        get_allow_player_osm_bridge: Optional[Callable[[], bool]] = None,
    ):
        self._cfg = config
        self._get_camera_area_costs = get_camera_area_costs
        self._get_sound_area_costs = get_sound_area_costs
        self._get_route_measure_enabled = get_route_measure_enabled
        self._dispatch_waypoints = dispatch_waypoints
        self._get_allow_player_osm_bridge = get_allow_player_osm_bridge

        self._is_active = False
        self._dirty = True
        self._auto_move_active = False
        self._last_path_points: List[Tuple[float, float, float]] = []
        # Per-segment speed multipliers for the last dispatched path. The
        # composer always emits these (NavMesh segments at 1×, OSM at 5×);
        # cleared between recomputes so a leftover from a previous compose
        # doesn't leak into a fresh dispatch.
        self._last_segment_speeds: List[float] = []
        # Per-segment path classes (``"navmesh"`` / ``"pedestrian"`` / ...)
        # parallel to ``_last_segment_speeds``. Used by auto_mover for the
        # player-path-class transition event + console log.
        self._last_segment_classes: List[str] = []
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
        # Cached world AABB (min/max) at path end; rebuilt when ``_last_path_points`` updates.
        self._arrival_aabb_min: Optional[Vec3] = None
        self._arrival_aabb_max: Optional[Vec3] = None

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

    def get_arrival_aabb_bounds(self) -> Optional[Tuple[Vec3, Vec3]]:
        """Return ``(min_xyz, max_xyz)`` world AABB at route end, or ``None`` if unset."""
        if self._arrival_aabb_min is None or self._arrival_aabb_max is None:
            return None
        return (self._arrival_aabb_min, self._arrival_aabb_max)

    def _clear_arrival_aabb(self) -> None:
        self._arrival_aabb_min = None
        self._arrival_aabb_max = None

    def _sync_arrival_aabb_from_path(self) -> None:
        """Rebuild arrival volume from the last polyline vertex and route kind."""
        pts = self._last_path_points
        if len(pts) < 2:
            self._clear_arrival_aabb()
            return
        ex, ey, ez = float(pts[-1][0]), float(pts[-1][1]), float(pts[-1][2])
        rid = str(self._cfg.route_id)
        seat_manual = rid == "seat_nav" and not self._auto_move_active
        if seat_manual:
            hx = ARRIVAL_SEAT_MANUAL_AABB_HALF_XZ_CM
            hy = ARRIVAL_SEAT_MANUAL_AABB_HALF_Y_CM
            hz = ARRIVAL_SEAT_MANUAL_AABB_HALF_XZ_CM
        else:
            hx = ARRIVAL_AABB_HALF_XZ_CM
            hy = ARRIVAL_AABB_HALF_Y_CM
            hz = ARRIVAL_AABB_HALF_XZ_CM
        self._arrival_aabb_min = (ex - hx, ey - hy, ez - hz)
        self._arrival_aabb_max = (ex + hx, ey + hy, ez + hz)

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

    def _next_player_calc_gen(self) -> int:
        self._player_calc_gen += 1
        return self._player_calc_gen

    # ─────────────────────────────────────────────────────────────────
    # Endpoint resolution
    # ─────────────────────────────────────────────────────────────────

    def _resolve_endpoints(self) -> Tuple[Optional[Vec3], Optional[Vec3], Optional[str]]:
        """Resolve ``start_ref`` / ``end_ref`` to world-space tuples.

        Returns ``(start, end, error)`` — ``error`` is non-None on any
        failure (bad ref, missing stage, etc.) and the caller should
        propagate it through ``dispatch_waypoints``.
        """
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if not stage:
                return None, None, "stage unavailable"
            sp = resolve_position(stage, self._cfg.start_ref, use_ground=self._cfg.start_use_ground)
            ep = resolve_position(stage, self._cfg.end_ref, use_ground=False)
            return (
                (float(sp[0]), float(sp[1]), float(sp[2])),
                (float(ep[0]), float(ep[1]), float(ep[2])),
                None,
            )
        except Exception as exc:
            return None, None, f"endpoint resolve failed: {exc}"

    def _resolve_player_world_pos(self) -> Optional[Vec3]:
        """Return the player's current world position, or ``None`` on failure.

        Used by the composer fast-path to feed a fresh start point every
        recalc tick (so pause + free-walk reroutes from the player's
        actual position, not the polyline origin).
        """
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if not stage:
                return None
            start_pos = resolve_position(
                stage, self._cfg.start_ref, use_ground=self._cfg.start_use_ground
            )
            return (float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))
        except Exception:
            return None

    # ─────────────────────────────────────────────────────────────────
    # Threaded player route (non-blocking, cancellable)
    # ─────────────────────────────────────────────────────────────────

    def _player_compute_in_thread(
        self,
        my_gen: int,
        start_pos: Vec3,
        end_pos: Vec3,
        all_costs: Dict[str, float],
        *,
        allow_osm_bridge: bool,
    ) -> Tuple[bool, List[Vec3], Optional[str], Optional[RouteMeasure]]:
        """Run on a worker thread. Cancels mid-compose via ``is_stale``.

        Always uses the composer (single pathfinder). For player point-
        and-click the composer will resolve ``OSM↔NavMesh`` bridging
        automatically if the click landed outside any island, and
        returns a smooth NavMesh polyline for in-island clicks. The
        validated XZ straightener gives the same per-leg quality as
        the legacy raw-NavMesh path.

        ``allow_osm_bridge`` is resolved on the main thread — when False,
        hybrid / OSM legs are skipped so off-NavMesh clicks fail without
        touching the city graph.
        """
        try:
            if my_gen != self._player_calc_gen:
                return False, [], "superseded", None
            composer = get_route_composer()
            composed = composer.compose(
                start_pos,
                end_pos,
                camera_area_costs=all_costs if all_costs else None,
                # Player route never auto-corridors; a click on the
                # floor must produce the direct path the user pointed
                # at, not a detour through ring waypoints.
                via_points=None,
                enable_corridor_routing=False,
                apply_navmesh_validated_straighten=True,
                is_stale=lambda: my_gen != self._player_calc_gen,
                allow_osm_bridge=bool(allow_osm_bridge),
            )
            if my_gen != self._player_calc_gen:
                return False, [], "superseded", None
            if composed is None or len(composed.polyline) < 2:
                return False, [], "no walkable route", None
            points = [(float(p[0]), float(p[1]), float(p[2])) for p in composed.polyline]
            # Smooth only when the polyline is purely NavMesh — OSM
            # polylines must keep their intersection vertices intact
            # (smoothing would cut corners through buildings).
            if not composed.has_osm:
                points = smooth_path_xz(points)
            self._last_segment_speeds = (
                list(composed.segment_speeds) if composed.segment_speeds else []
            )
            self._last_segment_classes = (
                list(composed.segment_classes) if composed.segment_classes else []
            )
            return True, points, None, None
        except Exception as e:
            return False, [], str(e), None

    def _apply_player_compute_result(
        self,
        ok: bool,
        points: List[Vec3],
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
            d_ok, draw_err = draw_path_curve(
                pts_gf,
                path_prim=self._cfg.path_prim,
                curve_width=self._cfg.curve_width,
            )
            if not d_ok:
                print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Draw failed: {draw_err}")
        self._last_path_points = points
        self._sync_arrival_aabb_from_path()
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

        # Resolve refs on the main thread (USD reads); pass world
        # tuples to the worker so the composer doesn't need stage
        # access from the off-main thread.
        start_t, end_t, err = self._resolve_endpoints()
        if err or start_t is None or end_t is None:
            self._apply_player_compute_result(False, [], err or "endpoint resolve failed", None)
            return

        self._cache_positions()

        allow_osm = True
        if self._get_allow_player_osm_bridge is not None:
            allow_osm = bool(self._get_allow_player_osm_bridge())

        loop = asyncio.get_running_loop()
        thread_call = functools.partial(
            self._player_compute_in_thread,
            my_gen,
            start_t,
            end_t,
            merged,
            allow_osm_bridge=allow_osm,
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

    # ─────────────────────────────────────────────────────────────────
    # Synchronous compute (every non-player route uses this)
    # ─────────────────────────────────────────────────────────────────

    def _compute_path(self) -> Tuple[bool, List[Vec3], Optional[str], Optional[RouteMeasure]]:
        """Single composer-driven path computation for every non-player route.

        Wires the route's options into the composer:

            * ``camera_area_costs`` / ``sound_area_costs`` — per-area
              cost overrides for crowd / quiet-zone routing
            * ``via_points`` — caller-supplied corridor points (POI /
              seat / search routes pre-compute these)
            * ``enable_corridor_routing`` — opt-in auto-corridor for
              bird-eye intra-island routes (player / default leave it off)
            * measure breakdown via :func:`compose_with_measure` when
              ``include_measure`` is on (default for everything except
              player), otherwise a single ``compose()`` call

        Returns ``(success, points, error, measure_or_none)`` matching
        the historical signature so all surrounding state-machine code
        stays unchanged.
        """
        # Composer always emits per-segment speeds; clear the cache
        # between recomputes so nothing leaks across a config swap.
        self._last_segment_speeds = []
        self._last_segment_classes = []

        start_t, end_t, err = self._resolve_endpoints()
        if err or start_t is None or end_t is None:
            return False, [], err or "endpoint resolve failed", None

        # Prune via-points the player has already passed so a
        # mid-route recalc doesn't loop them backwards.
        via_points: Optional[List[Vec3]] = None
        if self._cfg.via_points:
            via_points = self._prune_passed_via_points(
                start_t, list(self._cfg.via_points), end_t,
            )

        # Shortcut resume clears ``via_points``; seat_nav may still carry
        # ``corridor_section`` so we can rebuild ``plan_route`` chain.
        sec = getattr(self._cfg, "corridor_section", None)
        if (
            sec
            and str(self._cfg.route_id) == "seat_nav"
            and not via_points
            and end_t is not None
        ):
            try:
                from .waypoint_router import plan_route

                pr = plan_route(
                    (float(start_t[0]), float(start_t[1]), float(start_t[2])),
                    (float(end_t[0]), float(end_t[1]), float(end_t[2])),
                    str(sec).strip(),
                    floor_hint_y=float(start_t[1]),
                    branch_join_pos=(
                        float(start_t[0]),
                        float(start_t[1]),
                        float(start_t[2]),
                    ),
                )
                if pr:
                    via_points = [(float(p[0]), float(p[1]), float(p[2])) for p in pr]
            except Exception:
                pass

        cam_costs = self._get_camera_area_costs() or {}
        snd_costs = self._get_sound_area_costs() or {}
        do_measure = self._get_route_measure_enabled()

        composer = get_route_composer()

        # Validated XZ straightening is gated on the module-level toggle
        # ``ENABLE_VALIDATED_STRAIGHTEN_CALCULATED_ROUTES`` (default
        # False — see the constant's docstring for the wall-clip
        # rationale). When the toggle is True the legacy "single-leg
        # gets straightening, multi-leg corridor route doesn't" rule
        # is restored; when False every calculated route keeps the
        # raw NavMesh polyline regardless of via-point shape. Player
        # point-and-click is handled in ``_player_compute_in_thread``
        # and is never gated by this flag.
        apply_validated = (
            ENABLE_VALIDATED_STRAIGHTEN_CALCULATED_ROUTES
            and not bool(via_points)
        )

        if do_measure:
            composed, measure_dict = compose_with_measure(
                composer,
                start_t,
                end_t,
                camera_area_costs=cam_costs if cam_costs else None,
                sound_area_costs=snd_costs if snd_costs else None,
                via_points=via_points,
                enable_corridor_routing=bool(self._cfg.use_composer),
                enable_shortcuts=bool(self._cfg.use_shortcuts),
                prefer_shortcuts=bool(self._cfg.prefer_shortcuts),
                corridor_section=getattr(self._cfg, "corridor_section", None),
                speed_m_per_s=DEFAULT_WALK_SPEED_M_PER_S,
                apply_navmesh_validated_straighten=apply_validated,
            )
            if composed is None or len(composed.polyline) < 2:
                return False, [], "no walkable route", None
            measure = self._build_measure(measure_dict)
        else:
            composed = composer.compose(
                start_t,
                end_t,
                camera_area_costs=cam_costs if cam_costs else None,
                sound_area_costs=snd_costs if snd_costs else None,
                via_points=via_points,
                enable_corridor_routing=bool(self._cfg.use_composer),
                enable_shortcuts=bool(self._cfg.use_shortcuts),
                prefer_shortcuts=bool(self._cfg.prefer_shortcuts),
                corridor_section=getattr(self._cfg, "corridor_section", None),
                apply_navmesh_validated_straighten=apply_validated,
            )
            if composed is None or len(composed.polyline) < 2:
                return False, [], "no walkable route", None
            measure = None

        points: List[Vec3] = [
            (float(p[0]), float(p[1]), float(p[2])) for p in composed.polyline
        ]
        # Smooth only pure-NavMesh polylines; OSM legs must keep their
        # intersection vertices intact.
        if points and not composed.has_osm and not composed.has_shortcut and not via_points:
            points = smooth_path_xz(points)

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

        self._last_path_points = points
        self._sync_arrival_aabb_from_path()
        self._last_segment_speeds = (
            list(composed.segment_speeds) if composed.segment_speeds else []
        )
        self._last_segment_classes = (
            list(composed.segment_classes) if composed.segment_classes else []
        )
        self._cache_positions()
        self._dirty = False
        return True, points, None, measure

    @staticmethod
    def _build_measure(measure_dict: Optional[Dict[str, Optional[float]]]) -> Optional[RouteMeasure]:
        """Convert :func:`compose_with_measure`'s dict into a ``RouteMeasure``."""
        if not measure_dict:
            return None
        return RouteMeasure(
            distance_meters_base=float(measure_dict.get("distance_meters_base") or 0.0),
            estimated_time_seconds_base=float(measure_dict.get("estimated_time_seconds_base") or 0.0),
            distance_meters_actual=measure_dict.get("distance_meters_actual"),
            estimated_time_seconds_actual=measure_dict.get("estimated_time_seconds_actual"),
            distance_meters_crowd_delta=measure_dict.get("distance_meters_crowd_delta"),
            estimated_time_seconds_crowd_delta=measure_dict.get("estimated_time_seconds_crowd_delta"),
            distance_meters_sound_delta=measure_dict.get("distance_meters_sound_delta"),
            estimated_time_seconds_sound_delta=measure_dict.get("estimated_time_seconds_sound_delta"),
        )

    # ─────────────────────────────────────────────────────────────────
    # Position caching / via-point pruning
    # ─────────────────────────────────────────────────────────────────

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
        """Per-route logging wrapper around the shared pruning helper.

        Delegates to :func:`waypoint_router.prune_passed_via_points` so
        the composer's auto-corridor branch (bird-eye preview) and the
        engine apply the same forward-bias dot-product test. Without the
        shared helper the bird-eye preview would re-introduce passed
        ring waypoints as an "extra arm" the engine had pruned away.
        """
        from .waypoint_router import (
            VIA_POINT_REACHED_CM as _SHARED_REACHED_CM,
            prune_passed_via_points as _shared_prune,
        )

        original_count = len(via_points)
        pruned = _shared_prune(
            player_pos,
            list(via_points),
            end_pos,
            reached_threshold_cm=_SHARED_REACHED_CM,
        )
        dropped = original_count - len(pruned)
        if dropped > 0:
            print(
                f"[NAVMESH_ROUTE:{self._cfg.route_id}] "
                f"Pruned {dropped} passed via-points, {len(pruned)} remaining"
            )
        return pruned

    # ─────────────────────────────────────────────────────────────────
    # Arrival detection (uses cached polyline; no NavMesh re-query)
    # ─────────────────────────────────────────────────────────────────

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

            remaining_cm, _vertical_offset_cm = self._remaining_distance_along_path(
                player_pos, self._last_path_points
            )

            rid = str(self._cfg.route_id)
            path_ok = remaining_cm <= ARRIVAL_PATH_GUARD_MAX_REMAINING_CM
            in_aabb = False
            if self._arrival_aabb_min is not None and self._arrival_aabb_max is not None:
                in_aabb = _point_in_world_aabb(
                    player_pos, self._arrival_aabb_min, self._arrival_aabb_max
                )

            if rid == "seat_nav" and not self._auto_move_active:
                if in_aabb and path_ok:
                    print(
                        f"[NAVMESH_ROUTE:{rid}] Arrival AABB hit (remaining_along_path={remaining_cm:.0f} cm), "
                        "auto-move off — manual arrival"
                    )
                    dispatch_to_events2(
                        "navmeshRouteArrival",
                        {"routeId": rid, "manualNearDestination": True},
                    )
                    self.stop(waypoint_error="lightweight_arrival")
                    return True

            if rid == "seat_nav" and self._auto_move_active:
                if remaining_cm < ROUTE_ARRIVAL_THRESHOLD_CM:
                    if not self._seat_proximity_toast_sent:
                        self._seat_proximity_toast_sent = True
                        print(
                            f"[NAVMESH_ROUTE:{rid}] Within threshold ({remaining_cm:.0f} cm), auto-move on — "
                            f"continuing to path end; UI uses measures until autoMoveStatus arrived"
                        )
            elif rid != "seat_nav":
                if in_aabb and path_ok:
                    print(
                        f"[NAVMESH_ROUTE:{rid}] Arrival AABB hit (remaining_along_path={remaining_cm:.0f} cm)"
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

    # ─────────────────────────────────────────────────────────────────
    # Lifecycle
    # ─────────────────────────────────────────────────────────────────

    def recalc_now(self) -> None:
        if not self._is_active:
            return
        if self._cfg.route_id == "player":
            self._dispatch_waypoints(self._cfg.route_id, False, [], "recalculating", None)
            g = self._next_player_calc_gen()
            asyncio.ensure_future(self._do_player_compute_for_gen(g))
            return
        ok, points, err, measure = self._compute_path()
        self._dispatch_waypoints(self._cfg.route_id, ok, points, err, measure)

    async def _initial_calc(self) -> None:
        try:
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
            ok, points, err, measure = self._compute_path()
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
                        ok, points, err, measure = self._compute_path()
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
        self._clear_arrival_aabb()
        self._dirty = True
        if was_active:
            err = waypoint_error if waypoint_error is not None else "stopped"
            self._dispatch_waypoints(self._cfg.route_id, False, [], err, None)
