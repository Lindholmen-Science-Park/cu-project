"""High-level unified graph routing (replaces corridor + bowl merge when enabled)."""

from __future__ import annotations

from typing import List, Optional

from .loader import Point
from .nodemap_route import plan_nodemap_route
from .via_utils import prune_passed_via_points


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
    ring_destination: bool = False,
    log_plan: bool = False,
) -> Optional[List[Point]]:
    """Return graph A* vias when navigation graph routing is enabled.

    ``None`` means unified graph routing is disabled or planning failed.

    Set ``ring_destination=True`` when ``dest_pos`` is the section ring
    entrance (``corridor_{section}``) — skips bowl seat goal attach.
    """
    route = plan_nodemap_route(
        player_pos,
        dest_pos,
        corridor_section=corridor_section,
        target_seat_id=target_seat_id,
        ring_only=ring_destination,
        wheelchair=_is_wheelchair_mode(),
        log_plan=log_plan,
    )
    if route is None:
        return None
    return list(route.vias)


def plan_route_vias(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    prune_from: Optional[Point] = None,
    prune_to: Optional[Point] = None,
) -> List[Point]:
    """Plan + prune a via chain on the unified navigation graph."""
    vias = try_plan_unified_vias(
        player_pos,
        dest_pos,
        corridor_section=corridor_section,
        target_seat_id=target_seat_id,
    )
    if not vias:
        return []
    start = prune_from or player_pos
    end = prune_to or dest_pos
    pruned = prune_passed_via_points(start, list(vias), end)
    from .via_utils import compact_stitch_vias

    out = pruned if pruned else list(vias)
    return compact_stitch_vias(out)
