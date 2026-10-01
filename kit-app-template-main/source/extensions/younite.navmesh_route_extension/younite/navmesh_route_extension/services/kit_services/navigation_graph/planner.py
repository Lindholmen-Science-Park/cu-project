"""A* path planning on the unified navigation graph."""

from __future__ import annotations

import heapq
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .arena_rings import player_zone
from .edge_costs import corridor_heuristic_scale, edge_traversal_cost
from .loader import NavGraph, Point, dist_xz, graph_json_path, load_navigation_graph
from .navmesh_attach import is_outside_arena_bowl
from .schema import BOWL_KINDS
from .section_routing import is_bowl_zone_node, plan_via_section_entrance


@dataclass
class PlannerPreferences:
    avoid_stairs: bool = False
    prefer_stairs: bool = False
    prefer_elevators: bool = False


def _heuristic(g: NavGraph, a: str, b: str) -> float:
    pa = g.node_pos(a)
    pb = g.node_pos(b)
    if pa is None or pb is None:
        return 0.0
    return dist_xz(pa, pb) * corridor_heuristic_scale()


def _policy_multiplier(conn_type: str, prefs: PlannerPreferences) -> float:
    if conn_type == "stair":
        if prefs.avoid_stairs:
            return 10.0
        if prefs.prefer_stairs:
            return 0.5
    if conn_type == "transfer" and prefs.prefer_elevators:
        return 0.5
    return 1.0


def _edge_allowed(
    conn: Dict,
    *,
    wheelchair: bool,
    allow_transfers: bool = True,
    eligible_transfer_groups: Optional[set] = None,
) -> bool:
    ctype = str(conn.get("type") or "walk")
    if not allow_transfers and ctype == "transfer":
        return False
    target = str(conn.get("id") or "")
    if eligible_transfer_groups is not None and target.startswith("transfer:"):
        parts = target.split(":")
        if len(parts) >= 2 and parts[1] not in eligible_transfer_groups:
            return False
    if wheelchair and not bool(conn.get("wheelchair_accessible", True)):
        return False
    return True


def _edge_cost(
    g: NavGraph,
    current: str,
    conn: Dict,
    *,
    prefs: PlannerPreferences,
    dest_section: str,
    wheelchair: bool = False,
) -> float:
    ctype = str(conn.get("type") or "walk")
    return edge_traversal_cost(
        g,
        current,
        conn,
        dest_section=dest_section,
        policy_mult=_policy_multiplier(ctype, prefs),
        wheelchair=wheelchair,
    )


def astar(
    g: NavGraph,
    start_id: str,
    goal_id: str,
    *,
    wheelchair: bool = False,
    preferences: Optional[PlannerPreferences] = None,
    dest_section: str = "",
    corridor_only: bool = False,
    allow_transfers: bool = True,
    eligible_transfer_groups: Optional[set] = None,
) -> Optional[Tuple[List[str], float]]:
    prefs = preferences or PlannerPreferences()
    if start_id == goal_id:
        return [start_id], 0.0
    if start_id not in g.nodes or goal_id not in g.nodes:
        return None
    if not g.is_enabled(start_id) or not g.is_enabled(goal_id):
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
            return path, g_score[goal_id]

        for conn in g.adj.get(current, []):
            if not _edge_allowed(
                conn,
                wheelchair=wheelchair,
                allow_transfers=allow_transfers,
                eligible_transfer_groups=eligible_transfer_groups,
            ):
                continue
            target = str(conn.get("id") or "")
            if not target or not g.is_enabled(target):
                continue
            if corridor_only and is_bowl_zone_node(g, target):
                continue
            step = _edge_cost(
                g, current, conn, prefs=prefs, dest_section=dest_section,
                wheelchair=wheelchair,
            )
            tentative = g_score[current] + step
            if tentative >= g_score.get(target, float("inf")):
                continue
            came_from[target] = current
            g_score[target] = tentative
            f = tentative + _heuristic(g, target, goal_id)
            heapq.heappush(open_heap, (f, target))
    return None


