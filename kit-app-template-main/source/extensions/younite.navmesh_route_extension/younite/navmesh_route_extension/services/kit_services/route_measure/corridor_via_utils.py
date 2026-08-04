"""Corridor via-chain helpers for shortcut routing and lift joins."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .corridor_graph_constants import Point
from .graph_estimate_context import prepare_graph_context
from .graph_estimators import estimate_graph_walk_leg_cm


def corridor_anchor_ys_from_vias(
    via_points: Optional[Sequence[Point]],
) -> Optional[List[float]]:
    """Unique Y tiers from a corridor via-chain (ring + branch waypoints)."""
    if not via_points:
        return None
    ys = sorted({round(float(p[1]), 1) for p in via_points})
    return ys if ys else None


def corridor_lift_join_dest(
    via_points: Optional[Sequence[Point]],
) -> Optional[Point]:
    """First corridor via (main-ring join) — lift hop target for seat routes."""
    if not via_points:
        return None
    p = via_points[0]
    return (float(p[0]), float(p[1]), float(p[2]))


def corridor_ring_anchor_ys(
    via_points: Optional[Sequence[Point]],
    *,
    tolerance_cm: float = 250.0,
) -> Optional[List[float]]:
    """Y tiers at the ring join (first via tier), excluding upper-bowl branch."""
    if not via_points:
        return None
    first_y = float(via_points[0][1])
    tol = float(tolerance_cm)
    ys = sorted({
        round(float(p[1]), 1) for p in via_points
        if abs(float(p[1]) - first_y) <= tol
    })
    return ys if ys else [round(first_y, 1)]


def split_corridor_vias_ring_branch(
    via_points: Sequence[Point],
    *,
    tolerance_cm: float = 250.0,
) -> Tuple[List[Point], List[Point]]:
    """Split a via-chain into ring segment vs upper-bowl branch (by Y tier)."""
    if not via_points:
        return [], []
    first_y = float(via_points[0][1])
    tol = float(tolerance_cm)
    ring: List[Point] = []
    branch: List[Point] = []
    for p in via_points:
        pt = (float(p[0]), float(p[1]), float(p[2]))
        if abs(float(p[1]) - first_y) <= tol:
            ring.append(pt)
        else:
            branch.append(pt)
    return ring, branch


def corridor_branch_anchor_ys(
    branch_vias: Sequence[Point],
) -> Optional[List[float]]:
    """Y tiers on the section branch (after the main ring)."""
    if not branch_vias:
        return None
    ys = sorted({round(float(p[1]), 1) for p in branch_vias})
    return ys if ys else None


def corridor_branch_join_dest(
    branch_vias: Sequence[Point],
) -> Optional[Point]:
    """First branch waypoint — start of the upper-bowl leg."""
    if not branch_vias:
        return None
    p = branch_vias[0]
    return (float(p[0]), float(p[1]), float(p[2]))


def estimate_ring_join_baseline_cm(
    stage,
    player_pos: Point,
    lift_join: Point,
    *,
    corridor_section: Optional[str] = None,
) -> Optional[float]:
    """Graph walk estimate from player to the main-ring join (hop-1 compare only)."""
    if stage is None or lift_join is None:
        return None
    ctx = prepare_graph_context(stage, player_pos)
    if ctx is None:
        return None
    sec = str(corridor_section).strip() if corridor_section else None
    return estimate_graph_walk_leg_cm(
        ctx,
        player_pos,
        lift_join,
        corridor_section=sec,
        apply_branch_tail=False,
    )
