"""Vertical validity checks for shortcut hop exits (elevators)."""
from __future__ import annotations

from typing import Iterable, Optional, Sequence

from .constants import (
    ELEVATOR_BACKTRACK_DY_CM,
    ELEVATOR_BASEMENT_DIP_BELOW_LOW_CM,
    ELEVATOR_EXIT_TO_DEST_MAX_CM,
    ELEVATOR_GOAL_DY_CM,
    ELEVATOR_SAME_BAND_SPAN_CM,
    SHORTCUT_FLOOR_MATCH_CM,
)
from .types import ShortcutGroup, Vec3

# Minimum |start→end| Y span before RouteComposer skips the shortcut pre-pass
# when direct walking succeeds (dense floor stacks need more than half min_gap).
SAME_TIER_SKIP_MIN_DY_CM = 750.0


def elevator_tier_cut_cm(groups: Iterable[ShortcutGroup]) -> Optional[float]:
    """Smallest lift landing gap drives same-tier skip threshold, floored at 750 cm."""
    ys: list[float] = []
    for grp in groups:
        for node in grp.nodes:
            ys.append(float(node.pos[1]))
    if len(ys) < 2:
        return None
    ys_sorted = sorted(set(round(y, 1) for y in ys))
    min_gap = min(
        (ys_sorted[i + 1] - ys_sorted[i] for i in range(len(ys_sorted) - 1)),
        default=0.0,
    )
    if min_gap <= 0.0:
        return None
    return max(float(min_gap) * 0.5, SAME_TIER_SKIP_MIN_DY_CM)


def is_same_tier_span(
    start: Sequence[float],
    end: Sequence[float],
    tier_cut_cm: float,
) -> bool:
    return abs(float(start[1]) - float(end[1])) < float(tier_cut_cm)


def hop_floor_mismatch(
    start: Sequence[float],
    end: Sequence[float],
    entrance_y: float,
    exit_y: float,
    *,
    tolerance_cm: float = SHORTCUT_FLOOR_MATCH_CM,
    corridor_anchor_ys: Optional[Sequence[float]] = None,
    exit_floor_ref_y: Optional[float] = None,
) -> bool:
    """True if entrance/exit landings are not on the player/dest floors.

    When ``exit_floor_ref_y`` is set (seat routes: first ring via / lift join),
    the exit is **not** compared to ``end[1]`` (seat prim or branch waypoint P).
    Only ``corridor_anchor_ys`` at the ring tier are valid exit landings.
    """
    tol = float(tolerance_cm)
    if abs(float(entrance_y) - float(start[1])) > tol:
        return True
    if exit_floor_ref_y is not None:
        if abs(float(exit_y) - float(exit_floor_ref_y)) <= tol:
            return False
    elif abs(float(exit_y) - float(end[1])) <= tol:
        return False
    if corridor_anchor_ys:
        for anchor_y in corridor_anchor_ys:
            if abs(float(exit_y) - float(anchor_y)) <= tol:
                return False
    return True


def skip_hop_exit_vertical_backtrack(
    start: Vec3,
    end: Vec3,
    exit_pos: Vec3,
    *,
    prefer_mode: bool = False,
    apply_landing_y_check: bool = True,
    vertical_goal_y: Optional[float] = None,
) -> bool:
    """True if this hop exit should be discarded (wrong-way vertical).

    See shortcuts topic doc for semantics (basement dip, same-band, prefer
    landing-Y for non-seat routes). ``vertical_goal_y`` overrides ``end[1]``
    for seat corridor-end routing (first ring via Y — lift joins main ring).
    """
    sy = float(start[1])
    ey = float(vertical_goal_y) if vertical_goal_y is not None else float(end[1])
    xy = float(exit_pos[1])
    goal = ey - sy
    span = abs(goal)

    if goal > ELEVATOR_GOAL_DY_CM:
        if xy < sy - ELEVATOR_BACKTRACK_DY_CM:
            return True
    elif goal < -ELEVATOR_GOAL_DY_CM:
        if xy > sy + ELEVATOR_BACKTRACK_DY_CM:
            return True

    if span < ELEVATOR_SAME_BAND_SPAN_CM:
        low = min(sy, ey)
        high = max(sy, ey)
        if xy < low - ELEVATOR_BASEMENT_DIP_BELOW_LOW_CM:
            return True
        if xy > high + ELEVATOR_BASEMENT_DIP_BELOW_LOW_CM:
            return True

    if prefer_mode and apply_landing_y_check:
        if abs(xy - ey) > ELEVATOR_EXIT_TO_DEST_MAX_CM:
            return True
    return False
