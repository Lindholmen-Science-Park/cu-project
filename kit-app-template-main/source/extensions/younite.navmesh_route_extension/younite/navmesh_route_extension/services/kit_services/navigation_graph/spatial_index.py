"""Spatial queries over the unified navigation graph."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .loader import NavGraph, Point, dist_xz, load_navigation_graph
from .schema import BOWL_KINDS, CORRIDOR_KINDS

_SECTION_ENTRANCE_BONUS_CM = 400.0


def nearest_nodes(
    pos: Point,
    graph: Optional[NavGraph] = None,
    *,
    kinds: Optional[set[str]] = None,
    section: Optional[str] = None,
    prefer_section: Optional[str] = None,
    max_dist_cm: float = 8000.0,
    limit: int = 8,
) -> List[Tuple[str, float, Dict[str, Any]]]:
    """Return up to ``limit`` nearest enabled nodes sorted by biased distance."""
    g = graph or load_navigation_graph()
    if g is None:
        return []
    sec_filter = str(section).strip().upper() if section else ""
    prefer = str(prefer_section).strip().upper() if prefer_section else ""
    allowed = kinds
    hits: List[Tuple[str, float, Dict[str, Any], float]] = []
    for nid, pt, node in g.spatial:
        if not g.is_enabled(nid):
            continue
        kind = str(node.get("kind") or "")
        if allowed is not None and kind not in allowed:
            continue
        node_sec = str(node.get("section") or "").strip().upper()
        if sec_filter and node_sec != sec_filter:
            continue
        d = dist_xz(pos, pt)
        if d > max_dist_cm:
            continue
        bias = d
        if prefer and node_sec == prefer:
            bias -= _SECTION_ENTRANCE_BONUS_CM
        if prefer and kind == "section_entrance" and node_sec == prefer:
            bias -= _SECTION_ENTRANCE_BONUS_CM
        hits.append((nid, d, node, bias))
    hits.sort(key=lambda x: x[3])
    return [(nid, d, node) for nid, d, node, _bias in hits[:limit]]


def nearest_corridor_node(
    pos: Point,
    graph: Optional[NavGraph] = None,
    **kwargs: Any,
) -> Optional[Tuple[str, float, Dict[str, Any]]]:
    hits = nearest_nodes(pos, graph, kinds=set(CORRIDOR_KINDS), limit=1, **kwargs)
    return hits[0] if hits else None


def nearest_bowl_node(
    pos: Point,
    graph: Optional[NavGraph] = None,
    **kwargs: Any,
) -> Optional[Tuple[str, float, Dict[str, Any]]]:
    hits = nearest_nodes(pos, graph, kinds=set(BOWL_KINDS), limit=1, **kwargs)
    return hits[0] if hits else None


def seat_id_to_bowl_node_id(seat_id: str) -> Optional[str]:
    """Map ticket seat id (L-3-3) to baked bowl node id (bowl_L_3_3)."""
    parts = str(seat_id or "").strip().upper().split("-")
    if len(parts) != 3:
        return None
    sec, row, col = parts
    try:
        return f"bowl_{sec}_{int(row)}_{int(col)}"
    except ValueError:
        return None
