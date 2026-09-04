"""Guided-route via enrichment when the nodemap planner returned none."""

from __future__ import annotations

from typing import List, Optional

Point = tuple[float, float, float]


def _is_wheelchair_mode() -> bool:
    from ..route_measure.graph_navmesh_probe import is_wheelchair_mode

    return is_wheelchair_mode()


def count_vias_on_bowl_zone(
    vias: List[Point],
    *,
    tolerance_m: float = 2.0,
) -> int:
    """Count stitch vias snapped to bowl-zone nodes (dev compare logging)."""
    if not vias:
        return 0
    try:
        from .loader import load_navigation_graph
        from .section_routing import is_bowl_zone_node
        from .spatial_index import nearest_nodes

        g = load_navigation_graph()
        if g is None:
            return 0
        matched = 0
        for via in vias:
            hits = nearest_nodes(
                via,
                g,
                max_dist_m=tolerance_m,
                max_y_delta_m=4.0,
                limit=1,
            )
            if hits and is_bowl_zone_node(g, hits[0][0]):
                matched += 1
        return matched
    except Exception:
        return 0


def enrich_guided_vias(
    player_pos: Point,
    dest_pos: Point,
    corridor_vias: List[Point],
    *,
    route_id: str,
    corridor_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    has_shortcut: bool = False,
) -> List[Point]:
    """Replan nodemap vias for ``seat_nav`` when the guided planner returned none."""
    if route_id != "seat_nav":
        return list(corridor_vias or [])
    if has_shortcut:
        return list(corridor_vias or [])
    if corridor_vias:
        return list(corridor_vias or [])

    effective_section = corridor_section
    if not effective_section and target_seat_id:
        parts = str(target_seat_id).split("-")
        if parts:
            effective_section = parts[0].strip().upper() or None

    try:
        from .nodemap_route import plan_nodemap_route

        route = plan_nodemap_route(
            player_pos,
            dest_pos,
            corridor_section=effective_section,
            target_seat_id=target_seat_id,
            wheelchair=_is_wheelchair_mode(),
            log_plan=False,
        )
        if route and route.vias:
            return route.vias
    except Exception as exc:
        print(f"[nav_graph] seat nodemap enrich failed: {exc}")

    return []
