"""Batch player→exit measures for POI / evacuation panels."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple, Union

OnProgress = Callable[[List[Dict[str, Any]], bool], None]

from .constants import DEFAULT_WALK_SPEED_M_PER_S
from .corridor_graph_estimate import (
    POI_LIST_TYPES,
    apply_graph_estimate_to_entry,
    prepare_graph_context,
    prim_xform_id,
)
from .resolve import resolve_ref_to_vec3
from .types import Vec3Ref


_CMS_PLACEMENTS_PATH_TOKEN = "/CmsPlacements/"


def _is_cms_dynamic_poi_ref(end_ref: Union[str, Tuple[float, float, float]]) -> bool:
    return isinstance(end_ref, str) and _CMS_PLACEMENTS_PATH_TOKEN in end_ref


def _apply_navmesh_list_estimate(
    entry: Dict[str, Any],
    *,
    player_ref: Vec3Ref,
    end_ref: str,
    stage,
    player_pos_t: Tuple[float, float, float],
    speed_m_per_s: float,
) -> bool:
    """NavMesh measure for CMS session POIs (graph estimate fallback when needed).

    Populates graph + actual fields so the web list can show ``~`` estimates
    (``listEstimateOnly`` reads ``distanceMetersGraph`` / ``estimatedTimeSecondsGraph``).
    """
    from .compute_single import compute_route_measure
    from ..navigation_graph.via_utils import dist_xz

    success, _path_points, measure, err = compute_route_measure(
        player_ref,
        end_ref,
        start_use_ground=True,
        include_base=True,
        speed_m_per_s=speed_m_per_s,
    )

    dist_m = 0.0
    time_s = 0.0
    source = "navmesh_cms_poi"

    if success and measure is not None:
        dist_m = float(measure.distance_meters_actual or measure.distance_meters_base or 0.0)
        time_s = float(
            measure.estimated_time_seconds_actual or measure.estimated_time_seconds_base or 0.0
        )
        entry["distanceMetersBase"] = measure.distance_meters_base
        entry["estimatedTimeSecondsBase"] = measure.estimated_time_seconds_base
        entry["distanceMetersActual"] = measure.distance_meters_actual or 0.0
        entry["estimatedTimeSecondsActual"] = measure.estimated_time_seconds_actual or 0.0
    else:
        dest_pos = resolve_ref_to_vec3(stage, end_ref, use_ground=False)
        if dest_pos is None:
            if err:
                entry["error"] = str(err)
            return False
        dist_cm = dist_xz(player_pos_t, dest_pos)
        dist_m = dist_cm / 100.0
        time_s = dist_m / max(speed_m_per_s, 0.1)
        entry["distanceMetersBase"] = round(dist_m, 1)
        entry["estimatedTimeSecondsBase"] = round(time_s, 1)
        source = "navmesh_cms_poi_xz_fallback"
        if err:
            entry["error"] = str(err)

    if dist_m <= 0.0:
        return False

    entry["success"] = True
    entry["distanceMetersGraph"] = round(dist_m, 1)
    entry["estimatedTimeSecondsGraph"] = round(time_s, 1)
    entry["hasGraphEstimate"] = True
    entry["listEstimateOnly"] = True
    entry["estimateSource"] = source
    return True


def _sort_key(r: Dict[str, Any]) -> Tuple[float, float, float]:
    t_graph = r.get("estimatedTimeSecondsGraph")
    if t_graph is not None and float(t_graph) > 0:
        return (float(t_graph), 0.0, 0.0)
    t_actual = r.get("estimatedTimeSecondsActual")
    if t_actual is not None and float(t_actual) > 0:
        return (float(t_actual), float(r.get("estimatedTimeSecondsBase") or 0.0), 1.0)
    t_base = float(r.get("estimatedTimeSecondsBase") or 0.0)
    return (float("inf"), t_base, 2.0)


def _new_result_entry(
    end_ref: Union[str, Tuple[float, float, float]],
    i: int,
) -> Dict[str, Any]:
    exit_id = str(end_ref) if isinstance(end_ref, str) else f"exit_{i}"
    return {
        "exitRef": end_ref
        if isinstance(end_ref, str)
        else (list(end_ref) if isinstance(end_ref, (list, tuple)) else str(end_ref)),
        "exitId": exit_id,
        "success": False,
        "distanceMetersBase": 0.0,
        "estimatedTimeSecondsBase": 0.0,
        "distanceMetersActual": 0.0,
        "estimatedTimeSecondsActual": 0.0,
    }


def _build_graph_only_poi_list(
    exit_refs: List[Union[str, Tuple[float, float, float]]],
    *,
    stage,
    player_ref: Vec3Ref,
    player_pos_t: Tuple[float, float, float],
    speed_m_per_s: float,
) -> List[Dict[str, Any]]:
    graph_ctx = prepare_graph_context(stage, player_pos_t, speed_m_per_s=speed_m_per_s)
    results: List[Dict[str, Any]] = []
    for i, end_ref in enumerate(exit_refs):
        entry = _new_result_entry(end_ref, i)
        if isinstance(end_ref, str) and _is_cms_dynamic_poi_ref(end_ref):
            _apply_navmesh_list_estimate(
                entry,
                player_ref=player_ref,
                end_ref=end_ref,
                stage=stage,
                player_pos_t=player_pos_t,
                speed_m_per_s=speed_m_per_s,
            )
            results.append(entry)
            continue
        if graph_ctx is not None and isinstance(end_ref, str):
            dest_pos = resolve_ref_to_vec3(stage, end_ref, use_ground=False)
            if dest_pos is not None and apply_graph_estimate_to_entry(
                entry,
                graph_ctx,
                dest_pos,
                prim_xform_id(end_ref),
            ):
                entry["success"] = True
                entry["listEstimateOnly"] = True
        results.append(entry)
    results.sort(key=_sort_key)
    return results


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
    prefer_shortcuts: bool = False,
    poi_list_cache_type: Optional[str] = None,
    on_progress: Optional[OnProgress] = None,
) -> List[Dict[str, Any]]:
    """
    One-shot path measures for exit / POI panels.

    Restroom and quiet-zone lists use **navigation_graph** estimates only
    (no NavMesh). Full NavMesh runs when the user taps Get directions on a
    single POI (``poi_nav`` / ``quiet_zone_nav``).
    """
    use_graph_only = bool(
        poi_list_cache_type and poi_list_cache_type in POI_LIST_TYPES,
    )
    if use_graph_only:
        stage = None
        player_pos_t: Optional[Tuple[float, float, float]] = None
        try:
            import omni.usd

            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if stage:
                player_pos_t = resolve_ref_to_vec3(stage, player_ref, use_ground=True)
        except Exception:
            player_pos_t = None

        if stage is None or player_pos_t is None:
            results = [_new_result_entry(end_ref, i) for i, end_ref in enumerate(exit_refs)]
        else:
            results = _build_graph_only_poi_list(
                exit_refs,
                stage=stage,
                player_ref=player_ref,
                player_pos_t=player_pos_t,
                speed_m_per_s=speed_m_per_s,
            )
        if on_progress is not None:
            on_progress(list(results), False)
            on_progress(list(results), True)
        return results

    # ── Exits and other POI types: legacy NavMesh batch measure ──
    from ....scripts.navmesh_shortest_path import resolve_position
    from . import poi_list_route_cache
    from .compute_multi import measure_multi_segment, multi_segment_path_points
    from .compute_single import compute_route_measure
    from .poi_list_compose import compose_poi_list_route
    from .shortcut_fallback import shortcut_fallback_measure

    results: List[Dict[str, Any]] = []
    cam_costs = dict(camera_area_costs or {})
    snd_costs = dict(sound_area_costs or {})
    if poi_list_cache_type:
        poi_list_route_cache.clear_poi_type(poi_list_cache_type)

    stage = None
    player_pos_t = None
    if use_waypoints or enable_shortcuts:
        try:
            import omni.usd

            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if stage:
                player_pos_t = resolve_ref_to_vec3(stage, player_ref, use_ground=True)
        except Exception:
            player_pos_t = None

    for i, end_ref in enumerate(exit_refs):
        entry = _new_result_entry(end_ref, i)
        try:
            via_points: List[Tuple[float, float, float]] = []
            if use_waypoints and player_pos_t is not None and stage:
                try:
                    from ..navigation_graph.graph_route import plan_route_vias

                    if isinstance(end_ref, str):
                        end_gf = resolve_position(stage, end_ref, use_ground=False)
                        target_t = (float(end_gf[0]), float(end_gf[1]), float(end_gf[2]))
                        via_points = plan_route_vias(
                            player_pos_t,
                            target_t,
                            prune_from=player_pos_t,
                            prune_to=target_t,
                        )
                except Exception:
                    via_points = []

            path_points: List[Tuple[float, float, float]] = []
            segment_speeds: List[float] = []
            segment_classes: List[str] = []
            has_shortcut = False
            err: Optional[str] = None
            success = False
            measure = None
            stored_vias: List[Tuple[float, float, float]] = list(via_points)

            use_compose_for_cache = bool(
                poi_list_cache_type and enable_shortcuts and player_pos_t is not None
            )
            if use_compose_for_cache and stage is not None:
                end_pos_t = resolve_ref_to_vec3(stage, end_ref, use_ground=False)
                if end_pos_t is not None:
                    (
                        success,
                        path_points,
                        measure,
                        stored_vias,
                        segment_speeds,
                        segment_classes,
                        has_shortcut,
                        err,
                    ) = compose_poi_list_route(
                        player_pos_t,
                        end_pos_t,
                        via_points=via_points or None,
                        enable_corridor_routing=bool(use_waypoints and not via_points),
                        camera_area_costs=cam_costs if cam_costs else None,
                        sound_area_costs=snd_costs if snd_costs else None,
                        enable_shortcuts=True,
                        prefer_shortcuts=prefer_shortcuts,
                        speed_m_per_s=speed_m_per_s,
                    )
                else:
                    err = "cannot resolve destination"
            elif via_points:
                success, measure, err = measure_multi_segment(
                    player_ref,
                    end_ref,
                    via_points,
                    start_use_ground=True,
                    camera_area_costs=cam_costs if cam_costs else None,
                    speed_m_per_s=speed_m_per_s,
                    navmesh_override=navmesh_override,
                )
                if success and measure is not None and poi_list_cache_type:
                    ok_pts, path_points, _, err_pts = multi_segment_path_points(
                        player_ref,
                        end_ref,
                        via_points,
                        start_use_ground=True,
                        camera_area_costs=cam_costs if cam_costs else None,
                        speed_m_per_s=speed_m_per_s,
                        navmesh_override=navmesh_override,
                    )
                    if not ok_pts:
                        err = err_pts or err
                        success = False
            else:
                success, path_points, measure, err = compute_route_measure(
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
                if poi_list_cache_type and path_points:
                    poi_list_route_cache.store(
                        poi_list_cache_type,
                        player_ref,
                        end_ref,
                        points=path_points,
                        via_points=stored_vias,
                        measure=measure,
                        segment_speeds=segment_speeds or None,
                        segment_classes=segment_classes or None,
                        has_shortcut=has_shortcut,
                    )
                entry["success"] = True
                entry["distanceMetersBase"] = measure.distance_meters_base
                entry["estimatedTimeSecondsBase"] = measure.estimated_time_seconds_base
                entry["distanceMetersActual"] = measure.distance_meters_actual or 0.0
                entry["estimatedTimeSecondsActual"] = measure.estimated_time_seconds_actual or 0.0
                if has_shortcut:
                    entry["viaShortcut"] = True
            elif enable_shortcuts and stage is not None and player_pos_t is not None:
                end_pos_t = resolve_ref_to_vec3(stage, end_ref, use_ground=False)
                if end_pos_t is not None:
                    sc_measure = shortcut_fallback_measure(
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
        if on_progress is not None:
            on_progress(list(results), False)

    results.sort(key=_sort_key)
    if on_progress is not None:
        on_progress(list(results), True)
    return results
