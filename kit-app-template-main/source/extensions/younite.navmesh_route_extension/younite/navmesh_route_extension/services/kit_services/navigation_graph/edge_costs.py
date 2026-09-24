"""Distance × kind edge costs — corridors cheap, bowl expensive, not hop-count.

The ``cost`` field shown in Node Planner (usually ``1`` on corridor edges) is only
the JSON *base* factor.  A* uses::

    weighted_m = xz_distance_m × json_cost × kind_multiplier

where ``kind_multiplier`` encodes ring vs bowl preference (see below).
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from .loader import NavGraph, dist_xz
from .schema import CORRIDOR_KINDS, OUTSIDE_KINDS
from .section_routing import is_bowl_zone_node

# ── Kind multipliers (tune here) ─────────────────────────────────────────
# Ring / concourse — prefer these for POI and cross-venue travel.
_CORRIDOR_MULT = 0.25
_SECTION_ENTRANCE_MULT = 0.20  # section_entrance / main_entrance on the ring
_OUTSIDE_MULT = 0.15  # outdoor walkway nodes (cheapest — use before entering venue)

# Stepping between ring and bowl interior (either direction).
_BOWL_ENTRY_MULT = 80.0

# Inside the bowl.
_BOWL_DEST_SECTION_MULT = 2.0       # same section as destination seat / POI
_BOWL_CROSS_SECTION_MULT = 60.0     # wrong section — almost never worth it
_BOWL_DEFAULT_MULT = 18.0
_STAIR_INTERIOR_MULT = 6.0          # stair ↔ stair / bowl within seating
_TRANSFER_MULT = 2.5

# ``type: stair`` flights (D↔DEF towers, etc.). Same-kind corridor edges would
# otherwise get the cheap ring multiplier and look like shortcuts.
_STAIR_CONN_MULT = 8.0

# ``type: wheelchair`` ramps. Walking still may use them, but only when no
# walk/stair route exists: 40× loses to a few hundred metres of concourse
# and to stair flights (8×), and stays finite so a ramp-only link still routes.
# Wheelchair mode does not apply this — those edges cost like ``walk``.
_WALK_AVOID_WHEELCHAIR_EDGE = 40.0

_MIN_EDGE_COST = 0.5

# Ring section letters (concourse order) — neighbors share stair forks at entrances.
_RING_SECTION_ORDER = "ABCDEFGHIJKLMNOPQRSTU"


def _ring_section_index(sec: str) -> Optional[int]:
    s = str(sec or "").strip().upper()
    if len(s) != 1 or s not in _RING_SECTION_ORDER:
        return None
    return _RING_SECTION_ORDER.index(s)


def _are_adjacent_ring_sections(a: str, b: str) -> bool:
    """True when two section letters are neighbors on the concourse ring."""
    ia = _ring_section_index(a)
    ib = _ring_section_index(b)
    if ia is None or ib is None:
        return False
    n = len(_RING_SECTION_ORDER)
    diff = abs(ia - ib)
    return diff == 1 or diff == n - 1


def corridor_heuristic_scale() -> float:
    """Optimistic scale for A* heuristic (admissible when outside/corridor is cheapest)."""
    return _OUTSIDE_MULT


def _is_bowl_side(g: NavGraph, node_id: str) -> bool:
    kind = g.node_kind(node_id)
    return is_bowl_zone_node(g, node_id) or kind == "bowl"


def _kind_multiplier(
    g: NavGraph,
    current: str,
    target: str,
    *,
    dest_section: str,
) -> float:
    """Return the kind multiplier for edge ``current → target``."""
    cur_kind = g.node_kind(current)
    tgt_kind = g.node_kind(target)
    dest = str(dest_section or "").strip().upper()
    cur_sec = str(g.node_section(current) or "").strip().upper()
    tgt_sec = str(g.node_section(target) or "").strip().upper()
    cur_bowl = _is_bowl_side(g, current)
    tgt_bowl = _is_bowl_side(g, target)

    # ── Outdoor walkway (outside ↔ outside, outside → entrance) ──
    if cur_kind in OUTSIDE_KINDS and tgt_kind in OUTSIDE_KINDS:
        return _OUTSIDE_MULT
    if cur_kind in OUTSIDE_KINDS and tgt_kind in CORRIDOR_KINDS:
        return _OUTSIDE_MULT
    if cur_kind in CORRIDOR_KINDS and tgt_kind in OUTSIDE_KINDS:
        return _SECTION_ENTRANCE_MULT

    # ── Pure ring / concourse leg (corridor ↔ corridor / section_entrance) ──
    if (
        cur_kind in CORRIDOR_KINDS
        and tgt_kind in CORRIDOR_KINDS
        and not cur_bowl
        and not tgt_bowl
    ):
        if cur_kind in ("section_entrance", "main_entrance") or tgt_kind in (
            "section_entrance",
            "main_entrance",
        ):
            return _SECTION_ENTRANCE_MULT
        return _CORRIDOR_MULT

    # ── Crossing ring ↔ bowl (stairs, bowl row ends, etc.) ──
    if (cur_kind in CORRIDOR_KINDS and tgt_bowl) or (cur_bowl and tgt_kind in CORRIDOR_KINDS):
        return _BOWL_ENTRY_MULT

    # ── Bowl / stair interior ──
    if tgt_bowl or cur_bowl or tgt_kind == "bowl" or cur_kind == "bowl":
        if tgt_kind == "stair" or cur_kind == "stair":
            if dest and (tgt_sec == dest or cur_sec == dest):
                return _BOWL_DEST_SECTION_MULT
            # Neighbor sections share forks right at section entrances (O stair @ P).
            if dest and (
                _are_adjacent_ring_sections(tgt_sec, dest)
                or _are_adjacent_ring_sections(cur_sec, dest)
            ):
                return _STAIR_INTERIOR_MULT
            if dest and tgt_sec and cur_sec and tgt_sec != cur_sec:
                if _are_adjacent_ring_sections(tgt_sec, cur_sec):
                    return _STAIR_INTERIOR_MULT
                return _BOWL_CROSS_SECTION_MULT
            if dest and (tgt_sec != dest or cur_sec != dest):
                return _BOWL_CROSS_SECTION_MULT
            return _STAIR_INTERIOR_MULT
        if dest and tgt_sec == dest:
            return _BOWL_DEST_SECTION_MULT
        if dest and tgt_sec and tgt_sec != dest:
            if _are_adjacent_ring_sections(tgt_sec, dest):
                return _BOWL_DEFAULT_MULT
            return _BOWL_CROSS_SECTION_MULT
        if dest and cur_sec and cur_sec != dest:
            if _are_adjacent_ring_sections(cur_sec, dest):
                return _BOWL_DEFAULT_MULT
            return _BOWL_CROSS_SECTION_MULT
        return _BOWL_DEFAULT_MULT

    if tgt_kind == "transfer" or cur_kind == "transfer":
        return _TRANSFER_MULT
    return 1.0


def describe_edge_cost(
    g: NavGraph,
    current: str,
    target: str,
    conn: Dict,
    *,
    dest_section: str,
    wheelchair: bool = False,
) -> Tuple[float, str]:
    """Return (weighted_m, human-readable breakdown) for debug logs."""
    pa = g.node_pos(current)
    pb = g.node_pos(target)
    dist = max(dist_xz(pa, pb), 1.0) if pa is not None and pb is not None else 1.0
    base = float(conn.get("cost") or 1.0)
    kind_mult = _kind_multiplier(g, current, target, dest_section=dest_section)
    weighted = max(_MIN_EDGE_COST, dist * base * kind_mult)
    ctype = str(conn.get("type") or "walk")
    label_extra = ""
    if ctype == "stair":
        weighted *= _STAIR_CONN_MULT
        label_extra = " [STAIR flight]"
    elif ctype == "wheelchair" and not wheelchair:
        weighted *= _WALK_AVOID_WHEELCHAIR_EDGE
        label_extra = " [WHEELCHAIR ramp - walking avoids if a normal route exists]"
    elif ctype == "wheelchair":
        label_extra = " [WHEELCHAIR ramp]"
    label = (
        f"xz={dist:.1f} m × json_cost={base:g} × kind_mult={kind_mult:g} "
        f"= {weighted:.1f} m weighted"
    )
    if kind_mult <= _OUTSIDE_MULT + 0.01:
        label += " [OUTSIDE - preferred]"
    elif kind_mult <= _SECTION_ENTRANCE_MULT + 0.01:
        label += " [RING - preferred]"
    elif kind_mult >= _BOWL_ENTRY_MULT * 0.5:
        label += " [RING<->BOWL - heavily penalized]"
    elif kind_mult >= _BOWL_DEFAULT_MULT:
        label += " [BOWL interior - expensive]"
    label += label_extra
    return weighted, label


def edge_traversal_cost(
    g: NavGraph,
    current: str,
    conn: Dict,
    *,
    dest_section: str,
    policy_mult: float = 1.0,
    wheelchair: bool = False,
) -> float:
    """XZ distance weighted by node kind — long corridor spans beat many bowl hops."""
    target = str(conn.get("id") or "")
    weighted, _label = describe_edge_cost(
        g, current, target, conn, dest_section=dest_section, wheelchair=wheelchair,
    )
    return max(_MIN_EDGE_COST, weighted * policy_mult)