def costs_to_targets(
    g: NavGraph,
    starts: List[Tuple[str, float]],
    targets: List[str],
    *,
    wheelchair: bool = False,
) -> Dict[str, float]:
    """XZ metres along the planner-preferred path from ``starts`` to each target.

    Paths are chosen by weighted edge cost (same as ``astar``), but the value
    is real walked metres, so it can be summed with street distances.
    ``starts`` carry their attach distance in metres.
    """
    remaining = {t for t in targets if t in g.nodes and g.is_enabled(t)}
    prefs = PlannerPreferences()
    dist: Dict[str, float] = {}
    metres: Dict[str, float] = {}
    heap: List[Tuple[float, str]] = []
    for sid, d0 in starts:
        if sid in g.nodes and g.is_enabled(sid) and d0 < dist.get(sid, float("inf")):
            dist[sid] = float(d0)
            metres[sid] = float(d0)
            heapq.heappush(heap, (float(d0), sid))
    out: Dict[str, float] = {}
    settled: set = set()
    while heap and remaining:
        d, current = heapq.heappop(heap)
        if current in settled:
            continue
        settled.add(current)
        if current in remaining:
            out[current] = metres[current]
            remaining.discard(current)
        cur_pos = g.node_pos(current)
        for conn in g.adj.get(current, []):
            if not _edge_allowed(conn, wheelchair=wheelchair):
                continue
            target = str(conn.get("id") or "")
            if not target or target in settled or not g.is_enabled(target):
                continue
            nd = d + _edge_cost(
                g, current, conn, prefs=prefs, dest_section="",
                wheelchair=wheelchair,
            )
            if nd < dist.get(target, float("inf")):
                dist[target] = nd
                tgt_pos = g.node_pos(target)
                step_m = (
                    dist_xz(cur_pos, tgt_pos)
                    if cur_pos is not None and tgt_pos is not None
                    else 0.0
                )
                metres[target] = metres[current] + step_m
                heapq.heappush(heap, (nd, target))
    return out


def _resolve_goal_node(
    g: NavGraph,
    dest_pos: Point,
    *,
    target_section: str,
    target_seat_id: Optional[str],
    ring_destination: bool = False,
) -> List[Tuple[str, float]]:
    from .nodemap_attach import attach_goal

    seat = None if ring_destination else target_seat_id
    return attach_goal(
        dest_pos,
        g,
        target_section=target_section,
        target_seat_id=seat,
        ring_only=ring_destination,
    )


def _resolve_start_nodes(
    g: NavGraph,
    player_pos: Point,
    *,
    target_section: str,
) -> List[Tuple[str, float]]:
    from .nodemap_attach import attach_start

    return attach_start(player_pos, g, dest_section=target_section)


def _log_graph_plan(**kwargs) -> None:
    try:
        from .route_debug import log_graph_plan

        log_graph_plan(**kwargs)
    except Exception:
        pass


def dest_attach_is_bowl(g: NavGraph, goals: List[Tuple[str, float]]) -> bool:
    """True when dest snapped to a bowl/stair node (needs a section vomitory)."""
    return any(g.node_kind(nid) in BOWL_KINDS for nid, _d in goals)


def _seat_section(seat_id: Optional[str]) -> str:
    if not seat_id:
        return ""
    return str(seat_id).split("-")[0].strip().upper()


def _should_corridor_first(
    player_pos: Point,
    dest_section: str,
    *,
    target_seat_id: Optional[str] = None,
    dest_pos: Optional[Point] = None,
) -> bool:
    """Whether the player must hop ``corridor_{sec}`` before a bowl dest.

    Door / foyer / concourse dests are gated out by ``use_corridor_first``
    (dest attach is not bowl).
    * Plaza → seating/pitch: ring-first.
    * Concourse → ring-first only for seats.
    * Seating / pitch → ring-first when seat-id section ≠ dest section.
    """
    dest_zone = player_zone(dest_pos) if dest_pos is not None else None
    if not target_seat_id and dest_zone in ("outside", "corridor"):
        return False
    sec = str(dest_section or "").strip().upper()
    if not sec:
        return False
    zone = player_zone(player_pos)
    seat_sec = _seat_section(target_seat_id)
    if zone == "outside":
        return True
    if zone == "corridor":
        return bool(target_seat_id)
    if zone in ("seating", "bowl"):
        return bool(seat_sec and seat_sec != sec)
    if not is_outside_arena_bowl(player_pos):
        return bool(seat_sec and seat_sec != sec)
    return True


def use_corridor_first(
    g: NavGraph,
    goals: List[Tuple[str, float]],
    player_pos: Point,
    dest_section: str,
    *,
    dest_pos: Point,
    target_seat_id: Optional[str] = None,
    ring_only: bool = False,
) -> bool:
    """Two-phase via ``corridor_{sec}`` only when dest attach is bowl/stair."""
    sec = str(dest_section or "").strip().upper()
    if not sec or not dest_attach_is_bowl(g, goals):
        print(
            f"[nav_debug] corridor_first=False "
            f"(dest_sec={sec or '-'} dest_attach_bowl="
            f"{dest_attach_is_bowl(g, goals)})"
        )
        return False
    decided = bool(
        ring_only
        or _should_corridor_first(
            player_pos, sec, target_seat_id=target_seat_id, dest_pos=dest_pos,
        )
    )
    zone = player_zone(player_pos)
    dest_zone = player_zone(dest_pos) if dest_pos is not None else None
    seat_sec = _seat_section(target_seat_id)
    print(
        f"[nav_debug] corridor_first={decided} "
        f"zone={zone} dest_zone={dest_zone} "
        f"dest_sec={sec} seat_sec={seat_sec or '-'} "
        f"ring_only={ring_only} "
        f"(seating uses seat_sec!=dest_sec)"
    )
    return decided


