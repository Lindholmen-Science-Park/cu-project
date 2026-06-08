"""Shared corridor graph + shortcut planning (POI and seat).

Corridor + shortcut planning shared by seat, toilet, quiet zone, and exits.

**Seat (``corridor_section`` set):** three legs — (1) ``plan_ring_connect_vias``
(entrance if outside, else nearest ring join — same ``pick_endpoint`` as
``plan_route``, destination-agnostic), (2) shorter ring arc to section handoff,
(3) upper-bowl branch if any.  Hop-1 lift compare uses leg (1) only.

**POI / quiet zone (no section):** ``plan_route_to_position(player, POI pos)``;
hop-1 uses the **first via** of that chain.  Same ``evaluate_corridor_shortcut_chain``
and hop-1 scoring rules; different corridor planner.

Never score hop 1 toward ``nav_waypoint_P`` / ``OR`` (upper-bowl terminal).
"""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

Point = Tuple[float, float, float]
WalkLenFn = Callable[[Point, Point], Optional[float]]

# Match waypoint_router SKIP_THRESHOLD_CM for via dedupe when stitching chains.
_VIA_MERGE_TOLERANCE_CM = 200.0

# ``pick_endpoint`` ``other_idx`` for ring-connect only (not a route target).
# Basement starts must not use the seat letter as the anchor — that pulls OR/U
# before the player is on the ring.  D/C side is elevator-neutral.
_RING_CONNECT_ANCHOR_WAYPOINTS = (
    "nav_waypoint_D",
    "nav_waypoint_CD",
    "nav_waypoint_C",
    "nav_waypoint_BC",
    "nav_waypoint_B",
)


def _stage_from_context(stage=None):
    if stage is not None:
        return stage
    try:
        import omni.usd

        ctx = omni.usd.get_context()
        return ctx.get_stage() if ctx else None
    except Exception:
        return None


def _ring_connect_anchor_pos(stage) -> Optional[Point]:
    """XZ anchor for ``pick_endpoint`` only — not walked to as a hub target."""
    from ..waypoint_router.cache import build_caches, get_all_waypoints, get_ring

    build_caches(stage)
    ring = get_ring()
    all_wps = get_all_waypoints() or {}
    for name in _RING_CONNECT_ANCHOR_WAYPOINTS:
        pos = all_wps.get(name)
        if pos is not None:
            return (float(pos[0]), float(pos[1]), float(pos[2]))
    if ring:
        pos = ring[0][1]
        return (float(pos[0]), float(pos[1]), float(pos[2]))
    return None


def plan_ring_connect_vias(
    start: Point,
    *,
    stage=None,
) -> List[Point]:
    """Player → main ring only (entrance if outside, else ring join).

    Same ``pick_endpoint`` / entrance rules as ``plan_route``, but emits only
    the prefix up to the ring — no march along the ring toward a section or hub.
    ``other_idx`` uses a D/C-side anchor so basement starts are not pulled
    toward OR/U before the player is on the concourse ring.

    **Not used for** ``poi_nav`` / ``quiet_zone_nav`` — those use
    ``plan_route_to_position(player, POI world position)`` instead.
    """
    from ..waypoint_router.cache import build_caches, get_entrances, get_ring, resolve_name
    from ..waypoint_router.config import SKIP_THRESHOLD_CM
    from ..waypoint_router.geom import dist_xz
    from ..waypoint_router.ring_navmesh import nearest_index, pick_endpoint

    st = _stage_from_context(stage)
    if st is None:
        return []

    build_caches(st)
    ring = get_ring()
    entrances = get_entrances() or []
    if not ring:
        return []

    start_t = (float(start[0]), float(start[1]), float(start[2]))
    anchor = _ring_connect_anchor_pos(st)
    other_idx = (
        nearest_index(ring, anchor)
        if anchor is not None
        else nearest_index(ring, start_t)
    )

    start_idx, entrance_in = pick_endpoint(
        ring,
        entrances,
        start_t,
        other_idx,
        label="Start (ring connect)",
    )

    vias: List[Point] = []
    if entrance_in is not None:
        vias.append(
            (float(entrance_in[0]), float(entrance_in[1]), float(entrance_in[2]))
        )
    join_pos = ring[start_idx][1]
    join_t = (float(join_pos[0]), float(join_pos[1]), float(join_pos[2]))
    if entrance_in is not None or dist_xz(start_t, join_t) >= float(SKIP_THRESHOLD_CM):
        vias.append(join_t)

    if vias:
        names = [resolve_name(v) for v in vias]
        print(
            f"[waypoint_router] Ring connect via {len(vias)} waypoint(s): {names}"
        )
    return vias


