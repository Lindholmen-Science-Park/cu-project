"""NavMesh queries, island identification, and entrance scanning."""
from __future__ import annotations

from typing import List, Optional, Tuple

from .context import ComposeContext
from .geometry import is_segment_on_navmesh, xz_dist2
from .types import (
    DEFAULT_ISLAND,
    ENTRANCE_PREFIX,
    NAVMESH_TOLERANCE_CM,
    ComposedLeg,
    ComposedRoute,
    Vec3,
)
from .finalize import finalize_route


class NavmeshMixin:
    """NavMesh leg computation and island membership."""

    def _active_osm_mode(self) -> str:
        """Return the OSM routing mode that should apply to this compose."""
        cache = self._mode_cache
        if cache is None:
            return "walking"
        try:
            mode = cache.get_active_mode()
        except Exception:
            return "walking"
        if mode in ("walking", "wheelchair", "car"):
            return mode
        return "walking"

    def _identify_island(self, pos: Vec3) -> Optional[str]:
        """Return the island name a position belongs to, or ``None`` if OSM."""
        if not self._is_on_navmesh(pos):
            return None
        nearest = self._nearest_entrance(pos, island=None)
        if nearest is None:
            return DEFAULT_ISLAND
        island, _, _ = nearest
        return island

    def _is_on_navmesh(self, pos: Vec3) -> bool:
        navmesh = self._active_navmesh()
        if navmesh is None:
            return False
        try:
            import carb

            target = carb.Float3(pos[0], pos[1], pos[2])
            result = navmesh.query_closest_point(target=target)
            if result is None:
                return False
            cp, _ = result
            dx = float(cp.x) - pos[0]
            dz = float(cp.z) - pos[2]
            d2 = dx * dx + dz * dz
            return d2 <= (NAVMESH_TOLERANCE_CM * NAVMESH_TOLERANCE_CM)
        except Exception:
            return False

    def _active_navmesh(self):
        """Return the best NavMesh handle available (cache preferred)."""
        if self._mode_cache is not None:
            try:
                nm = self._mode_cache.get_active_navmesh()
                if nm is not None:
                    return nm
            except Exception:
                pass
        try:
            import omni.anim.navigation.core as nav_mod

            inav = nav_mod.acquire_interface()
            return inav.get_navmesh() if inav else None
        except Exception:
            return None

    def _nearest_navmesh_point(self, pos: Vec3) -> Optional[Vec3]:
        """Query the NavMesh for the closest walkable surface point to ``pos``."""
        navmesh = self._active_navmesh()
        if navmesh is None:
            return None
        try:
            import carb

            target = carb.Float3(pos[0], pos[1], pos[2])
            result = navmesh.query_closest_point(target=target)
            if result is None:
                return None
            cp, _ = result
            return (float(cp.x), float(cp.y), float(cp.z))
        except Exception:
            return None

    def _scan_entrances(self) -> List[Tuple[str, str, Vec3]]:
        """Return ``[(island, name, pos), ...]`` for every entrance."""
        try:
            import omni.usd

            from ..waypoint_router import _scan_waypoints

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return []
            wps = _scan_waypoints(stage)
        except Exception:
            return []

        out: List[Tuple[str, str, Vec3]] = []
        for name, pos in wps:
            if not name.startswith(ENTRANCE_PREFIX):
                continue
            rest = name[len(ENTRANCE_PREFIX):]
            parts = rest.rsplit("_", 1)
            if len(parts) == 2 and parts[0] and parts[1].isdigit():
                island = parts[0]
            else:
                island = DEFAULT_ISLAND
            out.append((island, name, pos))
        return out

    def _nearest_entrance(
        self, pos: Vec3, *, island: Optional[str],
    ) -> Optional[Tuple[str, str, Vec3]]:
        best: Optional[Tuple[str, str, Vec3]] = None
        best_d2 = float("inf")
        for item_island, name, epos in self._scan_entrances():
            if island is not None and item_island != island:
                continue
            d2 = xz_dist2(epos, pos)
            if d2 < best_d2:
                best_d2 = d2
                best = (item_island, name, epos)
        return best

    def _navmesh_leg(
        self, start: Vec3, end: Vec3, ctx: ComposeContext,
    ) -> Optional[List[Vec3]]:
        """Compute a NavMesh polyline between two world positions."""
        if ctx.stale():
            return None

        try:
            from ....scripts.navmesh_shortest_path import calculate_path_points
        except Exception as exc:
            print(f"[route_composer] navmesh import failed: {exc}")
            return None

        override = None
        if self._mode_cache is not None:
            try:
                override = self._mode_cache.get_active_navmesh()
            except Exception:
                override = None

        try:
            success, pts, _err = calculate_path_points(
                list(start),
                list(end),
                start_use_ground=False,
                camera_area_costs=ctx.merged_costs,
                apply_navmesh_validated_straighten=ctx.apply_navmesh_validated_straighten,
                is_stale=ctx.is_stale,
                navmesh_override=override,
            )
        except Exception:
            return None

        if not success or not pts:
            return None

        poly = [(float(p[0]), float(p[1]), float(p[2])) for p in pts]

        if len(poly) == 2:
            try:
                navmesh_for_validate = override
                if navmesh_for_validate is None:
                    import omni.anim.navigation.core as nav_mod

                    inav = nav_mod.acquire_interface()
                    navmesh_for_validate = inav.get_navmesh() if inav else None
                if navmesh_for_validate is not None and not is_segment_on_navmesh(
                    navmesh_for_validate, poly[0], poly[1],
                ):
                    return None
            except Exception:
                pass

        return poly

    def _plan_intra_island_via(
        self, start: Vec3, end: Vec3,
    ) -> List[Vec3]:
        """Waypoint-router via-points for an intra-island route, or ``[]``."""
        try:
            from ..waypoint_router import (
                plan_route_to_position,
                prune_passed_via_points,
            )
        except Exception:
            return []
        try:
            via = plan_route_to_position(
                (float(start[0]), float(start[1]), float(start[2])),
                (float(end[0]), float(end[1]), float(end[2])),
            )
        except Exception:
            return []
        if not via:
            return []
        normalised: List[Vec3] = [
            (float(p[0]), float(p[1]), float(p[2])) for p in via
        ]
        try:
            return prune_passed_via_points(
                (float(start[0]), float(start[1]), float(start[2])),
                normalised,
                (float(end[0]), float(end[1]), float(end[2])),
            )
        except Exception:
            return normalised

    def _build_multi_segment_navmesh_route(
        self,
        start: Vec3,
        end: Vec3,
        island: str,
        via: List[Vec3],
        ctx: ComposeContext,
        *,
        corridor_end: Optional[Vec3] = None,
    ) -> Optional[ComposedRoute]:
        """Walk ``start → vias → corridor_end`` (+ optional NavMesh tail to ``end``)."""
        seg_ctx = ComposeContext(
            camera_area_costs=ctx.camera_area_costs,
            sound_area_costs=ctx.sound_area_costs,
            via_points=None,
            apply_navmesh_validated_straighten=False,
            is_stale=ctx.is_stale,
            debug_log=ctx.debug_log,
        )

        route_end = corridor_end if corridor_end is not None else end
        anchors: List[Vec3] = [start] + list(via) + [route_end]
        leg_points: List[List[Vec3]] = []
        for i in range(len(anchors) - 1):
            seg = self._navmesh_leg(anchors[i], anchors[i + 1], seg_ctx)
            if seg is None:
                print(
                    "[route_composer] via leg failed "
                    f"{i + 1}/{len(anchors) - 1}: "
                    f"({anchors[i][0]:.0f},{anchors[i][2]:.0f}) -> "
                    f"({anchors[i + 1][0]:.0f},{anchors[i + 1][2]:.0f}) "
                    f"— refusing direct seat shortcut"
                )
                return None
            leg_points.append(seg)

        legs = [ComposedLeg("navmesh", island, pts) for pts in leg_points]
        tail = self._navmesh_tail_leg(route_end, end, island, ctx)
        if tail is None and route_end != end:
            return None
        if tail is not None:
            legs.append(tail)
        return finalize_route(legs, island, island)

    def _navmesh_tail_leg(
        self,
        route_end: Vec3,
        end: Vec3,
        island: str,
        ctx: ComposeContext,
    ) -> Optional[ComposedLeg]:
        """Plain NavMesh from corridor terminal to exact destination (seat / POI)."""
        if (
            abs(float(route_end[0]) - float(end[0])) < 1.0
            and abs(float(route_end[1]) - float(end[1])) < 1.0
            and abs(float(route_end[2]) - float(end[2])) < 1.0
        ):
            return None
        # Bowl routing: only allow a short final hop from the last row node.
        if ctx.via_points:
            try:
                from ..bowl_connectivity.via_enrichment import count_vias_on_bowl_graph
                from ..bowl_connectivity.path_planner import _BOWL_TAIL_MAX_CM

                if count_vias_on_bowl_graph(ctx.via_points) > 0:
                    dx = float(route_end[0]) - float(end[0])
                    dy = float(route_end[1]) - float(end[1])
                    dz = float(route_end[2]) - float(end[2])
                    if (dx * dx + dy * dy + dz * dz) ** 0.5 > _BOWL_TAIL_MAX_CM:
                        print(
                            "[route_composer] bowl tail refused — "
                            f"last via too far from seat ({_BOWL_TAIL_MAX_CM:.0f}cm max)"
                        )
                        return None
            except Exception:
                pass
        pts = self._navmesh_leg(route_end, end, ctx)
        if pts is None:
            return None
        return ComposedLeg("navmesh", island, pts)


__all__ = ["NavmeshMixin"]
