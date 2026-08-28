"""Merge corridor vias with in-bowl stair-aisle helpers."""

from __future__ import annotations

from typing import List, Optional

from .path_planner import plan_bowl_suffix_vias
from .spatial_index import is_near_bowl_graph, is_player_in_target_bowl

Point = tuple[float, float, float]

BOWL_ROUTE_IDS = frozenset({"seat_nav", "poi_nav", "quiet_zone_nav"})
BOWL_PROXIMITY_CM = 8000.0
_VIA_MERGE_TOLERANCE_CM = 200.0


def _dist_xz(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dz = a[2] - b[2]
    return (dx * dx + dz * dz) ** 0.5


def bowl_routing_enabled() -> bool:
    try:
        import carb

        val = carb.settings.get_settings().get("/younite/navmesh/bowlRoutingEnabled")
        if val is None:
            return True
        if isinstance(val, str):
            return val.strip().lower() not in ("0", "false", "no", "off")
        return bool(val)
    except Exception:
        return True


def _is_wheelchair_mode() -> bool:
    """Wheelchair mesh is main-floor only — never route through bowl stairs."""
    try:
        from ..route_measure.graph_navmesh_probe import active_navmesh_mode

        return active_navmesh_mode() == "wheelchair"
    except Exception:
        return False


def is_bowl_proximity_route(
    player_pos: Point,
    dest_pos: Point,
    *,
    route_id: Optional[str] = None,
) -> bool:
    """True when bowl routing should bypass corridor skip-entirely shortcuts."""
    if route_id and route_id not in BOWL_ROUTE_IDS:
        return False
    if not bowl_routing_enabled():
        return False
    if _is_wheelchair_mode():
        return False
    return (
        is_near_bowl_graph(player_pos, max_dist_cm=BOWL_PROXIMITY_CM)
        or is_near_bowl_graph(dest_pos, max_dist_cm=BOWL_PROXIMITY_CM)
    )


def should_use_bowl(
    player_pos: Point,
    dest_pos: Point,
    route_id: str,
    *,
    has_shortcut: bool = False,
    target_seat_id: Optional[str] = None,
    corridor_section: Optional[str] = None,
) -> bool:
    if route_id not in BOWL_ROUTE_IDS:
        return False
    if has_shortcut:
        return False
    if not bowl_routing_enabled():
        return False
    if _is_wheelchair_mode():
        return False
    # Seat targets in a known section always use the bowl graph in-bowl.
    if (
        route_id == "seat_nav"
        and target_seat_id
        and str(corridor_section or "").strip()
    ):
        return True
    return is_bowl_proximity_route(player_pos, dest_pos, route_id=route_id)


def _merge_vias(corridor_vias: List[Point], bowl_vias: List[Point]) -> List[Point]:
    merged: List[Point] = []
    for pt in list(corridor_vias or []) + list(bowl_vias or []):
        t = (float(pt[0]), float(pt[1]), float(pt[2]))
        if merged and _dist_xz(merged[-1], t) < _VIA_MERGE_TOLERANCE_CM:
            continue
        merged.append(t)
    return merged


def count_vias_on_bowl_graph(
    vias: List[Point],
    *,
    tolerance_cm: float = 150.0,
) -> int:
    """Count via-points that sit on a bowl graph node (for compare logging)."""
    if not vias:
        return 0
    try:
        from .graph_loader import load_bowl_graph

        g = load_bowl_graph()
        if g is None:
            return 0
        anchors = [
            pt
            for _nid, pt, node in g.nav_spatial
            if str(node.get("type") or "") in ("stair", "row_end", "seat")
        ]
        tol_sq = tolerance_cm * tolerance_cm
        matched = 0
        for via in vias:
            vx, vy, vz = float(via[0]), float(via[1]), float(via[2])
            for ax, ay, az in anchors:
                dx, dy, dz = vx - ax, vy - ay, vz - az
                if dx * dx + dy * dy + dz * dz <= tol_sq:
                    matched += 1
                    break
        return matched
    except Exception:
        return 0


def strip_bowl_vias(
    vias: List[Point],
    *,
    tolerance_cm: float = 150.0,
) -> List[Point]:
    """Remove via-points that sit on the bowl graph (before re-enriching)."""
    if not vias:
        return []
    try:
        from .graph_loader import load_bowl_graph

        g = load_bowl_graph()
        if g is None:
            return list(vias)
        anchors = [
            pt
            for _nid, pt, node in g.nav_spatial
            if str(node.get("type") or "") in ("stair", "row_end", "seat")
        ]
        tol_sq = tolerance_cm * tolerance_cm
        kept: List[Point] = []
        for via in vias:
            vx, vy, vz = float(via[0]), float(via[1]), float(via[2])
            on_graph = False
            for ax, ay, az in anchors:
                dx, dy, dz = vx - ax, vy - ay, vz - az
                if dx * dx + dy * dy + dz * dz <= tol_sq:
                    on_graph = True
                    break
            if not on_graph:
                kept.append((vx, vy, vz))
        return kept
    except Exception:
        return list(vias)


def enrich_guided_vias(
    player_pos: Point,
    dest_pos: Point,
    corridor_vias: List[Point],
    *,
    route_id: str,
    corridor_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    has_shortcut: bool = False,
) -> List[Point]:
    """Append bowl stair-aisle vias after corridor planning.

    When the unified navigation graph is enabled, returns a single A* path
    instead of merging corridor vias with the legacy bowl graph.
    """
    if has_shortcut:
        return list(corridor_vias or [])

    try:
        from ..navigation_graph.graph_route import try_plan_unified_vias

        unified = try_plan_unified_vias(
            player_pos,
            dest_pos,
            corridor_section=corridor_section,
            target_seat_id=target_seat_id,
        )
        if unified is not None:
            return unified
    except Exception as exc:
        print(f"[nav_graph] unified enrich failed, using legacy: {exc}")

    if not should_use_bowl(
        player_pos,
        dest_pos,
        route_id,
        has_shortcut=has_shortcut,
        target_seat_id=target_seat_id,
        corridor_section=corridor_section,
    ):
        return list(corridor_vias or [])

    corridor_only = strip_bowl_vias(list(corridor_vias or []))

    in_bowl = is_player_in_target_bowl(player_pos, corridor_section)

    if in_bowl:
        bowl_vias = plan_bowl_suffix_vias(
            player_pos,
            dest_pos,
            target_seat_id=target_seat_id,
            corridor_section=corridor_section,
            player_pos=player_pos,
            in_arena_bowl=True,
        )
        if not bowl_vias:
            print(
                f"[bowl_route] enrich: in bowl but no vias "
                f"(route={route_id} section={corridor_section or '-'})"
            )
            return corridor_only
        print(
            f"[bowl_route] enrich route={route_id} "
            f"bowl-only (in target bowl) bowl={len(bowl_vias)} "
            f"section={corridor_section or '-'}"
        )
        return bowl_vias

    # Pre-bowl: keep full corridor chain; append seat-first bowl suffix after the
    # last corridor via so NavMesh follows the ring/branch before entering rows.
    junction_pos = corridor_only[-1] if corridor_only else player_pos
    bowl_vias = plan_bowl_suffix_vias(
        junction_pos,
        dest_pos,
        target_seat_id=target_seat_id,
        corridor_section=corridor_section,
        player_pos=player_pos,
        in_arena_bowl=False,
    )
    if not bowl_vias:
        return corridor_only

    merged = _merge_vias(corridor_only, bowl_vias)
    print(
        f"[bowl_route] enrich route={route_id} "
        f"corridor={len(corridor_only)} bowl={len(bowl_vias)} "
        f"merged={len(merged)} section={corridor_section or '-'}"
    )
    return merged
