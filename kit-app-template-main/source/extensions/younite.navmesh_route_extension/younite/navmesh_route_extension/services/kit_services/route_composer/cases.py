"""Per-terrain route case handlers (same-island, hybrid, cross-island)."""
from __future__ import annotations

from typing import List, Optional

from .context import ComposeContext
from .finalize import finalize_route
from .geometry import dedupe_close
from .osm_classes import osm_leg_classes, stitch_osm_leg
from .types import ComposedLeg, ComposedRoute, Vec3


class CasesMixin:
    """One handler per start/end terrain combination."""

    def _same_navmesh(
        self, start: Vec3, end: Vec3, island: str, ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        """Plan an intra-island NavMesh route."""
        via: Optional[List[Vec3]] = None
        if ctx.via_points:
            via = ctx.via_points
        elif ctx.enable_corridor_routing:
            auto = self._plan_intra_island_via(start, end)
            via = auto if auto else None

        if via:
            return self._build_multi_segment_navmesh_route(
                start, end, island, via, ctx,
            )

        pts = self._navmesh_leg(start, end, ctx)
        if pts is None:
            return None
        legs = [ComposedLeg("navmesh", island, pts)]
        return finalize_route(legs, island, island)

    def _navmesh_to_osm(
        self, start: Vec3, end: Vec3, start_island: str, ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        mode = self._active_osm_mode()
        for label, bridge in self._candidate_bridges(
            end, island=start_island, start_pos=start,
        ):
            nm = self._navmesh_approach(
                start, bridge, ctx,
                follow_nodemap=label.startswith(("outside:", "entrance:")),
            )
            if nm is None:
                continue
            osm_res = self._osm.plan(
                bridge, end, ctx.is_stale, mode=mode, prefer_walkways=True,
            )
            if osm_res is None:
                continue
            osm_pts, osm_classes = osm_res
            osm_leg = stitch_osm_leg(
                osm_pts, osm_classes, bridge, end, trim="leading",
            )
            if osm_leg is None:
                continue
            legs = [
                ComposedLeg("navmesh", start_island, nm),
                osm_leg,
            ]
            print(
                f"[route_composer] navmesh→osm bridge={label} "
                f"({bridge[0]:.0f},{bridge[1]:.0f},{bridge[2]:.0f}) "
                f"nm_pts={len(nm)} osm_pts={len(osm_leg.points)}"
            )
            return finalize_route(legs, start_island, None)

        return None

    def _osm_to_navmesh(
        self, start: Vec3, end: Vec3, end_island: str, ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        mode = self._active_osm_mode()
        for label, bridge in self._candidate_bridges(
            start, island=end_island, start_pos=end,
        ):
            nm = self._navmesh_approach(
                bridge, end, ctx,
                follow_nodemap=label.startswith(("outside:", "entrance:")),
            )
            if nm is None:
                continue
            osm_res = self._osm.plan(
                start, bridge, ctx.is_stale, mode=mode, prefer_walkways=True,
            )
            if osm_res is None:
                continue
            osm_pts, osm_classes = osm_res
            osm_leg = stitch_osm_leg(
                osm_pts, osm_classes, start, bridge, trim="trailing",
            )
            if osm_leg is None:
                continue
            legs = [
                osm_leg,
                ComposedLeg("navmesh", end_island, nm),
            ]
            print(
                f"[route_composer] osm→navmesh bridge={label} "
                f"({bridge[0]:.0f},{bridge[1]:.0f},{bridge[2]:.0f})"
            )
            return finalize_route(legs, None, end_island)

        return None

    def _cross_navmesh(
        self,
        start: Vec3,
        end: Vec3,
        start_island: str,
        end_island: str,
        ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        mode = self._active_osm_mode()
        start_ent = self._nearest_entrance(start, island=start_island)
        end_ent = self._nearest_entrance(end, island=end_island)
        if start_ent is None or end_ent is None:
            return None
        _, _, se_pos = start_ent
        _, _, ee_pos = end_ent
        nm_start = self._navmesh_approach(
            start, se_pos, ctx, follow_nodemap=True,
        )
        osm_res = self._osm.plan(
            se_pos, ee_pos, ctx.is_stale, mode=mode, prefer_walkways=True,
        )
        nm_end = self._navmesh_approach(
            ee_pos, end, ctx, follow_nodemap=True,
        )
        if nm_start is None or osm_res is None or nm_end is None:
            return None
        osm_pts, osm_classes = osm_res
        osm_leg_cls = osm_leg_classes(osm_pts, osm_pts, osm_classes)
        legs = [
            ComposedLeg("navmesh", start_island, nm_start),
            ComposedLeg("osm", None, osm_pts, osm_leg_cls),
            ComposedLeg("navmesh", end_island, nm_end),
        ]
        return finalize_route(legs, start_island, end_island)

    def _osm_to_osm(
        self, start: Vec3, end: Vec3, ctx: ComposeContext,
    ) -> Optional[ComposedRoute]:
        mode = self._active_osm_mode()
        osm_res = self._osm.plan(
            start, end, ctx.is_stale, mode=mode, prefer_walkways=True,
        )
        if osm_res is None:
            return None
        osm_pts, osm_classes = osm_res
        osm_stitched = dedupe_close([start] + osm_pts + [end])
        osm_leg_cls = osm_leg_classes(osm_stitched, osm_pts, osm_classes)
        return finalize_route(
            [ComposedLeg("osm", None, osm_stitched, osm_leg_cls)],
            None,
            None,
        )


__all__ = ["CasesMixin"]