def plan_graph_path_ids(
    player_pos: Point,
    dest_pos: Point,
    *,
    target_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    wheelchair: bool = False,
    preferences: Optional[PlannerPreferences] = None,
    graph: Optional[NavGraph] = None,
    allow_transfers: bool = True,
    eligible_transfer_groups: Optional[set] = None,
    ring_destination: bool = False,
    log_plan: bool = True,
) -> Optional[List[str]]:
    """Best A* path as ordered node ids."""
    g = graph or load_navigation_graph()
    if g is None:
        return None
    sec = str(target_section or "").strip().upper()
    seat_goal = None if ring_destination else target_seat_id
    starts = _resolve_start_nodes(g, player_pos, target_section=sec)
    goals = _resolve_goal_node(
        g, dest_pos, target_section=sec, target_seat_id=seat_goal,
        ring_destination=ring_destination,
    )
    corridor_first = use_corridor_first(
        g, goals, player_pos, sec,
        dest_pos=dest_pos, target_seat_id=seat_goal, ring_only=ring_destination,
    )
    if not starts or not goals:
        if log_plan:
            _log_graph_plan(
                route_id="graph",
                player_pos=player_pos,
                dest_pos=dest_pos,
                target_section=sec,
                target_seat_id=seat_goal,
                path_ids=None,
                starts=starts,
                goals=goals,
                corridor_first=corridor_first,
                two_phase=False,
                wheelchair=wheelchair,
            )
        return None

    used_two_phase = False
    if corridor_first and sec:
        two_phase = plan_via_section_entrance(
            g,
            starts=starts,
            goals=goals,
            section=sec,
            astar_fn=astar,
            dest_section=sec,
            wheelchair=wheelchair,
            preferences=preferences,
            allow_transfers=allow_transfers,
            eligible_transfer_groups=eligible_transfer_groups,
        )
        if two_phase:
            used_two_phase = True
            if log_plan:
                _log_graph_plan(
                    route_id="graph",
                    player_pos=player_pos,
                    dest_pos=dest_pos,
                    target_section=sec,
                    target_seat_id=seat_goal,
                    path_ids=two_phase,
                    starts=starts,
                    goals=goals,
                    corridor_first=corridor_first,
                    two_phase=True,
                    wheelchair=wheelchair,
                )
            return two_phase

    best: Optional[List[str]] = None
    best_cost = float("inf")
    for start_id, _sd in starts:
        for goal_id, _gd in goals:
            result = astar(
                g,
                start_id,
                goal_id,
                wheelchair=wheelchair,
                preferences=preferences,
                dest_section=sec,
                allow_transfers=allow_transfers,
                eligible_transfer_groups=eligible_transfer_groups,
            )
            if not result:
                continue
            path, cost = result
            if cost < best_cost:
                best_cost = cost
                best = path
    if log_plan:
        _log_graph_plan(
            route_id="graph",
            player_pos=player_pos,
            dest_pos=dest_pos,
            target_section=sec,
            target_seat_id=seat_goal,
            path_ids=best,
            starts=starts,
            goals=goals,
            corridor_first=corridor_first,
            two_phase=used_two_phase,
            wheelchair=wheelchair,
        )
    return best


def plan_graph_route(
    player_pos: Point,
    dest_pos: Point,
    *,
    target_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    wheelchair: bool = False,
    preferences: Optional[PlannerPreferences] = None,
    graph: Optional[NavGraph] = None,
) -> List[Point]:
    """Ordered via positions for NavMesh legs between consecutive nodes."""
    path_ids = plan_graph_path_ids(
        player_pos,
        dest_pos,
        target_section=target_section,
        target_seat_id=target_seat_id,
        wheelchair=wheelchair,
        preferences=preferences,
        graph=graph,
    )
    if not path_ids:
        return []
    g = graph or load_navigation_graph()
    if g is None:
        return []
    vias: List[Point] = []
    for nid in path_ids:
        pt = g.node_pos(nid)
        if pt is not None:
            vias.append(pt)
    return vias


def navigation_graph_enabled() -> bool:
    try:
        import carb

        val = carb.settings.get_settings().get("/younite/navmesh/navigationGraphEnabled")
        if val is None:
            return os.path.isfile(graph_json_path())
        if isinstance(val, str):
            return val.strip().lower() not in ("0", "false", "no", "off")
        return bool(val)
    except Exception:
        return os.path.isfile(graph_json_path())
