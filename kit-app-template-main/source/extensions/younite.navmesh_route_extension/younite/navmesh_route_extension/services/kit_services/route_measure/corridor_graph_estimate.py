"""Fast player→POI distance/time from corridor_map.json + live ring geometry."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..waypoint_router.config import UPPER_SECTION_BRANCH
from ..waypoint_router.geom import dist_xz
from ..waypoint_router.ring_navmesh import nearest_index
from ..waypoint_router.ring_path import ring_travel_distance

from .constants import DEFAULT_WALK_SPEED_M_PER_S

Point = Tuple[float, float, float]

_map_cache: Optional[Dict[str, Any]] = None

# Fixed add-ons when the POI sits off the main concourse ring (cm, stage units).
_ZONE_EXTRA_CM: Dict[str, float] = {
    "main_concourse": 0.0,
    "below_concourse": 450.0,
    "upper_bowl_branch": 0.0,  # computed from branch chain when possible
}

POI_LIST_TYPES = frozenset({"restroom", "quiet_zone"})
POI_NAV_ROUTE_IDS = frozenset({"poi_nav", "quiet_zone_nav"})
COMPARE_LOG_PREFIX = "[POI_ESTIMATE_COMPARE]"

_VERTICAL_LIFT_THRESHOLD_CM = 350.0
_shortcuts_min_hop_cm_cache: Optional[float] = None


def _find_data_dir() -> Optional[str]:
    from ....events.poi_state import find_data_dir

    return find_data_dir()


def load_corridor_map(data_dir: Optional[str] = None) -> Dict[str, Any]:
    global _map_cache
    if _map_cache is not None:
        return _map_cache
    root = data_dir or _find_data_dir()
    if not root:
        _map_cache = {}
        return _map_cache
    path = os.path.join(root, "corridor_map.json")
    if not os.path.isfile(path):
        print(f"[corridor_graph] corridor_map.json not found: {path}")
        _map_cache = {}
        return _map_cache
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        _map_cache = raw if isinstance(raw, dict) else {}
        print(f"[corridor_graph] Loaded corridor_map ({len(_map_cache.get('pois') or {})} POIs)")
    except Exception as exc:
        print(f"[corridor_graph] Failed to load corridor_map.json: {exc}")
        _map_cache = {}
    return _map_cache


def invalidate_corridor_map_cache() -> None:
    global _map_cache
    _map_cache = None


def _min_shortcut_hop_walk_cm(data_dir: Optional[str] = None) -> float:
    """Cheapest lift hop expressed as equivalent walk distance (cm)."""
    global _shortcuts_min_hop_cm_cache
    if _shortcuts_min_hop_cm_cache is not None:
        return _shortcuts_min_hop_cm_cache
    root = data_dir or _find_data_dir()
    hop_cm = 650.0
    if root:
        path = os.path.join(root, "shortcuts.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f) or {}
            best = float("inf")
            for group in raw.get("groups") or []:
                if not isinstance(group, dict):
                    continue
                sec = float(group.get("traversalSeconds") or 0.0) + float(
                    group.get("waitSeconds") or 0.0
                )
                if sec > 0:
                    best = min(best, sec * 130.0)
            if best < float("inf"):
                hop_cm = best
        except Exception:
            pass
    _shortcuts_min_hop_cm_cache = hop_cm
    return hop_cm


def _ring_index_for_waypoint(
    ring: list,
    waypoint_name: Optional[str],
) -> Optional[int]:
    if not waypoint_name:
        return None
    for i, (name, _) in enumerate(ring):
        if name == waypoint_name:
            return i
    return None


def _branch_chain_cm(section: str, all_wps: Dict[str, Point]) -> float:
    chain = UPPER_SECTION_BRANCH.get(str(section or "").upper())
    if not chain or len(chain) < 2:
        return 600.0
    total = 0.0
    for i in range(1, len(chain)):
        a = all_wps.get(chain[i - 1])
        b = all_wps.get(chain[i])
        if a is None or b is None:
            return 600.0
        total += dist_xz(a, b)
    return total


def _nearest_section_from_ring(
    dest_pos: Point,
    ring: list,
    sections: Dict[str, Any],
) -> Tuple[str, int]:
    best_section = ""
    best_idx = nearest_index(ring, dest_pos)
    best_d = float("inf")
    for letter, meta in (sections or {}).items():
        if not isinstance(meta, dict):
            continue
        wp_name = str(meta.get("waypoint") or f"nav_waypoint_{letter}")
        idx = _ring_index_for_waypoint(ring, wp_name)
        if idx is None:
            continue
        d = dist_xz(dest_pos, ring[idx][1])
        if d < best_d:
            best_d = d
            best_section = str(letter)
            best_idx = idx
    if not best_section and ring:
        best_idx = nearest_index(ring, dest_pos)
    return best_section, best_idx


def _resolve_poi_ring_index(
    poi_entry: Optional[Dict[str, Any]],
    dest_pos: Point,
    ring: list,
    sections: Dict[str, Any],
) -> Tuple[int, str, str, str]:
    if poi_entry:
        idx = poi_entry.get("ring_index")
        wp = poi_entry.get("ring_waypoint")
        live_idx = _ring_index_for_waypoint(ring, str(wp) if wp else None)
        if live_idx is not None:
            idx = live_idx
        elif idx is None:
            idx = nearest_index(ring, dest_pos)
        section = str(poi_entry.get("section") or "")
        zone = str(poi_entry.get("zone") or "main_concourse")
        source = "corridor_map"
        return int(idx), section, zone, source

    section, idx = _nearest_section_from_ring(dest_pos, ring, sections)
    return idx, section, "main_concourse", "nearest_section"


class GraphEstimateContext:
    """Session bundle for bulk POI list graph estimates."""

    __slots__ = (
        "player_pos",
        "player_ring_idx",
        "ring",
        "all_wps",
        "pois",
        "sections",
        "speed_m_per_s",
    )

    def __init__(
        self,
        *,
        player_pos: Point,
        player_ring_idx: int,
        ring: list,
        all_wps: Dict[str, Point],
        pois: Dict[str, Any],
        sections: Dict[str, Any],
        speed_m_per_s: float,
    ) -> None:
        self.player_pos = player_pos
        self.player_ring_idx = player_ring_idx
        self.ring = ring
        self.all_wps = all_wps
        self.pois = pois
        self.sections = sections
        self.speed_m_per_s = speed_m_per_s


def prepare_graph_context(
    stage,
    player_pos: Point,
    *,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
    data_dir: Optional[str] = None,
) -> Optional[GraphEstimateContext]:
    if stage is None:
        return None
    from ..waypoint_router.cache import build_caches, get_all_waypoints, get_ring

    build_caches(stage)
    ring = get_ring()
    all_wps = get_all_waypoints() or {}
    if not ring or len(ring) < 2:
        return None

    cmap = load_corridor_map(data_dir)
    graph = cmap.get("graph") if isinstance(cmap.get("graph"), dict) else {}
    ring_meta = graph.get("ring") if isinstance(graph.get("ring"), dict) else {}
    sections = ring_meta.get("sections") if isinstance(ring_meta.get("sections"), dict) else {}
    pois = cmap.get("pois") if isinstance(cmap.get("pois"), dict) else {}

    return GraphEstimateContext(
        player_pos=player_pos,
        player_ring_idx=nearest_index(ring, player_pos),
        ring=ring,
        all_wps=all_wps,
        pois=pois,
        sections=sections,
        speed_m_per_s=float(speed_m_per_s),
    )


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

    poi_ring_idx, section, zone, source = _resolve_poi_ring_index(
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

    extra_cm = float(_ZONE_EXTRA_CM.get(zone, 0.0))
    if zone == "upper_bowl_branch" and section:
        extra_cm = _branch_chain_cm(section, ctx.all_wps)

    total_cm = approach_cm + ring_cm + tail_cm + extra_cm

    graph_via_shortcut_hint = False
    graph_lift_hop_cm = 0.0
    dy = abs(float(dest_pos[1]) - float(ctx.player_pos[1]))
    if dy >= _VERTICAL_LIFT_THRESHOLD_CM:
        graph_lift_hop_cm = _min_shortcut_hop_walk_cm()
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


def _section_ring_index(
    ctx: GraphEstimateContext,
    section: str,
) -> Optional[int]:
    sec = str(section or "").strip().upper()
    if not sec:
        return None
    meta = ctx.sections.get(sec)
    if not isinstance(meta, dict):
        return None
    wp_name = str(meta.get("waypoint") or f"nav_waypoint_{sec}")
    return _ring_index_for_waypoint(ctx.ring, wp_name)


def estimate_graph_to_seat(
    ctx: GraphEstimateContext,
    dest_pos: Point,
    section: str,
) -> Optional[Dict[str, Any]]:
    """Fast ring + upper-bowl branch estimate for a seat destination."""
    sec = str(section or "").strip().upper()
    poi_ring_idx = _section_ring_index(ctx, sec)
    if poi_ring_idx is None:
        poi_ring_idx = nearest_index(ctx.ring, dest_pos)
        sec = sec or _nearest_section_from_ring(dest_pos, ctx.ring, ctx.sections)[0]

    player_ring_pos = ctx.ring[ctx.player_ring_idx][1]
    poi_ring_pos = ctx.ring[poi_ring_idx][1]

    approach_cm = dist_xz(ctx.player_pos, player_ring_pos)
    if ctx.player_ring_idx != poi_ring_idx:
        ring_cm = ring_travel_distance(ctx.ring, ctx.player_ring_idx, poi_ring_idx)
    else:
        ring_cm = 0.0
    tail_cm = dist_xz(poi_ring_pos, dest_pos)
    branch_cm = _branch_chain_cm(sec, ctx.all_wps) if sec in UPPER_SECTION_BRANCH else 0.0

    total_cm = approach_cm + ring_cm + tail_cm + branch_cm

    graph_via_shortcut_hint = False
    graph_lift_hop_cm = 0.0
    dy = abs(float(dest_pos[1]) - float(ctx.player_pos[1]))
    if dy >= _VERTICAL_LIFT_THRESHOLD_CM:
        graph_lift_hop_cm = _min_shortcut_hop_walk_cm()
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
            total += _branch_chain_cm(sec, ctx.all_wps)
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
):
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


@dataclass(frozen=True)
class ShortcutGraphBundle:
    """Corridor-map graph estimators for shortcut hop ranking."""

    graph_walk_len_cm: Any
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


def _active_navmesh_override():
    """Cached handle for walking / wheelchair (see :class:`NavMeshModeCache`)."""
    try:
        from ..route_composer.registry import get_route_composer

        composer = get_route_composer()
        mode_cache = getattr(composer, "_mode_cache", None)
        if mode_cache is not None:
            return mode_cache.get_active_navmesh()
    except Exception:
        pass
    return None


def _active_navmesh_mode() -> str:
    try:
        from ..route_composer.registry import get_route_composer

        composer = get_route_composer()
        mode_cache = getattr(composer, "_mode_cache", None)
        if mode_cache is not None:
            return str(mode_cache.get_active_mode() or "walking")
    except Exception:
        pass
    return "walking"


def _navmesh_walk_len_cm(a: Point, b: Point) -> Optional[float]:
    from ....scripts.navmesh_shortest_path import navmesh_path_length_cm

    try:
        d = navmesh_path_length_cm(
            a,
            b,
            navmesh_override=_active_navmesh_override(),
        )
        if d is None or d <= 0 or d == float("inf"):
            return None
        return float(d)
    except Exception:
        return None


def _composer_same_tier_skip(
    player_pos: Point,
    dest_pos: Point,
    *,
    prefer_shortcuts: bool,
) -> Tuple[bool, Optional[float], float]:
    """Mirror RouteComposer tier-cut shortcut pre-pass skip (informational)."""
    dy = abs(float(dest_pos[1]) - float(player_pos[1]))
    if prefer_shortcuts:
        return False, None, dy
    try:
        from ..shortcut_router import get_shortcut_router
        from ..shortcut_router.vertical_filters import (
            elevator_tier_cut_cm,
            is_same_tier_span,
        )

        router = get_shortcut_router()
        if router is None:
            return False, None, dy
        tier_cut = elevator_tier_cut_cm(router.get_groups())
        if tier_cut is None:
            return False, None, dy
        if is_same_tier_span(player_pos, dest_pos, tier_cut):
            if _navmesh_walk_len_cm(player_pos, dest_pos) is not None:
                return True, tier_cut, dy
        return False, tier_cut, dy
    except Exception:
        return False, None, dy


def probe_shortcut_evaluation(
    player_pos: Point,
    dest_pos: Point,
    *,
    shortcuts_enabled: bool,
    prefer_shortcuts: bool = False,
    corridor_section: Optional[str] = None,
    via_points: Optional[List[Point]] = None,
    stage=None,
) -> Dict[str, Any]:
    """Run ShortcutRouter for compare logging (graph pre-rank, no NavMesh confirms)."""
    summary: Dict[str, Any] = {
        "shortcuts_enabled": bool(shortcuts_enabled),
        "prefer_shortcuts": bool(prefer_shortcuts),
    }
    dy = abs(float(dest_pos[1]) - float(player_pos[1]))
    summary["delta_y_cm"] = dy
    same_tier, tier_cut, _ = _composer_same_tier_skip(
        player_pos, dest_pos, prefer_shortcuts=prefer_shortcuts,
    )
    summary["composer_same_tier_skip"] = same_tier
    summary["composer_tier_cut_cm"] = tier_cut

    if not shortcuts_enabled:
        summary["outcome"] = "shortcuts_disabled"
        summary["reject_reason"] = "Route shortcuts disabled (dev testing toggle)"
        return summary

    from ..shortcut_router import get_shortcut_router

    router = get_shortcut_router()
    if router is None or not router.is_enabled():
        summary["outcome"] = "router_unavailable"
        return summary

    from .corridor_shortcut_plan import (
        corridor_graph_end_point,
        evaluate_corridor_shortcut_chain,
        navmesh_walk_len_or_inf,
    )

    graph_end = corridor_graph_end_point(
        dest_pos,
        corridor_section=corridor_section,
        stage=stage,
    )

    chain, _resolved = evaluate_corridor_shortcut_chain(
        player_pos,
        graph_end,
        navmesh_walk_len_or_inf,
        corridor_section=corridor_section,
        via_points=via_points,
        stage=stage,
        prefer_shortcut=prefer_shortcuts,
        max_navmesh_confirms=0,
        log_decision=False,
        eval_summary=summary,
    )
    if chain is not None:
        summary["chain_hops"] = len(chain.hops)
    return summary


def _format_shortcut_compare_lines(
    shortcut_summary: Dict[str, Any],
    *,
    route_used_shortcut: bool,
    shortcut_eval_always: bool = False,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
) -> List[str]:
    lines: List[str] = []
    prefix = COMPARE_LOG_PREFIX

    if not shortcut_summary.get("shortcuts_enabled"):
        lines.append(f"{prefix}   enabled=no  outcome=shortcuts disabled")
        lines.append(
            f"{prefix}   composed_route_used_lift={route_used_shortcut} "
            f"(dev: turn route shortcuts back ON to evaluate lifts)"
        )
        return lines

    dy = float(shortcut_summary.get("delta_y_cm") or 0.0)
    lines.append(f"{prefix}   enabled=yes  prefer={shortcut_summary.get('prefer_shortcuts')}")
    lines.append(f"{prefix}   |dY|={dy:.0f} cm")

    if shortcut_eval_always:
        lines.append(
            f"{prefix}   compose_shortcut_eval_always=yes "
            f"(seat_nav / poi_nav / quiet_zone_nav — same-tier skip bypassed)"
        )
    elif shortcut_summary.get("composer_same_tier_skip"):
        tier = shortcut_summary.get("composer_tier_cut_cm")
        lines.append(
            f"{prefix}   composer_same_tier_skip=yes (|dY| < tier_cut={tier:.0f} cm) "
            f"— RouteComposer may skip ShortcutRouter pre-pass"
        )
    else:
        lines.append(f"{prefix}   composer_same_tier_skip=no")

    direct = shortcut_summary.get("direct_cm")
    baseline = shortcut_summary.get("baseline_cm")
    compare = shortcut_summary.get("compare_cm")
    if baseline is not None:
        lines.append(
            f"{prefix}   corridor_baseline={float(baseline):.0f} cm "
            f"(graph via-chain; compare against this, not point-to-point NavMesh)"
        )
    elif direct is not None:
        lines.append(
            f"{prefix}   direct_navmesh={float(direct):.0f} cm "
            f"({float(direct) / 100.0 / speed_m_per_s:.0f} s walk equiv)"
        )
    else:
        lines.append(f"{prefix}   direct_navmesh=UNREACHABLE")
    if compare is not None and baseline is not None and direct is not None:
        compare_label = str(shortcut_summary.get("compare_label") or "baseline")
        if float(compare) > float(baseline):
            lines.append(
                f"{prefix}   lift_compare={compare_label}={float(compare):.0f} cm "
                f"(cross-floor |dY|; beats flat corridor baseline {float(baseline):.0f} cm)"
            )
        else:
            lines.append(
                f"{prefix}   point_to_point_navmesh={float(direct):.0f} cm "
                f"(not used for lift compare when corridor baseline is set)"
            )

    outcome = str(shortcut_summary.get("outcome") or "?")
    gc = shortcut_summary.get("graph_candidates")
    nc = shortcut_summary.get("navmesh_confirms")
    graph_note = ""
    if gc is not None:
        graph_note = f" graph_candidates={gc} navmesh_confirms={nc}"
    lines.append(
        f"{prefix}   ShortcutRouter probe: outcome={outcome}{graph_note} "
        f"groups={shortcut_summary.get('groups_evaluated')} "
        f"candidates={shortcut_summary.get('candidate_count')}"
    )

    best_feasible = shortcut_summary.get("best_feasible_hop_detail")
    if best_feasible:
        lines.append(f"{prefix}   best_feasible_hop: {best_feasible}")
        bft = shortcut_summary.get("best_feasible_hop_total_cm")
        if bft is not None:
            lines.append(f"{prefix}   best_feasible_hop_total={float(bft):.0f} cm")

    chosen = shortcut_summary.get("chosen_plan_detail")
    if chosen:
        lines.append(f"{prefix}   router_winner: {chosen}")
    else:
        reason = shortcut_summary.get("reject_reason")
        if reason:
            lines.append(f"{prefix}   why_no_lift: {reason}")

    lines.append(
        f"{prefix}   composed_route_used_lift={route_used_shortcut} "
        f"(actual path drawn)"
    )
    if route_used_shortcut and not chosen:
        lines.append(
            f"{prefix}   NOTE: route used lift but strict probe did not — "
            f"corridor vias / compose path may differ from direct probe"
        )
    elif not route_used_shortcut and chosen:
        lines.append(
            f"{prefix}   NOTE: router picked lift but composed route walked — "
            f"check composer same-tier skip or corridor vias"
        )

    return lines


def _resolve_corridor_vias_for_probe(
    player_pos: Point,
    dest_pos: Point,
    *,
    corridor_section: Optional[str] = None,
    stage=None,
) -> Optional[List[Point]]:
    """Match shared corridor graph resolution (terminal waypoint, not seat prim)."""
    from .corridor_shortcut_plan import (
        corridor_graph_end_point,
        resolve_corridor_vias_for_graph,
    )

    graph_end = corridor_graph_end_point(
        dest_pos,
        corridor_section=corridor_section,
        stage=stage,
    )
    return resolve_corridor_vias_for_graph(
        player_pos,
        graph_end,
        corridor_section=corridor_section,
        stage=stage,
    )


def log_graph_vs_navmesh_comparison(
    *,
    poi_type: str,
    route_id: str,
    xform_id: str,
    player_pos: Point,
    dest_pos: Point,
    graph_fields: Optional[Dict[str, Any]],
    measure: Any,
    via_shortcut: bool = False,
    stage=None,
    shortcuts_enabled: bool = False,
    prefer_shortcuts: bool = False,
    shortcut_eval_always: bool = False,
) -> None:
    """Testing log: harsh corridor-map estimate vs NavMesh measure (Get directions)."""
    if measure is None:
        return
    if graph_fields is None and stage is not None:
        graph_fields = estimate_graph_for_positions(
            stage, player_pos, dest_pos, xform_id,
        )

    nav_dist = float(
        getattr(measure, "distance_meters_actual", None)
        or getattr(measure, "distance_meters_base", None)
        or 0.0
    )
    nav_time = float(
        getattr(measure, "estimated_time_seconds_actual", None)
        or getattr(measure, "estimated_time_seconds_base", None)
        or 0.0
    )

    if graph_fields:
        g_dist = float(graph_fields.get("distanceMetersGraph") or 0.0)
        g_time = float(graph_fields.get("estimatedTimeSecondsGraph") or 0.0)
        g_src = graph_fields.get("estimateSource") or "?"
        g_zone = graph_fields.get("corridorZone") or "?"
        g_sec = graph_fields.get("corridorSection") or "?"
        g_lift = bool(graph_fields.get("graphViaShortcutHint"))
        g_lift_cm = float(graph_fields.get("graphLiftHopCm") or 0.0)
    else:
        g_dist = g_time = 0.0
        g_src = g_zone = g_sec = "unavailable"
        g_lift = False
        g_lift_cm = 0.0

    probe_vias: Optional[List[Point]] = None
    if route_id in POI_NAV_ROUTE_IDS:
        probe_vias = _resolve_corridor_vias_for_probe(
            player_pos, dest_pos, stage=stage,
        )

    shortcut_summary = probe_shortcut_evaluation(
        player_pos,
        dest_pos,
        shortcuts_enabled=shortcuts_enabled,
        prefer_shortcuts=prefer_shortcuts,
        via_points=probe_vias,
        stage=stage,
    )
    shortcut_lines = _format_shortcut_compare_lines(
        shortcut_summary,
        route_used_shortcut=via_shortcut,
        shortcut_eval_always=bool(shortcut_eval_always),
    )

    d_dist = nav_dist - g_dist
    d_time = nav_time - g_time
    d_time_min = d_time / 60.0

    lift_hint_line = (
        f"lift_hint=yes (+{g_lift_cm:.0f} cm min-hop from shortcuts.json)"
        if g_lift
        else "lift_hint=no (|dY| below threshold or same floor)"
    )

    body = (
        f"\n{COMPARE_LOG_PREFIX} {'=' * 56}\n"
        f"{COMPARE_LOG_PREFIX} Get directions — {poi_type} / {xform_id or route_id}\n"
        f"{COMPARE_LOG_PREFIX} HARSH (corridor_map ring + {lift_hint_line}):\n"
        f"{COMPARE_LOG_PREFIX}   source={g_src} section={g_sec} zone={g_zone}\n"
        f"{COMPARE_LOG_PREFIX}   distance={g_dist:.1f} m  time={g_time:.0f} s "
        f"({g_time / 60.0:.1f} min)\n"
        f"{COMPARE_LOG_PREFIX} ELEVATORS / SHORTCUTS:\n"
    )
    body += "\n".join(shortcut_lines) + "\n"
    body += (
        f"{COMPARE_LOG_PREFIX} NAVMESH (full compose + measure):\n"
        f"{COMPARE_LOG_PREFIX}   distance={nav_dist:.1f} m  time={nav_time:.0f} s "
        f"({nav_time / 60.0:.1f} min)  via_shortcut={via_shortcut}\n"
        f"{COMPARE_LOG_PREFIX} DELTA (navmesh − harsh):\n"
        f"{COMPARE_LOG_PREFIX}   distance={d_dist:+.1f} m  time={d_time:+.0f} s "
        f"({d_time_min:+.1f} min)\n"
        f"{COMPARE_LOG_PREFIX} {'=' * 56}\n"
    )
    print(body)


def log_seat_shortcut_comparison(
    *,
    seat_id: str,
    corridor_section: Optional[str],
    via_waypoint_count: int,
    player_pos: Point,
    dest_pos: Point,
    measure: Any,
    via_shortcut: bool = False,
    stage=None,
    shortcuts_enabled: bool = False,
    prefer_shortcuts: bool = False,
    shortcut_eval_always: bool = False,
) -> None:
    """Testing log: seat corridor plan + lift probe vs composed NavMesh route."""
    if measure is None:
        return

    nav_dist = float(
        getattr(measure, "distance_meters_actual", None)
        or getattr(measure, "distance_meters_base", None)
        or 0.0
    )
    nav_time = float(
        getattr(measure, "estimated_time_seconds_actual", None)
        or getattr(measure, "estimated_time_seconds_base", None)
        or 0.0
    )

    sec = str(corridor_section or "").strip() or "?"
    graph_fields: Optional[Dict[str, Any]] = None
    guided_plan = None
    try:
        from . import guided_route_cache

        guided_plan = guided_route_cache.get(
            "seat_nav", player_pos, dest_pos,
        )
        if guided_plan is None:
            guided_plan = guided_route_cache.get(
                "seat_nav", "/World/PlayerCharacter", dest_pos,
            )
    except Exception:
        guided_plan = None

    if guided_plan is not None:
        graph_fields = {
            "distanceMetersGraph": guided_plan.graph_distance_m,
            "estimatedTimeSecondsGraph": guided_plan.graph_time_s,
            "corridorSection": guided_plan.corridor_section or sec,
            "graphViaShortcutHint": guided_plan.has_shortcut,
            "graphLiftHopCm": 650.0 * guided_plan.chain_hops if guided_plan.has_shortcut else 0.0,
        }
        shortcut_summary: Dict[str, Any] = {
            "shortcuts_enabled": bool(shortcuts_enabled),
            "prefer_shortcuts": bool(prefer_shortcuts),
            "outcome": "lift_chosen" if guided_plan.has_shortcut else "walk_only",
            "chain_hops": guided_plan.chain_hops,
            "chosen_plan_detail": (
                _chain_plan_detail(guided_plan.chain)
                if guided_plan.chain and guided_plan.chain.hops
                else None
            ),
        }
        if guided_plan.chain and guided_plan.chain.hops:
            h0 = guided_plan.chain.hops[0]
            ride = h0.total_cost_cm - h0.walk_to_entrance_cm - h0.walk_from_exit_cm
            shortcut_summary.update({
                "router_enabled": True,
                "graph_candidates": len(guided_plan.chain.hops),
                "best_feasible_hop_detail": (
                    f"{h0.hop.group_id} {h0.hop.from_node.node_id}->"
                    f"{h0.hop.to_node.node_id} "
                    f"walk_in={h0.walk_to_entrance_cm:.0f} ride_equiv={ride:.0f} "
                    f"walk_out={h0.walk_from_exit_cm:.0f} total={h0.total_cost_cm:.0f} cm"
                ),
            })
    elif stage is not None and sec != "?":
        ctx = prepare_graph_context(stage, player_pos)
        if ctx is not None:
            graph_fields = estimate_graph_to_seat(ctx, dest_pos, sec)

    if guided_plan is None:
        probe_vias = _resolve_corridor_vias_for_probe(
            player_pos,
            dest_pos,
            corridor_section=sec if sec != "?" else None,
            stage=stage,
        )
        shortcut_summary = probe_shortcut_evaluation(
            player_pos,
            dest_pos,
            shortcuts_enabled=shortcuts_enabled,
            prefer_shortcuts=prefer_shortcuts,
            corridor_section=sec if sec != "?" else None,
            via_points=probe_vias,
            stage=stage,
        )
    shortcut_lines = _format_shortcut_compare_lines(
        shortcut_summary,
        route_used_shortcut=via_shortcut,
        shortcut_eval_always=bool(shortcut_eval_always),
    )

    if graph_fields:
        g_dist = float(graph_fields.get("distanceMetersGraph") or 0.0)
        g_time = float(graph_fields.get("estimatedTimeSecondsGraph") or 0.0)
        g_lift = bool(graph_fields.get("graphViaShortcutHint"))
        g_lift_cm = float(graph_fields.get("graphLiftHopCm") or 0.0)
        lift_hint = (
            f"lift_hint=yes (+{g_lift_cm:.0f} cm min-hop)"
            if g_lift
            else "lift_hint=no"
        )
        graph_block = (
            f"{COMPARE_LOG_PREFIX} GRAPH (corridor_map ring + branch, {lift_hint}):\n"
            f"{COMPARE_LOG_PREFIX}   section={sec}  distance={g_dist:.1f} m  "
            f"time={g_time:.0f} s ({g_time / 60.0:.1f} min)\n"
        )
    else:
        graph_block = (
            f"{COMPARE_LOG_PREFIX} GRAPH: unavailable (need stage + section)\n"
        )

    body = (
        f"\n{COMPARE_LOG_PREFIX} {'=' * 56}\n"
        f"{COMPARE_LOG_PREFIX} Find my seat — {seat_id or 'seat_nav'}\n"
        f"{graph_block}"
        f"{COMPARE_LOG_PREFIX} CORRIDOR (plan_route section={sec}):\n"
        f"{COMPARE_LOG_PREFIX}   via_waypoints="
        f"{len(guided_plan.resolved_corridor_vias) if guided_plan else via_waypoint_count} "
        f"(ring + section branch; graph baseline for lift compare)\n"
        f"{COMPARE_LOG_PREFIX}   navmesh_phase=graph_plan_cached={guided_plan is not None}\n"
        f"{COMPARE_LOG_PREFIX} ELEVATORS / SHORTCUTS:\n"
    )
    body += "\n".join(shortcut_lines) + "\n"
    body += (
        f"{COMPARE_LOG_PREFIX} NAVMESH (stitch along cached graph plan):\n"
        f"{COMPARE_LOG_PREFIX}   distance={nav_dist:.1f} m  time={nav_time:.0f} s "
        f"({nav_time / 60.0:.1f} min)  via_shortcut={via_shortcut}\n"
        f"{COMPARE_LOG_PREFIX} {'=' * 56}\n"
    )
    print(body)


def _chain_plan_detail(chain) -> Optional[str]:
    if chain is None or not getattr(chain, "hops", None):
        return None
    parts = []
    for plan in chain.hops:
        h = plan.hop
        parts.append(
            f"{h.group_id} {h.from_node.node_id}->{h.to_node.node_id} "
            f"total={plan.total_cost_cm:.0f} cm"
        )
    return " + ".join(parts) if parts else None
