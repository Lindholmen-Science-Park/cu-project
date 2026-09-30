"""Single entry point: nodemap attach → A* → via positions for NavMesh stitch."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .arena_rings import outdoor_approach_vias, player_zone
from .loader import NavGraph, Point, load_navigation_graph
from .navmesh_attach import is_outside_arena_bowl
from .nodemap_attach import attach_goal, attach_start
from .planner import (
    PlannerPreferences,
    astar,
    navigation_graph_enabled,
    use_corridor_first,
)
from .section_routing import is_bowl_zone_node, plan_via_section_entrance
from .spatial_index import infer_destination_section
from .via_utils import (
    path_ids_for_seat_stitch,
    path_ids_for_stitch,
    prune_passed_via_points,
    trim_overshoot_path_ids,
)


@dataclass
class NodemapRoute:
    """Graph-phase route: node ids + world via positions."""

    path_ids: List[str]
    vias: List[Point]
    section: str
    start_node: str
    goal_node: str


def _infer_section(
    *,
    corridor_section: Optional[str],
    target_seat_id: Optional[str],
    dest_pos: Point,
    g: NavGraph,
) -> str:
    sec = str(corridor_section or "").strip().upper()
    if sec:
        return sec
    if target_seat_id:
        parts = str(target_seat_id).split("-")
        if parts:
            return parts[0].strip().upper()
    inferred = infer_destination_section(dest_pos, g)
    return str(inferred or "").strip().upper()


def _path_to_vias(
    path_ids: List[str],
    g: NavGraph,
    *,
    section: str = "",
    ring_only_stitch: bool = False,
    seat_stitch: bool = False,
    strip_bowl_nodes: bool = False,
) -> List[Point]:
    if seat_stitch:
        ids = path_ids_for_seat_stitch(
            path_ids, g, corridor_section=section,
        )
    else:
        ids = path_ids_for_stitch(
            path_ids,
            g,
            corridor_section=section,
            ring_only_stitch=ring_only_stitch,
            strip_bowl_nodes=strip_bowl_nodes,
        )
    vias: List[Point] = []
    for nid in ids:
        pt = g.node_pos(nid)
        if pt is not None:
            vias.append((float(pt[0]), float(pt[1]), float(pt[2])))
    return vias


def _plan_astar(
    g: NavGraph,
    starts: List[tuple[str, float]],
    goals: List[tuple[str, float]],
    *,
    section: str,
    corridor_first: bool,
    ring_only: bool,
    target_seat_id: Optional[str],
    wheelchair: bool,
    concourse_only: bool = False,
) -> Optional[List[str]]:
    seat_goal = None if ring_only else target_seat_id
    prefs = PlannerPreferences(
        prefer_elevators=bool(wheelchair),
    )

    if corridor_first and section:
        two_phase = plan_via_section_entrance(
            g,
            starts=starts,
            goals=goals,
            section=section,
            astar_fn=astar,
            dest_section=section,
            wheelchair=wheelchair,
            preferences=prefs,
        )
        if two_phase:
            return two_phase
        print(
            f"[nav_debug] corridor_first requested but two-phase empty "
            f"— falling back to direct A* (section={section})"
        )

    best: Optional[List[str]] = None
    best_cost = float("inf")
    for start_id, sd in starts:
        for goal_id, gd in goals:
            result = astar(
                g,
                start_id,
                goal_id,
                wheelchair=wheelchair,
                preferences=prefs,
                dest_section=section,
                corridor_only=concourse_only,
            )
            if not result:
                continue
            path, cost = result
            total = cost + float(sd) * 1.5 + float(gd) * 0.5
            if total < best_cost:
                best_cost = total
                best = path
    return best


GATE_NODEMAP_SETTING = "/younite/navigation/useGateNodemap"


def gate_nodemap_enabled() -> bool:
    """Dev toggle: Gate API nodes replace navigation_graph.json vias."""
    try:
        import carb

        return bool(carb.settings.get_settings().get(GATE_NODEMAP_SETTING))
    except Exception:
        return False


def _gate_nodemap_route(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str],
    target_seat_id: Optional[str],
    wheelchair: bool,
) -> Optional[NodemapRoute]:
    try:
        from younite.external_wayfinding_extension.gate_nav import gate_vias_for_route
    except Exception as exc:
        print(f"[gate_nav] extension unavailable ({exc}); using our nodemap")
        return None
    try:
        vias = gate_vias_for_route(
            player_pos,
            dest_pos,
            wheelchair=wheelchair,
        )
    except Exception as exc:
        print(f"[gate_nav] request failed ({exc}); using our nodemap")
        return None
    if not vias:
        print("[gate_nav] no vias; using our nodemap")
        return None
    vias = prune_passed_via_points(player_pos, list(vias), dest_pos) or list(vias)
    section = ""
    try:
        g = load_navigation_graph()
        if g is not None:
            section = _infer_section(
                corridor_section=corridor_section,
                target_seat_id=target_seat_id,
                dest_pos=dest_pos,
                g=g,
            )
    except Exception:
        section = ""
    print(f"[gate_nav] NavMesh stitch uses {len(vias)} Gate vias")
    return NodemapRoute(
        path_ids=[f"gate_{i}" for i in range(len(vias))],
        vias=list(vias),
        section=section,
        start_node="gate_start",
        goal_node="gate_goal",
    )


def plan_nodemap_route(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    ring_only: bool = False,
    wheelchair: Optional[bool] = None,
    log_plan: bool = False,
    use_gate: Optional[bool] = None,
) -> Optional[NodemapRoute]:
    """Attach → A* on navigation graph → via chain for NavMesh stitch.

    This is the only planner callers should use for walk routes.
    NavMesh handles obstacle avoidance between consecutive vias.
    ``wheelchair=None`` follows the active NavMesh mode (non-accessible edges skipped).
    """
    if wheelchair is None:
        try:
            from ..route_measure.graph_navmesh_probe import is_wheelchair_mode

            wheelchair = is_wheelchair_mode()
        except Exception:
            wheelchair = False
    wheelchair = bool(wheelchair)

    # None follows the dev toggle. Callers pass False to keep list estimates local.
    want_gate = gate_nodemap_enabled() if use_gate is None else bool(use_gate)
    if want_gate and gate_nodemap_enabled():
        gated = _gate_nodemap_route(
            player_pos,
            dest_pos,
            corridor_section=corridor_section,
            target_seat_id=target_seat_id,
            wheelchair=wheelchair,
        )
        if gated is not None:
            return gated

    if not navigation_graph_enabled():
        return None
    g = load_navigation_graph()
    if g is None:
        return None

    section = _infer_section(
        corridor_section=corridor_section,
        target_seat_id=target_seat_id,
        dest_pos=dest_pos,
        g=g,
    )
    seat_goal = None if ring_only else target_seat_id
    zone = player_zone(player_pos)

    starts = attach_start(player_pos, g, dest_section=section)
    goals = attach_goal(
        dest_pos,
        g,
        target_section=section,
        target_seat_id=seat_goal,
        ring_only=ring_only,
    )
    if not starts or not goals:
        if log_plan:
            _log_failed(player_pos, dest_pos, section, seat_goal, starts, goals)
        return None

    corridor_first = use_corridor_first(
        g, goals, player_pos, section,
        dest_pos=dest_pos, target_seat_id=seat_goal, ring_only=ring_only,
    )
    if zone == "outside" and not corridor_first and goals:
        print(
            f"[nav_graph] dest attach '{goals[0][0]}' "
            f"({g.node_kind(goals[0][0]) or '-'}) — direct A* (no section hop)"
        )
    # POI / quiet on concourse: never route through bowl interior nodes.
    concourse_only = bool(
        not seat_goal
        and not ring_only
        and section
        and not corridor_first
        and (zone == "corridor" if zone is not None else True)
    )

    path_ids = _plan_astar(
        g,
        starts,
        goals,
        section=section,
        corridor_first=corridor_first,
        ring_only=ring_only,
        target_seat_id=seat_goal,
        wheelchair=wheelchair,
        concourse_only=concourse_only,
    )
    if not path_ids:
        if log_plan:
            _log_failed(
                player_pos, dest_pos, section, seat_goal, starts, goals,
                corridor_first=corridor_first,
            )
        return None

    path_ids = trim_overshoot_path_ids(path_ids, g, dest_pos)

    outside_to_seat = bool(
        corridor_first and seat_goal and (
            zone == "outside" if zone is not None else is_outside_arena_bowl(player_pos)
        )
    )
    # Concourse POI stitch: drop bowl nodes. Seating→toilet keeps stairs.
    concourse_poi = bool(concourse_only and not outside_to_seat)
    vias = _path_to_vias(
        path_ids,
        g,
        section=section,
        ring_only_stitch=outside_to_seat,
        seat_stitch=outside_to_seat,
        strip_bowl_nodes=concourse_poi,
    )
    vias = prune_passed_via_points(player_pos, vias, dest_pos)
    if not vias:
        vias = _path_to_vias(
            path_ids,
            g,
            section=section,
            ring_only_stitch=outside_to_seat,
            seat_stitch=outside_to_seat,
            strip_bowl_nodes=concourse_poi,
        )
    if zone == "outside" and vias:
        approach = outdoor_approach_vias(player_pos, vias[0])
        if approach:
            print(
                f"[nav_graph] Plaza approach: {len(approach)} hull vias "
                f"around building to '{path_ids[0]}'"
            )
            vias = approach + list(vias)

    if log_plan:
        _log_success(
            g,
            player_pos, dest_pos, section, seat_goal, path_ids, starts, goals,
            corridor_first=corridor_first,
            stitch_nodes=len(vias),
            ring_only_stitch=outside_to_seat,
            seat_stitch=outside_to_seat,
            concourse_only=concourse_poi,
            wheelchair=wheelchair,
        )
        _log_path_and_stitch(
            g, path_ids, vias,
            starts=starts, goals=goals,
            outside_to_seat=outside_to_seat,
            concourse_poi=concourse_poi,
        )

    return NodemapRoute(
        path_ids=path_ids,
        vias=vias,
        section=section,
        start_node=path_ids[0],
        goal_node=path_ids[-1],
    )


def _log_failed(
    player_pos, dest_pos, section, seat_goal, starts, goals, *,
    corridor_first: bool = False,
) -> None:
    try:
        from .route_debug import log_graph_plan

        log_graph_plan(
            route_id="nodemap",
            player_pos=player_pos,
            dest_pos=dest_pos,
            target_section=section,
            target_seat_id=seat_goal,
            path_ids=None,
            starts=starts,
            goals=goals,
            corridor_first=corridor_first,
            two_phase=False,
        )
    except Exception:
        pass


def _log_success(
    g: NavGraph,
    player_pos, dest_pos, section, seat_goal, path_ids, starts, goals, *,
    corridor_first: bool,
    stitch_nodes: int = 0,
    ring_only_stitch: bool = False,
    seat_stitch: bool = False,
    concourse_only: bool = False,
    wheelchair: bool = False,
) -> None:
    try:
        from .route_debug import log_graph_plan

        log_graph_plan(
            route_id="nodemap",
            player_pos=player_pos,
            dest_pos=dest_pos,
            target_section=section,
            target_seat_id=seat_goal,
            path_ids=path_ids,
            starts=starts,
            goals=goals,
            corridor_first=corridor_first,
            two_phase=corridor_first,
            wheelchair=wheelchair,
        )
    except Exception:
        pass
    if seat_stitch:
        stitch_note = f" stitch={stitch_nodes} ring+bowl"
    elif ring_only_stitch:
        stitch_note = f" stitch={stitch_nodes} ring_only"
    elif concourse_only:
        stitch_note = f" stitch={stitch_nodes} concourse_only"
    else:
        stitch_note = f" stitch={stitch_nodes or len(path_ids)}"
    bowl_n = sum(1 for nid in path_ids if is_bowl_zone_node(g, nid)) if path_ids else 0
    print(
        f"[nodemap] route: {len(path_ids)} nodes{stitch_note} "
        f"bowl_nodes={bowl_n} "
        f"section={section or '-'} seat={seat_goal or '-'} "
        f"wheelchair={wheelchair} "
        f"({path_ids[0]} -> {path_ids[-1]})"
    )


def _log_path_and_stitch(
    g: NavGraph,
    path_ids: List[str],
    vias: List,
    *,
    starts,
    goals,
    outside_to_seat: bool,
    concourse_poi: bool,
) -> None:
    from .loader import dist_xz

    start_s = ", ".join(
        f"{nid}({g.node_kind(nid) or '-'})" for nid, _d in (starts or [])[:4]
    )
    goal_s = ", ".join(
        f"{nid}({g.node_kind(nid) or '-'})" for nid, _d in (goals or [])[:4]
    )
    print(
        f"[nav_debug] attach start=[{start_s}] goal=[{goal_s}] "
        f"outside_to_seat={outside_to_seat} concourse_poi={concourse_poi}"
    )
    print(f"[nav_debug] graph path ({len(path_ids)} nodes):")
    for nid in path_ids:
        pt = g.node_pos(nid)
        pos = f" ({pt[0]:.0f},{pt[1]:.0f},{pt[2]:.0f})" if pt else ""
        print(
            f"[nav_debug]   {nid} {g.node_kind(nid) or '-'} "
            f"sec={g.node_section(nid) or '-'}{pos}"
        )
    print(
        f"[nav_debug] stitch vias ({len(vias)}) "
        f"seat_stitch={outside_to_seat}:"
    )
    prev = None
    for pt in vias:
        hop = ""
        if prev is not None:
            hop = (
                f"  xz={dist_xz(prev, pt):.2f} "
                f"dY={pt[1] - prev[1]:+.2f}"
            )
        print(
            f"[nav_debug]   via ({pt[0]:.0f},{pt[1]:.0f},{pt[2]:.0f}){hop}"
        )
        prev = pt
