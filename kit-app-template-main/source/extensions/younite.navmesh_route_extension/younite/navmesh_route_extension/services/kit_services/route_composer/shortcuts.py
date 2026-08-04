"""Shortcut pre-pass and shortcut-chain route assembly."""
from __future__ import annotations

from typing import List, Optional, Tuple

from .context import ComposeContext
from .finalize import finalize_route
from .types import DEFAULT_ISLAND, ComposedLeg, ComposedRoute, Vec3


class ShortcutsMixin:
    """Elevator / lift shortcut routing."""

    def _try_shortcut_route(
        self, start: Vec3, end: Vec3, ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        """Build a ComposedRoute when a shortcut chain beats direct walking."""
        try:
            from ..shortcut_router import get_shortcut_router
            from ..shortcut_router.vertical_filters import (
                elevator_tier_cut_cm,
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
                tier_cut = elevator_tier_cut_cm(groups)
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
        """Phase 2: NavMesh-only stitch along a graph-phase GuidedRoutePlan."""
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
            enable_corridor_routing=False,
            corridor_section=getattr(plan, "corridor_section", None),
            enable_shortcuts=False,
            prefer_shortcuts=False,
            apply_navmesh_validated_straighten=bool(apply_navmesh_validated_straighten),
            corridor_graph_end=getattr(plan, "graph_end", None),
        )
        if plan.has_shortcut and plan.chain and plan.chain.hops:
            return self._composed_route_from_shortcut_chain(
                start, end, plan.chain, ctx,
            )
        vias = list(plan.walk_only_vias or [])
        if vias:
            island = self._identify_island(start) or DEFAULT_ISLAND
            corridor_end = ctx.corridor_graph_end if ctx.corridor_graph_end is not None else end
            return self._build_multi_segment_navmesh_route(
                start, end, island, vias, ctx, corridor_end=corridor_end,
            )
        return self._same_navmesh(start, end, self._identify_island(start) or DEFAULT_ISLAND, ctx)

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
                NEAR_SHORTCUT_NODE_XZ_CM,
                NEAR_SHORTCUT_NODE_Y_CM,
            )
            from ..shortcut_router.plan_helpers import _xz_dist_cm
        except Exception:
            return False

        entrance = plan.hop.from_node.pos
        exit_ = plan.hop.to_node.pos
        py = float(player_pos[1])
        dy_exit = abs(py - float(exit_[1]))
        dy_entrance = abs(py - float(entrance[1]))
        xz_exit = _xz_dist_cm(player_pos, exit_)

        if dy_exit <= NEAR_SHORTCUT_NODE_Y_CM and dy_exit + 80.0 < dy_entrance:
            return True
        if (
            dy_exit <= NEAR_SHORTCUT_NODE_Y_CM
            and xz_exit <= NEAR_SHORTCUT_NODE_XZ_CM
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
        if inter_shortcut_walk:
            try:
                from ..waypoint_router import plan_route_to_position

                v = plan_route_to_position(
                    (float(a[0]), float(a[1]), float(a[2])),
                    (float(b[0]), float(b[1]), float(b[2])),
                )
            except Exception:
                return None
            return v if v else None

        if shortcut_walk_to_entrance:
            return None

        sec = ctx.corridor_section
        if sec and str(sec).strip():
            try:
                from ..waypoint_router import plan_route

                corridor_dest = (
                    ctx.corridor_graph_end
                    if ctx.corridor_graph_end is not None
                    else b
                )
                join_xyz: Optional[Tuple[float, float, float]] = None
                if post_elevator_floor_y is not None:
                    join_xyz = (
                        float(a[0]),
                        float(a[1]),
                        float(a[2]),
                    )
                v = plan_route(
                    (float(a[0]), float(a[1]), float(a[2])),
                    (
                        float(corridor_dest[0]),
                        float(corridor_dest[1]),
                        float(corridor_dest[2]),
                    ),
                    str(sec).strip(),
                    floor_hint_y=post_elevator_floor_y,
                    branch_join_pos=join_xyz,
                )
            except Exception:
                return None
            return v if v else None
        if ctx.via_points:
            try:
                from ..waypoint_router import plan_route_to_position

                v = plan_route_to_position(
                    (float(a[0]), float(a[1]), float(a[2])),
                    (float(b[0]), float(b[1]), float(b[2])),
                )
            except Exception:
                return None
            return v if v else None
        if ctx.enable_corridor_routing:
            v = self._plan_intra_island_via(a, b)
            return v if v else None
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


__all__ = ["ShortcutsMixin"]
