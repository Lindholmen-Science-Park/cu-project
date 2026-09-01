"""Dev compare logging: corridor-graph estimates vs NavMesh compose."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .constants import DEFAULT_WALK_SPEED_M_PER_S
from .corridor_graph_constants import COMPARE_LOG_PREFIX, POI_NAV_ROUTE_IDS, Point
from .graph_estimate_context import prepare_graph_context
from .graph_estimators import estimate_graph_for_positions, estimate_graph_to_seat
from .graph_navmesh_probe import probe_shortcut_evaluation


def _chain_plan_detail(chain) -> Optional[str]:
    if chain is None or not getattr(chain, "hops", None):
        return None
    parts = []
    for plan in chain.hops:
        h = plan.hop
        parts.append(
            f"{h.group_id} {h.from_node.node_id}->{h.to_node.node_id} "
            f"total={plan.total_cost_cm:.0f} cm"
        )
    return " + ".join(parts) if parts else None


def _resolve_corridor_vias_for_probe(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    stage=None,
) -> Optional[List[Point]]:
    """Match shared corridor graph resolution (terminal waypoint, not seat prim)."""
    from .corridor_shortcut_plan import (
        corridor_graph_end_point,
        resolve_corridor_vias_for_graph,
    )

    graph_end = corridor_graph_end_point(
        dest_pos,
        corridor_section=corridor_section,
        stage=stage,
    )
    return resolve_corridor_vias_for_graph(
        player_pos,
        graph_end,
        corridor_section=corridor_section,
        stage=stage,
        dest_pos=dest_pos,
    )


def _format_shortcut_compare_lines(
    shortcut_summary: Dict[str, Any],
    *,
    route_used_shortcut: bool,
    shortcut_eval_always: bool = False,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
) -> List[str]:
    lines: List[str] = []
    prefix = COMPARE_LOG_PREFIX

    if not shortcut_summary.get("shortcuts_enabled"):
        lines.append(f"{prefix}   enabled=no  outcome=shortcuts disabled")
        lines.append(
            f"{prefix}   composed_route_used_lift={route_used_shortcut} "
            f"(dev: turn route shortcuts back ON to evaluate lifts)"
        )
        return lines

    dy = float(shortcut_summary.get("delta_y_cm") or 0.0)
    lines.append(f"{prefix}   enabled=yes  prefer={shortcut_summary.get('prefer_shortcuts')}")
    lines.append(f"{prefix}   |dY|={dy:.0f} cm")

    if shortcut_eval_always:
        lines.append(
            f"{prefix}   compose_shortcut_eval_always=yes "
            f"(seat_nav / poi_nav / quiet_zone_nav — same-tier skip bypassed)"
        )
    elif shortcut_summary.get("composer_same_tier_skip"):
        tier = shortcut_summary.get("composer_tier_cut_cm")
        lines.append(
            f"{prefix}   composer_same_tier_skip=yes (|dY| < tier_cut={tier:.0f} cm) "
            f"— RouteComposer may skip ShortcutRouter pre-pass"
        )
    else:
        lines.append(f"{prefix}   composer_same_tier_skip=no")

    direct = shortcut_summary.get("direct_cm")
    baseline = shortcut_summary.get("baseline_cm")
    compare = shortcut_summary.get("compare_cm")
    if baseline is not None:
        lines.append(
            f"{prefix}   corridor_baseline={float(baseline):.0f} cm "
            f"(graph via-chain; compare against this, not point-to-point NavMesh)"
        )
    elif direct is not None:
        lines.append(
            f"{prefix}   direct_navmesh={float(direct):.0f} cm "
            f"({float(direct) / 100.0 / speed_m_per_s:.0f} s walk equiv)"
        )
    else:
        lines.append(f"{prefix}   direct_navmesh=UNREACHABLE")
    if compare is not None and baseline is not None and direct is not None:
        compare_label = str(shortcut_summary.get("compare_label") or "baseline")
        if float(compare) > float(baseline):
            lines.append(
                f"{prefix}   lift_compare={compare_label}={float(compare):.0f} cm "
                f"(cross-floor |dY|; beats flat corridor baseline {float(baseline):.0f} cm)"
            )
        else:
            lines.append(
                f"{prefix}   point_to_point_navmesh={float(direct):.0f} cm "
                f"(not used for lift compare when corridor baseline is set)"
            )

    outcome = str(shortcut_summary.get("outcome") or "?")
    gc = shortcut_summary.get("graph_candidates")
    nc = shortcut_summary.get("navmesh_confirms")
    graph_note = ""
    if gc is not None:
        graph_note = f" graph_candidates={gc} navmesh_confirms={nc}"
    lines.append(
        f"{prefix}   ShortcutRouter probe: outcome={outcome}{graph_note} "
        f"groups={shortcut_summary.get('groups_evaluated')} "
        f"candidates={shortcut_summary.get('candidate_count')}"
    )

    best_feasible = shortcut_summary.get("best_feasible_hop_detail")
    if best_feasible:
        lines.append(f"{prefix}   best_feasible_hop: {best_feasible}")
        bft = shortcut_summary.get("best_feasible_hop_total_cm")
        if bft is not None:
            lines.append(f"{prefix}   best_feasible_hop_total={float(bft):.0f} cm")

    chosen = shortcut_summary.get("chosen_plan_detail")
    if chosen:
        lines.append(f"{prefix}   router_winner: {chosen}")
    else:
        reason = shortcut_summary.get("reject_reason")
        if reason:
            lines.append(f"{prefix}   why_no_lift: {reason}")

    lines.append(
        f"{prefix}   composed_route_used_lift={route_used_shortcut} "
        f"(actual path drawn)"
    )
    if route_used_shortcut and not chosen:
        lines.append(
            f"{prefix}   NOTE: route used lift but strict probe did not — "
            f"corridor vias / compose path may differ from direct probe"
        )
    elif not route_used_shortcut and chosen:
        lines.append(
            f"{prefix}   NOTE: router picked lift but composed route walked — "
            f"check composer same-tier skip or corridor vias"
        )

    return lines


def log_graph_vs_navmesh_comparison(
    *,
    poi_type: str,
    route_id: str,
    xform_id: str,
    player_pos: Point,
    dest_pos: Point,
    graph_fields: Optional[Dict[str, Any]],
    measure: Any,
    via_shortcut: bool = False,
    stage=None,
    shortcuts_enabled: bool = False,
    prefer_shortcuts: bool = False,
    shortcut_eval_always: bool = False,
    stitch_vias: Optional[List[Point]] = None,
    corridor_section: Optional[str] = None,
) -> None:
    """Testing log: navigation-graph estimate vs NavMesh measure (Get directions)."""
    if measure is None:
        return
    if graph_fields is None and stage is not None:
        sec_hint = str(corridor_section or "").strip() or None
        graph_fields = estimate_graph_for_positions(
            stage,
            player_pos,
            dest_pos,
            xform_id,
            corridor_section=sec_hint,
        )

    nav_dist = float(
        getattr(measure, "distance_meters_actual", None)
        or getattr(measure, "distance_meters_base", None)
        or 0.0
    )
    nav_time = float(
        getattr(measure, "estimated_time_seconds_actual", None)
        or getattr(measure, "estimated_time_seconds_base", None)
        or 0.0
    )

    if graph_fields:
        g_dist = float(graph_fields.get("distanceMetersGraph") or 0.0)
        g_time = float(graph_fields.get("estimatedTimeSecondsGraph") or 0.0)
        g_src = graph_fields.get("estimateSource") or "?"
        g_zone = graph_fields.get("corridorZone") or "?"
        g_sec = graph_fields.get("corridorSection") or "?"
        g_lift = bool(graph_fields.get("graphViaShortcutHint"))
        g_lift_cm = float(graph_fields.get("graphLiftHopCm") or 0.0)
    else:
        g_dist = g_time = 0.0
        g_src = g_zone = g_sec = "unavailable"
        g_lift = False
        g_lift_cm = 0.0

    probe_vias: Optional[List[Point]] = stitch_vias
    if probe_vias is None and route_id in POI_NAV_ROUTE_IDS:
        probe_vias = _resolve_corridor_vias_for_probe(
            player_pos, dest_pos, stage=stage,
            corridor_section=corridor_section,
        )

    shortcut_summary = probe_shortcut_evaluation(
        player_pos,
        dest_pos,
        shortcuts_enabled=shortcuts_enabled,
        prefer_shortcuts=prefer_shortcuts,
        via_points=probe_vias,
        stage=stage,
    )
    shortcut_lines = _format_shortcut_compare_lines(
        shortcut_summary,
        route_used_shortcut=via_shortcut,
        shortcut_eval_always=bool(shortcut_eval_always),
    )

    d_dist = nav_dist - g_dist
    d_time = nav_time - g_time
    d_time_min = d_time / 60.0

    lift_hint_line = (
        f"lift_hint=yes (+{g_lift_cm:.0f} cm min-hop from shortcuts.json)"
        if g_lift
        else "lift_hint=no (|dY| below threshold or same floor)"
    )

    body = (
        f"\n{COMPARE_LOG_PREFIX} {'=' * 56}\n"
        f"{COMPARE_LOG_PREFIX} Get directions — {poi_type} / {xform_id or route_id}\n"
        f"{COMPARE_LOG_PREFIX} HARSH (navigation_graph + {lift_hint_line}):\n"
        f"{COMPARE_LOG_PREFIX}   source={g_src} section={g_sec} zone={g_zone}\n"
        f"{COMPARE_LOG_PREFIX}   distance={g_dist:.1f} m  time={g_time:.0f} s "
        f"({g_time / 60.0:.1f} min)\n"
        f"{COMPARE_LOG_PREFIX} ELEVATORS / SHORTCUTS:\n"
    )
    body += "\n".join(shortcut_lines) + "\n"
    try:
        from ..bowl_connectivity.via_enrichment import count_vias_on_bowl_graph

        if stitch_vias:
            bowl_n = count_vias_on_bowl_graph(stitch_vias)
            body += (
                f"{COMPARE_LOG_PREFIX}   bowl_graph_vias={bowl_n} "
                f"(of {len(stitch_vias)} total stitch vias)\n"
            )
    except Exception:
        pass
    body += (
        f"{COMPARE_LOG_PREFIX} NAVMESH (full compose + measure):\n"
        f"{COMPARE_LOG_PREFIX}   distance={nav_dist:.1f} m  time={nav_time:.0f} s "
        f"({nav_time / 60.0:.1f} min)  via_shortcut={via_shortcut}\n"
        f"{COMPARE_LOG_PREFIX} DELTA (navmesh − harsh):\n"
        f"{COMPARE_LOG_PREFIX}   distance={d_dist:+.1f} m  time={d_time:+.0f} s "
        f"({d_time_min:+.1f} min)\n"
        f"{COMPARE_LOG_PREFIX} {'=' * 56}\n"
    )
    print(body)


def log_seat_shortcut_comparison(
    *,
    seat_id: str,
    corridor_section: Optional[str],
    via_waypoint_count: int,
    player_pos: Point,
    dest_pos: Point,
    measure: Any,
    via_shortcut: bool = False,
    stage=None,
    shortcuts_enabled: bool = False,
    prefer_shortcuts: bool = False,
    shortcut_eval_always: bool = False,
    stitch_vias: Optional[List[Point]] = None,
) -> None:
    """Testing log: seat corridor plan + lift probe vs composed NavMesh route."""
    if measure is None:
        return

    nav_dist = float(
        getattr(measure, "distance_meters_actual", None)
        or getattr(measure, "distance_meters_base", None)
        or 0.0
    )
    nav_time = float(
        getattr(measure, "estimated_time_seconds_actual", None)
        or getattr(measure, "estimated_time_seconds_base", None)
        or 0.0
    )

    sec = str(corridor_section or "").strip() or "?"
    graph_fields: Optional[Dict[str, Any]] = None
    guided_plan = None
    try:
        from . import guided_route_cache

        guided_plan = guided_route_cache.get(
            "seat_nav", player_pos, dest_pos,
        )
        if guided_plan is None:
            guided_plan = guided_route_cache.get(
                "seat_nav", "/World/PlayerCharacter", dest_pos,
            )
    except Exception:
        guided_plan = None

    if guided_plan is not None:
        graph_fields = {
            "distanceMetersGraph": guided_plan.graph_distance_m,
            "estimatedTimeSecondsGraph": guided_plan.graph_time_s,
            "corridorSection": guided_plan.corridor_section or sec,
            "graphViaShortcutHint": guided_plan.has_shortcut,
            "graphLiftHopCm": 650.0 * guided_plan.chain_hops if guided_plan.has_shortcut else 0.0,
        }
        shortcut_summary: Dict[str, Any] = {
            "shortcuts_enabled": bool(shortcuts_enabled),
            "prefer_shortcuts": bool(prefer_shortcuts),
            "outcome": "lift_chosen" if guided_plan.has_shortcut else "walk_only",
            "chain_hops": guided_plan.chain_hops,
            "chosen_plan_detail": (
                _chain_plan_detail(guided_plan.chain)
                if guided_plan.chain and guided_plan.chain.hops
                else None
            ),
        }
        if guided_plan.chain and guided_plan.chain.hops:
            h0 = guided_plan.chain.hops[0]
            ride = h0.total_cost_cm - h0.walk_to_entrance_cm - h0.walk_from_exit_cm
            shortcut_summary.update({
                "router_enabled": True,
                "graph_candidates": len(guided_plan.chain.hops),
                "best_feasible_hop_detail": (
                    f"{h0.hop.group_id} {h0.hop.from_node.node_id}->"
                    f"{h0.hop.to_node.node_id} "
                    f"walk_in={h0.walk_to_entrance_cm:.0f} ride_equiv={ride:.0f} "
                    f"walk_out={h0.walk_from_exit_cm:.0f} total={h0.total_cost_cm:.0f} cm"
                ),
            })
    elif stage is not None and sec != "?":
        ctx = prepare_graph_context(stage, player_pos)
        if ctx is not None:
            graph_fields = estimate_graph_to_seat(ctx, dest_pos, sec)

    if guided_plan is None:
        probe_vias = _resolve_corridor_vias_for_probe(
            player_pos,
            dest_pos,
            corridor_section=sec if sec != "?" else None,
            stage=stage,
        )
        shortcut_summary = probe_shortcut_evaluation(
            player_pos,
            dest_pos,
            shortcuts_enabled=shortcuts_enabled,
            prefer_shortcuts=prefer_shortcuts,
            corridor_section=sec if sec != "?" else None,
            via_points=probe_vias,
            stage=stage,
        )
    shortcut_lines = _format_shortcut_compare_lines(
        shortcut_summary,
        route_used_shortcut=via_shortcut,
        shortcut_eval_always=bool(shortcut_eval_always),
    )

    if graph_fields:
        g_dist = float(graph_fields.get("distanceMetersGraph") or 0.0)
        g_time = float(graph_fields.get("estimatedTimeSecondsGraph") or 0.0)
        g_lift = bool(graph_fields.get("graphViaShortcutHint"))
        g_lift_cm = float(graph_fields.get("graphLiftHopCm") or 0.0)
        lift_hint = (
            f"lift_hint=yes (+{g_lift_cm:.0f} cm min-hop)"
            if g_lift
            else "lift_hint=no"
        )
        graph_block = (
            f"{COMPARE_LOG_PREFIX} GRAPH (navigation_graph, {lift_hint}):\n"
            f"{COMPARE_LOG_PREFIX}   section={sec}  distance={g_dist:.1f} m  "
            f"time={g_time:.0f} s ({g_time / 60.0:.1f} min)\n"
        )
    else:
        graph_block = (
            f"{COMPARE_LOG_PREFIX} GRAPH: unavailable (need stage + section)\n"
        )

    body = (
        f"\n{COMPARE_LOG_PREFIX} {'=' * 56}\n"
        f"{COMPARE_LOG_PREFIX} Find my seat — {seat_id or 'seat_nav'}\n"
        f"{graph_block}"
        f"{COMPARE_LOG_PREFIX} CORRIDOR (unified graph section={sec}):\n"
        f"{COMPARE_LOG_PREFIX}   via_waypoints="
        f"{len(guided_plan.resolved_corridor_vias) if guided_plan else via_waypoint_count} "
        f"(ring + section branch; graph baseline for lift compare)\n"
    )
    try:
        from ..bowl_connectivity.via_enrichment import count_vias_on_bowl_graph

        if stitch_vias:
            bowl_n = count_vias_on_bowl_graph(stitch_vias)
            body += (
                f"{COMPARE_LOG_PREFIX}   bowl_graph_vias={bowl_n} "
                f"(of {len(stitch_vias)} total stitch vias)\n"
            )
    except Exception:
        pass
    body += (
        f"{COMPARE_LOG_PREFIX}   navmesh_phase=graph_plan_cached={guided_plan is not None}\n"
        f"{COMPARE_LOG_PREFIX} ELEVATORS / SHORTCUTS:\n"
    )
    body += "\n".join(shortcut_lines) + "\n"
    body += (
        f"{COMPARE_LOG_PREFIX} NAVMESH (stitch along cached graph plan):\n"
        f"{COMPARE_LOG_PREFIX}   distance={nav_dist:.1f} m  time={nav_time:.0f} s "
        f"({nav_time / 60.0:.1f} min)  via_shortcut={via_shortcut}\n"
        f"{COMPARE_LOG_PREFIX} {'=' * 56}\n"
    )
    print(body)
