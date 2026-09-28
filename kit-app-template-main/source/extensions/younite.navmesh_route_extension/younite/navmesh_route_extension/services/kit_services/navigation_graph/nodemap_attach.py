"""Attach world positions to navigation-graph nodes (Y-aware)."""

from __future__ import annotations

from typing import List, Optional, Set, Tuple

from .loader import NavGraph, Point, dist_xz
from .navmesh_attach import (
    is_outside_arena_bowl,
    rank_nodes_by_navmesh,
    resolve_outside_start_attach,
)
from .arena_rings import player_zone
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
    max_dist_m: Optional[float] = None,
) -> List[AttachHit]:
    """Nearest nodes on the same floor band (Y), then relaxed if needed."""
    strict_dy = _max_y_delta_for_kinds(kinds)
    dist = max_dist_m
    if dist is None:
        dist = 150.0 if kinds and kinds <= OUTSIDE_KINDS else 120.0

    for max_dy in (strict_dy, _RELAXED_Y_DELTA_M, None):
        raw = nearest_nodes(
            pos,
            g,
            kinds=kinds,
            prefer_section=prefer_section or None,
            max_dist_m=dist,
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


def attach_start(
    pos: Point,
    g: NavGraph,
    *,
    dest_section: str = "",
) -> List[AttachHit]:
    """Nearest start node(s) for route planning — kinds follow arena zone."""
    _ = dest_section
    zone = player_zone(pos)

    if zone == "outside":
        # Plaza / street — never snap to indoor corridor through the outer wall.
        # Recast often reports a short walk to a ring node (leaky mesh).
        hits = _nearest_for_attach(
            pos, g, kinds=set(OUTSIDE_KINDS), validate_navmesh=False, max_dist_m=250.0,
        )
        if hits:
            print(
                f"[nav_graph] Plaza start: outside '{hits[0][0]}' "
                f"({hits[0][1]:.1f} m XZ) — skip indoor ring"
            )
            return hits
        hits = _nearest_for_attach(
            pos, g, kinds={"main_entrance"}, validate_navmesh=False, max_dist_m=250.0,
        )
        if hits:
            print(
                f"[nav_graph] Plaza start: entrance '{hits[0][0]}' "
                f"({hits[0][1]:.1f} m XZ) — skip indoor ring"
            )
            return hits
        return resolve_outside_start_attach(pos, g, limit=_ATTACH_LIMIT)

    if zone == "corridor":
        hits = _nearest_for_attach(
            pos, g, kinds=set(CORRIDOR_KINDS), validate_navmesh=True,
        )
        if hits:
            return hits
        return _nearest_for_attach(pos, g, kinds=None, validate_navmesh=True)

    if zone in ("seating", "bowl"):
        hits = _nearest_for_attach(
            pos, g, kinds=set(BOWL_KINDS), validate_navmesh=True,
        )
        if hits:
            return hits
        return _nearest_for_attach(pos, g, kinds=None, validate_navmesh=True)

    if is_outside_arena_bowl(pos):
        return resolve_outside_start_attach(pos, g, limit=_ATTACH_LIMIT)

    hits = _nearest_for_attach(
        pos,
        g,
        kinds=set(CORRIDOR_KINDS) | set(OUTSIDE_KINDS),
        validate_navmesh=True,
    )
    if hits:
        return hits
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
    """Nearest goal node(s) for route planning — kinds follow dest zone."""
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

    zone = player_zone(pos)
    if zone == "outside":
        hits = _nearest_for_attach(
            pos,
            g,
            kinds=set(OUTSIDE_KINDS) | {"main_entrance"},
            validate_navmesh=True,
        )
        if hits:
            return hits
    if zone in ("seating", "bowl"):
        hits = _nearest_for_attach(
            pos,
            g,
            kinds=set(BOWL_KINDS),
            prefer_section=sec,
            validate_navmesh=True,
        )
        if hits:
            return hits
    return _nearest_for_attach(
        pos,
        g,
        kinds=set(CORRIDOR_KINDS),
        prefer_section=sec,
        validate_navmesh=True,
    )
