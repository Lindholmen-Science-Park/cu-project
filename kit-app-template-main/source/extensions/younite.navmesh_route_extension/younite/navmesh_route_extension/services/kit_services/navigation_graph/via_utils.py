"""Geometry helpers for navigation-graph via chains."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .arena_rings import player_zone

Point = Tuple[float, float, float]

VIA_POINT_REACHED_M = 3.0

# NavMesh stitch runs one query per anchor; cap graph vias to stay instant.
MAX_STITCH_VIA_POINTS = 16
# Outside → seat: ring + bowl suffix (stairs / row ends).
MAX_SEAT_STITCH_VIA_POINTS = 22
_MAX_SEAT_RING_NODES = 12
_MAX_SEAT_BOWL_NODES = 10

_STITCH_KEEP_KINDS = frozenset(
    {
        "outside",
        "main_entrance",
        "section_entrance",
        "stair",
        "transfer",
    }
)
# Keep altitude changes so compacting cannot skip a stair flight.
_STITCH_Y_KEEP_M = 0.80
# Trailing via is a U-turn when going there then back to dest wastes this much.
_OVERSHOOT_EXTRA_M = 4.0
# Dest on another tier (bowl / stairs) — never XZ-shortcut the suffix.
_OVERSHOOT_MAX_Y_DELTA_M = 2.0
_OVERSHOOT_KEEP_KINDS = frozenset({"stair", "transfer", "bowl"})


def dist_xz(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dz * dz)


def dist_3d(a: Point, b: Point) -> float:
    dx = float(a[0]) - float(b[0])
    dy = float(a[1]) - float(b[1])
    dz = float(a[2]) - float(b[2])
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def prune_passed_via_points(
    player_pos: Point,
    via_points: List[Point],
    end_pos: Optional[Point] = None,
    *,
    reached_threshold_m: float = VIA_POINT_REACHED_M,
) -> List[Point]:
    """Drop via-points the player has already walked past."""
    if not via_points:
        return []

    n = len(via_points)
    prune_to = 0
    successors = list(via_points[1:])
    if end_pos is not None:
        successors.append(end_pos)

    for i in range(len(successors)):
        wp_curr = via_points[i]
        wp_next = successors[i]
        rdx = wp_next[0] - wp_curr[0]
        rdz = wp_next[2] - wp_curr[2]
        pdx = player_pos[0] - wp_curr[0]
        pdz = player_pos[2] - wp_curr[2]
        dot = rdx * pdx + rdz * pdz
        if dot > 0:
            prune_to = i + 1
        else:
            break

    if prune_to < n:
        if dist_xz(player_pos, via_points[prune_to]) < reached_threshold_m:
            prune_to += 1

    return via_points[prune_to:]


def trim_overshoot_path_ids(
    path_ids: List[str],
    g,
    dest_pos: Point,
    *,
    extra_m: float = _OVERSHOOT_EXTRA_M,
) -> List[str]:
    """Drop trailing graph nodes that overshoot dest on the same floor.

    Attach picks the nearest node to dest (foyer → ``corridor_UA``). A* still
    walks through an earlier node (``main_entrance``). If dest sits *before*
    the last node, stitch from the last node U-turns back. Drop while
    ``dist(prev, last) + dist(last, dest) - dist(prev, dest)`` is a real
    detour.

    Do not trim when dest is seating / pitch, or the last hop changes Y
    (stairs / bowl). XZ-closer is not a shortcut to a higher tier.
    """
    if not path_ids or dest_pos is None or len(path_ids) < 2:
        return list(path_ids)

    dest_zone = player_zone(dest_pos)
    if dest_zone in ("seating", "bowl"):
        return list(path_ids)

    ids = list(path_ids)
    dropped: List[str] = []
    last_extra = 0.0
    while len(ids) >= 2:
        last = ids[-1]
        prev = ids[-2]
        last_kind = str(g.node_kind(last) or "")
        if last_kind in _OVERSHOOT_KEEP_KINDS:
            break
        pb = g.node_pos(last)
        pa = g.node_pos(prev)
        if pa is None or pb is None:
            break
        if abs(float(pb[1]) - float(pa[1])) >= _STITCH_Y_KEEP_M:
            break
        if abs(float(dest_pos[1]) - float(pa[1])) >= _OVERSHOOT_MAX_Y_DELTA_M:
            break
        extra = dist_xz(pa, pb) + dist_xz(pb, dest_pos) - dist_xz(pa, dest_pos)
        if extra < extra_m:
            break
        last_extra = extra
        dropped.append(last)
        ids.pop()

    if dropped:
        keep = ids[-1] if ids else "-"
        print(
            f"[nav_graph] drop overshoot {dropped} "
            f"(U-turn extra={last_extra:.1f} m) — stitch from '{keep}'"
        )
    return ids


def compact_path_ids_for_stitch(
    path_ids: List[str],
    g,
    *,
    max_nodes: int = MAX_STITCH_VIA_POINTS,
) -> List[str]:
    """Thin a graph node path for NavMesh stitch (keep entrances / kind changes)."""
    if not path_ids or len(path_ids) <= max_nodes:
        return list(path_ids)

    n = len(path_ids)
    priority: set[int] = {0, n - 1}
    for i, nid in enumerate(path_ids):
        kind = str(g.node_kind(nid) or "")
        if kind in _STITCH_KEEP_KINDS:
            priority.add(i)
        if i > 0 and kind != str(g.node_kind(path_ids[i - 1]) or ""):
            priority.add(i)
        if i > 0:
            pa = g.node_pos(path_ids[i - 1])
            pb = g.node_pos(nid)
            if (
                pa is not None
                and pb is not None
                and abs(float(pa[1]) - float(pb[1])) >= _STITCH_Y_KEEP_M
            ):
                priority.add(i - 1)
                priority.add(i)

    pri_ordered = sorted(priority)
    if len(pri_ordered) >= max_nodes:
        out: List[str] = [path_ids[pri_ordered[0]]]
        interior = pri_ordered[1:-1]
        slots = max_nodes - 2
        if slots > 0 and interior:
            step = len(interior) / slots
            for j in range(slots):
                out.append(path_ids[interior[min(int(j * step), len(interior) - 1)]])
        out.append(path_ids[pri_ordered[-1]])
        return out

    extra = [i for i in range(n) if i not in priority]
    slots = max_nodes - len(pri_ordered)
    picked = set(priority)
    if slots > 0 and extra:
        step = len(extra) / slots
        for j in range(slots):
            picked.add(extra[min(int(j * step), len(extra) - 1)])
    return [path_ids[i] for i in sorted(picked)]


def path_ids_for_stitch(
    path_ids: List[str],
    g,
    *,
    corridor_section: str = "",
    ring_only_stitch: bool = False,
    strip_bowl_nodes: bool = False,
    max_nodes: int = MAX_STITCH_VIA_POINTS,
) -> List[str]:
    """Node ids used for NavMesh stitch (may be shorter than the full graph path).

    When ``ring_only_stitch`` is set (plaza ``outside`` → seat), trim at the section
    entrance on the ring. NavMesh stitches the bowl approach to ``dest_pos``.
    """
    if not path_ids:
        return []
    ids = list(path_ids)
    from .section_routing import find_section_corridor_entrance, is_bowl_zone_node

    if ring_only_stitch:
        sec = str(corridor_section or "").strip().upper()
        entrance_id = find_section_corridor_entrance(g, sec) if sec else None
        if entrance_id and entrance_id in ids:
            ids = ids[: ids.index(entrance_id) + 1]
        else:
            ids = [nid for nid in ids if not is_bowl_zone_node(g, nid)]
    elif strip_bowl_nodes:
        ids = [nid for nid in ids if not is_bowl_zone_node(g, nid)]
    return compact_path_ids_for_stitch(ids, g, max_nodes=max_nodes)


def path_ids_for_seat_stitch(
    path_ids: List[str],
    g,
    *,
    corridor_section: str = "",
) -> List[str]:
    """Ring + bowl graph nodes for outside → seat (NavMesh stitch per leg)."""
    if not path_ids:
        return []
    from .section_routing import find_section_corridor_entrance

    sec = str(corridor_section or "").strip().upper()
    entrance_id = find_section_corridor_entrance(g, sec) if sec else None
    if not entrance_id or entrance_id not in path_ids:
        return path_ids_for_stitch(
            path_ids,
            g,
            corridor_section=sec,
            ring_only_stitch=True,
            max_nodes=_MAX_SEAT_RING_NODES,
        )

    idx = path_ids.index(entrance_id)
    ring_ids = path_ids[: idx + 1]
    bowl_ids = path_ids[idx:]
    ring_c = compact_path_ids_for_stitch(
        ring_ids, g, max_nodes=_MAX_SEAT_RING_NODES,
    )
    bowl_c = compact_path_ids_for_stitch(
        bowl_ids, g, max_nodes=_MAX_SEAT_BOWL_NODES,
    )
    if ring_c and bowl_c and ring_c[-1] == bowl_c[0]:
        merged = ring_c + bowl_c[1:]
    else:
        merged = list(ring_c) + list(bowl_c)
    return compact_path_ids_for_stitch(
        merged, g, max_nodes=MAX_SEAT_STITCH_VIA_POINTS,
    )


def compact_stitch_vias(
    vias: List[Point],
    *,
    max_points: int = MAX_STITCH_VIA_POINTS,
) -> List[Point]:
    """Cap via count for NavMesh stitch when only positions are available."""
    if len(vias) <= max_points:
        return list(vias)
    if max_points < 2:
        return list(vias[:max_points])
    out: List[Point] = [vias[0]]
    interior = vias[1:-1]
    slots = max_points - 2
    step = len(interior) / slots if slots > 0 else 1.0
    for j in range(slots):
        out.append(interior[min(int(j * step), len(interior) - 1)])
    out.append(vias[-1])
    return out
