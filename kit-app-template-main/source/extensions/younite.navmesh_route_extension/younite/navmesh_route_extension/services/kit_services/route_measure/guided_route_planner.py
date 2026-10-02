"""Graph-only guided route planning (corridor + elevators) — phase 1 before NavMesh."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from ..shortcut_router.types import ShortcutChainPlan
from .constants import DEFAULT_WALK_SPEED_M_PER_S
from .corridor_graph_estimate import _active_navmesh_mode, _active_navmesh_override
from .corridor_shortcut_plan import (
    corridor_graph_end_point,
    evaluate_corridor_shortcut_chain,
    navmesh_walk_len_or_inf,
)

Point = Tuple[float, float, float]

# NavMesh leg checks per hop when planning in wheelchair mode (stairs often fail).
_WHEELCHAIR_PLAN_NAVMESH_CONFIRMS = 6


@dataclass
class GuidedRoutePlan:
    """Fixed corridor / elevator decision from the lightweight graph phase."""

    chain: Optional[ShortcutChainPlan] = None
    walk_only_vias: List[Point] = field(default_factory=list)
    corridor_section: Optional[str] = None
    resolved_corridor_vias: List[Point] = field(default_factory=list)
    graph_end: Optional[Point] = None
    has_shortcut: bool = False
    chain_hops: int = 0
    graph_distance_m: float = 0.0
    graph_time_s: float = 0.0
    # Gate vias: NavMesh between every node. Our graph still allows straight edges.
    navmesh_between_nodes: bool = False


def corridor_chain_walkable_on_active_mesh(
    player_pos: Point,
    graph_end: Point,
    walk_vias: List[Point],
    dest_pos: Point,
) -> bool:
    """Spot-check entry + tail on the active NavMesh (not every graph via)."""
    from ....scripts.navmesh_shortest_path import navmesh_path_length_m

    override = _active_navmesh_override()
    terminal = (
        (float(walk_vias[-1][0]), float(walk_vias[-1][1]), float(walk_vias[-1][2]))
        if walk_vias
        else (
            float(graph_end[0]),
            float(graph_end[1]),
            float(graph_end[2]),
        )
    )
    anchors: List[Point] = [
        (float(player_pos[0]), float(player_pos[1]), float(player_pos[2])),
        terminal,
        (float(dest_pos[0]), float(dest_pos[1]), float(dest_pos[2])),
    ]

    for i in range(len(anchors) - 1):
        d = navmesh_path_length_m(
            anchors[i], anchors[i + 1], navmesh_override=override,
        )
        if d is None or d <= 0 or d == float("inf"):
            return False
    return True


def _evaluate_shortcuts(
    player_pos: Point,
    graph_end: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str],
    stage,
    prefer_shortcuts: bool,
    max_navmesh_confirms: Optional[int],
    target_seat_id: Optional[str] = None,
):
    return evaluate_corridor_shortcut_chain(
        player_pos,
        graph_end,
        navmesh_walk_len_or_inf,
        corridor_section=corridor_section,
        stage=stage,
        prefer_shortcut=prefer_shortcuts,
        max_navmesh_confirms=max_navmesh_confirms,
        log_decision=True,
        dest_pos=dest_pos,
        target_seat_id=target_seat_id,
    )


def replan_guided_route_for_wheelchair(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
    stage=None,
    target_seat_id: Optional[str] = None,
) -> Optional[GuidedRoutePlan]:
    """Replan when wheelchair NavMesh stitch fails.

    Same nodemap A* (``wheelchair_accessible`` edges only). Lifts stay
    eligible even if the CU shortcuts toggle is off.
    """
    if _active_navmesh_mode() != "wheelchair":
        return None
    print(
        "[guided_route] Wheelchair phase-2 stitch failed — replanning graph phase "
        "with lift preference"
    )
    return plan_guided_route(
        player_pos,
        dest_pos,
        corridor_section=corridor_section,
        enable_shortcuts=True,
        prefer_shortcuts=True,
        force_lift_eval=True,
        speed_m_per_s=speed_m_per_s,
        stage=stage,
        target_seat_id=target_seat_id,
    )


def plan_guided_route(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    enable_shortcuts: bool = False,
    prefer_shortcuts: bool = False,
    force_lift_eval: bool = False,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
    stage=None,
    target_seat_id: Optional[str] = None,
) -> Optional[GuidedRoutePlan]:
    """Pick corridor vias + elevator chain for guided navigation.

    Walk vias come from ``navigation_graph.json``.  Phase-2 NavMesh adds a
    shortest-path leg from the last via to ``dest_pos`` when needed.
    """
    sec = str(corridor_section).strip() if corridor_section else ""
    graph_end = corridor_graph_end_point(
        dest_pos,
        corridor_section=sec or None,
        stage=stage,
    )

    from ..navigation_graph.nodemap_route import gate_nodemap_enabled, plan_nodemap_route

    if gate_nodemap_enabled():
        route = plan_nodemap_route(
            player_pos,
            dest_pos,
            corridor_section=sec or None,
            target_seat_id=target_seat_id,
            use_gate=True,
        )
        if route is not None and route.start_node == "gate_start":
            walk_vias = list(route.vias)
            print(
                f"[guided_route] Gate nodemap: {len(walk_vias)} vias "
                f"(our elevator chain skipped)"
            )
            return _walk_only_plan(
                player_pos,
                dest_pos,
                graph_end,
                walk_vias,
                sec,
                stage,
                speed_m_per_s,
                navmesh_between_nodes=True,
            )
        print("[guided_route] Gate nodemap missed; using our planner")

    if not enable_shortcuts:
        from ..navigation_graph.nodemap_route import plan_nodemap_route

        route = plan_nodemap_route(
            player_pos,
            dest_pos,
            corridor_section=sec or None,
            target_seat_id=target_seat_id,
        )
        walk_vias = list(route.vias) if route else []
        if sec and walk_vias:
            print(
                f"[guided_route] corridor vias for section {sec}: "
                f"{len(walk_vias)} waypoints → terminal "
                f"(graph phase; NavMesh tail to seat)"
            )
        graph_distance_m = _estimate_walk_graph_m(
            player_pos, graph_end, walk_vias, sec, stage, speed_m_per_s,
        )
        return GuidedRoutePlan(
            chain=None,
            walk_only_vias=walk_vias,
            corridor_section=sec or None,
            resolved_corridor_vias=walk_vias,
            graph_end=graph_end,
            has_shortcut=False,
            chain_hops=0,
            graph_distance_m=graph_distance_m,
            graph_time_s=graph_distance_m / max(speed_m_per_s, 0.1),
        )

    wheelchair = _active_navmesh_mode() == "wheelchair"
    max_confirms = _WHEELCHAIR_PLAN_NAVMESH_CONFIRMS if wheelchair else 0

    if force_lift_eval and wheelchair:
        chain, walk_vias = _evaluate_shortcuts(
            player_pos,
            graph_end,
            dest_pos,
            corridor_section=sec or None,
            stage=stage,
            prefer_shortcuts=True,
            max_navmesh_confirms=max_confirms,
            target_seat_id=target_seat_id,
        )
    else:
        chain, walk_vias = _evaluate_shortcuts(
            player_pos,
            graph_end,
            dest_pos,
            corridor_section=sec or None,
            stage=stage,
            prefer_shortcuts=prefer_shortcuts,
            max_navmesh_confirms=max_confirms,
            target_seat_id=target_seat_id,
        )

    if (
        wheelchair
        and not force_lift_eval
        and (chain is None or not chain.hops)
    ):
        if not corridor_chain_walkable_on_active_mesh(
            player_pos, graph_end, walk_vias, dest_pos,
        ):
            print(
                "[guided_route] Wheelchair: graph walk corridor not on wheelchair "
                "NavMesh — re-evaluating with lift preference"
            )
            chain_lift, walk_vias_lift = _evaluate_shortcuts(
                player_pos,
                graph_end,
                dest_pos,
                corridor_section=sec or None,
                stage=stage,
                prefer_shortcuts=True,
                max_navmesh_confirms=_WHEELCHAIR_PLAN_NAVMESH_CONFIRMS,
                target_seat_id=target_seat_id,
            )
            if chain_lift is not None and chain_lift.hops:
                chain, walk_vias = chain_lift, walk_vias_lift

    if sec and walk_vias:
        print(
            f"[guided_route] corridor vias for section {sec}: "
            f"{len(walk_vias)} waypoints → terminal "
            f"(graph phase; NavMesh tail to seat)"
        )

    if chain is None or not chain.hops:
        return _walk_only_plan(
            player_pos,
            dest_pos,
            graph_end,
            walk_vias,
            sec,
            stage,
            speed_m_per_s,
        )

    graph_distance_m = float(chain.total_cost_m)
    if graph_distance_m <= 0:
        graph_distance_m = _estimate_walk_graph_m(
            player_pos, graph_end, walk_vias, sec, stage, speed_m_per_s,
        )

    return GuidedRoutePlan(
        chain=chain,
        walk_only_vias=[],
        corridor_section=sec or None,
        resolved_corridor_vias=walk_vias,
        graph_end=graph_end,
        has_shortcut=True,
        chain_hops=len(chain.hops),
        graph_distance_m=graph_distance_m,
        graph_time_s=graph_distance_m / max(speed_m_per_s, 0.1),
    )


def _walk_only_plan(
    player_pos: Point,
    dest_pos: Point,
    graph_end: Point,
    walk_vias: List[Point],
    sec: str,
    stage,
    speed_m_per_s: float,
    *,
    navmesh_between_nodes: bool = False,
) -> GuidedRoutePlan:
    graph_distance_m = _estimate_walk_graph_m(
        player_pos, graph_end, walk_vias, sec, stage, speed_m_per_s,
    )
    return GuidedRoutePlan(
        chain=None,
        walk_only_vias=walk_vias,
        corridor_section=sec or None,
        resolved_corridor_vias=walk_vias,
        graph_end=graph_end,
        has_shortcut=False,
        chain_hops=0,
        graph_distance_m=graph_distance_m,
        graph_time_s=graph_distance_m / max(speed_m_per_s, 0.1),
        navmesh_between_nodes=bool(navmesh_between_nodes),
    )


def _estimate_walk_graph_m(
    player_pos: Point,
    graph_end: Point,
    walk_vias: List[Point],
    sec: str,
    stage,
    speed_m_per_s: float,
) -> float:
    if stage is not None and walk_vias:
        try:
            from .corridor_graph_estimate import (
                estimate_graph_corridor_chain_m,
                prepare_graph_context,
            )

            ctx = prepare_graph_context(stage, player_pos, speed_m_per_s=speed_m_per_s)
            if ctx is not None:
                chain = [player_pos] + list(walk_vias) + [graph_end]
                est = estimate_graph_corridor_chain_m(
                    ctx, chain, corridor_section=sec or None,
                )
                if est is not None and est > 0:
                    return float(est)
        except Exception:
            pass
    try:
        from ..navigation_graph.loader import dist_xz

        total = dist_xz(player_pos, graph_end)
        return float(total)
    except Exception:
        dx = float(graph_end[0]) - float(player_pos[0])
        dz = float(graph_end[2]) - float(player_pos[2])
        return (dx * dx + dz * dz) ** 0.5
