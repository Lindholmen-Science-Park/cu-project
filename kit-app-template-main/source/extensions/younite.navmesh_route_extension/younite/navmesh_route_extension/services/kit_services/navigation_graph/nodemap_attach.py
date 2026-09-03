"""Attach world positions to navigation-graph nodes (Y-aware)."""

from __future__ import annotations

from typing import List, Optional, Set, Tuple

from .loader import NavGraph, Point, dist_xz
from .navmesh_attach import (
    is_outside_arena_bowl,
    rank_nodes_by_navmesh,
    resolve_outside_start_attach,
)
from .schema import BOWL_KINDS, CORRIDOR_KINDS, OUTSIDE_KINDS
from .spatial_index import nearest_nodes

_ATTACH_LIMIT = 6
# Concourse / ring band — same floor only. 2.80 m allowed mid-tower
# nodes (corridor_DEF is 2.25 m above D) as "ring" attach.
_RING_MAX_Y_DELTA_M = 1.20
# Bowl seating tier — same row / nearby stairs.
_BOWL_MAX_Y_DELTA_M = 4.00
# Outdoor walkway — player and node should be near same grade.
_OUTSIDE_MAX_Y_DELTA_M = 2.50
# Last resort when no node passes strict Y gate.
_RELAXED_Y_DELTA_M = 9.00

AttachHit = Tuple[str, float]


def _max_y_delta_for_kinds(kinds: Optional[Set[str]]) -> float:
    if not kinds:
        return _RING_MAX_Y_DELTA_M
    if kinds <= OUTSIDE_KINDS:
        return _OUTSIDE_MAX_Y_DELTA_M
    if kinds <= BOWL_KINDS:
        return _BOWL_MAX_Y_DELTA_M
    if kinds <= CORRIDOR_KINDS:
        return _RING_MAX_Y_DELTA_M
    return _RING_MAX_Y_DELTA_M


def _nearest_for_attach(
    pos: Point,
    g: NavGraph,
    *,
    kinds: Optional[Set[str]],
    prefer_section: str = "",
    limit: int = _ATTACH_LIMIT,
    validate_navmesh: bool = False,
) -> List[AttachHit]:
    """Nearest nodes on the same floor band (Y), then relaxed if needed."""
    strict_dy = _max_y_delta_for_kinds(kinds)

    for max_dy in (strict_dy, _RELAXED_Y_DELTA_M, None):
        raw = nearest_nodes(
            pos,
            g,
            kinds=kinds,
            prefer_section=prefer_section or None,
            max_dist_m=150.0 if kinds and kinds <= OUTSIDE_KINDS else 120.0,
            max_y_delta_m=max_dy,
            limit=limit,
        )
        if not raw:
            continue
        if validate_navmesh:
            ranked = rank_nodes_by_navmesh(pos, g, raw)
            if ranked:
                return ranked[:limit]
        return [(nid, float(d)) for nid, d, _node in raw[:limit]]
    return []


def _player_on_seating_tier(pos: Point, g: NavGraph) -> bool:
    """True when the player Y is clearly on bowl seating, not the concourse ring."""
    ring_hits = nearest_nodes(
        pos,
        g,
        kinds=set(CORRIDOR_KINDS),
        max_y_delta_m=_RING_MAX_Y_DELTA_M,
        max_dist_m=40.0,
        limit=1,
    )
    if not ring_hits:
        return False
    _nid, _d, node = ring_hits[0]
    ring_y = float(node.get("pos", [0, 0, 0])[1])
    return float(pos[1]) > ring_y + 1.50


def _player_in_bowl_seating(pos: Point, g: NavGraph) -> bool:
    """Bowl attach only when seating tier — not foyer toilets under bowl geometry."""
    if not _player_on_seating_tier(pos, g):
        return False
    hits = nearest_nodes(
        pos,
        g,
        kinds=set(BOWL_KINDS),
        max_y_delta_m=_BOWL_MAX_Y_DELTA_M,
        max_dist_m=25.0,
        limit=1,
    )
    return bool(hits)


def attach_start(
    pos: Point,
    g: NavGraph,
    *,
    dest_section: str = "",
) -> List[AttachHit]:
    """Nearest start node(s) for route planning."""
    _ = dest_section
    if is_outside_arena_bowl(pos):
        return resolve_outside_start_attach(pos, g, limit=_ATTACH_LIMIT)

    # Concourse / foyer — prefer ring nodes even when bowl seats are closer in XZ.
    hits = _nearest_for_attach(
        pos,
        g,
        kinds=set(CORRIDOR_KINDS) | set(OUTSIDE_KINDS),
        validate_navmesh=True,
    )
    if hits:
        return hits

    if _player_in_bowl_seating(pos, g):
        bowl_hits = _nearest_for_attach(
            pos, g, kinds=set(BOWL_KINDS), validate_navmesh=True,
        )
        if bowl_hits:
            return bowl_hits

    return _nearest_for_attach(pos, g, kinds=None, validate_navmesh=True)


def attach_goal(
    pos: Point,
    g: NavGraph,
    *,
    target_section: str = "",
    target_seat_id: Optional[str] = None,
    ring_only: bool = False,
) -> List[AttachHit]:
    """Nearest goal node(s) for route planning."""
    from .section_routing import find_section_corridor_entrance
    from .spatial_index import seat_id_to_bowl_node_id

    sec = str(target_section or "").strip().upper()

    if target_seat_id and not ring_only:
        bowl_nid = seat_id_to_bowl_node_id(target_seat_id)
        if bowl_nid and bowl_nid in g.nodes and g.is_enabled(bowl_nid):
            pt = g.node_pos(bowl_nid)
            if pt is not None:
                return [(bowl_nid, dist_xz(pos, pt))]

    if ring_only and sec:
        entrance_id = find_section_corridor_entrance(g, sec)
        if entrance_id:
            pt = g.node_pos(entrance_id)
            if pt is not None:
                return [(entrance_id, 0.0)]

    return _nearest_for_attach(
        pos,
        g,
        kinds=set(CORRIDOR_KINDS),
        prefer_section=sec,
        validate_navmesh=True,
    )
