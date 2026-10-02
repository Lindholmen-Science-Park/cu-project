"""Trim / rejoin helpers for cached graph-phase guided routes (phase-2 only)."""

from __future__ import annotations

import math
from typing import Callable, List, Optional, Tuple

from .guided_route_planner import GuidedRoutePlan

Point = Tuple[float, float, float]

# Routes that keep the initial corridor / lift decision and only re-stitch NavMesh.
GUIDED_REJOIN_ROUTE_IDS = frozenset({"seat_nav", "poi_nav", "quiet_zone_nav"})

# If the player is farther than this from the active polyline (XZ), fall back to a full stitch.
GUIDED_REJOIN_MAX_LATERAL_M = 28.0

# Skip a NavMesh bridge when the player is already this close to the rejoin point (XZ).
REJOIN_AT_POINT_M = 1.20

# Do not drop the whole tail when only one vertex would remain after trim.
REJOIN_MIN_TAIL_VERTICES = 2


def player_lateral_error_m(
    player_pos: Point,
    path_points: List[Point],
) -> float:
    """XZ distance from ``player_pos`` to the closest point on the polyline."""
    if len(path_points) < 2:
        return float("inf")
    px, pz = float(player_pos[0]), float(player_pos[2])
    best = float("inf")
    for i in range(len(path_points) - 1):
        ax, az = float(path_points[i][0]), float(path_points[i][2])
        bx, bz = float(path_points[i + 1][0]), float(path_points[i + 1][2])
        dx, dz = bx - ax, bz - az
        seg_len_sq = dx * dx + dz * dz
        if seg_len_sq < 1e-12:
            t = 0.0
        else:
            t = max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / seg_len_sq))
        proj_x = ax + t * dx
        proj_z = az + t * dz
        d_sq = (px - proj_x) ** 2 + (pz - proj_z) ** 2
        if d_sq < best:
            best = d_sq
    return math.sqrt(best)


def project_player_on_polyline(
    player_pos: Point,
    path_points: List[Point],
) -> Tuple[Point, int, float, float]:
    """Project ``player_pos`` onto ``path_points``.

    Returns ``(rejoin_xyz, best_seg, t_on_seg, lateral_m)``.
    """
    if len(path_points) < 2:
        p0 = path_points[0]
        return (
            (float(p0[0]), float(p0[1]), float(p0[2])),
            0,
            0.0,
            player_lateral_error_m(player_pos, path_points),
        )

    px, py, pz = float(player_pos[0]), float(player_pos[1]), float(player_pos[2])
    best_seg = 0
    best_dist_sq = float("inf")
    best_t = 0.0

    for i in range(len(path_points) - 1):
        ax, az = float(path_points[i][0]), float(path_points[i][2])
        bx, bz = float(path_points[i + 1][0]), float(path_points[i + 1][2])
        dx, dz = bx - ax, bz - az
        seg_len_sq = dx * dx + dz * dz
        if seg_len_sq < 1e-12:
            t = 0.0
        else:
            t = max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / seg_len_sq))
        proj_x = ax + t * dx
        proj_z = az + t * dz
        d_sq = (px - proj_x) ** 2 + (pz - proj_z) ** 2
        if d_sq < best_dist_sq:
            best_dist_sq = d_sq
            best_seg = i
            best_t = t

    a = path_points[best_seg]
    b = path_points[best_seg + 1]
    ta, tb = float(a[1]), float(b[1])
    rejoin = (
        float(a[0]) + best_t * (float(b[0]) - float(a[0])),
        ta + best_t * (tb - ta),
        float(a[2]) + best_t * (float(b[2]) - float(a[2])),
    )
    lateral = math.sqrt(best_dist_sq)
    return rejoin, best_seg, best_t, lateral


def _advance_polyline_trim_index(
    player_pos: Point,
    path_points: List[Point],
) -> int:
    """Drop leading polyline vertices the player has already passed (XZ dot test)."""
    idx = 0
    n = len(path_points)
    while idx < n - 1:
        wp_curr = path_points[idx]
        wp_next = path_points[idx + 1]
        rdx = float(wp_next[0]) - float(wp_curr[0])
        rdz = float(wp_next[2]) - float(wp_curr[2])
        pdx = float(player_pos[0]) - float(wp_curr[0])
        pdz = float(player_pos[2]) - float(wp_curr[2])
        if rdx * pdx + rdz * pdz > 0:
            idx += 1
        else:
            break
    return idx


