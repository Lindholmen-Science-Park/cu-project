"""Scan navigation graph nodes for magnets / entrance discovery."""

from __future__ import annotations

from typing import List, Optional, Tuple

from .loader import NavGraph, Point, load_navigation_graph
from .schema import CORRIDOR_KINDS

MagnetEntry = Tuple[str, Point]


def iter_magnet_nodes(graph: Optional[NavGraph] = None) -> List[MagnetEntry]:
    """Corridor + entrance nodes for bird-eye pin snapping."""
    g = graph or load_navigation_graph()
    if g is None:
        return []
    out: List[MagnetEntry] = []
    for nid, pt, node in g.spatial:
        if not g.is_enabled(nid):
            continue
        kind = str(node.get("kind") or "")
        if kind in CORRIDOR_KINDS or kind in ("main_entrance", "outside"):
            out.append((nid, pt))
    return out


def iter_outside_nodes(graph: Optional[NavGraph] = None) -> List[MagnetEntry]:
    """``outside`` walkway nodes (exterior approach before main entrances)."""
    g = graph or load_navigation_graph()
    if g is None:
        return []
    return [
        (nid, pt)
        for nid, pt, node in g.spatial
        if g.is_enabled(nid) and str(node.get("kind") or "") == "outside"
    ]


def iter_osm_gateway_nodes(graph: Optional[NavGraph] = None) -> List[MagnetEntry]:
    """``outside`` nodes flagged ``osm_gateway`` — the only NavMesh ↔ OSM joins."""
    g = graph or load_navigation_graph()
    if g is None:
        return []
    return [
        (nid, pt)
        for nid, pt, node in g.spatial
        if g.is_enabled(nid) and bool(node.get("osm_gateway"))
    ]


def iter_main_entrances(graph: Optional[NavGraph] = None) -> List[MagnetEntry]:
    """``main_entrance`` nodes for route-composer island bridging."""
    g = graph or load_navigation_graph()
    if g is None:
        return []
    return [
        (nid, pt)
        for nid, pt, node in g.spatial
        if g.is_enabled(nid) and str(node.get("kind") or "") == "main_entrance"
    ]
