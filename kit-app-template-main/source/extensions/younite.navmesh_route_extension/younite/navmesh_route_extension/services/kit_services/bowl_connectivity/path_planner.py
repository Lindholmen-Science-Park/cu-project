"""A* path planning on the bowl stair / row graph."""

from __future__ import annotations

import heapq
import math
import re
from typing import Dict, List, Optional, Set, Tuple, Any

from .graph_loader import BowlGraph, Point, load_bowl_graph
from .spatial_index import nearest_goal_node, nearest_nav_node

_SEAT_ID_RE = re.compile(
    r"^([A-Z]+)-(\d+)-(\d+)$",
    re.IGNORECASE,
)

_EDGE_COST = {
    "stair_riser": 1.0,
    "branch": 1.1,
    "row": 1.2,
}

_ROW_Y_TOLERANCE_CM = 200.0
_BOWL_TAIL_MAX_CM = 80.0


def parse_seat_id(seat_id: str) -> Optional[Tuple[str, int, int]]:
    m = _SEAT_ID_RE.match(str(seat_id or "").strip().upper())
    if not m:
        return None
    return m.group(1), int(m.group(2)), int(m.group(3))


def _heuristic(g: BowlGraph, a: str, b: str) -> float:
    pa = g.node_pos(a)
    pb = g.node_pos(b)
    if pa is None or pb is None:
        return 0.0
    return math.sqrt(
        (pa[0] - pb[0]) ** 2
        + (pa[1] - pb[1]) ** 2
        + (pa[2] - pb[2]) ** 2
    )


def _column_key(section: str, aisle_id: str) -> str:
    return f"{str(section).strip().upper()}:{aisle_id}"


def _stairs_on_column_between(
    g: BowlGraph,
    section: str,
    aisle_id: str,
    from_row: int,
    to_row: int,
) -> List[str]:
    """All stair nodes on an aisle column between two rows (inclusive)."""
    entries = list(g.stairs_by_aisle.get(_column_key(section, aisle_id), []))
    if not entries:
        return []
    lo, hi = (from_row, to_row) if from_row <= to_row else (to_row, from_row)
    on_column = [(r, nid) for r, nid in entries if lo <= r <= hi]
    on_column.sort(key=lambda x: x[0], reverse=(from_row > to_row))
    return [nid for _r, nid in on_column]


def astar(
    g: BowlGraph,
    start_id: str,
    goal_id: str,
    *,
    allowed_edge_types: Optional[Set[str]] = None,
) -> Optional[List[str]]:
    if start_id == goal_id:
        return [start_id]
    if start_id not in g.nodes or goal_id not in g.nodes:
        return None

    open_heap: List[Tuple[float, str]] = []
    heapq.heappush(open_heap, (0.0, start_id))
    came_from: Dict[str, str] = {}
    g_score: Dict[str, float] = {start_id: 0.0}

    while open_heap:
        _, current = heapq.heappop(open_heap)
        if current == goal_id:
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            path.reverse()
            return path

        cur_pos = g.node_pos(current)
        if cur_pos is None:
            continue

        for nb, et in g.adj.get(current, []):
            if allowed_edge_types is not None and et not in allowed_edge_types:
                continue
            nb_pos = g.node_pos(nb)
            if nb_pos is None:
                continue
            step = math.sqrt(
                (nb_pos[0] - cur_pos[0]) ** 2
                + (nb_pos[1] - cur_pos[1]) ** 2
                + (nb_pos[2] - cur_pos[2]) ** 2
            ) * _EDGE_COST.get(et, 1.0)
            tentative = g_score[current] + step
            if tentative >= g_score.get(nb, float("inf")):
                continue
            came_from[nb] = current
            g_score[nb] = tentative
            f = tentative + _heuristic(g, nb, goal_id)
            heapq.heappush(open_heap, (f, nb))
    return None


def _dist_xz(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dz * dz)


