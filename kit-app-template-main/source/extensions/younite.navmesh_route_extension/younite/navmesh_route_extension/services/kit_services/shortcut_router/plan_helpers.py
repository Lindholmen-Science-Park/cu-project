"""Shared helpers for ``ShortcutRouter.find_best_plan``."""

from __future__ import annotations

from typing import Callable, Optional, Sequence, Tuple

from .constants import NEAR_SHORTCUT_NODE_XZ_M, NEAR_SHORTCUT_NODE_Y_M
from .types import ShortcutGroup, ShortcutHop, ShortcutNode, ShortcutPlan, Vec3

_Candidate = Tuple[float, ShortcutGroup, ShortcutNode, ShortcutNode, float]
GraphWalkFn = Callable[[Vec3, Vec3], float]


def _as_vec3(p: Sequence[float]) -> Vec3:
    return (float(p[0]), float(p[1]), float(p[2]))


def _xz_dist_m(a: Sequence[float], b: Sequence[float]) -> float:
    dx = float(a[0]) - float(b[0])
    dz = float(a[2]) - float(b[2])
    return (dx * dx + dz * dz) ** 0.5


def effective_hop_leg_m(
    from_pt: Sequence[float],
    to_pt: Sequence[float],
    graph_walk_len_m: GraphWalkFn,
) -> float:
    """Corridor-map leg length, with XZ when already beside the shortcut node."""
    xz = _xz_dist_m(from_pt, to_pt)
    dy = abs(float(from_pt[1]) - float(to_pt[1]))
    if xz <= NEAR_SHORTCUT_NODE_XZ_M and dy <= NEAR_SHORTCUT_NODE_Y_M:
        return xz
    return float(graph_walk_len_m(_as_vec3(from_pt), _as_vec3(to_pt)))


def make_shortcut_plan(
    grp: ShortcutGroup,
    entrance: ShortcutNode,
    exit_: ShortcutNode,
    *,
    walk_in_m: float,
    walk_out_m: float,
    hop_cost_m: float,
) -> ShortcutPlan:
    return ShortcutPlan(
        hop=ShortcutHop(
            group_id=grp.group_id,
            type_=grp.type_,
            from_node=entrance,
            to_node=exit_,
            traversal_seconds=grp.traversal_seconds,
        ),
        walk_to_entrance_m=float(walk_in_m),
        walk_from_exit_m=float(walk_out_m),
        total_cost_m=float(walk_in_m + walk_out_m + hop_cost_m),
    )


def plan_from_graph_candidate(
    cand: _Candidate,
    start: Sequence[float],
    end: Sequence[float],
    graph_walk_len_m: GraphWalkFn,
    *,
    graph_dest: Optional[Sequence[float]] = None,
) -> ShortcutPlan:
    """Build a ``ShortcutPlan`` from a graph-ranked hop candidate."""
    _lb, grp, entrance, exit_, hop_cost_m = cand
    walk_in, walk_out = split_graph_walk_legs_m(
        cand, start, end, graph_walk_len_m, graph_dest=graph_dest,
    )
    return make_shortcut_plan(
        grp,
        entrance,
        exit_,
        walk_in_m=walk_in,
        walk_out_m=walk_out,
        hop_cost_m=hop_cost_m,
    )


def split_graph_walk_legs_m(
    cand: _Candidate,
    start: Sequence[float],
    end: Sequence[float],
    graph_walk_len_m: GraphWalkFn,
    *,
    graph_dest: Optional[Sequence[float]] = None,
) -> Tuple[float, float]:
    _lb, _grp, entrance, exit_, _hop_cost_m = cand
    dest = graph_dest if graph_dest is not None else end
    return (
        effective_hop_leg_m(start, entrance.pos, graph_walk_len_m),
        effective_hop_leg_m(exit_.pos, dest, graph_walk_len_m),
    )


def estimate_hop_total_m(
    cand: _Candidate,
    start: Sequence[float],
    end: Sequence[float],
    graph_walk_len_m: Optional[WalkLenFn],
    *,
    graph_dest: Optional[Sequence[float]] = None,
) -> float:
    lower_bound, _grp, entrance, exit_, hop_cost_m = cand
    dest = graph_dest if graph_dest is not None else end
    if graph_walk_len_m is not None:
        walk_in = effective_hop_leg_m(start, entrance.pos, graph_walk_len_m)
        walk_out = effective_hop_leg_m(exit_.pos, dest, graph_walk_len_m)
        return float(walk_in + walk_out + hop_cost_m)
    return float(lower_bound)
