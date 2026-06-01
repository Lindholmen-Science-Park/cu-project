"""Shared helpers for ``ShortcutRouter.find_best_plan``."""

from __future__ import annotations

from typing import Callable, Optional, Sequence, Tuple

from .constants import NEAR_SHORTCUT_NODE_XZ_CM, NEAR_SHORTCUT_NODE_Y_CM
from .types import ShortcutGroup, ShortcutHop, ShortcutNode, ShortcutPlan, Vec3

_Candidate = Tuple[float, ShortcutGroup, ShortcutNode, ShortcutNode, float]
GraphWalkFn = Callable[[Vec3, Vec3], float]


def _as_vec3(p: Sequence[float]) -> Vec3:
    return (float(p[0]), float(p[1]), float(p[2]))


def _xz_dist_cm(a: Sequence[float], b: Sequence[float]) -> float:
    dx = float(a[0]) - float(b[0])
    dz = float(a[2]) - float(b[2])
    return (dx * dx + dz * dz) ** 0.5


def effective_hop_leg_cm(
    from_pt: Sequence[float],
    to_pt: Sequence[float],
    graph_walk_len_cm: GraphWalkFn,
) -> float:
    """Corridor-map leg length, with XZ when already beside the shortcut node."""
    xz = _xz_dist_cm(from_pt, to_pt)
    dy = abs(float(from_pt[1]) - float(to_pt[1]))
    if xz <= NEAR_SHORTCUT_NODE_XZ_CM and dy <= NEAR_SHORTCUT_NODE_Y_CM:
        return xz
    return float(graph_walk_len_cm(_as_vec3(from_pt), _as_vec3(to_pt)))


def make_shortcut_plan(
    grp: ShortcutGroup,
    entrance: ShortcutNode,
    exit_: ShortcutNode,
    *,
    walk_in_cm: float,
    walk_out_cm: float,
    hop_cost_cm: float,
) -> ShortcutPlan:
    return ShortcutPlan(
        hop=ShortcutHop(
            group_id=grp.group_id,
            type_=grp.type_,
            from_node=entrance,
            to_node=exit_,
            traversal_seconds=grp.traversal_seconds,
        ),
        walk_to_entrance_cm=float(walk_in_cm),
        walk_from_exit_cm=float(walk_out_cm),
        total_cost_cm=float(walk_in_cm + walk_out_cm + hop_cost_cm),
    )


def plan_from_graph_candidate(
    cand: _Candidate,
    start: Sequence[float],
    end: Sequence[float],
    graph_walk_len_cm: GraphWalkFn,
    *,
    graph_dest: Optional[Sequence[float]] = None,
) -> ShortcutPlan:
    """Build a ``ShortcutPlan`` from a graph-ranked hop candidate."""
    _lb, grp, entrance, exit_, hop_cost_cm = cand
    walk_in, walk_out = split_graph_walk_legs_cm(
        cand, start, end, graph_walk_len_cm, graph_dest=graph_dest,
    )
    return make_shortcut_plan(
        grp,
        entrance,
        exit_,
        walk_in_cm=walk_in,
        walk_out_cm=walk_out,
        hop_cost_cm=hop_cost_cm,
    )


def split_graph_walk_legs_cm(
    cand: _Candidate,
    start: Sequence[float],
    end: Sequence[float],
    graph_walk_len_cm: GraphWalkFn,
    *,
    graph_dest: Optional[Sequence[float]] = None,
) -> Tuple[float, float]:
    _lb, _grp, entrance, exit_, _hop_cost_cm = cand
    dest = graph_dest if graph_dest is not None else end
    return (
        effective_hop_leg_cm(start, entrance.pos, graph_walk_len_cm),
        effective_hop_leg_cm(exit_.pos, dest, graph_walk_len_cm),
    )


def estimate_hop_total_cm(
    cand: _Candidate,
    start: Sequence[float],
    end: Sequence[float],
    graph_walk_len_cm: Optional[WalkLenFn],
    *,
    graph_dest: Optional[Sequence[float]] = None,
) -> float:
    lower_bound, _grp, entrance, exit_, hop_cost_cm = cand
    dest = graph_dest if graph_dest is not None else end
    if graph_walk_len_cm is not None:
        walk_in = effective_hop_leg_cm(start, entrance.pos, graph_walk_len_cm)
        walk_out = effective_hop_leg_cm(exit_.pos, dest, graph_walk_len_cm)
        return float(walk_in + walk_out + hop_cost_cm)
    return float(lower_bound)
