"""NavMesh probes and shortcut-router evaluation for compare logging."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .corridor_graph_constants import Point


def active_navmesh_override():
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


def active_navmesh_mode() -> str:
    try:
        from ..route_composer.registry import get_route_composer

        composer = get_route_composer()
        mode_cache = getattr(composer, "_mode_cache", None)
        if mode_cache is not None:
            return str(mode_cache.get_active_mode() or "walking")
    except Exception:
        pass
    return "walking"


def is_wheelchair_mode() -> bool:
    return active_navmesh_mode() == "wheelchair"


def navmesh_walk_len_cm(a: Point, b: Point) -> Optional[float]:
    from ....scripts.navmesh_shortest_path import navmesh_path_length_cm

    try:
        d = navmesh_path_length_cm(
            a,
            b,
            navmesh_override=active_navmesh_override(),
        )
        if d is None or d <= 0 or d == float("inf"):
            return None
        return float(d)
    except Exception:
        return None


def composer_same_tier_skip(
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
            if navmesh_walk_len_cm(player_pos, dest_pos) is not None:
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
    same_tier, tier_cut, _ = composer_same_tier_skip(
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
