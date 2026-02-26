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
    path_length_cm,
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


def compute_route_measure(
    start_ref: Vec3Ref,
    end_ref: Vec3Ref,
    *,
    start_use_ground: bool = True,
    camera_area_costs: Optional[Dict[str, float]] = None,
    include_base: bool = True,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
) -> Tuple[bool, List[Tuple[float, float, float]], Optional[RouteMeasure], Optional[str]]:
    """
    Compute path and optional measure (base and/or actual).

    Returns:
        (success, points_actual, measure_or_none, error_message)
        - points_actual: path points with camera_area_costs applied (for drawing/waypoints).
        - measure: populated when include_base or always (actual from points_actual).
    """
    measure = RouteMeasure() if include_base else None
    costs = camera_area_costs or {}

    if include_base:
        success_base, points_base_gf, _ = calculate_path_points(
            start_ref,
            end_ref,
            start_use_ground=start_use_ground,
            camera_area_costs=None,
        )
        if success_base and points_base_gf and measure is not None:
            len_cm_base = path_length_cm(points_base_gf)
            measure.distance_meters_base = len_cm_base / 100.0
            measure.estimated_time_seconds_base = estimate_walk_time_seconds(len_cm_base, speed_m_per_s)

    success, points_gf, error = calculate_path_points(
        start_ref,
        end_ref,
        start_use_ground=start_use_ground,
        camera_area_costs=costs if costs else None,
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

    return True, points, measure, None


def compute_routes_to_exits(
    player_ref: Vec3Ref,
    exit_refs: List[Union[str, Tuple[float, float, float]]],
    *,
    camera_area_costs: Optional[Dict[str, float]] = None,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
) -> List[Dict[str, Any]]:
    """
    One-shot: compute path from player to each exit; return list of measure results sorted by best time.
    Does not create or draw routes.
    """
    results: List[Dict[str, Any]] = []
    costs = dict(camera_area_costs or {})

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
            success, _, measure, err = compute_route_measure(
                player_ref,
                end_ref,
                start_use_ground=True,
                camera_area_costs=costs if costs else None,
                include_base=True,
                speed_m_per_s=speed_m_per_s,
            )
            if success and measure is not None:
                entry["success"] = True
                entry["distanceMetersBase"] = measure.distance_meters_base
                entry["estimatedTimeSecondsBase"] = measure.estimated_time_seconds_base
                entry["distanceMetersActual"] = measure.distance_meters_actual or 0.0
                entry["estimatedTimeSecondsActual"] = measure.estimated_time_seconds_actual or 0.0
            if not success and err:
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
