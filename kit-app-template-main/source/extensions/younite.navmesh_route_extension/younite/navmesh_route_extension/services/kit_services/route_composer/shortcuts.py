"""Shortcut pre-pass and shortcut-chain route assembly."""
from __future__ import annotations

from typing import List, Optional, Tuple

from .context import ComposeContext
from .finalize import finalize_route
from .geometry import xz_dist2
from .types import DEFAULT_ISLAND, ComposedLeg, ComposedRoute, Vec3

# A via farther than this from the outside node is a different graph node.
_BRIDGE_VIA_MATCH_M = 15.0


class ShortcutsMixin:
    """Elevator / lift shortcut routing."""

    def _try_shortcut_route(
        self, start: Vec3, end: Vec3, ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        """Build a ComposedRoute when a shortcut chain beats direct walking."""
        try:
            from ..shortcut_router import get_shortcut_router
            from ..shortcut_router.vertical_filters import (
                elevator_tier_cut_m,
                is_same_tier_span,
            )
        except Exception as exc:
            print(f"[shortcut_router] import failed: {exc}")
            return None
        router = get_shortcut_router()
        if router is None:
            print("[shortcut_router] singleton not registered")
            return None
        if not router.is_enabled():
            print("[shortcut_router] disabled — route shortcuts turned off")
            return None
        try:
            groups = router.get_groups()
        except Exception as exc:
            print(f"[shortcut_router] get_groups failed: {exc}")
            return None
        if not groups:
            try:
                router.reload()
                groups = router.get_groups()
            except Exception:
                groups = []
        if not groups:
            print("[shortcut_router] no groups loaded (check shortcuts.json + USD)")
            return None

        def _walk_len(a: Vec3, b: Vec3) -> Optional[float]:
            pts = self._navmesh_leg(a, b, ctx)
            if pts is None or len(pts) < 2:
                return None
            total = 0.0
            for i in range(1, len(pts)):
                p, q = pts[i - 1], pts[i]
                dx = p[0] - q[0]
                dz = p[2] - q[2]
                total += (dx * dx + dz * dz) ** 0.5
            return total

        if not ctx.prefer_shortcuts and not ctx.shortcut_eval_always:
            try:
                tier_cut = elevator_tier_cut_m(groups)
                if tier_cut is not None and is_same_tier_span(start, end, tier_cut):
                    if _walk_len(start, end) is not None:
                        return None
            except Exception:
                pass

        preset_vias = list(ctx.via_points) if ctx.via_points else None
        graph_end: Vec3 = (
            ctx.corridor_graph_end
            if ctx.corridor_graph_end is not None
            else end
        )

        try:
            import omni.usd

            from ..route_measure.corridor_shortcut_plan import (
                corridor_graph_end_point,
                evaluate_corridor_shortcut_chain,
            )

            stage = omni.usd.get_context().get_stage()
            if ctx.corridor_graph_end is None and ctx.corridor_section and stage:
                ge = corridor_graph_end_point(
                    end,
                    corridor_section=ctx.corridor_section,
                    stage=stage,
                )
                graph_end = (float(ge[0]), float(ge[1]), float(ge[2]))

            chain, _resolved = evaluate_corridor_shortcut_chain(
                start,
                graph_end,
                _walk_len,
                corridor_section=ctx.corridor_section,
                via_points=preset_vias,
                stage=stage,
                prefer_shortcut=ctx.prefer_shortcuts,
                max_navmesh_confirms=None,
                log_decision=True,
            )
        except Exception as exc:
            print(f"[route_composer] shortcut router failed: {exc}")
            return None
        if chain is None or not chain.hops:
            return None

        if ctx.corridor_graph_end is None:
            ctx = ComposeContext(
                camera_area_costs=ctx.camera_area_costs,
                sound_area_costs=ctx.sound_area_costs,
                via_points=ctx.via_points,
                enable_corridor_routing=ctx.enable_corridor_routing,
                corridor_section=ctx.corridor_section,
                enable_shortcuts=ctx.enable_shortcuts,
                prefer_shortcuts=ctx.prefer_shortcuts,
                shortcut_eval_always=ctx.shortcut_eval_always,
                apply_navmesh_validated_straighten=ctx.apply_navmesh_validated_straighten,
                is_stale=ctx.is_stale,
                debug_log=ctx.debug_log,
                allow_osm_bridge=ctx.allow_osm_bridge,
                corridor_graph_end=graph_end,
            )

        return self._composed_route_from_shortcut_chain(start, end, chain, ctx)

    def compose_from_guided_plan(
        self,
        start: Vec3,
        end: Vec3,
        plan,
        *,
        camera_area_costs: Optional[dict] = None,
        sound_area_costs: Optional[dict] = None,
        apply_navmesh_validated_straighten: bool = False,
        prune_progress: bool = True,
    ) -> Optional[ComposedRoute]:
        """Phase 2: stitch a graph-phase GuidedRoutePlan.

        On the stadium mesh this is a NavMesh stitch. Off the mesh (city)
        it prefixes the OSM bridge to the closest outside node, then stitches.
        """
        if prune_progress:
            try:
                from ..route_measure.guided_route_progress import (
                    prune_guided_plan_for_player,
                )

                plan = prune_guided_plan_for_player(plan, start, end)
            except Exception:
                pass
        ctx = ComposeContext(
            camera_area_costs=dict(camera_area_costs) if camera_area_costs else None,
            sound_area_costs=dict(sound_area_costs) if sound_area_costs else None,
            via_points=None,
            enable_corridor_routing=True,
            corridor_section=getattr(plan, "corridor_section", None),
            enable_shortcuts=False,
            prefer_shortcuts=False,
            apply_navmesh_validated_straighten=bool(apply_navmesh_validated_straighten),
            corridor_graph_end=getattr(plan, "graph_end", None),
        )
        if not self._is_on_navmesh(start):
            print(
                "[guided_route] player off NavMesh — OSM bridge then nodemap "
                "stitch"
            )
            return self._compose_guided_from_city(start, end, plan, ctx)
        if plan.has_shortcut and plan.chain and plan.chain.hops:
            return self._composed_route_from_shortcut_chain(
                start, end, plan.chain, ctx,
            )
        vias = list(plan.walk_only_vias or [])
        if vias:
            island = self._identify_island(start) or DEFAULT_ISLAND
            corridor_end = ctx.corridor_graph_end if ctx.corridor_graph_end is not None else end
            return self._build_multi_segment_navmesh_route(
                start,
                end,
                island,
                vias,
                ctx,
                corridor_end=corridor_end,
                straight_edges=not bool(getattr(plan, "navmesh_between_nodes", False)),
            )
        try:
            from ..route_measure.corridor_shortcut_plan import (
                corridor_graph_end_point,
                resolve_corridor_vias_for_graph,
            )

            sec = getattr(plan, "corridor_section", None)
            graph_end = corridor_graph_end_point(
                end,
                corridor_section=sec,
            )
            fallback_vias = resolve_corridor_vias_for_graph(
                start,
                graph_end,
                corridor_section=sec,
                dest_pos=end,
            )
            if fallback_vias:
                print(
                    f"[guided_route] Late graph vias fallback: {len(fallback_vias)} "
                    "ring waypoints (avoiding direct NavMesh through bowl)"
                )
                island = self._identify_island(start) or DEFAULT_ISLAND
                return self._build_multi_segment_navmesh_route(
                    start,
                    end,
                    island,
                    fallback_vias,
                    ctx,
                    corridor_end=graph_end,
                )
        except Exception:
            pass
        return self._same_navmesh(start, end, self._identify_island(start) or DEFAULT_ISLAND, ctx)

    def _compose_guided_from_city(
        self,
        start: Vec3,
        end: Vec3,
        plan,
        ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        """City first-person guided route: OSM to the outside node, then nodemap.

        The street leg is the same stitch as overview. The indoor leg is a
        fresh nodemap from that outside node, not the city plan's vias —
        those include the building outline.
        """
        end_island = self._identify_island(end) or DEFAULT_ISLAND
        mode = self._active_osm_mode()
        for label, bridge, gate_node in self._bridge_plan(
            start, end, island=end_island, mode=mode, is_stale=ctx.is_stale,
        ):
            indoor = self._guided_indoor_from_bridge(
                bridge, end, plan, ctx, end_island,
            )
            if indoor is None or not indoor.legs:
                continue
            osm_leg = self._handover_street_leg(
                start, bridge, ctx, mode=mode, label=label, gate_node=gate_node,
                gate_is_head=False,
            )
            if osm_leg is None:
                continue
            legs = [osm_leg, *list(indoor.legs)]
            print(
                f"[route_composer] guided osm→navmesh bridge={label} "
                f"({bridge[0]:.0f},{bridge[1]:.0f},{bridge[2]:.0f}) "
                f"osm_pts={len(osm_leg.points)} indoor_legs={len(indoor.legs)}"
            )
            return finalize_route(legs, None, end_island)
        return None

    def _guided_indoor_from_bridge(
        self,
        bridge: Vec3,
        end: Vec3,
        plan,
        ctx: ComposeContext,
        end_island: str,
    ) -> Optional[ComposedRoute]:
        """Nodemap from the plaza node, as if the player were already standing there.

        The city plan's via list includes the building-outline walk. Stitching
        those points from the door hugs the wall. Replan on the graph from
        the bridge so the indoor path is the same node chain a plaza start uses.
        """
        if plan.has_shortcut and plan.chain and plan.chain.hops:
            lifted = self._composed_route_from_shortcut_chain(
                bridge, end, plan.chain, ctx,
            )
            if lifted is not None:
                return lifted
        vias, from_gate = _nodemap_vias_from_bridge(bridge, end, plan)
        if not vias:
            print(
                "[guided_route] nodemap replan from bridge produced no vias "
                f"({bridge[0]:.0f},{bridge[1]:.0f},{bridge[2]:.0f})"
            )
            return None
        return self._build_multi_segment_navmesh_route(
            bridge,
            end,
            end_island,
            vias,
            ctx,
            straight_edges=not from_gate,
        )

    def _shortcut_leg_meta(self, plan) -> dict:
        h = plan.hop
        return {
            "groupId": h.group_id,
            "type": h.type_,
            "fromPrimPath": h.from_node.prim_path,
            "toPrimPath": h.to_node.prim_path,
            "fromNodeId": h.from_node.node_id,
            "toNodeId": h.to_node.node_id,
            "fromLabel": h.from_node.label,
            "toLabel": h.to_node.label,
            "traversalSeconds": h.traversal_seconds,
        }

    @staticmethod
    def _should_skip_shortcut_hop(player_pos: Vec3, plan) -> bool:
        """True when the player is already on the hop exit tier (e.g. took stairs)."""
        try:
            from ..shortcut_router.constants import (
                NEAR_SHORTCUT_NODE_XZ_M,
                NEAR_SHORTCUT_NODE_Y_M,
            )
            from ..shortcut_router.plan_helpers import _xz_dist_m
        except Exception:
            return False

        entrance = plan.hop.from_node.pos
        exit_ = plan.hop.to_node.pos
        py = float(player_pos[1])
        dy_exit = abs(py - float(exit_[1]))
        dy_entrance = abs(py - float(entrance[1]))
        xz_exit = _xz_dist_m(player_pos, exit_)

        if dy_exit <= NEAR_SHORTCUT_NODE_Y_M and dy_exit + 0.80 < dy_entrance:
            return True
        if (
            dy_exit <= NEAR_SHORTCUT_NODE_Y_M
            and xz_exit <= NEAR_SHORTCUT_NODE_XZ_M
        ):
            return True
        return False

    def _composed_route_from_shortcut_chain(
        self,
        start: Vec3,
        end: Vec3,
        chain,
        ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        """Build navmesh / shortcut legs for one- or two-hop chains."""
        legs: List[ComposedLeg] = []
        start_island: Optional[str] = None
        end_island: Optional[str] = None
        active_hops = list(chain.hops)
        walk_start = start
        exit_floor_y: Optional[float] = None

        if (
            active_hops
            and self._should_skip_shortcut_hop(walk_start, active_hops[0])
        ):
            h = active_hops[0].hop
            print(
                "[route_composer] Skipping shortcut hop "
                f"{h.group_id} {h.from_node.node_id}->{h.to_node.node_id} "
                "— player already on exit tier (stairs / ring)"
            )
            exit_floor_y = float(active_hops[0].hop.to_node.pos[1])
            active_hops = active_hops[1:]

        for i, plan in enumerate(active_hops):
            hop_start = (
                walk_start if i == 0 else active_hops[i - 1].hop.to_node.pos
            )
            in_island = self._identify_island(plan.hop.from_node.pos)
            if start_island is None:
                start_island = in_island
            leg_in = self._shortcut_navmesh_walk_polyline(
                hop_start,
                plan.hop.from_node.pos,
                in_island,
                ctx,
                shortcut_walk_to_entrance=(i == 0 and walk_start == start),
                inter_shortcut_walk=(i > 0),
                post_elevator_floor_y=(
                    float(active_hops[i - 1].hop.to_node.pos[1]) if i > 0 else None
                ),
            )
            if not leg_in:
                return None
            legs.append(ComposedLeg("navmesh", in_island, leg_in))
            legs.append(
                ComposedLeg(
                    kind="shortcut",
                    island=None,
                    points=[plan.hop.from_node.pos, plan.hop.to_node.pos],
                    shortcut_meta=self._shortcut_leg_meta(plan),
                )
            )
            exit_floor_y = float(plan.hop.to_node.pos[1])

        if active_hops:
            last = active_hops[-1]
            leg_out_start = last.hop.to_node.pos
            out_island = self._identify_island(last.hop.to_node.pos)
            end_island = out_island
            if exit_floor_y is None:
                exit_floor_y = float(last.hop.to_node.pos[1])
        else:
            leg_out_start = walk_start
            out_island = self._identify_island(walk_start)
            end_island = out_island
            if exit_floor_y is None:
                exit_floor_y = float(walk_start[1])

        corridor_end: Vec3 = (
            ctx.corridor_graph_end
            if ctx.corridor_graph_end is not None
            else end
        )

        leg_out = self._shortcut_navmesh_walk_polyline(
            leg_out_start,
            corridor_end,
            out_island,
            ctx,
            post_elevator_floor_y=exit_floor_y,
        )
        if not leg_out:
            return None
        legs.append(ComposedLeg("navmesh", out_island, leg_out))
        tail = self._navmesh_tail_leg(corridor_end, end, out_island, ctx)
        if tail is None and corridor_end != end:
            return None
        if tail is not None:
            legs.append(tail)
            end_island = out_island
        return finalize_route(legs, start_island, end_island)

    def _shortcut_leg_vias(
        self,
        a: Vec3,
        b: Vec3,
        ctx: ComposeContext,
        *,
        shortcut_walk_to_entrance: bool = False,
        post_elevator_floor_y: Optional[float] = None,
        inter_shortcut_walk: bool = False,
    ) -> Optional[List[Vec3]]:
        """Corridor via-points for one NavMesh leg of a shortcut route."""
        _ = a, b, ctx, shortcut_walk_to_entrance, post_elevator_floor_y, inter_shortcut_walk
        # Graph vias are planned once in phase 1 — never replan A* per stitch leg.
        return None

    def _shortcut_navmesh_walk_polyline(
        self,
        start: Vec3,
        end: Vec3,
        island: Optional[str],
        ctx: ComposeContext,
        *,
        shortcut_walk_to_entrance: bool = False,
        post_elevator_floor_y: Optional[float] = None,
        inter_shortcut_walk: bool = False,
    ) -> Optional[List[Vec3]]:
        """NavMesh polyline for one shortcut outer leg (walk segment)."""
        isl = island or self._identify_island(start) or DEFAULT_ISLAND
        vias = self._shortcut_leg_vias(
            start,
            end,
            ctx,
            shortcut_walk_to_entrance=shortcut_walk_to_entrance,
            post_elevator_floor_y=post_elevator_floor_y,
            inter_shortcut_walk=inter_shortcut_walk,
        )
        if vias:
            r = self._build_multi_segment_navmesh_route(start, end, isl, vias, ctx)
            if r is not None and r.polyline and len(r.polyline) >= 2:
                return [
                    (float(p[0]), float(p[1]), float(p[2]))
                    for p in r.polyline
                ]
        return self._navmesh_leg(start, end, ctx)


def _nodemap_vias_from_bridge(bridge: Vec3, end: Vec3, plan) -> Tuple[List[Vec3], bool]:
    """Graph vias from the outside node inward. Empty when planning fails.

    The bool is True when those vias came from Gate ``/route``.
    """
    seat_id = None
    try:
        from ....seat_nav_target_bridge import get_seat_nav_target_seat_id

        seat_id = get_seat_nav_target_seat_id()
    except Exception:
        seat_id = None
    try:
        from ..navigation_graph.nodemap_route import plan_nodemap_route

        route = plan_nodemap_route(
            (float(bridge[0]), float(bridge[1]), float(bridge[2])),
            (float(end[0]), float(end[1]), float(end[2])),
            corridor_section=getattr(plan, "corridor_section", None),
            target_seat_id=seat_id,
        )
    except Exception as exc:
        print(f"[guided_route] nodemap replan from bridge failed: {exc}")
        return [], False
    if route is None or not route.vias:
        return [], False
    from_gate = getattr(route, "start_node", None) == "gate_start"
    vias = _vias_after_bridge(list(route.vias), bridge)
    if vias:
        return vias, from_gate
    # The graph path is only the bridge node. Keep one step so the stitch
    # still has the door, and the destination tail is a normal NavMesh leg.
    return [
        (float(bridge[0]), float(bridge[1]), float(bridge[2])),
    ], from_gate


def _vias_after_bridge(vias: List[Vec3], bridge: Vec3) -> List[Vec3]:
    """Drop the bridge node itself. A miss means these are not that node's vias."""
    if not vias:
        return []
    best_i = 0
    best_d2 = xz_dist2(vias[0], bridge)
    for i, pt in enumerate(vias):
        d2 = xz_dist2(pt, bridge)
        if d2 < best_d2:
            best_d2 = d2
            best_i = i
    if best_d2 > (_BRIDGE_VIA_MATCH_M * _BRIDGE_VIA_MATCH_M):
        return []
    return list(vias[best_i + 1:])


__all__ = ["ShortcutsMixin"]
