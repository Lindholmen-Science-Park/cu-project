"""Human-readable logging for navigation-graph routing decisions.

Routine attach / corridor traces stay off. Composer result lines are separate.
Set ``VERBOSE`` to print the edge-by-edge plan again.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

from .edge_costs import (
    _BOWL_CROSS_SECTION_MULT,
    _BOWL_DEFAULT_MULT,
    _BOWL_ENTRY_MULT,
    _CORRIDOR_MULT,
    _OUTSIDE_MULT,
    _SECTION_ENTRANCE_MULT,
    describe_edge_cost,
    edge_traversal_cost,
)
from .loader import NavGraph, Point, dist_xz, load_navigation_graph
from .schema import CORRIDOR_KINDS

# Edge-by-edge plan dumps. Composer result lines are printed elsewhere.
VERBOSE = False

Point3 = Tuple[float, float, float]

_BOWL_DETOUR_RATIO = 4.0


def _fmt_pos(p: Point) -> str:
    return f"({p[0]:.0f}, {p[1]:.0f}, {p[2]:.0f})"


def _edge_cost_note(
    g: NavGraph, src: str, dst: str, dest_section: str, *, wheelchair: bool = False,
) -> str:
    conns = g.adj.get(src, [])
    conn = next((c for c in conns if str(c.get("id") or "") == dst), None)
    if conn is None:
        return "no edge"
    _weighted, label = describe_edge_cost(
        g, src, dst, conn, dest_section=dest_section, wheelchair=wheelchair,
    )
    tgt_kind = g.node_kind(dst)
    return f"{label} (target_kind={tgt_kind})"


def log_graph_plan(
    *,
    route_id: str,
    player_pos: Point,
    dest_pos: Point,
    target_section: Optional[str],
    target_seat_id: Optional[str],
    path_ids: Optional[List[str]],
    starts: Sequence[Tuple[str, float]],
    goals: Sequence[Tuple[str, float]],
    corridor_first: bool,
    two_phase: bool,
    wheelchair: bool = False,
) -> None:
    """Explain graph-phase attach + A* result."""
    if not VERBOSE:
        return
    sec = str(target_section or "").strip().upper() or "-"
    print(
        f"[nav_graph_debug] ── graph plan ({route_id}) section={sec} "
        f"seat={target_seat_id or '-'} ──"
    )
    print(
        f"[nav_graph_debug]   player={_fmt_pos(player_pos)} "
        f"dest={_fmt_pos(dest_pos)}"
    )
    print(
        f"[nav_graph_debug]   corridor_first={corridor_first} two_phase={two_phase}"
    )
    start_s = ", ".join(f"{nid}({d:.1f} m)" for nid, d in starts[:4]) or "none"
    goal_s = ", ".join(f"{nid}({d:.1f} m)" for nid, d in goals[:4]) or "none"
    print(
        "[nav_graph_debug]   cost model: weighted = xz_m × json_cost × kind_mult "
        f"(outside≈{_OUTSIDE_MULT}×, ring≈{_CORRIDOR_MULT}–{_SECTION_ENTRANCE_MULT}×, "
        f"bowl_entry≈{_BOWL_ENTRY_MULT}×, "
        f"bowl_interior≈{_BOWL_DEFAULT_MULT}–{_BOWL_CROSS_SECTION_MULT}×)"
    )
    print(f"[nav_graph_debug]   start_attach: {start_s}")
    print(f"[nav_graph_debug]   goal_attach: {goal_s}")

    if not path_ids:
        print(
            "[nav_graph_debug]   RESULT: no graph path — "
            "NavMesh stitch will fall back to direct path (may cut through bowl)"
        )
        return

    g = load_navigation_graph()
    if g is None:
        return

    print(f"[nav_graph_debug]   RESULT: {len(path_ids)} nodes")
    total_weighted = 0.0
    for i, nid in enumerate(path_ids):
        pt = g.node_pos(nid)
        kind = g.node_kind(nid)
        sec_n = g.node_section(nid) or "-"
        pos_s = _fmt_pos(pt) if pt else "?"
        note = ""
        if kind == "section_entrance":
            note = " <- arena section entrance (ring node at doorway; NavMesh leg may enter bowl)"
        elif kind == "outside":
            note = " <- outdoor walkway (exterior approach before main entrance)"
        elif kind == "main_entrance":
            note = " <- main entrance (foyer door onto ring)"
        elif kind == "bowl" or str(nid).startswith("bowl_"):
            note = " ← BOWL node (expensive in graph; should not appear on POI ring route)"
        elif kind == "stair":
            note = " <- stair node"
        print(f"[nav_graph_debug]     [{i}] {nid} kind={kind} sec={sec_n} {pos_s}{note}")
        if i + 1 < len(path_ids):
            nxt = path_ids[i + 1]
            ec = _edge_cost_note(g, nid, nxt, sec, wheelchair=wheelchair)
            total_weighted += edge_traversal_cost(
                g,
                nid,
                next(c for c in g.adj.get(nid, []) if c.get("id") == nxt),
                dest_section=sec,
                wheelchair=wheelchair,
            ) if any(c.get("id") == nxt for c in g.adj.get(nid, [])) else 0.0
            print(f"[nav_graph_debug]         → {nxt}: {ec}")
    print(
        f"[nav_graph_debug]   graph weighted cost ≈ {total_weighted:.1f} m "
        f"(lower than bowl shortcuts when corridor path is used)"
    )


def log_stitch_leg(
    *,
    route_id: str,
    leg_index: int,
    leg_count: int,
    start: Point3,
    end: Point3,
    polyline: Optional[Sequence[Point3]],
    corridor_section: Optional[str],
    used_corridor_routing: bool,
) -> None:
    """Explain one NavMesh stitch leg between graph waypoints."""
    xz = dist_xz(start, end)
    pts = len(polyline) if polyline else 0
    walk = 0.0
    if polyline and len(polyline) >= 2:
        for i in range(len(polyline) - 1):
            walk += dist_xz(polyline[i], polyline[i + 1])
    ratio = (walk / xz) if xz > 0.50 else 1.0
    mode = "corridor_graph_subroute" if used_corridor_routing else "navmesh_shortest"
    print(
        f"[nav_graph_debug]   stitch leg {leg_index}/{leg_count} [{mode}] "
        f"{_fmt_pos(start)} → {_fmt_pos(end)} "
        f"xz={xz:.1f} m walk={walk:.1f} m pts={pts} ratio={ratio:.1f} "
        f"section={corridor_section or '-'}"
    )
    if ratio >= _BOWL_DETOUR_RATIO:
        print(
            f"[nav_graph_debug]     WARN NavMesh leg is {ratio:.1f}x longer than straight XZ — "
            "likely detouring through arena bowl NavMesh instead of staying on concourse. "
            "Graph chose corridor ring nodes; stitch phase ignored ring geometry."
        )


def snap_nearest_corridor_label(pos: Point3, g: Optional[NavGraph] = None) -> str:
    """Nearest corridor-kind node id for debug messages."""
    graph = g or load_navigation_graph()
    if graph is None:
        return "?"
    try:
        from .spatial_index import nearest_nodes

        hits = nearest_nodes(
            pos,
            graph,
            kinds=set(CORRIDOR_KINDS),
            max_dist_m=30.0,
            limit=1,
        )
        if hits:
            return f"{hits[0][0]}({hits[0][1]:.1f} m)"
    except Exception:
        pass
    return "?"


__all__ = [
    "log_graph_plan",
    "log_stitch_leg",
    "snap_nearest_corridor_label",
]
