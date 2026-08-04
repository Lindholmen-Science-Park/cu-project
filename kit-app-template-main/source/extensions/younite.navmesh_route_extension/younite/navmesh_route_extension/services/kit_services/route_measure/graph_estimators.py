"""Core corridor-graph distance and time estimators."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from ..waypoint_router.config import UPPER_SECTION_BRANCH
from ..waypoint_router.geom import dist_xz
from ..waypoint_router.ring_navmesh import nearest_index
from ..waypoint_router.ring_path import ring_travel_distance

from .constants import DEFAULT_WALK_SPEED_M_PER_S
from .corridor_graph_constants import (
    VERTICAL_LIFT_THRESHOLD_CM,
    ZONE_EXTRA_CM,
    Point,
)
from .corridor_map_loader import min_shortcut_hop_walk_cm
from .corridor_ring_resolve import (
    branch_chain_cm,
    nearest_section_from_ring,
    resolve_poi_ring_index,
    section_ring_index,
)
from .graph_estimate_context import GraphEstimateContext, prepare_graph_context


def estimate_graph_to_poi(
    ctx: GraphEstimateContext,
    dest_pos: Point,
    xform_id: str,
) -> Optional[Dict[str, Any]]:
    poi_entry = ctx.pois.get(xform_id)
    if isinstance(poi_entry, dict):
        poi_entry = poi_entry
    else:
        poi_entry = None

    poi_ring_idx, section, zone, source = resolve_poi_ring_index(
        poi_entry, dest_pos, ctx.ring, ctx.sections,
    )

    player_ring_pos = ctx.ring[ctx.player_ring_idx][1]
    poi_ring_pos = ctx.ring[poi_ring_idx][1]

    approach_cm = dist_xz(ctx.player_pos, player_ring_pos)
    if ctx.player_ring_idx != poi_ring_idx:
        ring_cm = ring_travel_distance(ctx.ring, ctx.player_ring_idx, poi_ring_idx)
    else:
        ring_cm = 0.0
    tail_cm = dist_xz(poi_ring_pos, dest_pos)

    extra_cm = float(ZONE_EXTRA_CM.get(zone, 0.0))
    if zone == "upper_bowl_branch" and section:
        extra_cm = branch_chain_cm(section, ctx.all_wps)

    total_cm = approach_cm + ring_cm + tail_cm + extra_cm

    graph_via_shortcut_hint = False
    graph_lift_hop_cm = 0.0
    dy = abs(float(dest_pos[1]) - float(ctx.player_pos[1]))
    if dy >= VERTICAL_LIFT_THRESHOLD_CM:
        graph_lift_hop_cm = min_shortcut_hop_walk_cm()
        total_cm += graph_lift_hop_cm
        graph_via_shortcut_hint = True

    if total_cm <= 0.0:
        total_cm = dist_xz(ctx.player_pos, dest_pos)

    meters = total_cm / 100.0
    seconds = meters / max(ctx.speed_m_per_s, 0.1)

    return {
        "distanceMetersGraph": round(meters, 1),
        "estimatedTimeSecondsGraph": round(seconds, 1),
        "corridorSection": section or None,
        "corridorZone": zone,
        "estimateSource": source,
        "graphViaShortcutHint": graph_via_shortcut_hint,
        "graphLiftHopCm": round(graph_lift_hop_cm, 1),
    }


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
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
) -> Optional[Dict[str, Any]]:
    ctx = prepare_graph_context(stage, player_pos, speed_m_per_s=speed_m_per_s)
    if ctx is None:
        return None
    return estimate_graph_to_poi(ctx, dest_pos, xform_id)


def estimate_graph_to_seat(
    ctx: GraphEstimateContext,
    dest_pos: Point,
    section: str,
) -> Optional[Dict[str, Any]]:
    """Fast ring + upper-bowl branch estimate for a seat destination."""
    sec = str(section or "").strip().upper()
    poi_ring_idx = section_ring_index(ctx.ring, ctx.sections, sec)
    if poi_ring_idx is None:
        poi_ring_idx = nearest_index(ctx.ring, dest_pos)
        sec = sec or nearest_section_from_ring(dest_pos, ctx.ring, ctx.sections)[0]

    player_ring_pos = ctx.ring[ctx.player_ring_idx][1]
    poi_ring_pos = ctx.ring[poi_ring_idx][1]

    approach_cm = dist_xz(ctx.player_pos, player_ring_pos)
    if ctx.player_ring_idx != poi_ring_idx:
        ring_cm = ring_travel_distance(ctx.ring, ctx.player_ring_idx, poi_ring_idx)
    else:
        ring_cm = 0.0
    tail_cm = dist_xz(poi_ring_pos, dest_pos)
    branch_cm = branch_chain_cm(sec, ctx.all_wps) if sec in UPPER_SECTION_BRANCH else 0.0

    total_cm = approach_cm + ring_cm + tail_cm + branch_cm

    graph_via_shortcut_hint = False
    graph_lift_hop_cm = 0.0
    dy = abs(float(dest_pos[1]) - float(ctx.player_pos[1]))
    if dy >= VERTICAL_LIFT_THRESHOLD_CM:
        graph_lift_hop_cm = min_shortcut_hop_walk_cm()
        total_cm += graph_lift_hop_cm
        graph_via_shortcut_hint = True

    if total_cm <= 0.0:
        total_cm = dist_xz(ctx.player_pos, dest_pos)

    meters = total_cm / 100.0
    seconds = meters / max(ctx.speed_m_per_s, 0.1)

    return {
        "distanceMetersGraph": round(meters, 1),
        "estimatedTimeSecondsGraph": round(seconds, 1),
        "corridorSection": sec or None,
        "corridorZone": "upper_bowl_branch" if branch_cm > 0 else "main_concourse",
        "estimateSource": "corridor_map+branch",
        "graphViaShortcutHint": graph_via_shortcut_hint,
        "graphLiftHopCm": round(graph_lift_hop_cm, 1),
    }


def estimate_graph_walk_leg_cm(
    ctx: GraphEstimateContext,
    a: Point,
    b: Point,
    *,
    corridor_section: Optional[str] = None,
    apply_branch_tail: bool = False,
) -> float:
    """Ring-arc XZ walk estimate between two positions (no NavMesh query)."""
    idx_a = nearest_index(ctx.ring, a)
    idx_b = nearest_index(ctx.ring, b)
    total = dist_xz(a, ctx.ring[idx_a][1])
    if idx_a != idx_b:
        total += ring_travel_distance(ctx.ring, idx_a, idx_b)
    total += dist_xz(ctx.ring[idx_b][1], b)
    if apply_branch_tail and corridor_section:
        sec = str(corridor_section).strip().upper()
        if sec in UPPER_SECTION_BRANCH:
            total += branch_chain_cm(sec, ctx.all_wps)
    return float(total)


def estimate_graph_corridor_chain_cm(
    ctx: GraphEstimateContext,
    chain: List[Point],
    *,
    corridor_section: Optional[str] = None,
) -> float:
    if len(chain) < 2:
        return 0.0
    total = 0.0
    dest = chain[-1]
    for i in range(len(chain) - 1):
        a, b = chain[i], chain[i + 1]
        apply_branch = dist_xz(b, dest) < 500.0
        total += estimate_graph_walk_leg_cm(
            ctx,
            a,
            b,
            corridor_section=corridor_section,
            apply_branch_tail=apply_branch,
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
        apply_branch = dist_xz(b, dest_pos) < 500.0
        return estimate_graph_walk_leg_cm(
            ctx,
            a,
            b,
            corridor_section=corridor_section,
            apply_branch_tail=apply_branch,
        )

    return fn
