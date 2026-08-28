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


def _resolve_player_tuple(
    start_ref,
    *,
    use_ground: bool = True,
) -> Optional[Point]:
    try:
        import omni.usd

        from ..scripts.navmesh_shortest_path import resolve_position

        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return None
        ref = start_ref if isinstance(start_ref, str) else "/World/PlayerCharacter"
        gf = resolve_position(stage, ref, use_ground=use_ground)
        return (float(gf[0]), float(gf[1]), float(gf[2]))
    except Exception:
        return None


def enrich_route_vias_with_bowl(
    start_ref,
    dest_pos: Point,
    corridor_vias: Optional[List[Point]],
    *,
    route_id: str,
    corridor_section: Optional[str] = None,
    target_seat_id: Optional[str] = None,
    has_shortcut: bool = False,
) -> List[Point]:
    """Append bowl stair-aisle vias when player or dest is inside the bowl."""
    player_t = _resolve_player_tuple(start_ref)
    if player_t is None:
        return list(corridor_vias or [])
    try:
        from ..services.kit_services.bowl_connectivity.via_enrichment import (
            enrich_guided_vias,
        )

        return enrich_guided_vias(
            player_t,
            dest_pos,
            list(corridor_vias or []),
            route_id=route_id,
            corridor_section=corridor_section,
            target_seat_id=target_seat_id,
            has_shortcut=has_shortcut,
        )
    except Exception as exc:
        print(f"[navmesh_route] Bowl via enrichment failed: {exc}")
        return list(corridor_vias or [])


def prepare_guided_route_for_nav(
    route_id: str,
    start_ref,
    end_ref,
    *,
    corridor_section: Optional[str] = None,
    enable_shortcuts: bool = False,
    prefer_shortcuts: bool = False,
    target_seat_id: Optional[str] = None,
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

        walk_vias = list(guided_plan.walk_only_vias or [])
        walk_vias = enrich_route_vias_with_bowl(
            start_ref,
            dest_t,
            walk_vias,
            route_id=route_id,
            corridor_section=sec or None,
            target_seat_id=target_seat_id,
            has_shortcut=False,
        )
        return GuidedNavPrep(via_points=walk_vias, plan=guided_plan)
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
        try:
            from ..services.kit_services.navigation_graph.graph_route import try_plan_unified_vias

            unified = try_plan_unified_vias(
                player_t,
                dest_pos,
                corridor_section=sec,
            )
            if unified is not None:
                return unified
        except Exception:
            pass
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


def compute_poi_waypoints(start_ref, end_ref, *, route_id: str = "poi_nav"):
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
            dest_t = (float(end_gf[0]), float(end_gf[1]), float(end_gf[2]))
        else:
            dest_t = (float(end_ref[0]), float(end_ref[1]), float(end_ref[2]))
        try:
            from ..services.kit_services.navigation_graph.graph_route import try_plan_unified_vias

            unified = try_plan_unified_vias(player_t, dest_t)
            if unified is not None:
                return unified
        except Exception:
            pass
        corridor_vias = waypoint_router.plan_route_to_position(player_t, dest_t)
        return enrich_route_vias_with_bowl(
            ref,
            dest_t,
            corridor_vias or [],
            route_id=route_id,
            corridor_section=None,
            has_shortcut=False,
        )
    except Exception as e:
        print(f"[navmesh_route] POI waypoint routing failed, using direct path: {e}")
        return []
