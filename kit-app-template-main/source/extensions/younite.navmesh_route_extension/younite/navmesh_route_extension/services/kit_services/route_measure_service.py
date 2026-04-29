"""
Route measurement service: distance and estimated time for navmesh paths.

Provides:
- RouteMeasure: dataclass for base (no crowd) and actual (with crowd) distance/time.
- compute_route_measure(): one path A→B with optional base + actual metrics.
- compute_routes_to_exits(): multiple player→exit one-shot measures, sorted by best time.

Used by NavMeshRouteService for "move to x" measure and for the exits widget.
Stage units are centimeters; speeds in m/s.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from ...scripts.navmesh_shortest_path import (
    calculate_path_points,
    estimate_walk_time_seconds,
    navmesh_path_length_cm,
    path_length_cm,
    resolve_position,
)

# Default walk speed (m/s) for estimated time. Evacuation/exit can override per call.
DEFAULT_WALK_SPEED_M_PER_S = 1.3

Vec3Ref = Union[str, Sequence[float]]


@dataclass
class RouteMeasure:
    """Distance and estimated time for a route (base = no crowd costs, actual = with crowd/costs)."""
    distance_meters_base: float = 0.0
    estimated_time_seconds_base: float = 0.0
    distance_meters_actual: Optional[float] = None
    estimated_time_seconds_actual: Optional[float] = None
    # Per-source deltas: how much each cost source adds vs. the base path
    distance_meters_crowd_delta: Optional[float] = None
    estimated_time_seconds_crowd_delta: Optional[float] = None
    distance_meters_sound_delta: Optional[float] = None
    estimated_time_seconds_sound_delta: Optional[float] = None


def _any_cost_above_default(costs: Optional[Dict[str, float]]) -> bool:
    """True if any cost value is meaningfully above the default 1.0."""
    if not costs:
        return False
    return any(v > 1.05 for v in costs.values())


def _resolve_to_vec3(
    stage,
    ref: Vec3Ref,
    *,
    use_ground: bool,
) -> Optional[Tuple[float, float, float]]:
    """Resolve a Vec3Ref (USD prim path or explicit XYZ tuple) to (x, y, z).

    Returns ``None`` when the USD lookup fails or the input shape is
    unrecognised — callers are expected to skip the relevant feature
    in that case rather than crash.
    """
    try:
        if isinstance(ref, str):
            gf = resolve_position(stage, ref, use_ground=use_ground)
            return (float(gf[0]), float(gf[1]), float(gf[2]))
        if isinstance(ref, (list, tuple)) and len(ref) >= 3:
            return (float(ref[0]), float(ref[1]), float(ref[2]))
    except Exception:
        return None
    return None


def _shortcut_fallback_measure(
    player_pos_t: Tuple[float, float, float],
    end_pos_t: Tuple[float, float, float],
    *,
    camera_area_costs: Optional[Dict[str, float]],
    sound_area_costs: Optional[Dict[str, float]],
    speed_m_per_s: float,
) -> Optional[RouteMeasure]:
    """Try to reach ``end_pos_t`` from ``player_pos_t`` via a shortcut hop.

    Calls the registered ``RouteComposer`` with ``enable_shortcuts=True``.
    ``prefer_shortcuts`` is left at its default ``False`` — discovery is
    about feasibility (does *any* route exist?), not about user
    preference.

    The composer's same-tier skip already probes direct walking before
    bailing out (see ``_try_shortcut_route``), so when walking is
    unreachable in the active mode (typical wheelchair-mode case for the
    lower-restaurant quiet zone) ``find_best_plan`` runs against
    ``direct_cm = None`` and any vertically-valid lift hop wins. When
    walking IS reachable, the strict-shortest comparison prevents an
    unnecessary lift detour and the entry is left as the original
    direct measure produced.

    Both ``base`` and ``actual`` distances are populated with the
    composed polyline length: the shortcut hop itself has no
    NavMesh-area cost to distinguish, and the on-NavMesh outer legs
    already had ``camera_area_costs`` / ``sound_area_costs`` applied
    inside ``calculate_path_points``.

    Returns ``None`` when the composer cannot produce a route (no valid
    lift hop, navmesh leg fails, etc.) — caller leaves the entry's
    ``success=False``.
    """
    try:
        from .route_composer.registry import get_route_composer
    except Exception:
        return None
    try:
        composer = get_route_composer()
    except Exception:
        return None
    if composer is None:
        return None
    try:
        composed = composer.compose(
            player_pos_t,
            end_pos_t,
            camera_area_costs=camera_area_costs,
            sound_area_costs=sound_area_costs,
            enable_shortcuts=True,
        )
    except Exception:
        return None
    if composed is None:
        return None
    distance_cm = float(getattr(composed, "distance_cm", 0.0) or 0.0)
    if distance_cm <= 0.0:
        return None
    distance_m = distance_cm / 100.0
    eta_s = estimate_walk_time_seconds(distance_cm, speed_m_per_s)
    return RouteMeasure(
        distance_meters_base=distance_m,
        estimated_time_seconds_base=eta_s,
        distance_meters_actual=distance_m,
        estimated_time_seconds_actual=eta_s,
    )


def compute_route_measure(
    start_ref: Vec3Ref,
    end_ref: Vec3Ref,
    *,
    start_use_ground: bool = True,
    camera_area_costs: Optional[Dict[str, float]] = None,
    sound_area_costs: Optional[Dict[str, float]] = None,
    include_base: bool = True,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
    navmesh_override: Optional[object] = None,
) -> Tuple[bool, List[Tuple[float, float, float]], Optional[RouteMeasure], Optional[str]]:
    """
    Compute path and optional measure (base and/or actual).

    When both camera_area_costs and sound_area_costs have non-default values,
    an intermediate camera-only path is computed to break down contributions:
      crowd_delta = camera_only - base
      sound_delta = actual - camera_only

    When ``navmesh_override`` is provided, all internal path queries run
    against that cached ``INavMesh`` handle (see ``NavMeshModeCache``).

    Returns:
        (success, points_actual, measure_or_none, error_message)
        - points_actual: path points with all costs applied (for drawing/waypoints).
        - measure: populated when include_base or always (actual from points_actual).
    """
    measure = RouteMeasure() if include_base else None
    cam_costs = camera_area_costs or {}
    snd_costs = sound_area_costs or {}
    all_costs: Dict[str, float] = {}
    if cam_costs:
        all_costs.update(cam_costs)
    if snd_costs:
        all_costs.update(snd_costs)

    has_crowd = _any_cost_above_default(cam_costs)
    has_sound = _any_cost_above_default(snd_costs)

    # 1) Base path (no custom costs)
    if include_base:
        success_base, points_base_gf, _ = calculate_path_points(
            start_ref,
            end_ref,
            start_use_ground=start_use_ground,
            camera_area_costs=None,
            navmesh_override=navmesh_override,
        )
        if success_base and points_base_gf and measure is not None:
            len_cm_base = path_length_cm(points_base_gf)
            measure.distance_meters_base = len_cm_base / 100.0
            measure.estimated_time_seconds_base = estimate_walk_time_seconds(len_cm_base, speed_m_per_s)

    # 2) Intermediate camera-only path (for crowd/sound breakdown)
    cam_only_dist: Optional[float] = None
    cam_only_time: Optional[float] = None
    if include_base and has_crowd and has_sound:
        success_cam, points_cam_gf, _ = calculate_path_points(
            start_ref,
            end_ref,
            start_use_ground=start_use_ground,
            camera_area_costs=cam_costs,
            navmesh_override=navmesh_override,
        )
        if success_cam and points_cam_gf:
            len_cm_cam = path_length_cm(points_cam_gf)
            cam_only_dist = len_cm_cam / 100.0
            cam_only_time = estimate_walk_time_seconds(len_cm_cam, speed_m_per_s)

    # 3) Actual path (all costs)
    success, points_gf, error = calculate_path_points(
        start_ref,
        end_ref,
        start_use_ground=start_use_ground,
        camera_area_costs=all_costs if all_costs else None,
        navmesh_override=navmesh_override,
    )
    if not success:
        return False, [], (measure if include_base else None), error

    points = [(float(p[0]), float(p[1]), float(p[2])) for p in points_gf]
    if measure is None:
        measure = RouteMeasure()
    if points_gf:
        len_cm_actual = path_length_cm(points_gf)
        measure.distance_meters_actual = len_cm_actual / 100.0
        measure.estimated_time_seconds_actual = estimate_walk_time_seconds(len_cm_actual, speed_m_per_s)
        if measure.distance_meters_base == 0 and measure.distance_meters_actual:
            measure.distance_meters_base = measure.distance_meters_actual
            measure.estimated_time_seconds_base = measure.estimated_time_seconds_actual or 0.0

    # When no costs are active, force actual = base to avoid false "crowd" display
    # from NavMesh query nondeterminism producing tiny distance differences.
    if not has_crowd and not has_sound and measure is not None:
        measure.distance_meters_actual = measure.distance_meters_base
        measure.estimated_time_seconds_actual = measure.estimated_time_seconds_base

    # Derive per-source deltas
    if include_base and measure is not None:
        base_d = measure.distance_meters_base
        base_t = measure.estimated_time_seconds_base
        actual_d = measure.distance_meters_actual or base_d
        actual_t = measure.estimated_time_seconds_actual or base_t

        if has_crowd and has_sound and cam_only_dist is not None and cam_only_time is not None:
            measure.distance_meters_crowd_delta = max(0.0, cam_only_dist - base_d)
            measure.estimated_time_seconds_crowd_delta = max(0.0, cam_only_time - base_t)
            measure.distance_meters_sound_delta = max(0.0, actual_d - cam_only_dist)
            measure.estimated_time_seconds_sound_delta = max(0.0, actual_t - cam_only_time)
        elif has_crowd and not has_sound:
            measure.distance_meters_crowd_delta = max(0.0, actual_d - base_d)
            measure.estimated_time_seconds_crowd_delta = max(0.0, actual_t - base_t)
            measure.distance_meters_sound_delta = 0.0
            measure.estimated_time_seconds_sound_delta = 0.0
        elif has_sound and not has_crowd:
            measure.distance_meters_crowd_delta = 0.0
            measure.estimated_time_seconds_crowd_delta = 0.0
            measure.distance_meters_sound_delta = max(0.0, actual_d - base_d)
            measure.estimated_time_seconds_sound_delta = max(0.0, actual_t - base_t)

    return True, points, measure, None


def _measure_multi_segment(
    start_ref: Vec3Ref,
    end_ref: Vec3Ref,
    via_points: List[Tuple[float, float, float]],
    *,
    start_use_ground: bool = True,
    camera_area_costs: Optional[Dict[str, float]] = None,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
    navmesh_override: Optional[object] = None,
) -> Tuple[bool, Optional[RouteMeasure], Optional[str]]:
    """Compute distance/time for a multi-segment route through via_points.

    Uses ``INavMeshPath.length()`` per leg — no point extraction or
    Python-side distance accumulation needed for measurement.
    """
    import omni.usd
    ctx = omni.usd.get_context()
    stage = ctx.get_stage() if ctx else None
    if not stage:
        return False, None, "No USD stage"

    try:
        start_gf = resolve_position(stage, start_ref, use_ground=start_use_ground)
        start_t = (float(start_gf[0]), float(start_gf[1]), float(start_gf[2]))
    except Exception as e:
        return False, None, f"Cannot resolve start: {e}"

    try:
        end_gf = resolve_position(stage, end_ref, use_ground=False)
        end_t = (float(end_gf[0]), float(end_gf[1]), float(end_gf[2]))
    except Exception as e:
        return False, None, f"Cannot resolve end: {e}"

    legs: List[Tuple[Tuple[float, float, float], Tuple[float, float, float]]] = []
    legs.append((start_t, via_points[0]))
    for i in range(len(via_points) - 1):
        legs.append((via_points[i], via_points[i + 1]))
    legs.append((via_points[-1], end_t))

    total_cm = 0.0
    for seg_start, seg_end in legs:
        d = navmesh_path_length_cm(
            seg_start,
            seg_end,
            camera_area_costs=camera_area_costs,
            navmesh_override=navmesh_override,
        )
        if d == float("inf"):
            return False, None, "Segment failed in multi-segment measure"
        total_cm += d

    measure = RouteMeasure(
        distance_meters_base=total_cm / 100.0,
        estimated_time_seconds_base=estimate_walk_time_seconds(total_cm, speed_m_per_s),
        distance_meters_actual=total_cm / 100.0,
        estimated_time_seconds_actual=estimate_walk_time_seconds(total_cm, speed_m_per_s),
    )
    return True, measure, None


def compute_routes_to_exits(
    player_ref: Vec3Ref,
    exit_refs: List[Union[str, Tuple[float, float, float]]],
    *,
    camera_area_costs: Optional[Dict[str, float]] = None,
    sound_area_costs: Optional[Dict[str, float]] = None,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
    use_waypoints: bool = False,
    navmesh_override: Optional[object] = None,
    enable_shortcuts: bool = False,
) -> List[Dict[str, Any]]:
    """
    One-shot: compute path from player to each exit; return list of measure results sorted by best time.
    Does not create or draw routes.

    When ``use_waypoints`` is True, each target is routed through corridor
    waypoints (via ``plan_route_to_position``).

    When ``enable_shortcuts`` is True (sourced from the dev "Use
    shortcuts" toggle in ``NavMeshRouteService``), each entry whose
    direct/waypoint measure fails is retried via
    ``RouteComposer.compose(enable_shortcuts=True)`` so destinations
    behind stairs (e.g. the lower-restaurant quiet zone in wheelchair
    mode) become reachable through an elevator hop and thus visible in
    the POI / quiet-zone panels. Strict-shortest mode is used —
    discovery is about feasibility, not user preference, and the
    composer's same-tier walking probe already promotes lifts to
    "infinite-cost-walk wins" when walking is unreachable. Successful
    direct measures are not retried, so the common case stays as fast
    as before.
    """
    results: List[Dict[str, Any]] = []
    cam_costs = dict(camera_area_costs or {})
    snd_costs = dict(sound_area_costs or {})

    stage = None
    player_pos_t: Optional[Tuple[float, float, float]] = None
    # The shortcut fallback also needs the player position. Resolve
    # once up-front when either feature requires it.
    if use_waypoints or enable_shortcuts:
        try:
            import omni.usd
            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if stage:
                player_pos_t = _resolve_to_vec3(stage, player_ref, use_ground=True)
        except Exception:
            player_pos_t = None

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
            via_points: List[Tuple[float, float, float]] = []
            if use_waypoints and player_pos_t is not None and stage:
                try:
                    from .waypoint_router import plan_route_to_position
                    if isinstance(end_ref, str):
                        end_gf = resolve_position(stage, end_ref, use_ground=False)
                        target_t = (float(end_gf[0]), float(end_gf[1]), float(end_gf[2]))
                        via_points = plan_route_to_position(player_pos_t, target_t)
                except Exception:
                    via_points = []

            if via_points:
                success, measure, err = _measure_multi_segment(
                    player_ref, end_ref, via_points,
                    start_use_ground=True,
                    camera_area_costs=cam_costs if cam_costs else None,
                    speed_m_per_s=speed_m_per_s,
                    navmesh_override=navmesh_override,
                )
            else:
                success, _, measure, err = compute_route_measure(
                    player_ref,
                    end_ref,
                    start_use_ground=True,
                    camera_area_costs=cam_costs if cam_costs else None,
                    sound_area_costs=snd_costs if snd_costs else None,
                    include_base=True,
                    speed_m_per_s=speed_m_per_s,
                    navmesh_override=navmesh_override,
                )
            if success and measure is not None:
                entry["success"] = True
                entry["distanceMetersBase"] = measure.distance_meters_base
                entry["estimatedTimeSecondsBase"] = measure.estimated_time_seconds_base
                entry["distanceMetersActual"] = measure.distance_meters_actual or 0.0
                entry["estimatedTimeSecondsActual"] = measure.estimated_time_seconds_actual or 0.0
            elif enable_shortcuts and stage is not None and player_pos_t is not None:
                # Direct/waypoint measure failed (typical wheelchair-mode
                # case for destinations behind stairs). Retry via the
                # composer with shortcuts enabled — succeeds when an
                # elevator hop bridges the gap (e.g. quiet zone in the
                # lower restaurant via ``elevator_1.floor_0``). Tag the
                # result so panels can render a small "via elevator"
                # hint if they want to.
                end_pos_t = _resolve_to_vec3(stage, end_ref, use_ground=False)
                if end_pos_t is not None:
                    sc_measure = _shortcut_fallback_measure(
                        player_pos_t,
                        end_pos_t,
                        camera_area_costs=cam_costs if cam_costs else None,
                        sound_area_costs=snd_costs if snd_costs else None,
                        speed_m_per_s=speed_m_per_s,
                    )
                    if sc_measure is not None:
                        entry["success"] = True
                        entry["distanceMetersBase"] = sc_measure.distance_meters_base
                        entry["estimatedTimeSecondsBase"] = sc_measure.estimated_time_seconds_base
                        entry["distanceMetersActual"] = sc_measure.distance_meters_actual or 0.0
                        entry["estimatedTimeSecondsActual"] = sc_measure.estimated_time_seconds_actual or 0.0
                        entry["viaShortcut"] = True
                    elif err:
                        entry["error"] = str(err)
                elif err:
                    entry["error"] = str(err)
            elif err:
                entry["error"] = str(err)
        except Exception as e:
            entry["error"] = str(e)
        results.append(entry)

    def sort_key(r: Dict[str, Any]) -> Tuple[float, float]:
        t_actual = r.get("estimatedTimeSecondsActual")
        t_base = r.get("estimatedTimeSecondsBase", 0.0) or 0.0
        if t_actual is not None and t_actual > 0:
            return (t_actual, t_base)
        return (float("inf"), t_base)

    results.sort(key=sort_key)
    return results
