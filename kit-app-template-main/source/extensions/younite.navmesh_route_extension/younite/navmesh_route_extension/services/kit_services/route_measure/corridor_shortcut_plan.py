"""Corridor walk vias + shortcut evaluation for guided routes.

Walk vias and elevator hops both use ``navigation_graph.json`` (including
``transfer:*`` nodes baked from ``shortcuts.json``).
"""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

Point = Tuple[float, float, float]
WalkLenFn = Callable[[Point, Point], Optional[float]]


def corridor_graph_end_point(
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    stage=None,
) -> Point:
    """Reference point for shortcut baseline (section entrance on the unified graph)."""
    sec = str(corridor_section or "").strip().upper()
    if not sec:
        return (
            float(dest_pos[0]),
            float(dest_pos[1]),
            float(dest_pos[2]),
        )
    try:
        from ..navigation_graph.loader import load_navigation_graph
        from ..navigation_graph.section_routing import find_section_corridor_entrance

        g = load_navigation_graph()
        if g is not None:
            entrance_id = find_section_corridor_entrance(g, sec)
            if entrance_id:
                pt = g.node_pos(entrance_id)
                if pt is not None:
                    return (float(pt[0]), float(pt[1]), float(pt[2]))
    except Exception:
        pass
    return (
        float(dest_pos[0]),
        float(dest_pos[1]),
        float(dest_pos[2]),
    )


def resolve_corridor_vias_for_graph(
    start: Point,
    graph_end: Point,
    *,
    corridor_section: Optional[str] = None,
    preset_vias: Optional[List[Point]] = None,
    stage=None,
    dest_pos: Optional[Point] = None,
    target_seat_id: Optional[str] = None,
) -> Optional[List[Point]]:
    """Walk vias from the unified navigation graph."""
    if preset_vias:
        try:
            from ..navigation_graph.via_utils import prune_passed_via_points

            via = [(float(p[0]), float(p[1]), float(p[2])) for p in preset_vias]
            pruned = prune_passed_via_points(start, via, graph_end)
            return pruned if pruned else via
        except Exception:
            return list(preset_vias)

    sec = str(corridor_section or "").strip() or None
    route_dest = dest_pos if dest_pos is not None else graph_end
    try:
        from ..navigation_graph.nodemap_route import plan_nodemap_route

        route = plan_nodemap_route(
            (float(start[0]), float(start[1]), float(start[2])),
            (
                float(route_dest[0]),
                float(route_dest[1]),
                float(route_dest[2]),
            ),
            corridor_section=sec,
            target_seat_id=target_seat_id,
            ring_only=False,
            log_plan=False,
        )
        if route is None or not route.vias:
            return None
        try:
            from ..navigation_graph.via_utils import prune_passed_via_points

            pruned = prune_passed_via_points(start, route.vias, graph_end)
            return pruned if pruned else route.vias
        except Exception:
            return route.vias
    except Exception:
        return None


def evaluate_corridor_shortcut_chain(
    start: Point,
    graph_end: Point,
    walk_len_cm: WalkLenFn,
    *,
    corridor_section: Optional[str] = None,
    via_points: Optional[List[Point]] = None,
    stage=None,
    prefer_shortcut: bool = False,
    max_navmesh_confirms: Optional[int] = None,
    log_decision: bool = True,
    eval_summary: Optional[dict] = None,
    dest_pos: Optional[Point] = None,
    target_seat_id: Optional[str] = None,
):
    """Shortcut evaluation shared by seat, toilet, quiet zone, and exits."""
    from ..shortcut_router import get_shortcut_router
    from ..navigation_graph.transfer_plan import evaluate_graph_shortcut_chain

    sec = str(corridor_section or "").strip()
    resolved = resolve_corridor_vias_for_graph(
        start,
        graph_end,
        corridor_section=sec or None,
        preset_vias=via_points,
        stage=stage,
        dest_pos=dest_pos,
        target_seat_id=target_seat_id,
    )
    walk_vias = list(resolved) if resolved else []

    router = get_shortcut_router()
    if router is None or not router.is_enabled():
        return None, walk_vias

    wheelchair = False
    try:
        from .corridor_graph_estimate import _active_navmesh_mode

        wheelchair = _active_navmesh_mode() == "wheelchair"
    except Exception:
        pass

    chain, walk_vias = evaluate_graph_shortcut_chain(
        start,
        graph_end,
        walk_len_cm,
        corridor_section=sec or None,
        dest_pos=dest_pos,
        target_seat_id=target_seat_id,
        prefer_shortcut=prefer_shortcut,
        wheelchair=wheelchair,
        walk_vias_preset=walk_vias,
        log_decision=log_decision,
    )

    if eval_summary is not None and chain is not None and chain.hops:
        first = chain.hops[0].hop
        eval_summary["shortcut_eval_end"] = first.from_node.pos
        eval_summary["delta_y_cm"] = abs(float(first.from_node.pos[1]) - float(start[1]))

    if chain is None or not chain.hops:
        return None, walk_vias
    return chain, walk_vias


def navmesh_walk_len_cm(a: Point, b: Point) -> Optional[float]:
    from .corridor_graph_estimate import _navmesh_walk_len_cm

    v = _navmesh_walk_len_cm(
        (float(a[0]), float(a[1]), float(a[2])),
        (float(b[0]), float(b[1]), float(b[2])),
    )
    if v is None or v <= 0:
        return None
    return float(v)


def navmesh_walk_len_or_inf(a: Point, b: Point) -> float:
    v = navmesh_walk_len_cm(a, b)
    return float(v) if v is not None else float("inf")
