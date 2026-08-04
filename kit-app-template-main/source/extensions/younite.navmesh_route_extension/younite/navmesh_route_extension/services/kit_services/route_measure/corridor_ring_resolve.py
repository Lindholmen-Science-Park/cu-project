"""Ring index and section resolution for corridor-graph estimates."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from ..waypoint_router.config import UPPER_SECTION_BRANCH
from ..waypoint_router.geom import dist_xz
from ..waypoint_router.ring_navmesh import nearest_index

from .corridor_graph_constants import Point


def ring_index_for_waypoint(
    ring: list,
    waypoint_name: Optional[str],
) -> Optional[int]:
    if not waypoint_name:
        return None
    for i, (name, _) in enumerate(ring):
        if name == waypoint_name:
            return i
    return None


def branch_chain_cm(section: str, all_wps: Dict[str, Point]) -> float:
    chain = UPPER_SECTION_BRANCH.get(str(section or "").upper())
    if not chain or len(chain) < 2:
        return 600.0
    total = 0.0
    for i in range(1, len(chain)):
        a = all_wps.get(chain[i - 1])
        b = all_wps.get(chain[i])
        if a is None or b is None:
            return 600.0
        total += dist_xz(a, b)
    return total


def nearest_section_from_ring(
    dest_pos: Point,
    ring: list,
    sections: Dict[str, Any],
) -> Tuple[str, int]:
    best_section = ""
    best_idx = nearest_index(ring, dest_pos)
    best_d = float("inf")
    for letter, meta in (sections or {}).items():
        if not isinstance(meta, dict):
            continue
        wp_name = str(meta.get("waypoint") or f"nav_waypoint_{letter}")
        idx = ring_index_for_waypoint(ring, wp_name)
        if idx is None:
            continue
        d = dist_xz(dest_pos, ring[idx][1])
        if d < best_d:
            best_d = d
            best_section = str(letter)
            best_idx = idx
    if not best_section and ring:
        best_idx = nearest_index(ring, dest_pos)
    return best_section, best_idx


def resolve_poi_ring_index(
    poi_entry: Optional[Dict[str, Any]],
    dest_pos: Point,
    ring: list,
    sections: Dict[str, Any],
) -> Tuple[int, str, str, str]:
    if poi_entry:
        idx = poi_entry.get("ring_index")
        wp = poi_entry.get("ring_waypoint")
        live_idx = ring_index_for_waypoint(ring, str(wp) if wp else None)
        if live_idx is not None:
            idx = live_idx
        elif idx is None:
            idx = nearest_index(ring, dest_pos)
        section = str(poi_entry.get("section") or "")
        zone = str(poi_entry.get("zone") or "main_concourse")
        source = "corridor_map"
        return int(idx), section, zone, source

    section, idx = nearest_section_from_ring(dest_pos, ring, sections)
    return idx, section, "main_concourse", "nearest_section"


def section_ring_index(
    ring: list,
    sections: Dict[str, Any],
    section: str,
) -> Optional[int]:
    sec = str(section or "").strip().upper()
    if not sec:
        return None
    meta = sections.get(sec)
    if not isinstance(meta, dict):
        return None
    wp_name = str(meta.get("waypoint") or f"nav_waypoint_{sec}")
    return ring_index_for_waypoint(ring, wp_name)
