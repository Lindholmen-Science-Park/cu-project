"""Multi-segment measure through waypoint chains (``INavMeshPath.length`` per leg)."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ....scripts.navmesh_shortest_path import (
    estimate_walk_time_seconds,
    navmesh_path_length_cm,
    resolve_position,
)

from .constants import DEFAULT_WALK_SPEED_M_PER_S
from .types import RouteMeasure, Vec3Ref


def measure_multi_segment(
    start_ref: Vec3Ref,
    end_ref: Vec3Ref,
    via_points: List[Tuple[float, float, float]],
    *,
    start_use_ground: bool = True,
    camera_area_costs: Optional[Dict[str, float]] = None,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
    navmesh_override: Optional[object] = None,
) -> Tuple[bool, Optional[RouteMeasure], Optional[str]]:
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
