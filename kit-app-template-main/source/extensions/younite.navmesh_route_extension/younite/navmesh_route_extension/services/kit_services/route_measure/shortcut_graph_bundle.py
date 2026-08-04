"""Graph walk-length bundle for shortcut hop pre-ranking."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

from .corridor_graph_constants import Point
from .graph_estimate_context import prepare_graph_context
from .graph_estimators import (
    estimate_graph_corridor_chain_cm,
    make_graph_walk_len_fn,
)


@dataclass(frozen=True)
class ShortcutGraphBundle:
    """Corridor-map graph estimators for shortcut hop ranking."""

    graph_walk_len_cm: Callable[[Point, Point], float]
    baseline_cm: Optional[float] = None


def build_shortcut_graph_bundle(
    stage,
    start: Point,
    end: Point,
    *,
    via_points: Optional[List[Point]] = None,
    corridor_section: Optional[str] = None,
    graph_dest: Optional[Point] = None,
) -> Optional[ShortcutGraphBundle]:
    """Build graph walk fn (+ optional corridor baseline) for shortcut routing."""
    if stage is None:
        return None
    ctx = prepare_graph_context(stage, start)
    if ctx is None:
        return None
    sec = str(corridor_section).strip() if corridor_section else None
    rank_dest = graph_dest if graph_dest is not None else end
    graph_fn = make_graph_walk_len_fn(
        ctx,
        dest_pos=rank_dest,
        corridor_section=sec,
    )
    baseline_cm: Optional[float] = None
    if via_points:
        chain = [start] + list(via_points) + [end]
        baseline_cm = estimate_graph_corridor_chain_cm(
            ctx,
            chain,
            corridor_section=sec,
        )
    return ShortcutGraphBundle(
        graph_walk_len_cm=graph_fn,
        baseline_cm=baseline_cm,
    )
