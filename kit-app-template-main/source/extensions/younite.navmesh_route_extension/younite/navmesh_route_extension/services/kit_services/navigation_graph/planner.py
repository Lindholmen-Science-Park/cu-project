"""A* path planning on the unified navigation graph."""

from __future__ import annotations

import heapq
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .loader import NavGraph, Point, dist_xz, graph_json_path, load_navigation_graph
from .spatial_index import nearest_nodes, seat_id_to_bowl_node_id

_START_CANDIDATES = 6
_END_CANDIDATES = 8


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
    return dist_xz(pa, pb)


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
    prefs: PlannerPreferences,
) -> bool:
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
) -> float:
    base = float(conn.get("cost") or 1.0)
    ctype = str(conn.get("type") or "walk")
    target = str(conn.get("id") or "")
    target_kind = g.node_kind(target)
    # Do not penalize bowl walk edges when destination is in that section.
    if (
        ctype == "walk"
        and target_kind == "bowl"
        and dest_section
        and g.node_section(target) == dest_section
    ):
        base = min(base, 1.0)
    return base * _policy_multiplier(ctype, prefs)


def astar(
    g: NavGraph,
    start_id: str,
    goal_id: str,
    *,
    wheelchair: bool = False,
    preferences: Optional[PlannerPreferences] = None,
    dest_section: str = "",
) -> Optional[List[str]]:
    prefs = preferences or PlannerPreferences()
    if start_id == goal_id:
        return [start_id]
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
            return path

        for conn in g.adj.get(current, []):
            if not _edge_allowed(conn, wheelchair=wheelchair, prefs=prefs):
                continue
            target = str(conn.get("id") or "")
            if not target or not g.is_enabled(target):
                continue
            step = _edge_cost(
                g, current, conn, prefs=prefs, dest_section=dest_section,
            )
            tentative = g_score[current] + step
            if tentative >= g_score.get(target, float("inf")):
                continue
            came_from[target] = current
            g_score[target] = tentative
            f = tentative + _heuristic(g, target, goal_id)
            heapq.heappush(open_heap, (f, target))
    return None


def _resolve_goal_node(
    g: NavGraph,
    dest_pos: Point,
    *,
    target_section: str,
    target_seat_id: Optional[str],
) -> List[Tuple[str, float]]:
    if target_seat_id:
        bowl_nid = seat_id_to_bowl_node_id(target_seat_id)
        if bowl_nid and bowl_nid in g.nodes and g.is_enabled(bowl_nid):
            pt = g.node_pos(bowl_nid)
            if pt is not None:
                return [(bowl_nid, dist_xz(dest_pos, pt))]
    hits = nearest_nodes(
        dest_pos,
        g,
        prefer_section=target_section or None,
        max_dist_cm=12000.0,
        limit=_END_CANDIDATES,
    )
    return [(nid, d) for nid, d, _node in hits]


def _resolve_start_nodes(
    g: NavGraph,
    player_pos: Point,
    *,
    target_section: str,
) -> List[Tuple[str, float]]:
    hits = nearest_nodes(
        player_pos,
        g,
        prefer_section=target_section or None,
        max_dist_cm=12000.0,
        limit=_START_CANDIDATES,
    )
    return [(nid, d) for nid, d, _node in hits]


def plan_graph_path_ids(
    player_pos: Point,
    dest_pos: Point,
    *,
    target_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    wheelchair: bool = False,
    preferences: Optional[PlannerPreferences] = None,
    graph: Optional[NavGraph] = None,
) -> Optional[List[str]]:
    """Best A* path as ordered node ids."""
    g = graph or load_navigation_graph()
    if g is None:
        return None
    sec = str(target_section or "").strip().upper()
    starts = _resolve_start_nodes(g, player_pos, target_section=sec)
    goals = _resolve_goal_node(
        g, dest_pos, target_section=sec, target_seat_id=target_seat_id,
    )
    if not starts or not goals:
        return None

    best: Optional[List[str]] = None
    best_cost = float("inf")
    for start_id, _sd in starts:
        for goal_id, _gd in goals:
            path = astar(
                g,
                start_id,
                goal_id,
                wheelchair=wheelchair,
                preferences=preferences,
                dest_section=sec,
            )
            if not path:
                continue
            cost = float(len(path))
            if cost < best_cost:
                best_cost = cost
                best = path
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