def _dist_3d(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _aisles_reaching_row(
    g: BowlGraph,
    section: str,
    target_row: int,
) -> List[str]:
    """Aisle columns that have a stair tread at or above ``target_row``."""
    sec = str(section).strip().upper()
    out: List[str] = []
    for key, entries in g.stairs_by_aisle.items():
        if not key.startswith(f"{sec}:") or not entries:
            continue
        max_row = max(int(r) for r, _ in entries)
        if max_row >= int(target_row) - 1:
            out.append(key.split(":", 1)[1])
    return out


def _column_stair_on_aisle(
    g: BowlGraph,
    section: str,
    aisle_id: str,
    target_row: int,
) -> Optional[str]:
    """Top tread on ``aisle_id`` at or below ``target_row`` (prefer exact row)."""
    sec = str(section).strip().upper()
    for nid in g.stairs_on_row(sec, int(target_row)):
        if str((g.nodes.get(nid) or {}).get("aisle_id") or "") == aisle_id:
            return nid
    entries = list(g.stairs_by_aisle.get(_column_key(sec, aisle_id), []))
    best_nid: Optional[str] = None
    best_row = -1
    for r, nid in entries:
        ri = int(r)
        if ri <= int(target_row) and ri >= best_row:
            best_row = ri
            best_nid = nid
    return best_nid


def _target_row_height(
    g: BowlGraph,
    section: str,
    target_row: int,
) -> Optional[float]:
    for nid in g.stairs_on_row(section, target_row):
        pos = g.node_pos(nid)
        if pos is not None:
            return float(pos[1])
    return None


def _effective_climb_row(
    g: BowlGraph,
    section: str,
    player_pos: Point,
    player_row: int,
    target_row: int,
) -> int:
    """Row to continue vertical ascent from (for via emission)."""
    target_y = _target_row_height(g, section, target_row)
    if target_y is not None and float(player_pos[1]) < target_y - 200.0:
        return 0
    return int(player_row)


def _climb_row_for_column_pick(player_row: int, target_row: int) -> int:
    """Row baseline when comparing aisle columns (always from concourse if below target)."""
    if int(player_row) < int(target_row):
        return 0
    return int(player_row)


def _is_above_bowl_tier(
    g: BowlGraph,
    section: str,
    target_row: int,
    player_pos: Point,
    *,
    margin_cm: float = 200.0,
) -> bool:
    """True when the player is on an upper walkway above the target row tier."""
    target_y = _target_row_height(g, section, target_row)
    if target_y is None:
        return False
    return float(player_pos[1]) > float(target_y) + margin_cm


def _same_row_y_ok(
    g: BowlGraph,
    section: str,
    player_pos: Point,
    target_row: int,
    *,
    margin_cm: float = _ROW_Y_TOLERANCE_CM,
) -> bool:
    """XZ-only graph snap can attach to a row below — require Y alignment."""
    target_y = _target_row_height(g, section, target_row)
    if target_y is None:
        return True
    return abs(float(player_pos[1]) - float(target_y)) <= margin_cm


def _nearest_stair_at_player_height(
    g: BowlGraph,
    player_pos: Point,
    section: str,
    *,
    max_dist_cm: float = 8000.0,
    y_tolerance_cm: float = _ROW_Y_TOLERANCE_CM,
) -> Optional[Tuple[str, float, Dict[str, Any]]]:
    """Stair tread on the player's tier (Y), not XZ-nearest below."""
    sec = str(section).strip().upper()
    best_nid: Optional[str] = None
    best_d = float("inf")
    best_node: Dict[str, Any] = {}
    for nid, pt, node in g.nav_spatial:
        if str(node.get("type") or "") != "stair":
            continue
        if str(node.get("section") or "").upper() != sec:
            continue
        if abs(float(pt[1]) - float(player_pos[1])) > y_tolerance_cm:
            continue
        d = _dist_xz(player_pos, pt)
        if d > max_dist_cm or d >= best_d:
            continue
        best_d = d
        best_nid = nid
        best_node = node
    if best_nid is None:
        return None
    return best_nid, best_d, best_node


def _resolve_player_hit(
    g: BowlGraph,
    player_pos: Point,
    section: str,
    *,
    prefer_section: Optional[str] = None,
) -> Optional[Tuple[str, float, Dict[str, Any]]]:
    """Nearest bowl node — prefer same Y tier over XZ-only snap."""
    height_hit = _nearest_stair_at_player_height(g, player_pos, section)
    if height_hit is not None:
        return height_hit
    return nearest_nav_node(
        player_pos,
        g,
        section=section,
        types={"stair", "row_end", "seat"},
        max_dist_cm=8000.0,
        prefer_section=prefer_section or section,
    )


def _infer_player_row(
    g: BowlGraph,
    section: str,
    player_pos: Point,
    target_row: int,
    player_hit: Optional[Tuple[str, float, Dict[str, Any]]],
) -> int:
    player_row = int(target_row)
    if not player_hit or player_hit[2].get("row") is None:
        return player_row
    hit_pos = g.node_pos(player_hit[0])
    if hit_pos is not None and abs(float(hit_pos[1]) - float(player_pos[1])) <= _ROW_Y_TOLERANCE_CM:
        return int(player_hit[2].get("row"))
    if _is_above_bowl_tier(g, section, target_row, player_pos):
        alt = _nearest_stair_at_player_height(g, player_pos, section)
        if alt and alt[2].get("row") is not None:
            return int(alt[2].get("row"))
    if _is_below_bowl_tier(g, section, target_row, player_pos):
        return 0
    return int(player_hit[2].get("row") or target_row)


def _is_below_bowl_tier(
    g: BowlGraph,
    section: str,
    target_row: int,
    player_pos: Point,
    *,
    margin_cm: float = 200.0,
) -> bool:
    """True when the player is still on the concourse / below the target row tier."""
    target_y = _target_row_height(g, section, target_row)
    if target_y is None:
        return False
    return float(player_pos[1]) < float(target_y) - margin_cm


def _approach_stair_on_column(
    g: BowlGraph,
    section: str,
    aisle_id: str,
    player_pos: Point,
    vertical_row: int,
    *,
    below_tier: bool,
) -> Tuple[Optional[str], float]:
    """Entry tread on a column — prefer at/below player height when on concourse."""
    entries = list(g.stairs_by_aisle.get(_column_key(section, aisle_id), []))
    best_nid: Optional[str] = None
    best_d = float("inf")
    lowest: Optional[Tuple[int, str]] = None

    for r, nid in entries:
        ri = int(r)
        if ri > int(vertical_row):
            continue
        pos = g.node_pos(nid)
        if pos is None:
            continue
        if lowest is None or ri < lowest[0]:
            lowest = (ri, nid)
        if below_tier and float(pos[1]) > float(player_pos[1]) + 120.0:
            # Do not "approach" a tread that sits above the player — that
            # implies climbing to an upper sphere then walking back down.
            continue
        d = _dist_xz(player_pos, pos)
        if d < best_d:
            best_d = d
            best_nid = nid

    if best_nid is not None:
        return best_nid, best_d
    if lowest is not None:
        pos = g.node_pos(lowest[1])
        if pos is not None:
            return lowest[1], _dist_xz(player_pos, pos)
    return None, float("inf")


def _row_walk_cost_cm(
    g: BowlGraph,
    row_entry_id: Optional[str],
    seat_nid: Optional[str],
    dest_pos: Point,
) -> float:
    """Graph-accurate row-walk distance from row entry to the seat."""
    if not row_entry_id:
        return 0.0
    if row_entry_id and seat_nid:
        path = astar(g, row_entry_id, seat_nid, allowed_edge_types={"row"})
        if path is None:
            path = astar(
                g, row_entry_id, seat_nid,
                allowed_edge_types={"row", "branch"},
            )
            if path:
                for nid in path:
                    if str((g.nodes.get(nid) or {}).get("type") or "") == "stair":
                        # Must change aisle mid-row — prefer a column that
                        # lands on this row next to the seat instead.
                        return 5000.0
        if path:
            total = 0.0
            prev = g.node_pos(path[0])
            for nid in path[1:]:
                pos = g.node_pos(nid)
                if prev is None or pos is None:
                    continue
                total += _dist_3d(prev, pos)
                prev = pos
            return total
    re_pos = g.node_pos(row_entry_id)
    if re_pos is not None:
        return _dist_xz(re_pos, dest_pos)
    return 0.0


def _estimate_column_route_cost(
    g: BowlGraph,
    section: str,
    aisle_id: str,
    player_pos: Point,
    climb_row: int,
    target_row: int,
    dest_pos: Point,
    *,
    seat_nid: Optional[str] = None,
) -> Tuple[float, Optional[str]]:
    """Estimate entrance → column → row → seat cost (XZ + vertical, cm)."""
    column_stair = _column_stair_on_aisle(g, section, aisle_id, target_row)
    if not column_stair:
        return float("inf"), None

    column_pos = g.node_pos(column_stair)
    if column_pos is None:
        return float("inf"), None

    vertical_row = int((g.nodes.get(column_stair) or {}).get("row") or target_row)
    below_tier = _is_below_bowl_tier(g, section, target_row, player_pos)

    approach_stair, approach_d = _approach_stair_on_column(
        g, section, aisle_id, player_pos, vertical_row, below_tier=below_tier,
    )
    if approach_stair is None:
        return float("inf"), None

    cost = approach_d
    cursor = player_pos

    # Vertical: walk the column treads between climb row and the top tread on this aisle.
    if climb_row < vertical_row:
        stair_ids = _stairs_on_column_between(
            g, section, aisle_id, max(climb_row, 1), vertical_row,
        )
        if not stair_ids:
            stair_ids = _stairs_on_column_between(
                g, section, aisle_id, int((g.nodes.get(approach_stair) or {}).get("row") or 1),
                vertical_row,
            )
        for nid in stair_ids:
            pos = g.node_pos(nid)
            if pos is None:
                continue
            cost += _dist_3d(cursor, pos)
            cursor = pos
    elif _dist_xz(cursor, column_pos) > 80.0:
        cost += _dist_3d(cursor, column_pos)
        cursor = column_pos

    # Row entry + walk along the target row to the seat.
    if vertical_row >= target_row:
        row_entry_id = _row_entry_from_stair(
            g, column_stair, dest_pos=dest_pos,
        )
    else:
        row_entry_id = _row_entry_on_row_near_dest(
            g, section, target_row, dest_pos,
        )

    if row_entry_id:
        re_pos = g.node_pos(row_entry_id)
        if re_pos is not None:
            if _dist_xz(cursor, re_pos) > 80.0:
                cost += _dist_3d(cursor, re_pos)
            cost += _row_walk_cost_cm(g, row_entry_id, seat_nid, dest_pos)
    else:
        cost += _dist_xz(column_pos, dest_pos)

    # Column stops below the target row — NavMesh must hop rows (unreliable).
    if vertical_row < int(target_row):
        cost += 2500.0

    return cost, column_stair


def pick_best_column_stair(
    g: BowlGraph,
    section: str,
    target_row: int,
    dest_pos: Point,
    *,
    player_pos: Point,
    player_row: int,
    player_hit: Optional[Tuple[str, float, Dict[str, Any]]] = None,
    seat_nid: Optional[str] = None,
) -> Optional[str]:
    """Pick the stair column that minimises approach + climb + row-walk to the seat."""
    climb_row = _climb_row_for_column_pick(player_row, target_row)
    aisles = _aisles_reaching_row(g, section, target_row)
    if not aisles:
        return pick_column_stair_for_player(
            g, section, target_row, dest_pos,
            player_pos=player_pos, player_hit=player_hit,
        )

    best_cost = float("inf")
    best_stair: Optional[str] = None
    player_aisle = _nearest_stair_aisle(g, player_pos, section)
    below_tier = False
    if seat_nid:
        node = g.nodes.get(seat_nid) or {}
        sec = str(node.get("section") or section).strip().upper()
        row = node.get("row")
        if row is not None:
            below_tier = _is_below_bowl_tier(g, sec, int(row), player_pos)
    for aisle_id in aisles:
        cost, stair = _estimate_column_route_cost(
            g, section, aisle_id, player_pos, climb_row, target_row, dest_pos,
            seat_nid=seat_nid,
        )
        if stair is None:
            continue
        if player_aisle and aisle_id == player_aisle and not below_tier:
            cost -= 350.0
        if cost >= best_cost:
            continue
        best_cost = cost
        best_stair = stair

    if best_stair:
        aisle_id = str((g.nodes.get(best_stair) or {}).get("aisle_id") or "")
        print(
            f"[bowl_route] column pick {best_stair} aisle={aisle_id} "
            f"est_cost={best_cost:.0f}cm climb_row={climb_row}"
        )
        return best_stair

    return pick_column_stair_for_player(
        g, section, target_row, dest_pos,
        player_pos=player_pos, player_hit=player_hit,
    )


def pick_column_stair(
    g: BowlGraph,
    section: str,
    row: int,
    dest_pos: Point,
) -> Optional[str]:
    """Pick the stair column on ``row`` whose aisle angle best matches ``dest_pos``."""
    stairs = g.stairs_on_row(section, row)
    if not stairs:
        return None
    if len(stairs) == 1:
        return stairs[0]

    dest_angle = g.angle_to_dest(dest_pos)
    best_id: Optional[str] = None
    best_delta = float("inf")
    for nid in stairs:
        node = g.nodes.get(nid) or {}
        aisle_deg = node.get("aisle_angle_deg")
        if aisle_deg is None:
            pos = g.node_pos(nid)
            if pos is None:
                continue
            aisle_rad = g.angle_to_dest(pos)
        else:
            aisle_rad = math.radians(float(aisle_deg))
        delta = abs(math.atan2(
            math.sin(dest_angle - aisle_rad),
            math.cos(dest_angle - aisle_rad),
        ))
        if delta < best_delta:
            best_delta = delta
            best_id = nid
    return best_id


def _nearest_stair_aisle(
    g: BowlGraph,
    player_pos: Point,
    section: str,
    *,
    max_dist_cm: float = 8000.0,
) -> Optional[str]:
    """Aisle id of the stair column nearest the player in XZ."""
    sec = str(section).strip().upper()
    best_aisle: Optional[str] = None
    best_d = float("inf")
    for _nid, pt, node in g.nav_spatial:
        if str(node.get("type") or "") != "stair":
            continue
        if str(node.get("section") or "").upper() != sec:
            continue
        aisle_id = str(node.get("aisle_id") or "")
        if not aisle_id:
            continue
        dx = player_pos[0] - pt[0]
        dz = player_pos[2] - pt[2]
        d = math.sqrt(dx * dx + dz * dz)
        if d > max_dist_cm or d >= best_d:
            continue
        best_d = d
        best_aisle = aisle_id
    return best_aisle


def pick_column_stair_for_player(
    g: BowlGraph,
    section: str,
    target_row: int,
    dest_pos: Point,
    *,
    player_pos: Optional[Point] = None,
    player_hit: Optional[Tuple[str, float, Dict[str, Any]]] = None,
) -> Optional[str]:
    """Prefer the stair column the player is already ascending."""
    sec = str(section).strip().upper()
    stairs_target = g.stairs_on_row(sec, target_row)

    player_aisle: Optional[str] = None
    if player_hit:
        player_aisle = str(player_hit[2].get("aisle_id") or "") or None
    if not player_aisle and player_pos is not None:
        player_aisle = _nearest_stair_aisle(g, player_pos, sec)

    if player_aisle:
        for nid in stairs_target:
            if str((g.nodes.get(nid) or {}).get("aisle_id") or "") == player_aisle:
                return nid
        col_key = f"{sec}:{player_aisle}"
        entries = list(g.stairs_by_aisle.get(col_key, []))
        best_nid: Optional[str] = None
        best_row = -1
        for r, nid in entries:
            if int(r) <= int(target_row) and int(r) >= best_row:
                best_row = int(r)
                best_nid = nid
        if best_nid:
            return best_nid

    return pick_column_stair(g, sec, target_row, dest_pos)


def _nearest_row_end_on_row(
    g: BowlGraph,
    section: str,
    row: int,
    dest_pos: Point,
) -> Optional[str]:
    best_nid: Optional[str] = None
    best_d = float("inf")
    for nid, pt, node in g.nav_spatial:
        if str(node.get("type") or "") != "row_end":
            continue
        if str(node.get("section") or "").upper() != section.upper():
            continue
        if node.get("row") is None or int(node.get("row")) != int(row):
            continue
        d = math.hypot(dest_pos[0] - pt[0], dest_pos[2] - pt[2])
        if d < best_d:
            best_d = d
            best_nid = nid
    return best_nid


def _row_entry_from_stair(
    g: BowlGraph,
    stair_id: str,
    *,
    dest_pos: Optional[Point] = None,
) -> Optional[str]:
    """Row-end at the aisle branch from a target-row stair tread."""
    stair = g.nodes.get(stair_id) or {}
    stair_row = stair.get("row")
    candidates: List[str] = []
    for nb, et in g.adj.get(stair_id, []):
        if et != "branch":
            continue
        node = g.nodes.get(nb) or {}
        if str(node.get("type") or "") != "row_end":
            continue
        if stair_row is not None and node.get("row") is not None:
            if int(node.get("row")) != int(stair_row):
                continue
        candidates.append(nb)
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    if dest_pos is not None:
        best_nid: Optional[str] = None
        best_d = float("inf")
        for nid in candidates:
            pos = g.node_pos(nid)
            if pos is None:
                continue
            d = math.hypot(dest_pos[0] - pos[0], dest_pos[2] - pos[2])
            if d < best_d:
                best_d = d
                best_nid = nid
        if best_nid:
            return best_nid
    stair_pos = g.node_pos(stair_id)
    if stair_pos is None:
        return candidates[0]
    best_nid = candidates[0]
    best_d = float("inf")
    for nid in candidates:
        pos = g.node_pos(nid)
        if pos is None:
            continue
        d = math.hypot(stair_pos[0] - pos[0], stair_pos[2] - pos[2])
        if d < best_d:
            best_d = d
            best_nid = nid
    return best_nid


def _row_entry_on_row_near_dest(
    g: BowlGraph,
    section: str,
    row: int,
    dest_pos: Point,
) -> Optional[str]:
    """Row-end on ``row`` closest to the destination (aisle entry for row walk)."""
    sec = str(section).strip().upper()
    best_nid: Optional[str] = None
    best_d = float("inf")
    for nid, pt, node in g.nav_spatial:
        if str(node.get("type") or "") != "row_end":
            continue
        if str(node.get("section") or "").upper() != sec:
            continue
        if node.get("row") is None or int(node.get("row")) != int(row):
            continue
        d = math.hypot(dest_pos[0] - pt[0], dest_pos[2] - pt[2])
        if d < best_d:
            best_d = d
            best_nid = nid
    return best_nid


def _path_to_vias(
    g: BowlGraph,
    path: List[str],
    *,
    include_row_seats: bool = False,
) -> List[Point]:
    """Emit stair / row_end / seat nodes along a graph path."""
    if not path:
        return []
    out: List[Point] = []
    last_seat_idx = -1
    for i, nid in enumerate(path):
        ntype = str((g.nodes.get(nid) or {}).get("type") or "")
        if ntype == "seat":
            last_seat_idx = i

    for i, nid in enumerate(path):
        node = g.nodes.get(nid) or {}
        ntype = str(node.get("type") or "")
        if ntype == "seat":
            if not include_row_seats and i != last_seat_idx:
                continue
        if ntype not in ("stair", "row_end", "seat", "vomitory_join", "macro_stair"):
            continue
        pos = g.node_pos(nid)
        if pos is not None:
            out.append(pos)
    return out


def _append_unique_vias(
    out: List[Point],
    new_pts: List[Point],
    *,
    min_sep_cm: float = 15.0,
) -> None:
    """Append via-points; only skip true duplicates (3D), not nearby tiers."""
    min_sep_sq = min_sep_cm * min_sep_cm
    for pt in new_pts:
        t = (float(pt[0]), float(pt[1]), float(pt[2]))
        if out:
            last = out[-1]
            dx = t[0] - last[0]
            dy = t[1] - last[1]
            dz = t[2] - last[2]
            if dx * dx + dy * dy + dz * dz < min_sep_sq:
                continue
        out.append(t)


def plan_bowl_vias(
    player_pos: Point,
    dest_pos: Point,
    *,
    target_seat_id: Optional[str] = None,
    corridor_section: Optional[str] = None,
    allow_stair_riser: bool = True,
) -> List[Point]:
    """Plan in-bowl via-points: stair column first, then row walk to seat."""
    g = load_bowl_graph()
    if g is None:
        print("[bowl_route] plan_bowl_vias: graph unavailable")
        return []

    parsed = parse_seat_id(target_seat_id) if target_seat_id else None
    section = (
        parsed[0]
        if parsed
        else str(corridor_section or "").strip().upper()
    )
    target_row = parsed[1] if parsed else None

    if not section:
        hit = nearest_nav_node(
            dest_pos,
            g,
            types={"stair", "row_end", "seat"},
            max_dist_cm=8000.0,
        )
        if hit:
            section = str(hit[2].get("section") or "").upper()
            if target_row is None and hit[2].get("row") is not None:
                target_row = int(hit[2].get("row"))

    if not section or target_row is None:
        print(
            f"[bowl_route] plan_bowl_vias: missing section/row "
            f"(section={section!r}, row={target_row})"
        )
        return []

    seat_nid = f"seat:{str(target_seat_id).strip().upper()}" if target_seat_id else None
    if seat_nid and seat_nid not in g.nodes:
        seat_nid = None

    player_hit = _resolve_player_hit(
        g, player_pos, section, prefer_section=section,
    )
    player_row = _infer_player_row(
        g, section, player_pos, int(target_row), player_hit,
    )

    climb_row = _effective_climb_row(
        g, section, player_pos, player_row, target_row,
    )
    if _is_below_bowl_tier(g, section, target_row, player_pos):
        # XZ-only nearest-node snap can attach to a high tread while the
        # player is still on the concourse — always climb from the bottom.
        player_row = 0
        climb_row = 0

    # Player on an upper walkway — follow the full bowl graph (stairs down,
    # vomitory bridge, row walk) instead of XZ-shortcutting to the seat row.
    if (
        player_row > int(target_row)
        and not _same_row_y_ok(g, section, player_pos, int(target_row))
        and player_hit
        and seat_nid
    ):
        graph_path = astar(g, player_hit[0], seat_nid)
        if graph_path:
            vias: List[Point] = []
            _append_unique_vias(
                vias,
                _path_to_vias(g, graph_path, include_row_seats=True),
            )
            if vias:
                print(
                    f"[bowl_route] planned {len(vias)} bowl vias (graph descent) "
                    f"section={section} player_row={player_row} "
                    f"target_row={target_row}"
                )
                return vias

    column_stair = pick_best_column_stair(
        g,
        section,
        target_row,
        dest_pos,
        player_pos=player_pos,
        player_row=player_row,
        player_hit=player_hit,
        seat_nid=seat_nid,
    )
    if not column_stair:
        print(f"[bowl_route] plan_bowl_vias: no stair column on {section}-{target_row}")
        return []

    column_node = g.nodes.get(column_stair) or {}
    aisle_id = str(column_node.get("aisle_id") or "")
    if not aisle_id:
        print(f"[bowl_route] plan_bowl_vias: stair {column_stair} has no aisle_id")
        return []

    vertical_row = int(column_node.get("row") or target_row)

    vias: List[Point] = []

    # Same row — walk along the seat row (no stair column).
    if (
        player_row == target_row
        and _same_row_y_ok(g, section, player_pos, int(target_row))
    ):
        row_start_nid: Optional[str] = None
        if (
            player_hit
            and player_hit[2].get("row") is not None
            and int(player_hit[2].get("row")) == int(target_row)
        ):
            row_start_nid = player_hit[0]
        row_goal = seat_nid or nearest_goal_node(
            dest_pos,
            g,
            section=section,
            row=target_row,
            target_seat_id=target_seat_id,
        )
        if row_goal and row_start_nid and row_start_nid != row_goal:
            row_path = astar(
                g,
                row_start_nid,
                row_goal,
                allowed_edge_types={"row", "branch"},
            )
            if row_path:
                _append_unique_vias(
                    vias,
                    _path_to_vias(g, row_path, include_row_seats=True),
                )
            elif (
                parsed
                and row_start_nid.startswith("seat:")
                and row_goal.startswith("seat:")
            ):
                _start_seat = int(row_start_nid.rsplit("-", 1)[-1])
                _goal_seat = int(row_goal.rsplit("-", 1)[-1])
                lo, hi = (
                    (_start_seat, _goal_seat)
                    if _start_seat <= _goal_seat
                    else (_goal_seat, _start_seat)
                )
                for seat_num in range(lo, hi + 1):
                    sid = f"seat:{section}-{target_row}-{seat_num}"
                    pos = g.node_pos(sid)
                    if pos is not None:
                        _append_unique_vias(vias, [pos])
            elif seat_nid:
                seat_pos = g.node_pos(seat_nid)
                if seat_pos is not None:
                    _append_unique_vias(vias, [seat_pos])
        if vias:
            print(
                f"[bowl_route] planned {len(vias)} bowl vias (same row) "
                f"section={section} row={target_row}"
            )
            return vias

    # Phase 1 — stair column on the chosen aisle up to the top tread on that aisle.
    vertical_goal_row = vertical_row
    vertical_start_row = climb_row
    if vertical_start_row <= 0:
        entries = list(g.stairs_by_aisle.get(_column_key(section, aisle_id), []))
        if entries:
            vertical_start_row = min(int(r) for r, _ in entries)

    if vertical_start_row < vertical_goal_row and allow_stair_riser:
        stair_ids = _stairs_on_column_between(
            g, section, aisle_id, vertical_start_row, vertical_goal_row,
        )
        if not stair_ids:
            # Fall back to graph walk along risers when column list is sparse.
            start_id = player_hit[0] if player_hit else column_stair
            riser_path = astar(
                g,
                start_id,
                column_stair,
                allowed_edge_types={"stair_riser", "branch"},
            )
            if riser_path:
                _append_unique_vias(vias, _path_to_vias(g, riser_path))
        else:
            for nid in stair_ids:
                pos = g.node_pos(nid)
                if pos is not None:
                    _append_unique_vias(vias, [pos])
    elif vertical_start_row > vertical_goal_row and allow_stair_riser:
        stair_ids = _stairs_on_column_between(
            g, section, aisle_id, vertical_goal_row, vertical_start_row,
        )
        for nid in stair_ids:
            pos = g.node_pos(nid)
            if pos is not None:
                _append_unique_vias(vias, [pos])

    # Ensure we at least touch the top tread on the player's column.
    target_stair_pos = g.node_pos(column_stair)
    if target_stair_pos is not None:
        _append_unique_vias(vias, [target_stair_pos])

    # Phase 2 — enter the target row (branch from tread, or jump to row near seat).
    if vertical_row >= target_row:
        row_entry_id = _row_entry_from_stair(
            g, column_stair, dest_pos=dest_pos,
        )
        if row_entry_id and row_entry_id != column_stair:
            branch_path = astar(
                g,
                column_stair,
                row_entry_id,
                allowed_edge_types={"branch"},
            )
            if branch_path:
                _append_unique_vias(vias, _path_to_vias(g, branch_path))
            else:
                re_pos = g.node_pos(row_entry_id)
                if re_pos is not None:
                    _append_unique_vias(vias, [re_pos])
    else:
        row_entry_id = _row_entry_on_row_near_dest(
            g, section, target_row, dest_pos,
        )
        if row_entry_id:
            re_pos = g.node_pos(row_entry_id)
            if re_pos is not None:
                _append_unique_vias(vias, [re_pos])

    # Phase 3 — walk along the seat row to the target seat (row edges only).
    row_start = row_entry_id or column_stair
    row_goal = seat_nid or nearest_goal_node(
        dest_pos,
        g,
        section=section,
        row=target_row,
        target_seat_id=target_seat_id,
    )
    if row_goal and row_start != row_goal:
        row_path = astar(
            g,
            row_start,
            row_goal,
            allowed_edge_types={"row"},
        )
        if row_path is None:
            row_path = astar(
                g,
                row_start,
                row_goal,
                allowed_edge_types={"row", "branch"},
            )
        if row_path:
            _append_unique_vias(
                vias,
                _path_to_vias(g, row_path, include_row_seats=True),
            )
        elif seat_nid:
            seat_pos = g.node_pos(seat_nid)
            if seat_pos is not None:
                _append_unique_vias(vias, [seat_pos])

    if not vias:
        print("[bowl_route] plan_bowl_vias: produced no vias")
        return []

    print(
        f"[bowl_route] planned {len(vias)} bowl vias "
        f"section={section} player_row={player_row} climb_row={climb_row} "
        f"target_row={target_row} "
        f"vertical_row={vertical_row} column={column_stair} aisle={aisle_id}"
    )
    return vias


def _path_cost_3d(g: BowlGraph, path: List[str]) -> float:
    total = 0.0
    prev = g.node_pos(path[0]) if path else None
    for nid in path[1:]:
        pos = g.node_pos(nid)
        if prev is None or pos is None:
            continue
        total += _dist_3d(prev, pos)
        prev = pos
    return total


TELE_ROW_MAX = 5


def _resolved_seat_row(g: BowlGraph, seat_nid: str, target_row: int) -> int:
    node = g.nodes.get(seat_nid) or {}
    row = node.get("row")
    if row is not None:
        return int(row)
    return int(target_row)


def _is_upper_entry_stair(node: Dict[str, Any]) -> bool:
    """Upper-aisle tread (row 6+, not vomitory tele)."""
    if str(node.get("type") or "") != "stair":
        return False
    if node.get("vomitory"):
        return False
    if str(node.get("band") or "") == "upper":
        return True
    row = node.get("row")
    return row is not None and int(row) >= 6


def _path_uses_tele_stairs(g: BowlGraph, path: List[str]) -> bool:
    for nid in path:
        node = g.nodes.get(nid) or {}
        if _is_tele_entry_stair(node):
            return True
        if str(node.get("band") or "") == "tele" and str(node.get("type") or "") == "stair":
            return True
    return False


def _is_tele_entry_stair(node: Dict[str, Any]) -> bool:
    """Centre-aisle tele tread (not upper tier, not vomitory phantom)."""
    if str(node.get("type") or "") != "stair":
        return False
    if str(node.get("band") or "") != "tele":
        return False
    if node.get("vomitory"):
        return False
    return True


def _path_uses_upper_stairs(g: BowlGraph, path: List[str]) -> bool:
    for nid in path:
        node = g.nodes.get(nid) or {}
        if str(node.get("band") or "") == "upper":
            return True
        row = node.get("row")
        if row is not None and int(row) >= 6 and str(node.get("type") or "") == "stair":
            return True
    return False


def _tele_stairs_reaching_seat(
    g: BowlGraph,
    seat_nid: str,
) -> List[Tuple[str, str, int]]:
    """Tele treads that can reach ``seat_nid`` without using upper-aisle stairs."""
    out: List[Tuple[str, str, int]] = []
    for nid, node in g.nodes.items():
        if not _is_tele_entry_stair(node):
            continue
        path = astar(g, nid, seat_nid)
        if not path or _path_uses_upper_stairs(g, path):
            continue
        aisle_id = str(node.get("aisle_id") or nid)
        out.append((nid, aisle_id, int(node.get("row") or 0)))
    return out


def _tele_base_treads_for_seat(
    g: BowlGraph,
    seat_nid: str,
) -> Dict[str, str]:
    """Lowest tread per tele column that reaches the seat (arena-floor entry)."""
    bases: Dict[str, Tuple[int, str]] = {}
    for nid, aisle_id, row in _tele_stairs_reaching_seat(g, seat_nid):
        prev = bases.get(aisle_id)
        if prev is None or row < prev[0]:
            bases[aisle_id] = (row, nid)
    return {aisle: nid for aisle, (_row, nid) in bases.items()}


def _pick_tele_base_for_seat(
    g: BowlGraph,
    seat_nid: str,
    approach_pos: Point,
    *,
    prefer_section: Optional[str] = None,
) -> Optional[Tuple[str, List[str], float]]:
    """Seat-first reverse pick: tele column whose base tread is nearest ``approach_pos``.

    NavMesh walks the player to that base tread; bowl vias cover base → row → seat.
    Tele and upper tiers are never graph-linked.
    """
    bases = _tele_base_treads_for_seat(g, seat_nid)
    if not bases:
        return None

    best_base: Optional[str] = None
    best_path: Optional[List[str]] = None
    best_cost = float("inf")
    prefer = str(prefer_section or "").strip().upper()

    for _aisle, base_nid in bases.items():
        base_pos = g.node_pos(base_nid)
        if base_pos is None:
            continue
        approach_cost = _dist_xz(approach_pos, base_pos)
        node = g.nodes.get(base_nid) or {}
        sec = str(node.get("section") or "").upper()
        if prefer and sec == prefer:
            approach_cost *= 0.85
        bowl_path = astar(g, base_nid, seat_nid)
        if not bowl_path or _path_uses_upper_stairs(g, bowl_path):
            continue
        cost = approach_cost
        if cost >= best_cost:
            continue
        best_cost = cost
        best_base = base_nid
        best_path = bowl_path

    if best_base and best_path:
        print(
            f"[bowl_route] tele base pick {best_base} "
            f"approach={best_cost:.0f}cm path_len={len(best_path)}"
        )
        return best_base, best_path, best_cost
    return None


def _upper_stairs_reaching_seat(
    g: BowlGraph,
    seat_nid: str,
) -> List[Tuple[str, str, int]]:
    """Upper treads that reach ``seat_nid`` without crossing into the tele aisle."""
    out: List[Tuple[str, str, int]] = []
    for nid, node in g.nodes.items():
        if not _is_upper_entry_stair(node):
            continue
        path = astar(g, nid, seat_nid)
        if not path or _path_uses_tele_stairs(g, path):
            continue
        aisle_id = str(node.get("aisle_id") or nid)
        out.append((nid, aisle_id, int(node.get("row") or 0)))
    return out


def _upper_base_treads_for_seat(
    g: BowlGraph,
    seat_nid: str,
) -> Dict[str, str]:
    """Lowest tread per upper column that reaches the seat (walkway entry)."""
    bases: Dict[str, Tuple[int, str]] = {}
    for nid, aisle_id, row in _upper_stairs_reaching_seat(g, seat_nid):
        prev = bases.get(aisle_id)
        if prev is None or row < prev[0]:
            bases[aisle_id] = (row, nid)
    return {aisle: nid for aisle, (_row, nid) in bases.items()}


def _pick_upper_base_for_seat(
    g: BowlGraph,
    seat_nid: str,
    approach_pos: Point,
    *,
    prefer_section: Optional[str] = None,
) -> Optional[Tuple[str, List[str], float]]:
    """Upper column whose lowest tread is nearest ``approach_pos`` (separate from tele)."""
    bases = _upper_base_treads_for_seat(g, seat_nid)
    if not bases:
        return None

    best_base: Optional[str] = None
    best_path: Optional[List[str]] = None
    best_cost = float("inf")
    prefer = str(prefer_section or "").strip().upper()

    for _aisle, base_nid in bases.items():
        base_pos = g.node_pos(base_nid)
        if base_pos is None:
            continue
        approach_cost = _dist_xz(approach_pos, base_pos)
        node = g.nodes.get(base_nid) or {}
        sec = str(node.get("section") or "").upper()
        if prefer and sec == prefer:
            approach_cost *= 0.85
        bowl_path = astar(g, base_nid, seat_nid)
        if not bowl_path or _path_uses_tele_stairs(g, bowl_path):
            continue
        cost = approach_cost
        if cost >= best_cost:
            continue
        best_cost = cost
        best_base = base_nid
        best_path = bowl_path

    if best_base and best_path:
        print(
            f"[bowl_route] upper base pick {best_base} "
            f"approach={best_cost:.0f}cm path_len={len(best_path)}"
        )
        return best_base, best_path, best_cost
    return None


def _pick_bowl_base_for_seat(
    g: BowlGraph,
    seat_nid: str,
    approach_pos: Point,
    *,
    seat_row: int,
    prefer_section: Optional[str] = None,
) -> Optional[Tuple[str, List[str], float]]:
    """Dispatch to tele or upper island based on seat row (never cross-link)."""
    if int(seat_row) >= TELE_ROW_MAX + 1:
        return _pick_upper_base_for_seat(
            g, seat_nid, approach_pos, prefer_section=prefer_section,
        )
    return _pick_tele_base_for_seat(
        g, seat_nid, approach_pos, prefer_section=prefer_section,
    )


def _is_upper_stair_node(g: BowlGraph, nid: str) -> bool:
    node = g.nodes.get(nid) or {}
    if str(node.get("type") or "") != "stair":
        return False
    if str(node.get("band") or "") == "upper":
        return True
    row = node.get("row")
    return row is not None and int(row) >= 6


def _stairs_reaching_seat(
    g: BowlGraph,
    section: str,
    seat_nid: str,
    *,
    upper_entry_only: bool = False,
) -> List[Tuple[str, List[str], float]]:
    """All stair nodes in ``section`` with a graph path to ``seat_nid``."""
    sec = str(section).strip().upper()
    out: List[Tuple[str, List[str], float]] = []
    for nid, node in g.nodes.items():
        if str(node.get("type") or "") != "stair":
            continue
        if str(node.get("section") or "").upper() != sec:
            continue
        if upper_entry_only:
            row = int(node.get("row") or 0)
            band = str(node.get("band") or "")
            if band != "upper" and row < 6:
                continue
        path = astar(g, nid, seat_nid)
        if not path:
            continue
        out.append((nid, path, _path_cost_3d(g, path)))
    return out


def _pick_entry_stair_for_seat(
    g: BowlGraph,
    section: str,
    seat_nid: str,
    approach_pos: Point,
    *,
    target_row: Optional[int] = None,
    upper_entry_only: bool = False,
) -> Optional[Tuple[str, List[str], float]]:
    """Seat-first: pick the stair that minimises approach + in-bowl walk."""
    seat_pos = g.node_pos(seat_nid)
    seat_y = float(seat_pos[1]) if seat_pos else None
    approach_y = float(approach_pos[1])
    best: Optional[Tuple[str, List[str], float]] = None
    best_cost = float("inf")
    candidates = _stairs_reaching_seat(
        g, section, seat_nid, upper_entry_only=upper_entry_only,
    )
    for stair_nid, path, bowl_cost in candidates:
        stair_pos = g.node_pos(stair_nid)
        if stair_pos is None:
            continue
        node = g.nodes.get(stair_nid) or {}
        stair_row = int(node.get("row") or 0)
        approach_cost = _dist_3d(approach_pos, stair_pos)
        dy = float(stair_pos[1]) - approach_y
        penalty = 0.0
        if dy > 150.0:
            penalty += 2500.0
        # Corridor / upper walkway: must enter via upper-aisle stairs and descend,
        # not XZ-hop to the tele row under the seat.
        if seat_y is not None and approach_y > seat_y + 200.0:
            if str(node.get("band") or "") == "tele" and stair_row <= int(target_row or 99):
                penalty += 6000.0
            elif stair_row < 6 and approach_y > seat_y + 400.0:
                penalty += 4000.0
            elif str(node.get("band") or "") == "upper" and dy < -100.0:
                penalty -= 400.0
        cost = approach_cost + bowl_cost + penalty
        if cost >= best_cost:
            continue
        best_cost = cost
        best = (stair_nid, path, cost)
    if best:
        print(
            f"[bowl_route] seat-first entry {best[0]} "
            f"est_cost={best[2]:.0f}cm section={section}"
        )
    return best


def _ensure_dest_via(vias: List[Point], dest_pos: Point) -> None:
    """Last via must be the exact seat / POI position (no fence tail hop)."""
    dest = (float(dest_pos[0]), float(dest_pos[1]), float(dest_pos[2]))
    if not vias:
        vias.append(dest)
        return
    last = vias[-1]
    if (
        abs(last[0] - dest[0]) > 1.0
        or abs(last[1] - dest[1]) > 1.0
        or abs(last[2] - dest[2]) > 1.0
    ):
        vias.append(dest)


def plan_bowl_suffix_vias(
    junction_pos: Point,
    dest_pos: Point,
    *,
    target_seat_id: Optional[str] = None,
    corridor_section: Optional[str] = None,
    player_pos: Optional[Point] = None,
    in_arena_bowl: bool = False,
) -> List[Point]:
    """Plan in-bowl suffix: chosen stair column → row → exact seat.

    Outside the arena bowl the corridor brings the player to ``junction_pos``
    (last corridor via); bowl nodes are picked seat-first (reverse graph walk)
    then emitted forward stair → row → seat.  Inside the bowl, ``player_pos``
    drives the stair column / descent directly on the graph.
    """
    g = load_bowl_graph()
    if g is None:
        print("[bowl_route] plan_bowl_suffix_vias: graph unavailable")
        return []

    parsed = parse_seat_id(target_seat_id) if target_seat_id else None
    section = (
        parsed[0]
        if parsed
        else str(corridor_section or "").strip().upper()
    )
    target_row = parsed[1] if parsed else None

    if not section or target_row is None:
        print(
            f"[bowl_route] plan_bowl_suffix_vias: missing section/row "
            f"(section={section!r}, row={target_row})"
        )
        return []

    seat_nid = f"seat:{str(target_seat_id).strip().upper()}" if target_seat_id else None
    if seat_nid and seat_nid not in g.nodes:
        seat_nid = None
    if not seat_nid:
        seat_nid = nearest_goal_node(
            dest_pos,
            g,
            section=section,
            row=target_row,
            target_seat_id=target_seat_id,
        )
    if not seat_nid:
        print(f"[bowl_route] plan_bowl_suffix_vias: no seat node for {target_seat_id}")
        return []

    seat_row = _resolved_seat_row(g, seat_nid, int(target_row))
    upper_seat = seat_row >= TELE_ROW_MAX + 1

    vias: List[Point] = []

    approach_pos = junction_pos
    if in_arena_bowl and player_pos is not None:
        approach_pos = player_pos
        player_hit = _resolve_player_hit(
            g, player_pos, section, prefer_section=section,
        )
        player_on_upper = bool(
            player_hit and _is_upper_stair_node(g, player_hit[0]),
        )
        player_row = int((player_hit[2].get("row") or target_row)) if player_hit else seat_row

        if (
            player_hit
            and upper_seat
            and player_on_upper
            and player_row == seat_row
            and player_hit[0] != seat_nid
        ):
            row_path = astar(
                g,
                player_hit[0],
                seat_nid,
                allowed_edge_types={"row", "branch"},
            )
            if row_path and not _path_uses_tele_stairs(g, row_path):
                _append_unique_vias(
                    vias,
                    _path_to_vias(g, row_path, include_row_seats=True),
                )
                _ensure_dest_via(vias, dest_pos)
                print(
                    f"[bowl_route] planned {len(vias)} bowl vias (in-bowl upper row) "
                    f"section={section}"
                )
                return vias
        if (
            player_hit
            and upper_seat
            and player_on_upper
            and player_row != seat_row
        ):
            upper_path = astar(g, player_hit[0], seat_nid)
            if upper_path and not _path_uses_tele_stairs(g, upper_path):
                _append_unique_vias(
                    vias,
                    _path_to_vias(g, upper_path, include_row_seats=True),
                )
                _ensure_dest_via(vias, dest_pos)
                print(
                    f"[bowl_route] planned {len(vias)} bowl vias (in-bowl upper) "
                    f"section={section} from={player_hit[0]}"
                )
                return vias
        # Tele tier — walk the row/column graph from here.
        if (
            player_hit
            and not upper_seat
            and not player_on_upper
            and _same_row_y_ok(g, section, player_pos, int(target_row))
            and player_row == int(target_row)
            and player_hit[0] != seat_nid
        ):
            row_path = astar(
                g,
                player_hit[0],
                seat_nid,
                allowed_edge_types={"row", "branch"},
            )
            if row_path and not _path_uses_upper_stairs(g, row_path):
                _append_unique_vias(
                    vias,
                    _path_to_vias(g, row_path, include_row_seats=True),
                )
                _ensure_dest_via(vias, dest_pos)
                print(
                    f"[bowl_route] planned {len(vias)} bowl vias (in-bowl same row) "
                    f"section={section}"
                )
                return vias
        if (
            player_hit
            and not upper_seat
            and not player_on_upper
            and not _same_row_y_ok(g, section, player_pos, int(target_row))
        ):
            tele_path = astar(g, player_hit[0], seat_nid)
            if tele_path and not _path_uses_upper_stairs(g, tele_path):
                _append_unique_vias(
                    vias,
                    _path_to_vias(g, tele_path, include_row_seats=True),
                )
                _ensure_dest_via(vias, dest_pos)
                print(
                    f"[bowl_route] planned {len(vias)} bowl vias (in-bowl tele) "
                    f"section={section} from={player_hit[0]}"
                )
                return vias
        # Wrong island (e.g. upper walkway → tele seat): NavMesh to base tread.

    picked = _pick_bowl_base_for_seat(
        g,
        seat_nid,
        approach_pos,
        seat_row=seat_row,
        prefer_section=section,
    )
    if not picked:
        band = "upper" if upper_seat else "tele"
        print(
            f"[bowl_route] plan_bowl_suffix_vias: no {band} column to "
            f"{target_seat_id}"
        )
        return []

    _base_nid, bowl_path, _cost = picked
    _append_unique_vias(
        vias,
        _path_to_vias(g, bowl_path, include_row_seats=True),
    )
    _ensure_dest_via(vias, dest_pos)

    print(
        f"[bowl_route] planned {len(vias)} bowl suffix vias "
        f"section={section} base={_base_nid} band={'upper' if upper_seat else 'tele'} "
        f"in_bowl={in_arena_bowl}"
    )
    return vias