def _append_unique_vias(merged: List[Point], extra: List[Point]) -> None:
    from ..waypoint_router.geom import dist_xz

    tol = float(_VIA_MERGE_TOLERANCE_CM)
    for p in extra:
        pt = (float(p[0]), float(p[1]), float(p[2]))
        if merged and dist_xz(merged[-1], pt) < tol:
            continue
        merged.append(pt)


def _ring_arc_vias(
    from_pos: Point,
    to_pos: Point,
    *,
    section: Optional[str] = None,
    stage=None,
) -> List[Point]:
    """Waypoints along the shorter corridor-ring arc (no ``plan_route_to_position``).

    ``plan_route_to_position`` re-picks start/end ring nodes and can send the
    player the long way around or past the goal (e.g. C → B → AB → A → UA when
    the target is ``nav_waypoint_T``).  Use after ``plan_ring_connect_vias``.
    """
    from ..waypoint_router.cache import build_caches, get_all_waypoints, get_ring, resolve_name
    from ..waypoint_router.ring_navmesh import nearest_index
    from ..waypoint_router.ring_path import ring_path
    from ..waypoint_router.section_exit import exit_index_for_section

    st = _stage_from_context(stage)
    if st is None:
        return []
    build_caches(st)
    ring = get_ring()
    all_wps = get_all_waypoints() or {}
    if not ring or len(ring) < 2:
        return []

    from_idx = nearest_index(ring, from_pos)
    sec = str(section).strip().upper() if section else ""
    if sec:
        to_idx = exit_index_for_section(ring, sec, all_wps)
        if to_idx is None:
            to_idx = nearest_index(ring, to_pos)
    else:
        to_idx = nearest_index(ring, to_pos)

    if from_idx == to_idx:
        return []

    indices = ring_path(len(ring), from_idx, to_idx)
    pts = [
        (
            float(ring[i][1][0]),
            float(ring[i][1][1]),
            float(ring[i][1][2]),
        )
        for i in indices
    ]
    if pts:
        names = [ring[i][0] for i in indices]
        print(
            f"[waypoint_router] Ring arc ({len(pts)} wp): "
            f"{resolve_name(from_pos)} -> "
            f"{names[0] if names else '?'} … {names[-1] if names else '?'}"
            + (f" (section {sec} exit)" if sec else "")
        )
    return pts


def _resolve_section_corridor_vias(
    start: Point,
    graph_end: Point,
    section: str,
    *,
    stage=None,
) -> Optional[List[Point]]:
    """Seat: ring connect → shortest ring arc → optional upper-bowl branch."""
    from ..waypoint_router import plan_route
    from ..waypoint_router.cache import build_caches, get_all_waypoints, resolve_name
    from ..waypoint_router.config import UPPER_SECTION_BRANCH
    from ..waypoint_router.geom import dist_xz
    from .corridor_graph_estimate import split_corridor_vias_ring_branch

    sec = str(section).strip().upper()
    if not sec:
        return None

    start_t = (float(start[0]), float(start[1]), float(start[2]))
    end_t = (float(graph_end[0]), float(graph_end[1]), float(graph_end[2]))
    st = _stage_from_context(stage)
    tol = float(_VIA_MERGE_TOLERANCE_CM)

    try:
        full_raw = plan_route(start_t, end_t, sec)
    except Exception:
        full_raw = None
    if not full_raw:
        return None

    full = [(float(p[0]), float(p[1]), float(p[2])) for p in full_raw]
    branch_part: List[Point] = []
    ring_handoff = end_t

    if st is not None:
        build_caches(st)
        all_wps = get_all_waypoints() or {}
        if sec in UPPER_SECTION_BRANCH:
            ring_part, branch_part = split_corridor_vias_ring_branch(full)
            ring_handoff = ring_part[-1] if ring_part else end_t
        else:
            ring_wp = all_wps.get(f"nav_waypoint_{sec}")
            if ring_wp is not None:
                ring_handoff = (
                    float(ring_wp[0]),
                    float(ring_wp[1]),
                    float(ring_wp[2]),
                )

    connect = plan_ring_connect_vias(start_t, stage=st)
    if not connect:
        return full

    merged: List[Point] = list(connect)
    if dist_xz(merged[-1], ring_handoff) >= tol:
        arc = _ring_arc_vias(
            merged[-1], ring_handoff, section=sec, stage=st,
        )
        if arc:
            _append_unique_vias(merged, arc)

    if branch_part:
        _append_unique_vias(merged, branch_part)

    if merged:
        names = [resolve_name(v) for v in merged]
        print(
            f"[waypoint_router] Planned seat route (ring connect + arc) "
            f"via {len(merged)} waypoints: {names}"
        )
    return merged if merged else full


