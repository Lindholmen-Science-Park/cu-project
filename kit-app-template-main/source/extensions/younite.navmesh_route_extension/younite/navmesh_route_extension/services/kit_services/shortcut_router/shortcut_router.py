"""``ShortcutRouter`` — load config, scan USD, pick best shortcut hop chain."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .config_io import load_shortcuts_config_dict
from .constants import (
    CROSS_FLOOR_COMPARE_DY_CM,
    DEFAULT_WALK_CM_PER_SEC,
    LOG_PREFIX,
    MAX_SHORTCUT_GRAPH_NAVMESH_CONFIRMS,
    SHORTCUT_SLACK_FRACTION,
)
from .plan_helpers import (
    effective_hop_leg_cm,
    estimate_hop_total_cm,
    plan_from_graph_candidate,
)
from .groups import build_shortcut_groups
from .types import (
    ShortcutChainPlan,
    ShortcutGroup,
    ShortcutNode,
    ShortcutPlan,
    Vec3,
    WalkLenFn,
)
from .usd_scan import scan_navshortcut_node_positions
from .vertical_filters import hop_floor_mismatch, skip_hop_exit_vertical_backtrack

# (lower_bound, group, entrance, exit, hop_cost_cm)
_Candidate = Tuple[float, ShortcutGroup, ShortcutNode, ShortcutNode, float]


class ShortcutRouter:
    """Loads shortcuts.json + USD positions and answers shortcut queries."""

    def __init__(
        self,
        *,
        config_path: Optional[str] = None,
        walk_cm_per_sec: float = DEFAULT_WALK_CM_PER_SEC,
    ) -> None:
        self._config_path = config_path
        self._walk_cm_per_sec = float(walk_cm_per_sec)
        self._groups: Dict[str, ShortcutGroup] = {}
        self._loaded = False
        self._enabled = True

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

    def is_enabled(self) -> bool:
        return self._enabled

    def reload(self) -> None:
        """Re-read shortcuts.json + re-scan USD positions on next query."""
        self._loaded = False
        self._groups = {}

    def _ensure_loaded(self) -> None:
        if self._loaded and self._groups:
            return
        cfg = load_shortcuts_config_dict(self._config_path)
        if cfg is None:
            self._loaded = True
            self._groups = {}
            return
        positions = scan_navshortcut_node_positions()
        self._groups = build_shortcut_groups(cfg, positions)
        if self._groups:
            self._loaded = True
            node_count = sum(len(g.nodes) for g in self._groups.values())
            print(
                f"{LOG_PREFIX} Loaded {len(self._groups)} groups / "
                f"{node_count} nodes from shortcuts.json"
            )
        else:
            # USD NavShortcuts often are not in stage yet at extension startup;
            # leave _loaded False so the next route query retries the scan.
            self._loaded = False
            if positions:
                print(
                    f"{LOG_PREFIX} No valid shortcut groups after USD scan "
                    f"({len(positions)} prims) — check shortcuts.json edges"
                )
            else:
                print(
                    f"{LOG_PREFIX} Shortcut load deferred — "
                    "NavShortcuts not in stage yet (will retry)"
                )

    def _eligible_groups(self) -> Dict[str, ShortcutGroup]:
        """Shortcut groups allowed for routing — CMS-enabled elevators only."""
        self._ensure_loaded()
        try:
            from younite.cms_extension.elevator_registry import (
                cms_elevators_active,
                get_active_shortcut_group_ids,
            )

            if not cms_elevators_active():
                return {
                    gid: grp
                    for gid, grp in self._groups.items()
                    if str(getattr(grp, "type_", "") or "").strip() != "elevator"
                }
            allowed = get_active_shortcut_group_ids()
            return {
                gid: grp
                for gid, grp in self._groups.items()
                if str(getattr(grp, "type_", "") or "").strip() != "elevator" or gid in allowed
            }
        except Exception:
            return dict(self._groups)

    def get_groups(self) -> List[ShortcutGroup]:
        return list(self._eligible_groups().values())

    def get_node_by_prim(self, prim_path: str) -> Optional[ShortcutNode]:
        for grp in self._eligible_groups().values():
            for n in grp.nodes:
                if n.prim_path == prim_path:
                    return n
        return None

    def get_group(self, group_id: str) -> Optional[ShortcutGroup]:
        return self._eligible_groups().get(group_id)

    def find_best_plan(
        self,
        start: Sequence[float],
        end: Sequence[float],
        walk_len_cm: WalkLenFn,
        *,
        prefer_shortcut: bool = False,
        corridor_section: Optional[str] = None,
        baseline_cm: Optional[float] = None,
        eval_summary: Optional[Dict[str, Any]] = None,
        graph_walk_len_cm: Optional[WalkLenFn] = None,
        max_navmesh_confirms: Optional[int] = None,
        corridor_anchor_ys: Optional[Sequence[float]] = None,
        corridor_graph_dest: Optional[Sequence[float]] = None,
        log_decision: bool = True,
    ) -> Optional[ShortcutPlan]:
        """Pick the cheapest valid shortcut hop on the corridor map, or ``None``.

        **Decision** uses corridor-map graph legs + hop cost vs corridor
        baseline (or direct NavMesh when no baseline). **Compose** verifies
        the graph winner has walkable NavMesh approach/exit legs once; polylines
        are built afterward in ``RouteComposer``.
        """
        if not self._enabled:
            if eval_summary is not None:
                eval_summary.update({
                    "router_enabled": False,
                    "outcome": "router_disabled",
                })
            return None
        self._ensure_loaded()
        groups = self._eligible_groups()
        if not groups:
            if eval_summary is not None:
                eval_summary.update({
                    "router_enabled": True,
                    "groups_loaded": 0,
                    "outcome": "no_groups",
                })
            return None

        is_seat_route = bool(
            corridor_section is not None and str(corridor_section).strip()
        )

        s = (float(start[0]), float(start[1]), float(start[2]))
        e = (float(end[0]), float(end[1]), float(end[2]))
        if corridor_graph_dest is not None:
            g = (
                float(corridor_graph_dest[0]),
                float(corridor_graph_dest[1]),
                float(corridor_graph_dest[2]),
            )
        else:
            g = e
        exit_floor_ref_y: Optional[float] = None
        vertical_goal_y: Optional[float] = None
        if is_seat_route and corridor_graph_dest is not None:
            exit_floor_ref_y = float(g[1])
            vertical_goal_y = float(g[1])

        raw_direct_cm: Optional[float] = None
        dy_cm = abs(float(e[1]) - float(s[1]))
        if prefer_shortcut:
            compare_cm: Optional[float] = None
        elif baseline_cm is not None:
            raw_direct_cm = walk_len_cm(s, e)
            compare_cm = float(baseline_cm)
            if (
                raw_direct_cm is not None
                and math.isfinite(float(raw_direct_cm))
                and dy_cm >= CROSS_FLOOR_COMPARE_DY_CM
                and float(raw_direct_cm) > compare_cm
            ):
                compare_cm = float(raw_direct_cm)
        else:
            compare_cm = walk_len_cm(s, e)
            raw_direct_cm = compare_cm

        best: Optional[ShortcutPlan] = None
        best_feasible: Optional[ShortcutPlan] = None
        if compare_cm is not None:
            best_cost = float(compare_cm) * (1.0 + SHORTCUT_SLACK_FRACTION)
        else:
            best_cost = float("inf")
        min_completed_total: Optional[float] = None
        navmesh_pairs_ok = 0
        evaluated = 0
        groups_evaluated: Set[str] = set()

        candidates: List[_Candidate] = []
        for grp in groups.values():
            hop_cost_cm = (
                grp.traversal_seconds + grp.wait_seconds
            ) * self._walk_cm_per_sec
            for a_id, b_id in grp.edge_iter():
                a = self._find_node(grp, a_id)
                b = self._find_node(grp, b_id)
                if a is None or b is None:
                    continue
                for entrance, exit_ in ((a, b), (b, a)):
                    xz_in = self._xz_dist(s, entrance.pos)
                    xz_out = self._xz_dist(exit_.pos, g)
                    y_align = (
                        0.35 * abs(float(entrance.pos[1]) - s[1])
                        + 0.35 * abs(float(exit_.pos[1]) - g[1])
                    )
                    lower_bound = xz_in + xz_out + hop_cost_cm + y_align
                    candidates.append(
                        (lower_bound, grp, entrance, exit_, hop_cost_cm),
                    )

        eval_order = candidates
        navmesh_cap = (
            max(0, int(max_navmesh_confirms))
            if max_navmesh_confirms is not None
            else MAX_SHORTCUT_GRAPH_NAVMESH_CONFIRMS
        )

        ranked: List[Tuple[float, _Candidate]] = []
        for cand in candidates:
            _lb, grp, entrance, exit_, hop_cost_cm = cand
            if hop_floor_mismatch(
                s,
                e,
                float(entrance.pos[1]),
                float(exit_.pos[1]),
                corridor_anchor_ys=corridor_anchor_ys,
                exit_floor_ref_y=exit_floor_ref_y,
            ):
                continue
            if skip_hop_exit_vertical_backtrack(
                s,
                e,
                exit_.pos,
                prefer_mode=prefer_shortcut,
                apply_landing_y_check=not is_seat_route,
                vertical_goal_y=vertical_goal_y,
            ):
                continue
            if graph_walk_len_cm is None:
                continue
            total_est = estimate_hop_total_cm(
                cand, s, e, graph_walk_len_cm, graph_dest=g,
            )
            ranked.append((total_est, cand))
        ranked.sort(key=lambda row: row[0])

        compare_label = (
            "walk_compare"
            if (
                baseline_cm is not None
                and raw_direct_cm is not None
                and dy_cm >= CROSS_FLOOR_COMPARE_DY_CM
                and float(raw_direct_cm) > float(baseline_cm)
            )
            else (
                "baseline"
                if baseline_cm is not None
                else ("direct" if compare_cm is not None else "prefer")
            )
        )

        graph_winner: Optional[_Candidate] = None
        graph_winner_total: Optional[float] = None
        if ranked:
            min_completed_total = ranked[0][0]
            groups_evaluated = {ranked[0][1][1].group_id}

        for total_est, cand in ranked:
            if prefer_shortcut or total_est < best_cost:
                graph_winner = cand
                graph_winner_total = total_est
                groups_evaluated = {cand[1].group_id}
                break

        if graph_winner is None or graph_walk_len_cm is None:
            pass
        elif navmesh_cap == 0:
            _lb, grp, entrance, exit_, _hop = graph_winner
            best = plan_from_graph_candidate(
                graph_winner, s, e, graph_walk_len_cm, graph_dest=g,
            )
            best_feasible = best
            min_completed_total = graph_winner_total
            groups_evaluated = {grp.group_id}
        else:
            _lb, grp, entrance, exit_, _hop = graph_winner
            evaluated = 1
            groups_evaluated = {grp.group_id}
            walk_in = walk_len_cm(s, entrance.pos)
            walk_out = walk_len_cm(exit_.pos, e)
            if walk_in is not None and walk_out is not None:
                navmesh_pairs_ok = 1
                best = plan_from_graph_candidate(
                    graph_winner, s, e, graph_walk_len_cm, graph_dest=g,
                )
                best_feasible = best
                min_completed_total = graph_winner_total
            else:
                min_completed_total = graph_winner_total
                if log_decision:
                    print(
                        f"{LOG_PREFIX} graph winner not walkable on NavMesh "
                        f"({grp.group_id} {entrance.node_id}->{exit_.node_id}) "
                        f"— falling back to corridor walk"
                    )

        if graph_winner is not None and log_decision and navmesh_cap > 0:
            print(
                f"{LOG_PREFIX} graph pick: {len(ranked)} candidates, "
                f"winner verified on NavMesh={navmesh_pairs_ok == 1}"
            )
        elif graph_winner is not None and log_decision and navmesh_cap == 0:
            print(
                f"{LOG_PREFIX} graph pick: {len(ranked)} candidates (probe only)"
            )

        if best is not None and log_decision:
            h = best.hop
            ride_cm = best.total_cost_cm - best.walk_to_entrance_cm - best.walk_from_exit_cm
            cmp_s = (
                f"{compare_label}={compare_cm:.0f}"
                if compare_cm is not None
                else "inf(prefer_shortcut)"
            )
            mode = "prefer" if compare_cm is None else "graph_beat"
            print(
                f"{LOG_PREFIX} shortcut wins: "
                f"group={h.group_id} {h.from_node.node_id}->{h.to_node.node_id} "
                f"walk_in~={best.walk_to_entrance_cm:.0f} ride_equiv={ride_cm:.0f} "
                f"walk_out~={best.walk_from_exit_cm:.0f} "
                f"shortcut_total~={best.total_cost_cm:.0f} cm vs {cmp_s} cm "
                f"({mode})"
            )
        elif log_decision:
            cmp_s = (
                f"{compare_label}={compare_cm:.0f}"
                if compare_cm is not None
                else "None (no direct navmesh / prefer_shortcut)"
            )
            if min_completed_total is not None:
                delta = (
                    min_completed_total - float(compare_cm)
                    if compare_cm is not None
                    else None
                )
                delta_s = f" delta={delta:+.0f} cm (graph est)" if delta is not None else ""
                print(
                    f"{LOG_PREFIX} no shortcut beats {compare_label}: "
                    f"{cmp_s} best_graph_hop~={min_completed_total:.0f} cm"
                    f"{delta_s} (graph_hops={len(ranked)}, "
                    f"navmesh_verifies={evaluated}/{navmesh_cap}, "
                    f"best_group={sorted(groups_evaluated)})"
                )
            else:
                print(
                    f"{LOG_PREFIX} no shortcut beats {compare_label}: "
                    f"{cmp_s} — no graph hop under threshold "
                    f"(graph_hops={len(ranked)}, "
                    f"navmesh_verifies={evaluated}/{navmesh_cap})"
                )

        if eval_summary is not None:
            _fill_eval_summary(
                eval_summary,
                direct_cm=raw_direct_cm,
                baseline_cm=baseline_cm,
                compare_threshold_cm=compare_cm,
                compare_label=compare_label,
                best_cost=best_cost,
                prefer_shortcut=prefer_shortcut,
                best=best,
                best_feasible=best_feasible,
                min_completed_total=min_completed_total,
                groups_evaluated=sorted(groups_evaluated),
                navmesh_confirms=evaluated,
                candidate_count=len(eval_order),
                navmesh_pairs_ok=navmesh_pairs_ok,
                graph_candidates=len(ranked),
            )

        return best

    def find_best_chained_plan(
        self,
        start: Sequence[float],
        end: Sequence[float],
        walk_len_cm: WalkLenFn,
        *,
        prefer_shortcut: bool = False,
        corridor_section: Optional[str] = None,
        baseline_cm: Optional[float] = None,
        chain_baseline_cm: Optional[float] = None,
        graph_walk_len_cm: Optional[WalkLenFn] = None,
        route_graph_walk_len_cm: Optional[WalkLenFn] = None,
        branch_graph_walk_len_cm: Optional[WalkLenFn] = None,
        corridor_anchor_ys: Optional[Sequence[float]] = None,
        corridor_graph_dest: Optional[Sequence[float]] = None,
        route_terminal: Optional[Sequence[float]] = None,
        resolved_vias: Optional[Sequence[Sequence[float]]] = None,
        eval_summary: Optional[Dict[str, Any]] = None,
        max_navmesh_confirms: Optional[int] = None,
        log_decision: bool = True,
    ) -> Optional[ShortcutChainPlan]:
        """Up to two hops: ring join lift, then optional branch lift (e.g. elevator_2).

        ``end`` is the hop-1 evaluation target (main-ring join — first corridor
        via; seat uses ``plan_ring_connect_vias``, POI uses
        ``plan_route_to_position`` to the POI).  ``route_terminal`` is the full
        corridor end (e.g. ``nav_waypoint_P``) for hop-2 and chain totals on
        seats; defaults to ``end`` for single-hop POI / quiet zone / exit.
        """
        plan1 = self.find_best_plan(
            start,
            end,
            walk_len_cm,
            prefer_shortcut=prefer_shortcut,
            corridor_section=corridor_section,
            baseline_cm=baseline_cm,
            graph_walk_len_cm=graph_walk_len_cm,
            corridor_anchor_ys=corridor_anchor_ys,
            corridor_graph_dest=corridor_graph_dest,
            max_navmesh_confirms=max_navmesh_confirms,
            eval_summary=eval_summary,
            log_decision=log_decision,
        )
        if plan1 is None:
            return None

        sec = str(corridor_section).strip() if corridor_section else ""
        branch_vias: List[Vec3] = []
        branch_join: Optional[Vec3] = None
        branch_anchors: Optional[List[float]] = None
        if sec and resolved_vias and branch_graph_walk_len_cm is not None:
            try:
                from ..route_measure.corridor_graph_estimate import (
                    corridor_branch_anchor_ys,
                    corridor_branch_join_dest,
                    split_corridor_vias_ring_branch,
                )

                _ring, branch_vias_raw = split_corridor_vias_ring_branch(resolved_vias)
                branch_vias = [
                    (float(p[0]), float(p[1]), float(p[2])) for p in branch_vias_raw
                ]
                branch_join = corridor_branch_join_dest(branch_vias)
                branch_anchors = corridor_branch_anchor_ys(branch_vias)
            except Exception:
                branch_vias = []

        if not branch_vias or branch_join is None:
            chain = ShortcutChainPlan(hops=[plan1], total_cost_cm=plan1.total_cost_cm)
            if eval_summary is not None:
                eval_summary["chain_hops"] = 1
            return chain

        start2 = plan1.hop.to_node.pos
        if route_terminal is not None:
            end_pt: Vec3 = (
                float(route_terminal[0]),
                float(route_terminal[1]),
                float(route_terminal[2]),
            )
        else:
            end_pt = (float(end[0]), float(end[1]), float(end[2]))
        hop2_baseline: Optional[float] = None
        to_join = effective_hop_leg_cm(start2, branch_join, branch_graph_walk_len_cm)
        to_end = effective_hop_leg_cm(branch_join, end_pt, branch_graph_walk_len_cm)
        if to_join is not None and to_end is not None:
            hop2_baseline = float(to_join) + float(to_end)

        plan2 = self.find_best_plan(
            start2,
            end_pt,
            walk_len_cm,
            prefer_shortcut=prefer_shortcut,
            corridor_section=corridor_section,
            baseline_cm=hop2_baseline,
            graph_walk_len_cm=branch_graph_walk_len_cm,
            corridor_anchor_ys=branch_anchors,
            corridor_graph_dest=branch_join,
            max_navmesh_confirms=max_navmesh_confirms,
            log_decision=False,
        )

        if prefer_shortcut:
            compare_cm: Optional[float] = None
        elif chain_baseline_cm is not None:
            compare_cm = float(chain_baseline_cm)
        elif baseline_cm is not None:
            compare_cm = float(baseline_cm)
        else:
            compare_cm = walk_len_cm(
                (float(start[0]), float(start[1]), float(start[2])),
                end_pt,
            )

        if compare_cm is not None:
            chain_threshold = float(compare_cm) * (1.0 + SHORTCUT_SLACK_FRACTION)
        else:
            chain_threshold = float("inf")

        single_total = float(plan1.total_cost_cm)
        rest_graph_fn = graph_walk_len_cm
        if route_terminal is not None and route_graph_walk_len_cm is not None:
            rest_graph_fn = route_graph_walk_len_cm
        if rest_graph_fn is not None:
            rest = effective_hop_leg_cm(start2, end_pt, rest_graph_fn)
            if rest is not None:
                single_total += float(rest)

        chain_total: Optional[float] = None
        if plan2 is not None:
            chain_total = float(plan1.total_cost_cm) + float(plan2.total_cost_cm)

        use_chain = (
            plan2 is not None
            and chain_total is not None
            and (prefer_shortcut or chain_total < chain_threshold)
            and chain_total + 1e-6 < single_total
        )

        if use_chain and plan2 is not None:
            chain = ShortcutChainPlan(
                hops=[plan1, plan2],
                total_cost_cm=float(chain_total),
            )
            if log_decision:
                print(
                    f"{LOG_PREFIX} chain wins: 2 hops "
                    f"hop1={plan1.hop.group_id} {plan1.hop.from_node.node_id}->"
                    f"{plan1.hop.to_node.node_id} "
                    f"hop2={plan2.hop.group_id} {plan2.hop.from_node.node_id}->"
                    f"{plan2.hop.to_node.node_id} "
                    f"chain_total~={chain.total_cost_cm:.0f} cm vs "
                    f"single~={single_total:.0f} cm"
                )
        else:
            chain = ShortcutChainPlan(hops=[plan1], total_cost_cm=plan1.total_cost_cm)
            if log_decision and plan2 is not None and chain_total is not None:
                print(
                    f"{LOG_PREFIX} chain: single hop kept "
                    f"(single~={single_total:.0f} cm vs chain~={chain_total:.0f} cm)"
                )

        if eval_summary is not None:
            eval_summary["chain_hops"] = len(chain.hops)
            if len(chain.hops) > 1 and plan2 is not None:
                eval_summary["chosen_plan_detail"] = (
                    f"{_plan_detail(plan1)} + {_plan_detail(plan2)}"
                )
        return chain

    @staticmethod
    def _xz_dist(a: Sequence[float], b: Sequence[float]) -> float:
        dx = float(a[0]) - float(b[0])
        dz = float(a[2]) - float(b[2])
        return (dx * dx + dz * dz) ** 0.5

    @staticmethod
    def _find_node(grp: ShortcutGroup, node_id: str) -> Optional[ShortcutNode]:
        for n in grp.nodes:
            if n.node_id == node_id:
                return n
        return None


def _plan_detail(plan: Optional[ShortcutPlan]) -> Optional[str]:
    if plan is None:
        return None
    h = plan.hop
    ride = plan.total_cost_cm - plan.walk_to_entrance_cm - plan.walk_from_exit_cm
    return (
        f"{h.group_id} {h.from_node.node_id}->{h.to_node.node_id} "
        f"walk_in={plan.walk_to_entrance_cm:.0f} ride_equiv={ride:.0f} "
        f"walk_out={plan.walk_from_exit_cm:.0f} total={plan.total_cost_cm:.0f} cm"
    )


def _fill_eval_summary(
    summary: Dict[str, Any],
    *,
    direct_cm: Optional[float],
    baseline_cm: Optional[float],
    compare_threshold_cm: Optional[float],
    compare_label: str,
    best_cost: float,
    prefer_shortcut: bool,
    best: Optional[ShortcutPlan],
    best_feasible: Optional[ShortcutPlan],
    min_completed_total: Optional[float],
    groups_evaluated: List[str],
    navmesh_confirms: int,
    candidate_count: int,
    navmesh_pairs_ok: int,
    graph_candidates: int,
) -> None:
    summary.update({
        "router_enabled": True,
        "prefer_shortcut": bool(prefer_shortcut),
        "direct_cm": direct_cm,
        "baseline_cm": baseline_cm,
        "compare_cm": compare_threshold_cm,
        "compare_label": compare_label,
        "beat_threshold_cm": None if prefer_shortcut else best_cost,
        "best_feasible_hop_total_cm": min_completed_total,
        "best_feasible_hop_detail": _plan_detail(best_feasible),
        "chosen_plan_detail": _plan_detail(best),
        "groups_evaluated": groups_evaluated,
        "navmesh_confirms": int(navmesh_confirms),
        "candidate_count": candidate_count,
        "navmesh_hop_pairs_ok": navmesh_pairs_ok,
        "graph_candidates": int(graph_candidates),
    })
    if best is not None:
        summary["outcome"] = "lift_chosen"
        summary["reject_reason"] = None
    elif min_completed_total is not None and compare_threshold_cm is not None:
        summary["outcome"] = "walk_wins_strict"
        delta = float(min_completed_total) - float(compare_threshold_cm)
        summary["reject_reason"] = (
            f"best feasible hop {min_completed_total:.0f} cm is {delta:+.0f} cm vs "
            f"{compare_label} {compare_threshold_cm:.0f} cm (strict beat required)"
        )
    elif min_completed_total is not None:
        summary["outcome"] = "walk_wins_strict"
        summary["reject_reason"] = (
            f"best feasible hop {min_completed_total:.0f} cm but no direct/baseline to beat"
        )
    elif navmesh_pairs_ok == 0 and graph_candidates > 0:
        summary["outcome"] = "no_feasible_hop"
        summary["reject_reason"] = (
            "graph winner not walkable on NavMesh (approach or exit leg failed)"
        )
    else:
        summary["outcome"] = "no_feasible_hop"
        summary["reject_reason"] = "no complete hop evaluated"
