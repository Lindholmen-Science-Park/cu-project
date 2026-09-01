"""Guided-route via enrichment — unified navigation graph only."""

from __future__ import annotations

from typing import List, Optional

from .spatial_index import is_near_bowl_graph

Point = tuple[float, float, float]

BOWL_ROUTE_IDS = frozenset({"seat_nav", "poi_nav", "quiet_zone_nav"})
BOWL_PROXIMITY_CM = 8000.0


def bowl_routing_enabled() -> bool:
    try:
        import carb

        val = carb.settings.get_settings().get("/younite/navmesh/bowlRoutingEnabled")
        if val is None:
            return True
        if isinstance(val, str):
            return val.strip().lower() not in ("0", "false", "no", "off")
        return bool(val)
    except Exception:
        return True


def _is_wheelchair_mode() -> bool:
    try:
        from ..route_measure.graph_navmesh_probe import active_navmesh_mode

        return active_navmesh_mode() == "wheelchair"
    except Exception:
        return False


def is_bowl_proximity_route(
    player_pos: Point,
    dest_pos: Point,
    *,
    route_id: Optional[str] = None,
) -> bool:
    """True when bowl routing should bypass corridor skip-entirely shortcuts."""
    if route_id and route_id not in BOWL_ROUTE_IDS:
        return False
    if not bowl_routing_enabled():
        return False
    if _is_wheelchair_mode():
        return False
    return (
        is_near_bowl_graph(player_pos, max_dist_cm=BOWL_PROXIMITY_CM)
        or is_near_bowl_graph(dest_pos, max_dist_cm=BOWL_PROXIMITY_CM)
    )


def count_vias_on_bowl_graph(
    vias: List[Point],
    *,
    tolerance_cm: float = 200.0,
) -> int:
    """Count stitch vias on bowl-zone nodes (unified graph; for compare logging)."""
    if not vias:
        return 0
    try:
        from ..navigation_graph.loader import load_navigation_graph
        from ..navigation_graph.section_routing import is_bowl_zone_node
        from ..navigation_graph.spatial_index import nearest_nodes

        g = load_navigation_graph()
        if g is None:
            return 0
        matched = 0
        for via in vias:
            hits = nearest_nodes(
                via,
                g,
                max_dist_cm=tolerance_cm,
                max_y_delta_cm=400.0,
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
        return list(corridor_vias)

    effective_section = corridor_section
    if not effective_section and target_seat_id:
        parts = str(target_seat_id).split("-")
        if parts:
            effective_section = parts[0].strip().upper() or None

    try:
        from ..navigation_graph.nodemap_route import plan_nodemap_route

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
