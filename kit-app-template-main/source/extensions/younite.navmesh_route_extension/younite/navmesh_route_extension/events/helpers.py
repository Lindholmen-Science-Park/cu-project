"""Small parsing / waypoint helpers shared by event handlers."""

from __future__ import annotations

from typing import Any, List, NamedTuple, Optional, Tuple

Point = Tuple[float, float, float]


class GuidedNavPrep(NamedTuple):
    """Result of graph-phase guided planning for Get directions / seat nav."""

    via_points: Optional[List[Point]]
    plan: Any  # GuidedRoutePlan | None — ``None`` when planning failed


def parse_vec3(payload: dict, keys: list[str]):
    for k in keys:
        if k not in payload:
            continue
        v = payload.get(k)
        if isinstance(v, (list, tuple)) and len(v) >= 3:
            try:
                return (float(v[0]), float(v[1]), float(v[2]))
            except Exception:
                continue
        if isinstance(v, dict):
            x = v.get("x", v.get("X"))
            y = v.get("y", v.get("Y"))
            z = v.get("z", v.get("Z"))
            if x is not None and y is not None and z is not None:
                try:
                    return (float(x), float(y), float(z))
                except Exception:
                    continue
    return None


def prepare_guided_route_for_nav(
    route_id: str,
    start_ref,
    end_ref,
    *,
    corridor_section: Optional[str] = None,
    enable_shortcuts: bool = False,
    prefer_shortcuts: bool = False,
) -> GuidedNavPrep:
    """Graph-phase plan + cache (seat / POI Get directions).

    ``via_points`` is ``[]`` when a lift wins, a non-empty list for walk-only
    corridor vias, or ``None`` when planning failed (caller may fall back).
    """
    try:
        import omni.usd

        from ..scripts.navmesh_shortest_path import resolve_position
        from ..services.kit_services.route_measure import (
            guided_route_cache,
            guided_route_planner,
        )

        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return GuidedNavPrep(via_points=None, plan=None)

        player_ref = (
            start_ref if isinstance(start_ref, str) else "/World/PlayerCharacter"
        )
        player_gf = resolve_position(stage, player_ref, use_ground=True)
        player_t = (
            float(player_gf[0]),
            float(player_gf[1]),
            float(player_gf[2]),
        )
        if isinstance(end_ref, str):
            end_gf = resolve_position(stage, end_ref, use_ground=False)
            dest_t = (float(end_gf[0]), float(end_gf[1]), float(end_gf[2]))
        else:
            dest_t = (float(end_ref[0]), float(end_ref[1]), float(end_ref[2]))

        sec = str(corridor_section).strip() if corridor_section else ""
        guided_plan = guided_route_planner.plan_guided_route(
            player_t,
            dest_t,
            corridor_section=sec or None,
            enable_shortcuts=bool(enable_shortcuts),
            prefer_shortcuts=bool(prefer_shortcuts),
            stage=stage,
        )
        if guided_plan is None:
            return GuidedNavPrep(via_points=None, plan=None)

        guided_route_cache.store(route_id, start_ref, end_ref, guided_plan)
        if guided_plan.has_shortcut:
            return GuidedNavPrep(via_points=[], plan=guided_plan)
        return GuidedNavPrep(
            via_points=list(guided_plan.walk_only_vias or []),
            plan=guided_plan,
        )
    except Exception as e:
        print(f"[navmesh_route] Guided route graph plan failed: {e}")
        return GuidedNavPrep(via_points=None, plan=None)


def corridor_section_walk_vias_fallback(
    corridor_section: str,
    dest_pos: Point,
    *,
    player_ref: str = "/World/PlayerCharacter",
) -> List[Point]:
    """Walk-only corridor vias when guided planning failed (seat nav fallback)."""
    try:
        import omni.usd

        from ..scripts.navmesh_shortest_path import resolve_position
        from ..services.kit_services.route_measure.corridor_shortcut_plan import (
            corridor_graph_end_point,
            resolve_corridor_vias_for_graph,
        )

        sec = str(corridor_section).strip().upper()
        if not sec:
            return []
        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return []
        player_gf = resolve_position(stage, player_ref, use_ground=True)
        player_t = (
            float(player_gf[0]),
            float(player_gf[1]),
            float(player_gf[2]),
        )
        graph_end = corridor_graph_end_point(
            dest_pos,
            corridor_section=sec,
            stage=stage,
        )
        return (
            resolve_corridor_vias_for_graph(
                player_t,
                graph_end,
                corridor_section=sec,
                stage=stage,
            )
            or []
        )
    except Exception:
        return []


def compute_poi_waypoints(start_ref, end_ref):
    """Compute corridor waypoints for a POI route. Returns list or None."""
    try:
        import omni.usd

        from ..services.kit_services import waypoint_router
        from ..scripts.navmesh_shortest_path import resolve_position

        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return []
        ref = start_ref if isinstance(start_ref, str) else "/World/PlayerCharacter"
        player_gf = resolve_position(stage, ref, use_ground=True)
        player_t = (float(player_gf[0]), float(player_gf[1]), float(player_gf[2]))
        if isinstance(end_ref, str):
            end_gf = resolve_position(stage, end_ref, use_ground=False)
            target_t = (float(end_gf[0]), float(end_gf[1]), float(end_gf[2]))
        else:
            target_t = (float(end_ref[0]), float(end_ref[1]), float(end_ref[2]))
        return waypoint_router.plan_route_to_position(player_t, target_t)
    except Exception as e:
        print(f"[navmesh_route] POI waypoint routing failed, using direct path: {e}")
        return []
