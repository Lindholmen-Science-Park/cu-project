"""High-level unified graph routing (replaces corridor + bowl merge when enabled)."""

from __future__ import annotations

from typing import List, Optional

from .loader import Point
from .planner import navigation_graph_enabled, plan_graph_route


def _is_wheelchair_mode() -> bool:
    try:
        from ..route_measure.graph_navmesh_probe import active_navmesh_mode

        return active_navmesh_mode() == "wheelchair"
    except Exception:
        return False


def try_plan_unified_vias(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
) -> Optional[List[Point]]:
    """Return graph A* vias when navigation graph routing is enabled.

    ``None`` means caller should use legacy waypoint_router + bowl enrichment.
    """
    if not navigation_graph_enabled():
        return None
    vias = plan_graph_route(
        player_pos,
        dest_pos,
        target_section=corridor_section,
        target_seat_id=target_seat_id,
        wheelchair=_is_wheelchair_mode(),
    )
    if not vias:
        return None
    print(
        f"[nav_graph] unified route: {len(vias)} vias "
        f"section={corridor_section or '-'} seat={target_seat_id or '-'}"
    )
    return vias