# A later stretch must be this much nearer than the origin to skip ahead.
_FORWARD_KEEP_MARGIN_M = 0.75


def forward_keep_index(player_pos: Point, path_points: List[Point]) -> int:
    """First vertex to keep when resuming off the route origin.

    Half-plane trim drops vertices the player has already passed. If they
    left the origin toward a later stretch of the path (the OSM line) and
    that stretch is closer than walking back to the start, keep from there.
    """
    n = len(path_points)
    half = _advance_polyline_trim_index(player_pos, path_points)
    if n < 3:
        return half
    px, pz = float(player_pos[0]), float(player_pos[2])
    ox, oz = float(path_points[0][0]), float(path_points[0][2])
    d_origin = math.hypot(px - ox, pz - oz)
    _rejoin, seg, _t, lat = project_player_on_polyline(player_pos, path_points[1:])
    if lat + _FORWARD_KEEP_MARGIN_M < d_origin:
        return max(half, seg + 1)
    return half


def trim_polyline_tail(
    player_pos: Point,
    path_points: List[Point],
) -> Tuple[List[Point], int]:
    """Return the remaining polyline tail and the segment index used for metadata slicing.

    The tail keeps the **original** corridor geometry — no corridor replan.
    """
    if len(path_points) < 2:
        return list(path_points), 0

    lead = forward_keep_index(player_pos, path_points)
    sub = path_points[lead:]
    if len(sub) < 2:
        sub = path_points[-2:]

    rejoin, best_seg, _best_t, _lat = project_player_on_polyline(player_pos, sub)
    tail_start = best_seg + 1
    tail = list(sub[tail_start:])
    if len(tail) < REJOIN_MIN_TAIL_VERTICES:
        tail = list(sub[max(0, len(sub) - REJOIN_MIN_TAIL_VERTICES) :])

    out: List[Point] = [rejoin]
    if tail:
        ax, az = rejoin[0], rejoin[2]
        bx, bz = float(tail[0][0]), float(tail[0][2])
        if (ax - bx) ** 2 + (az - bz) ** 2 > REJOIN_AT_POINT_M * REJOIN_AT_POINT_M:
            out.extend(tail)
        elif len(tail) > 1:
            out.extend(tail[1:])

    trim_seg = lead + best_seg
    return out, trim_seg


BridgeFn = Callable[[Point, Point], Optional[List[Point]]]


def _rejoin_seg_meta(
    original: Optional[List],
    orig_n_pts: int,
    trim_seg: int,
    bridge_seg_count: int,
    n_seg: int,
    fill,
) -> List:
    """Pad/trim per-segment metadata after a rejoin splice."""
    if original and len(original) == orig_n_pts - 1:
        head = [fill] * max(0, bridge_seg_count)
        merged = head + list(original[trim_seg:])
        if len(merged) < n_seg:
            merged = (merged + [fill] * n_seg)[:n_seg]
        else:
            merged = merged[:n_seg]
        return merged
    return [fill] * n_seg


