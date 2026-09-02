"""Spatial queries over bowl graph navigation nodes."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .graph_loader import BowlGraph, Point, load_bowl_graph

_NAV_ANCHOR_TYPES = frozenset({"stair", "row_end"})
_BOWL_PROXIMITY_TYPES = frozenset({"stair", "row_end", "seat"})


def _dist3(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _dist_xz(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dz * dz)


def nearest_nav_node(
    pos: Point,
    graph: Optional[BowlGraph] = None,
    *,
    section: Optional[str] = None,
    types: Optional[set[str]] = None,
    max_dist_cm: float = 8000.0,
    prefer_section: Optional[str] = None,
) -> Optional[Tuple[str, float, Dict[str, Any]]]:
    """Nearest routing anchor (stair / row_end / seat). Uses XZ for range gate."""
    g = graph or load_bowl_graph()
    if g is None:
        return None
    sec_filter = str(section).strip().upper() if section else ""
    prefer = str(prefer_section).strip().upper() if prefer_section else ""
    allowed = types or _NAV_ANCHOR_TYPES
    best: Optional[Tuple[str, float, Dict[str, Any], bool]] = None
    for nid, pt, node in g.nav_spatial:
        ntype = str(node.get("type") or "")
        if ntype not in allowed:
            continue
        if sec_filter and str(node.get("section") or "").upper() != sec_filter:
            continue
        d_xz = _dist_xz(pos, pt)
        if d_xz > max_dist_cm:
            continue
        same_sec = (
            prefer
            and str(node.get("section") or "").upper() == prefer
        )
        if best is None:
            best = (nid, d_xz, node, same_sec)
            continue
        if same_sec and not best[3]:
            best = (nid, d_xz, node, same_sec)
        elif same_sec == best[3] and d_xz < best[1]:
            best = (nid, d_xz, node, same_sec)
        elif not best[3] and not same_sec and d_xz < best[1]:
            best = (nid, d_xz, node, same_sec)
    if best is None:
        return None
    return best[0], best[1], best[2]


def nearest_goal_node(
    dest_pos: Point,
    graph: Optional[BowlGraph] = None,
    *,
    section: Optional[str] = None,
    row: Optional[int] = None,
    target_seat_id: Optional[str] = None,
    max_dist_cm: float = 400.0,
) -> Optional[str]:
    """Resolve a graph goal node for a seat or POI world position."""
    g = graph or load_bowl_graph()
    if g is None:
        return None

    if target_seat_id:
        seat_nid = f"seat:{str(target_seat_id).strip().upper()}"
        if seat_nid in g.nodes:
            return seat_nid

    sec = str(section or "").strip().upper()
    row_i = int(row) if row is not None else None

    candidates: List[Tuple[str, Point, Dict[str, Any]]] = []
    for nid, pt, node in g.nav_spatial:
        ntype = str(node.get("type") or "")
        if ntype not in ("seat", "row_end", "stair"):
            continue
        if sec and str(node.get("section") or "").upper() != sec:
            continue
        if row_i is not None and node.get("row") is not None:
            if int(node.get("row")) != row_i:
                continue
        candidates.append((nid, pt, node))

    if not candidates:
        hit = nearest_nav_node(
            dest_pos,
            g,
            section=sec or None,
            types=_BOWL_PROXIMITY_TYPES,
            max_dist_cm=max(max_dist_cm, 8000.0),
        )
        return hit[0] if hit else None

    best_nid: Optional[str] = None
    best_d = float("inf")
    for nid, pt, node in candidates:
        d = _dist_xz(dest_pos, pt)
        if d < best_d:
            best_d = d
            best_nid = nid
    return best_nid


def is_near_bowl_graph(
    pos: Point,
    *,
    max_dist_cm: float = 8000.0,
) -> bool:
    hit = nearest_nav_node(
        pos,
        types=_BOWL_PROXIMITY_TYPES,
        max_dist_cm=max_dist_cm,
    )
    return hit is not None


def is_player_in_target_bowl(
    pos: Point,
    section: Optional[str],
    *,
    max_xz_cm: float = 2500.0,
    y_tolerance_cm: float = 200.0,
) -> bool:
    """True when the player is on a stair tread in the target section (arena bowl).

    Stricter than :func:`is_near_bowl_graph` — foyer / basement can share Y with
    tele rows but sit far in XZ; bowl routing must not activate there.
    """
    sec = str(section or "").strip().upper()
    if not sec:
        return False
    g = load_bowl_graph()
    if g is None:
        return False
    best_d = float("inf")
    for _nid, pt, node in g.nav_spatial:
        if str(node.get("type") or "") != "stair":
            continue
        if str(node.get("section") or "").upper() != sec:
            continue
        if abs(float(pt[1]) - float(pos[1])) > y_tolerance_cm:
            continue
        d = _dist_xz(pos, pt)
        if d < best_d:
            best_d = d
    return best_d <= max_xz_cm
