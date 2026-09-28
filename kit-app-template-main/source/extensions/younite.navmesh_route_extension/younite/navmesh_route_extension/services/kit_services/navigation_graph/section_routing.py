"""Two-phase routing: corridor ring → target section entrance → bowl."""

from __future__ import annotations

from typing import List, Optional, Tuple

from .loader import NavGraph, Point

PathResult = Tuple[List[str], float]


def is_bowl_zone_node(g: NavGraph, node_id: str) -> bool:
    """Bowl interior nodes — not allowed during the corridor-only phase."""
    nid = str(node_id or "")
    if nid.startswith("arena_inner"):
        return True
    kind = g.node_kind(nid)
    if kind == "bowl":
        return True
    if kind == "stair" and nid.startswith("stair:"):
        return True
    return False


def find_section_corridor_entrance(g: NavGraph, section: str) -> Optional[str]:
    """``corridor_{section}`` section_entrance for the destination section."""
    sec = str(section or "").strip().upper()
    if not sec:
        return None
    preferred = f"corridor_{sec}"
    if preferred in g.nodes and g.is_enabled(preferred):
        if g.node_kind(preferred) == "section_entrance":
            return preferred
    for nid in g.nodes:
        if not g.is_enabled(nid):
            continue
        if g.node_kind(nid) != "section_entrance":
            continue
        if str(g.node_section(nid) or "").strip().upper() == sec:
            return nid
    return None


def merge_paths(path_a: List[str], path_b: List[str]) -> List[str]:
    if not path_a:
        return list(path_b)
    if not path_b:
        return list(path_a)
    if path_a[-1] == path_b[0]:
        return path_a + path_b[1:]
    return path_a + path_b


def plan_via_section_entrance(
    g: NavGraph,
    *,
    starts: List[Tuple[str, float]],
    goals: List[Tuple[str, float]],
    section: str,
    astar_fn,
    dest_section: str,
    wheelchair: bool,
    preferences,
    allow_transfers: bool = True,
    eligible_transfer_groups=None,
) -> Optional[List[str]]:
    """Corridor ring to ``corridor_{section}``, then bowl path to goal."""
    entrance_id = find_section_corridor_entrance(g, section)
    if not entrance_id:
        print(f"[nav_graph] No section_entrance for section {section}")
        return None

    best: Optional[List[str]] = None
    best_cost = float("inf")

    for start_id, attach_d in starts:
        leg1 = astar_fn(
            g,
            start_id,
            entrance_id,
            wheelchair=wheelchair,
            preferences=preferences,
            dest_section=dest_section,
            corridor_only=True,
            allow_transfers=allow_transfers,
            eligible_transfer_groups=eligible_transfer_groups,
        )
        if not leg1:
            print(
                f"[nav_debug] two-phase corridor_only failed "
                f"{start_id} ({g.node_kind(start_id) or '-'}) -> {entrance_id} "
                f"(bowl_start={is_bowl_zone_node(g, start_id)})"
            )
            continue
        path1, cost1 = leg1
        # Prefer nearest attach — graph cost alone picks a distant outside node.
        total1 = cost1 + float(attach_d) * 1.5

        for goal_id, _gd in goals:
            if goal_id == entrance_id:
                combined = path1
                total = total1
            else:
                leg2 = astar_fn(
                    g,
                    entrance_id,
                    goal_id,
                    wheelchair=wheelchair,
                    preferences=preferences,
                    # Bowl leg: entrance is the section bottleneck — do not
                    # penalize neighboring section labels on stairs (O at P fork).
                    dest_section="",
                    corridor_only=False,
                    allow_transfers=allow_transfers,
                    eligible_transfer_groups=eligible_transfer_groups,
                )
                if not leg2:
                    continue
                path2, cost2 = leg2
                combined = merge_paths(path1, path2)
                total = total1 + cost2

            if total < best_cost:
                best_cost = total
                best = combined

    if best:
        print(
            f"[nav_graph] two-phase route via {entrance_id} "
            f"({len(best)} nodes, cost={best_cost:.1f}, "
            f"wheelchair={bool(wheelchair)})"
        )
    else:
        print(
            f"[nav_debug] two-phase produced no path "
            f"starts={[s for s, _d in starts]} -> {entrance_id}"
        )
    return best