def polyline_rejoin_from_player(
    player_pos: Point,
    path_points: List[Point],
    *,
    bridge_fn: BridgeFn,
    segment_speeds: Optional[List[float]] = None,
    segment_classes: Optional[List[str]] = None,
    bridge_speed: float = 1.0,
    bridge_class: str = "navmesh",
) -> Optional[Tuple[List[Point], List[float], List[str]]]:
    """Trim ``path_points`` and connect ``player_pos`` with one bridge to the tail.

    Always drops vertices the player has passed. When already within
    ``REJOIN_AT_POINT_M`` of the rejoin point, skip the bridge and
    keep original tail spacing (no corridor sparsify).
    ``bridge_fn(start, end)`` returns walkable bridge points (>= 2) or ``None``.
    ``bridge_speed`` / ``bridge_class`` tag that connector. Off-mesh OSM
    resume uses street pace (``"bridge"``); on-mesh rejoin stays ``1.0``.
    """
    if len(path_points) < 2:
        return None

    tail, trim_seg = trim_polyline_tail(player_pos, path_points)
    if len(tail) < 2:
        return None

    rejoin_target = tail[0]
    px, pz = float(player_pos[0]), float(player_pos[2])
    rx, rz = float(rejoin_target[0]), float(rejoin_target[2])
    dist_xz = math.sqrt((px - rx) ** 2 + (pz - rz) ** 2)

    if dist_xz <= REJOIN_AT_POINT_M:
        if dist_xz < 1.0:
            merged = list(tail)
        else:
            merged = [player_pos] + list(tail)
        bridge_seg_count = 0
    else:
        bridged = bridge_fn(player_pos, rejoin_target)
        if not bridged or len(bridged) < 2:
            return None
        bridge_pts = [
            (float(p[0]), float(p[1]), float(p[2])) for p in bridged
        ]
        from ..route_composer.geometry import dedupe_close

        # Dedupe only the bridge. Keep committed tail spacing so auto-move
        # does not cut corners and feel faster than the original stitch.
        bridge_pts = dedupe_close(bridge_pts, min_dist_m=0.20)
        merged = list(bridge_pts) + list(tail)[1:]
        bridge_seg_count = max(0, len(bridge_pts) - 1)
    if len(merged) < 2:
        return None

    n_seg = len(merged) - 1
    orig_n = len(path_points)
    speeds = _rejoin_seg_meta(
        segment_speeds, orig_n, trim_seg, bridge_seg_count, n_seg,
        float(bridge_speed),
    )
    classes = _rejoin_seg_meta(
        segment_classes, orig_n, trim_seg, bridge_seg_count, n_seg,
        str(bridge_class or "navmesh"),
    )

    return merged, speeds, classes


def prune_guided_plan_for_player(
    plan: GuidedRoutePlan,
    player_pos: Point,
    end_pos: Point,
) -> GuidedRoutePlan:
    """Return a copy of ``plan`` with corridor via-lists trimmed for ``player_pos``.

    Does not mutate the cached plan. Shortcut hop skipping still happens in
    :meth:`RouteComposer.compose_from_guided_plan` via ``_should_skip_shortcut_hop``.
    """
    from ..navigation_graph.via_utils import prune_passed_via_points

    graph_end: Optional[Point] = plan.graph_end
    successor_end: Optional[Point] = graph_end if graph_end is not None else end_pos

    walk_vias = list(plan.walk_only_vias or [])
    if walk_vias:
        walk_vias = prune_passed_via_points(
            player_pos, walk_vias, successor_end,
        )

    resolved = list(plan.resolved_corridor_vias or [])
    if resolved:
        resolved = prune_passed_via_points(
            player_pos, resolved, successor_end,
        )

    if (
        walk_vias == list(plan.walk_only_vias or [])
        and resolved == list(plan.resolved_corridor_vias or [])
    ):
        return plan

    return GuidedRoutePlan(
        chain=plan.chain,
        walk_only_vias=walk_vias,
        corridor_section=plan.corridor_section,
        resolved_corridor_vias=resolved,
        graph_end=plan.graph_end,
        has_shortcut=plan.has_shortcut,
        chain_hops=plan.chain_hops,
        graph_distance_m=plan.graph_distance_m,
        graph_time_s=plan.graph_time_s,
        navmesh_between_nodes=bool(getattr(plan, "navmesh_between_nodes", False)),
    )


def walk_only_plan_from_vias(
    via_points: List[Point],
    *,
    corridor_section: Optional[str] = None,
    graph_end: Optional[Point] = None,
) -> GuidedRoutePlan:
    """Synthetic guided plan for POI / quiet routes that only stored corridor vias."""
    vias = list(via_points)
    return GuidedRoutePlan(
        chain=None,
        walk_only_vias=vias,
        corridor_section=corridor_section,
        resolved_corridor_vias=vias,
        graph_end=graph_end,
        has_shortcut=False,
        chain_hops=0,
        graph_distance_m=0.0,
        graph_time_s=0.0,
    )


__all__ = [
    "GUIDED_REJOIN_MAX_LATERAL_M",
    "GUIDED_REJOIN_ROUTE_IDS",
    "REJOIN_AT_POINT_M",
    "player_lateral_error_m",
    "forward_keep_index",
    "polyline_rejoin_from_player",
    "prune_guided_plan_for_player",
    "project_player_on_polyline",
    "trim_polyline_tail",
    "walk_only_plan_from_vias",
]
