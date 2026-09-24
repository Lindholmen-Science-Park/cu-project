"""Elevator / shortcut hops via ``transfer:*`` nodes on the unified graph."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Set, Tuple

from ..shortcut_router.config_io import load_shortcuts_config_dict
from ..shortcut_router.constants import SHORTCUT_SLACK_FRACTION
from ..shortcut_router.plan_helpers import effective_hop_leg_m, make_shortcut_plan
from ..shortcut_router.types import ShortcutChainPlan, ShortcutNode, ShortcutPlan, Vec3, WalkLenFn
from .edge_costs import edge_traversal_cost
from .loader import NavGraph, Point, load_navigation_graph
from .planner import PlannerPreferences, _policy_multiplier, plan_graph_path_ids

TRANSFER_PREFIX = "transfer:"
LOG_PREFIX = "[transfer_plan]"


def transfer_group_id(node_id: str) -> Optional[str]:
    if not str(node_id or "").startswith(TRANSFER_PREFIX):
        return None
    parts = str(node_id).split(":")
    return parts[1] if len(parts) >= 3 else None


def eligible_transfer_groups_for_planning() -> Optional[Set[str]]:
    """CMS elevator filter — ``None`` when CMS is not active (all transfers allowed)."""
    try:
        from younite.cms_extension.elevator_registry import (
            cms_elevators_active,
            get_active_shortcut_group_ids,
        )

        if not cms_elevators_active():
            return set()
        return set(get_active_shortcut_group_ids())
    except Exception:
        return None


def graph_has_transfer_nodes(g: NavGraph) -> bool:
    for nid in g.nodes:
        if str(nid).startswith(TRANSFER_PREFIX) and g.is_enabled(nid):
            return True
    return False


def _conn_between(g: NavGraph, src: str, dst: str) -> Optional[dict]:
    for conn in g.adj.get(src, []):
        if str(conn.get("id") or "") == dst:
            return conn
    return None


def _path_graph_cost(
    g: NavGraph,
    path_ids: List[str],
    *,
    prefs: PlannerPreferences,
    dest_section: str,
    wheelchair: bool = False,
) -> float:
    total = 0.0
    for i in range(len(path_ids) - 1):
        conn = _conn_between(g, path_ids[i], path_ids[i + 1])
        if conn is None:
            return float("inf")
        ctype = str(conn.get("type") or "walk")
        total += edge_traversal_cost(
            g,
            path_ids[i],
            conn,
            dest_section=dest_section,
            policy_mult=_policy_multiplier(ctype, prefs),
            wheelchair=wheelchair,
        )
    return total


def _path_corridor_vias(g: NavGraph, path_ids: List[str]) -> List[Point]:
    """Walk via positions before the first transfer node."""
    vias: List[Point] = []
    for nid in path_ids:
        if str(nid).startswith(TRANSFER_PREFIX):
            break
        pt = g.node_pos(nid)
        if pt is not None:
            vias.append((float(pt[0]), float(pt[1]), float(pt[2])))
    if len(vias) > 1:
        return vias[1:]
    return vias


def _ring_stitch_vias(
    g: NavGraph,
    path_ids: List[str],
    section: str,
) -> List[Point]:
    """Ring-phase stitch vias only (trim bowl crawl; NavMesh tail covers seating)."""
    from .via_utils import compact_stitch_vias, path_ids_for_stitch

    sec = str(section or "").strip().upper()
    ids = path_ids_for_stitch(
        path_ids,
        g,
        corridor_section=sec,
        ring_only_stitch=True,
    )
    vias: List[Point] = []
    for nid in ids:
        pt = g.node_pos(nid)
        if pt is not None:
            vias.append((float(pt[0]), float(pt[1]), float(pt[2])))
    vias = compact_stitch_vias(vias)
    if len(vias) > 1:
        return vias[1:]
    return vias


def _shortcut_node_from_graph(g: NavGraph, node_id: str) -> ShortcutNode:
    raw = g.nodes.get(node_id) or {}
    pos = g.node_pos(node_id) or (0.0, 0.0, 0.0)
    return ShortcutNode(
        group_id=str(raw.get("shortcutGroup") or transfer_group_id(node_id) or ""),
        node_id=str(raw.get("shortcutNode") or node_id.split(":")[-1]),
        type_=str(raw.get("shortcutType") or "elevator"),
        prim_path=str(raw.get("primPath") or ""),
        label=str(raw.get("labelEn") or ""),
        i18n_key=raw.get("i18nKey"),
        pos=(float(pos[0]), float(pos[1]), float(pos[2])),
    )


def _load_group_traversal_seconds() -> Dict[str, float]:
    out: Dict[str, float] = {}
    cfg = load_shortcuts_config_dict()
    if not cfg:
        return out
    for grp in cfg.get("groups") or []:
        gid = str(grp.get("id") or "").strip()
        if gid:
            out[gid] = float(grp.get("traversalSeconds") or 0.0)
    return out


def _extract_transfer_hops(g: NavGraph, path_ids: List[str]) -> List[Tuple[str, str, str]]:
    """Return (group_id, from_nid, to_nid) for each elevator ride on the path."""
    hops: List[Tuple[str, str, str]] = []
    i = 0
    while i < len(path_ids) - 1:
        a, b = path_ids[i], path_ids[i + 1]
        conn = _conn_between(g, a, b)
        if conn is None or str(conn.get("type") or "") != "transfer":
            i += 1
            continue
        group = transfer_group_id(a) or transfer_group_id(b)
        if not group:
            i += 1
            continue
        from_nid = a
        to_nid = b
        j = i + 1
        while j < len(path_ids) - 1:
            nxt_conn = _conn_between(g, path_ids[j], path_ids[j + 1])
            if (
                nxt_conn is not None
                and str(nxt_conn.get("type") or "") == "transfer"
                and transfer_group_id(path_ids[j + 1]) == group
            ):
                to_nid = path_ids[j + 1]
                j += 1
            else:
                break
        hops.append((group, from_nid, to_nid))
        i = j
    return hops


def build_chain_from_path(
    g: NavGraph,
    path_ids: List[str],
    start: Point,
    graph_end: Point,
    walk_len_m: WalkLenFn,
) -> Optional[ShortcutChainPlan]:
    hops = _extract_transfer_hops(g, path_ids)
    if not hops:
        return None

    traversal_by_group = _load_group_traversal_seconds()
    plans: List[ShortcutPlan] = []
    total = 0.0
    prev_exit: Optional[Vec3] = None

    for idx, (group_id, from_nid, to_nid) in enumerate(hops):
        entrance = _shortcut_node_from_graph(g, from_nid)
        exit_ = _shortcut_node_from_graph(g, to_nid)
        conn = _conn_between(g, from_nid, to_nid)
        hop_cost = float(conn.get("cost") or 0.0) if conn else 0.0

        if idx == 0:
            walk_in = effective_hop_leg_m(start, entrance.pos, walk_len_m)
        elif prev_exit is not None:
            walk_in = effective_hop_leg_m(prev_exit, entrance.pos, walk_len_m)
        else:
            walk_in = effective_hop_leg_m(start, entrance.pos, walk_len_m)

        if idx == len(hops) - 1:
            walk_out = effective_hop_leg_m(exit_.pos, graph_end, walk_len_m)
        else:
            walk_out = 0.0

        from ..shortcut_router.types import ShortcutGroup

        grp = ShortcutGroup(
            group_id=group_id,
            type_=entrance.type_,
            label=entrance.label,
            i18n_key=entrance.i18n_key,
            traversal_seconds=traversal_by_group.get(group_id, 0.0),
            wait_seconds=0.0,
            edges="all",
            nodes=[entrance, exit_],
        )
        plan = make_shortcut_plan(
            grp,
            entrance,
            exit_,
            walk_in_m=walk_in,
            walk_out_m=walk_out,
            hop_cost_m=hop_cost,
        )
        plans.append(plan)
        total += plan.total_cost_m
        prev_exit = exit_.pos

    if not plans:
        return None
    return ShortcutChainPlan(hops=plans, total_cost_m=total)


def evaluate_graph_shortcut_chain(
    start: Point,
    graph_end: Point,
    walk_len_m: WalkLenFn,
    *,
    corridor_section: Optional[str] = None,
    dest_pos: Optional[Point] = None,
    target_seat_id: Optional[str] = None,
    prefer_shortcut: bool = False,
    wheelchair: bool = False,
    walk_vias_preset: Optional[List[Point]] = None,
    log_decision: bool = True,
) -> Tuple[Optional[ShortcutChainPlan], List[Point]]:
    """Pick walk vias + optional elevator chain from the unified navigation graph."""
    g = load_navigation_graph()
    if g is None or not graph_has_transfer_nodes(g):
        return None, list(walk_vias_preset or [])

    sec = str(corridor_section or "").strip().upper()
    route_dest = dest_pos or graph_end
    eligible = eligible_transfer_groups_for_planning()
    if eligible is not None and not eligible:
        return None, list(walk_vias_preset or [])

    prefs_base = PlannerPreferences()
    prefs_lift = PlannerPreferences(
        prefer_elevators=prefer_shortcut,
    )

    # Ring-only baseline for cost — never expand stitch vias through the bowl.
    walk_path = plan_graph_path_ids(
        start,
        graph_end,
        target_section=sec or None,
        target_seat_id=None,
        wheelchair=wheelchair,
        preferences=prefs_base,
        graph=g,
        allow_transfers=False,
        ring_destination=True,
        log_plan=False,
    )
    walk_vias = list(walk_vias_preset or [])
    if not walk_vias and walk_path:
        walk_vias = _ring_stitch_vias(g, walk_path, sec)

    transfer_path = plan_graph_path_ids(
        start,
        route_dest,
        target_section=sec or None,
        target_seat_id=target_seat_id,
        wheelchair=wheelchair,
        preferences=prefs_lift,
        graph=g,
        allow_transfers=True,
        eligible_transfer_groups=eligible,
        log_plan=False,
    )
    if not transfer_path or not _extract_transfer_hops(g, transfer_path):
        return None, walk_vias

    walk_cost = (
        _path_graph_cost(
            g, walk_path, prefs=prefs_base, dest_section=sec, wheelchair=wheelchair,
        )
        if walk_path
        else float("inf")
    )
    transfer_cost = _path_graph_cost(
        g, transfer_path, prefs=prefs_lift, dest_section=sec, wheelchair=wheelchair,
    )

    use_transfer = prefer_shortcut
    if not use_transfer:
        slack = 1.0 - max(0.0, min(1.0, SHORTCUT_SLACK_FRACTION))
        use_transfer = transfer_cost < walk_cost * slack

    if not use_transfer:
        if log_decision:
            print(
                f"{LOG_PREFIX} walk wins "
                f"(walk={walk_cost:.1f} m vs transfer={transfer_cost:.1f} m)"
            )
        return None, walk_vias

    chain = build_chain_from_path(g, transfer_path, start, graph_end, walk_len_m)
    if chain is None or not chain.hops:
        return None, walk_vias

    transfer_vias = _path_corridor_vias(g, transfer_path)
    if transfer_vias:
        # Pre-elevator ring walk only; preset ring vias are replaced when lift wins.
        walk_vias = transfer_vias

    if log_decision:
        hop_desc = " → ".join(
            f"{h.hop.group_id}:{h.hop.from_node.node_id}->{h.hop.to_node.node_id}"
            for h in chain.hops
        )
        print(
            f"{LOG_PREFIX} transfer path chosen ({hop_desc}) "
            f"cost={chain.total_cost_m:.1f} m (walk baseline={walk_cost:.1f} m)"
        )
    return chain, walk_vias
