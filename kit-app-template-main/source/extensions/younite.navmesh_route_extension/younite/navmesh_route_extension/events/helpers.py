"""Small parsing / guided-nav helpers shared by event handlers."""

from __future__ import annotations

from typing import Any, List, NamedTuple, Optional, Tuple

from ..services.kit_services.route_measure.corridor_graph_constants import (
    POI_NAV_ROUTE_IDS,
)

Point = Tuple[float, float, float]

GUIDED_POI_ROUTE_IDS = POI_NAV_ROUTE_IDS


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
    """Append bowl stair-aisle vias for ``seat_nav`` when the graph plan is empty."""
    if route_id != "seat_nav":
        return list(corridor_vias or [])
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
    """Graph-phase plan + cache (seat / POI / quiet zone Get directions).

    ``via_points`` is ``[]`` when a lift wins, a non-empty list for walk-only
    corridor vias, or ``None`` when planning failed.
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
        if not sec and route_id in GUIDED_POI_ROUTE_IDS:
            try:
                from ..services.kit_services.navigation_graph.loader import (
                    load_navigation_graph,
                )
                from ..services.kit_services.navigation_graph.spatial_index import (
                    infer_destination_section,
                )

                g = load_navigation_graph()
                if g is not None:
                    inferred = infer_destination_section(dest_t, g)
                    if inferred:
                        sec = inferred
                        print(
                            f"[nav_graph] Guided plan section inferred: {sec} "
                            f"(route={route_id})"
                        )
            except Exception:
                pass

        guided_plan = guided_route_planner.plan_guided_route(
            player_t,
            dest_t,
            corridor_section=sec or None,
            enable_shortcuts=bool(enable_shortcuts),
            prefer_shortcuts=bool(prefer_shortcuts),
            stage=stage,
            target_seat_id=target_seat_id,
        )
        if guided_plan is None:
            return GuidedNavPrep(via_points=None, plan=None)

        guided_route_cache.clear_route(route_id)
        guided_route_cache.store(route_id, player_t, dest_t, guided_plan)
        if guided_plan.has_shortcut:
            return GuidedNavPrep(via_points=[], plan=guided_plan)

        walk_vias = list(guided_plan.walk_only_vias or [])
        if not walk_vias and route_id == "seat_nav":
            walk_vias = enrich_route_vias_with_bowl(
                start_ref,
                dest_t,
                walk_vias,
                route_id=route_id,
                corridor_section=sec or None,
                target_seat_id=target_seat_id,
                has_shortcut=False,
            )
        if not walk_vias:
            print(
                f"[nav_graph] Guided plan produced no corridor vias "
                f"(route={route_id})"
            )
            return GuidedNavPrep(via_points=None, plan=guided_plan)

        return GuidedNavPrep(via_points=walk_vias, plan=guided_plan)
    except Exception as e:
        print(f"[navmesh_route] Guided route graph plan failed: {e}")
        return GuidedNavPrep(via_points=None, plan=None)


def corridor_section_walk_vias_fallback(
    corridor_section: str,
    dest_pos: Point,
    *,
    player_ref: str = "/World/PlayerCharacter",
    target_seat_id: Optional[str] = None,
) -> List[Point]:
    """Walk-only vias when guided planning failed (seat nav fallback)."""
    try:
        import omni.usd

        from ..scripts.navmesh_shortest_path import resolve_position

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
        from ..services.kit_services.navigation_graph.nodemap_route import plan_nodemap_route

        route = plan_nodemap_route(
            player_t,
            dest_pos,
            corridor_section=sec,
            target_seat_id=target_seat_id,
            ring_only=not bool(target_seat_id),
        )
        return list(route.vias) if route else []
    except Exception:
        return []
