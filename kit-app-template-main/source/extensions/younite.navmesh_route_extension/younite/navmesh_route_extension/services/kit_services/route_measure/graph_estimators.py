"""Core corridor-graph distance and time estimators."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from ..navigation_graph.loader import dist_xz
from ..navigation_graph.spatial_index import infer_destination_section
from .constants import DEFAULT_WALK_SPEED_M_PER_S
from .corridor_graph_constants import Point
from .graph_estimate_context import GraphEstimateContext, prepare_graph_context


def _chain_length_m(chain: List[Point]) -> float:
    total = 0.0
    for i in range(len(chain) - 1):
        total += dist_xz(chain[i], chain[i + 1])
    return total


def estimate_navigation_graph_route(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
) -> Optional[Dict[str, Any]]:
    """Distance/time from unified navigation_graph.json."""
    try:
        from ..navigation_graph.graph_route import try_plan_unified_vias
        from ..navigation_graph.loader import load_navigation_graph
        from ..navigation_graph.planner import navigation_graph_enabled

        if not navigation_graph_enabled():
            return None
        g = load_navigation_graph()
        if g is None:
            return None
        sec = str(corridor_section or "").strip().upper()
        if not sec:
            sec = infer_destination_section(dest_pos, g) or ""
        graph_end = dest_pos
        if sec:
            try:
                from .corridor_shortcut_plan import corridor_graph_end_point

                graph_end = corridor_graph_end_point(
                    dest_pos,
                    corridor_section=sec,
                )
            except Exception:
                graph_end = dest_pos
        vias = try_plan_unified_vias(
            player_pos,
            graph_end,
            corridor_section=sec or None,
            target_seat_id=target_seat_id,
            ring_destination=bool(sec and not target_seat_id),
            use_gate=False,
        )
        if not vias:
            return None
        chain = [player_pos] + list(vias)
        total_m = _chain_length_m(chain)
        if total_m <= 0.0:
            total_m = dist_xz(player_pos, dest_pos)
        meters = total_m
        seconds = meters / max(speed_m_per_s, 0.1)
        return {
            "distanceMetersGraph": round(meters, 1),
            "estimatedTimeSecondsGraph": round(seconds, 1),
            "corridorSection": sec or None,
            "corridorZone": "navigation_graph",
            "estimateSource": "navigation_graph",
            "graphViaShortcutHint": False,
            "graphLiftHopM": 0.0,
        }
    except Exception:
        return None


def estimate_graph_to_poi(
    ctx: GraphEstimateContext,
    dest_pos: Point,
    xform_id: str,
) -> Optional[Dict[str, Any]]:
    return estimate_navigation_graph_route(
        ctx.player_pos,
        dest_pos,
        speed_m_per_s=ctx.speed_m_per_s,
    )


def prim_xform_id(end_ref: Any) -> str:
    if isinstance(end_ref, str):
        return end_ref.rsplit("/", 1)[-1]
    return ""


def apply_graph_estimate_to_entry(
    entry: Dict[str, Any],
    ctx: GraphEstimateContext,
    dest_pos: Point,
    xform_id: str,
) -> bool:
    est = estimate_graph_to_poi(ctx, dest_pos, xform_id)
    if not est:
        return False
    entry.update(est)
    entry["hasGraphEstimate"] = True
    return True


def estimate_graph_for_positions(
    stage,
    player_pos: Point,
    dest_pos: Point,
    xform_id: str,
    *,
    corridor_section: Optional[str] = None,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
) -> Optional[Dict[str, Any]]:
    _ = stage, xform_id
    return estimate_navigation_graph_route(
        player_pos,
        dest_pos,
        corridor_section=corridor_section,
        speed_m_per_s=speed_m_per_s,
    )


def estimate_graph_to_seat(
    ctx: GraphEstimateContext,
    dest_pos: Point,
    section: str,
) -> Optional[Dict[str, Any]]:
    sec = str(section or "").strip().upper()
    return estimate_navigation_graph_route(
        ctx.player_pos,
        dest_pos,
        corridor_section=sec or None,
        speed_m_per_s=ctx.speed_m_per_s,
    )


def estimate_graph_walk_leg_m(
    ctx: GraphEstimateContext,
    a: Point,
    b: Point,
    *,
    corridor_section: Optional[str] = None,
    apply_branch_tail: bool = False,
) -> float:
    """XZ distance between two positions (no graph replan — chain is already planned)."""
    _ = ctx, corridor_section, apply_branch_tail
    return dist_xz(a, b)


def estimate_graph_corridor_chain_m(
    ctx: GraphEstimateContext,
    chain: List[Point],
    *,
    corridor_section: Optional[str] = None,
) -> float:
    if len(chain) < 2:
        return 0.0
    total = 0.0
    for i in range(len(chain) - 1):
        total += estimate_graph_walk_leg_m(
            ctx,
            chain[i],
            chain[i + 1],
            corridor_section=corridor_section,
        )
    return total


def make_graph_walk_len_fn(
    ctx: GraphEstimateContext,
    *,
    dest_pos: Point,
    corridor_section: Optional[str] = None,
) -> Callable[[Point, Point], float]:
    """Return a walk-length fn for ShortcutRouter graph pre-rank."""

    def fn(a: Point, b: Point) -> float:
        return estimate_graph_walk_leg_m(
            ctx,
            a,
            b,
            corridor_section=corridor_section,
        )

    return fn