def corridor_graph_end_point(
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    stage=None,
) -> Point:
    """Last corridor waypoint before a plain NavMesh tail (POI or section anchor)."""
    sec = str(corridor_section or "").strip().upper()
    if not sec:
        return (
            float(dest_pos[0]),
            float(dest_pos[1]),
            float(dest_pos[2]),
        )
    if stage is None:
        return (
            float(dest_pos[0]),
            float(dest_pos[1]),
            float(dest_pos[2]),
        )
    try:
        from ..waypoint_router.cache import build_caches, get_all_waypoints
        from ..waypoint_router.config import UPPER_SECTION_BRANCH

        build_caches(stage)
        all_wps = get_all_waypoints()
        branch = UPPER_SECTION_BRANCH.get(sec)
        if branch:
            terminal = all_wps.get(branch[-1])
            if terminal is not None:
                return (
                    float(terminal[0]),
                    float(terminal[1]),
                    float(terminal[2]),
                )
        ring_wp = all_wps.get(f"nav_waypoint_{sec}")
        if ring_wp is not None:
            return (
                float(ring_wp[0]),
                float(ring_wp[1]),
                float(ring_wp[2]),
            )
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
) -> Optional[List[Point]]:
    """Corridor via-chain ending at ``graph_end`` (not the seat prim)."""
    if preset_vias:
        try:
            from ..waypoint_router import prune_passed_via_points

            via = [(float(p[0]), float(p[1]), float(p[2])) for p in preset_vias]
            pruned = prune_passed_via_points(start, via, graph_end)
            return pruned if pruned else via
        except Exception:
            return list(preset_vias)

    sec = str(corridor_section or "").strip()
    try:
        from ..waypoint_router import (
            plan_route_to_position,
            prune_passed_via_points,
        )
    except Exception:
        return None

    raw = None
    if sec:
        try:
            raw = _resolve_section_corridor_vias(
                (float(start[0]), float(start[1]), float(start[2])),
                (float(graph_end[0]), float(graph_end[1]), float(graph_end[2])),
                sec,
                stage=stage,
            )
        except Exception:
            raw = None
    else:
        try:
            raw = plan_route_to_position(
                (float(start[0]), float(start[1]), float(start[2])),
                (float(graph_end[0]), float(graph_end[1]), float(graph_end[2])),
            )
        except Exception:
            raw = None

    if not raw:
        return None
    via = [(float(p[0]), float(p[1]), float(p[2])) for p in raw]
    try:
        pruned = prune_passed_via_points(start, via, graph_end)
        return pruned if pruned else via
    except Exception:
        return via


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
):
    """Shortcut evaluation shared by seat, toilet, quiet zone, and exits.

    **Hop 1 (all guided routes):** compare lifts vs walk to the **main ring
    join** only — ``corridor_lift_join_dest(walk_vias)`` (first corridor via).
    Do not score toward upper-bowl terminals (``nav_waypoint_P``) or POI prim height.

    **Seat:** ``walk_vias`` from ``_resolve_section_corridor_vias`` (ring connect
    + arc + branch).  **POI / quiet zone:** ``walk_vias`` from
    ``plan_route_to_position(player, graph_end)``.

    ``graph_end`` is the corridor terminal (section anchor or POI on ring);
    used for full-chain baseline and hop 2 on seats.
    """
    from ..shortcut_router import get_shortcut_router

    sec = str(corridor_section or "").strip()
    resolved = resolve_corridor_vias_for_graph(
        start,
        graph_end,
        corridor_section=sec or None,
        preset_vias=via_points,
        stage=stage,
    )
    walk_vias = list(resolved) if resolved else []

    router = get_shortcut_router()
    if router is None or not router.is_enabled():
        return None, walk_vias

    graph_walk_fn = None
    branch_graph_walk_fn = None
    baseline_cm: Optional[float] = None
    chain_baseline_cm: Optional[float] = None
    corridor_anchor_ys = None
    corridor_graph_dest: Optional[Point] = None
    shortcut_eval_end: Point = graph_end
    route_graph_walk_fn = None
    branch_join = None
    branch_vias: List[Point] = []

    if stage is not None:
        try:
            from .corridor_graph_estimate import (
                build_shortcut_graph_bundle,
                corridor_anchor_ys_from_vias,
                corridor_branch_join_dest,
                corridor_lift_join_dest,
                corridor_ring_anchor_ys,
                estimate_ring_join_baseline_cm,
                split_corridor_vias_ring_branch,
            )

            if walk_vias:
                ring_join = corridor_lift_join_dest(walk_vias)
                if ring_join is not None:
                    # Hop 1: first via of walk_vias (ring connect / entrance).
                    shortcut_eval_end = ring_join
                    corridor_graph_dest = ring_join
                    corridor_anchor_ys = (
                        corridor_ring_anchor_ys(walk_vias)
                        if sec
                        else corridor_anchor_ys_from_vias(walk_vias)
                    )
                    ring_base = estimate_ring_join_baseline_cm(
                        stage,
                        start,
                        ring_join,
                        corridor_section=None,
                    )
                    if ring_base is not None and ring_base > 0:
                        baseline_cm = float(ring_base)
                if sec:
                    _ring, branch_vias_raw = split_corridor_vias_ring_branch(walk_vias)
                    branch_vias = [
                        (float(p[0]), float(p[1]), float(p[2])) for p in branch_vias_raw
                    ]
                    branch_join = corridor_branch_join_dest(branch_vias)

            rank_dest = (
                corridor_graph_dest if corridor_graph_dest is not None else graph_end
            )
            bundle = build_shortcut_graph_bundle(
                stage,
                start,
                shortcut_eval_end,
                via_points=list(walk_vias) if walk_vias else None,
                corridor_section=sec or None,
                graph_dest=rank_dest,
            )
            if bundle is not None:
                graph_walk_fn = bundle.graph_walk_len_cm
                if baseline_cm is None and bundle.baseline_cm is not None:
                    baseline_cm = float(bundle.baseline_cm)
            if branch_join is not None and branch_vias:
                branch_bundle = build_shortcut_graph_bundle(
                    stage,
                    start,
                    graph_end,
                    via_points=list(branch_vias),
                    corridor_section=sec or None,
                    graph_dest=branch_join,
                )
                if branch_bundle is not None:
                    branch_graph_walk_fn = branch_bundle.graph_walk_len_cm
            if sec and walk_vias:
                full_bundle = build_shortcut_graph_bundle(
                    stage,
                    start,
                    graph_end,
                    via_points=list(walk_vias),
                    corridor_section=sec or None,
                    graph_dest=graph_end,
                )
                if full_bundle is not None:
                    if full_bundle.baseline_cm is not None:
                        chain_baseline_cm = float(full_bundle.baseline_cm)
                    route_graph_walk_fn = full_bundle.graph_walk_len_cm
        except Exception:
            pass

    if walk_vias and corridor_graph_dest is not None:
        print(
            "[corridor_shortcut] hop-1 eval: ring join only "
            f"(target={shortcut_eval_end[1]:.0f} cm Y; "
            f"full route still → corridor terminal)"
        )

    chain = router.find_best_chained_plan(
        start,
        shortcut_eval_end,
        walk_len_cm,
        prefer_shortcut=prefer_shortcut,
        corridor_section=sec or None,
        baseline_cm=baseline_cm,
        chain_baseline_cm=chain_baseline_cm,
        graph_walk_len_cm=graph_walk_fn,
        route_graph_walk_len_cm=route_graph_walk_fn,
        branch_graph_walk_len_cm=branch_graph_walk_fn,
        corridor_anchor_ys=corridor_anchor_ys,
        corridor_graph_dest=corridor_graph_dest,
        route_terminal=graph_end if sec and walk_vias else None,
        resolved_vias=walk_vias,
        eval_summary=eval_summary,
        max_navmesh_confirms=max_navmesh_confirms,
        log_decision=log_decision,
    )
    if eval_summary is not None and corridor_graph_dest is not None:
        eval_summary["shortcut_eval_end"] = shortcut_eval_end
        eval_summary["delta_y_cm"] = abs(
            float(shortcut_eval_end[1]) - float(start[1])
        )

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
