"""NavMesh queries, island identification, and entrance scanning."""
from __future__ import annotations

from typing import List, Optional, Tuple

from .context import ComposeContext
from .geometry import is_segment_on_navmesh, xz_dist2
from .types import (
    DEFAULT_ISLAND,
    ENTRANCE_PREFIX,
    NAVMESH_TOLERANCE_M,
    ComposedLeg,
    ComposedRoute,
    Vec3,
)
from .finalize import finalize_route

# Skip redundant anchor when already at a graph node / destination.
_GRAPH_ENDPOINT_EPS_M = 0.80
# Graph edges are the intended walking lines. The NavMesh string-pull hugs
# polygon edges (ramp sides, sliver zigzags), so an edge is walked straight
# when the NavMesh agrees it is open floor: its shortest path is about the
# chord length AND every chord sample sits on the mesh with no height jump
# (a length check alone passes low walls with short detours).
_EDGE_STRAIGHT_RATIO = 1.10
_EDGE_STRAIGHT_SLACK_M = 0.20
_EDGE_SAMPLE_M = 0.50
# Below the 0.35 m agent radius, so a sample inside a wall fails.
_EDGE_ON_MESH_XZ_M = 0.25
# Largest floor rise between samples (stair riser); tier jumps fail.
_EDGE_MAX_STEP_M = 0.45
# Floor height along a straight edge: only slope breaks become vertices,
# spaced apart so the auto-mover's per-vertex snap stays invisible.
_EDGE_HEIGHT_TOL_M = 0.08
_EDGE_HEIGHT_MIN_GAP_M = 1.0


def _xz_dist_m(a: Vec3, b: Vec3) -> float:
    return float(xz_dist2(a, b)) ** 0.5


def _floor_vertices(prof: List[Vec3]) -> List[Vec3]:
    """Endpoints plus the slope breaks of a floor-following sample run."""
    n = len(prof)
    if n <= 2:
        return list(prof)
    s = [0.0]
    for i in range(1, n):
        s.append(s[-1] + _xz_dist_m(prof[i - 1], prof[i]))
    keep = {0, n - 1}
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi - lo < 2:
            continue
        span = s[hi] - s[lo]
        best, best_d = -1, _EDGE_HEIGHT_TOL_M
        for k in range(lo + 1, hi):
            f = (s[k] - s[lo]) / span if span > 1e-9 else 0.0
            y_lin = prof[lo][1] + (prof[hi][1] - prof[lo][1]) * f
            d = abs(prof[k][1] - y_lin)
            if d > best_d:
                best, best_d = k, d
        if best >= 0:
            keep.add(best)
            stack.append((lo, best))
            stack.append((best, hi))
    idx = sorted(keep)
    out = [idx[0]]
    for k in idx[1:-1]:
        if s[k] - s[out[-1]] >= _EDGE_HEIGHT_MIN_GAP_M and s[-1] - s[k] >= _EDGE_HEIGHT_MIN_GAP_M:
            out.append(k)
    out.append(n - 1)
    return [prof[k] for k in out]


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
            return d2 <= (NAVMESH_TOLERANCE_M * NAVMESH_TOLERANCE_M)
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

    def _probe_navmesh_point(self, pos: Vec3) -> str:
        """3D on/off-mesh label for Kit logs (XZ-only checks miss seats above aisles)."""
        snap = self._nearest_navmesh_point(pos)
        if snap is None:
            return "OFF-MESH (no closest point)"
        dx = float(snap[0]) - float(pos[0])
        dy = float(snap[1]) - float(pos[1])
        dz = float(snap[2]) - float(pos[2])
        d3 = (dx * dx + dy * dy + dz * dz) ** 0.5
        dxz = (dx * dx + dz * dz) ** 0.5
        if d3 <= NAVMESH_TOLERANCE_M:
            return f"on-mesh (3D {d3:.2f} m)"
        return (
            f"OFF-MESH 3D={d3:.2f} m XZ={dxz:.2f} m dY={dy:+.2f} m "
            f"snap=({snap[0]:.1f},{snap[1]:.1f},{snap[2]:.1f})"
        )

    def _log_off_mesh_if_needed(self, label: str, pos: Vec3) -> bool:
        """Log when ``pos`` is off the walking mesh. Return True if off-mesh."""
        probe = self._probe_navmesh_point(pos)
        if not probe.startswith("OFF-MESH"):
            return False
        print(
            f"[route_composer] {label} is {probe} "
            f"at ({pos[0]:.1f},{pos[1]:.1f},{pos[2]:.1f})"
        )
        return True

    def _scan_entrances(self) -> List[Tuple[str, str, Vec3]]:
        """Return ``[(island, name, pos), ...]`` for every main entrance."""
        try:
            from ..navigation_graph.graph_scan import iter_main_entrances

            entrances = iter_main_entrances()
        except Exception:
            return []

        out: List[Tuple[str, str, Vec3]] = []
        for name, pos in entrances:
            if name.startswith("corridor_entrance_"):
                island = DEFAULT_ISLAND
            elif name.startswith(ENTRANCE_PREFIX):
                rest = name[len(ENTRANCE_PREFIX):]
                parts = rest.rsplit("_", 1)
                if len(parts) == 2 and parts[0] and parts[1].isdigit():
                    island = parts[0]
                else:
                    island = DEFAULT_ISLAND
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

        override = self._active_navmesh()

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

        if len(poly) == 2 and override is not None:
            try:
                if not is_segment_on_navmesh(override, poly[0], poly[1]):
                    return None
            except Exception:
                pass

        return poly

    def _active_navmesh(self):
        if self._mode_cache is not None:
            try:
                mesh = self._mode_cache.get_active_navmesh()
                if mesh is not None:
                    return mesh
            except Exception:
                pass
        try:
            import omni.anim.navigation.core as nav_mod

            inav = nav_mod.acquire_interface()
            return inav.get_navmesh() if inav else None
        except Exception:
            return None

    def _straight_edge_profile(self, a: Vec3, b: Vec3) -> Optional[List[Vec3]]:
        """Floor-following chord samples ``a → b``; ``None`` if it leaves the mesh."""
        import carb

        navmesh = self._active_navmesh()
        if navmesh is None:
            return None
        tol2 = _EDGE_ON_MESH_XZ_M * _EDGE_ON_MESH_XZ_M

        def floor_y(x: float, y: float, z: float) -> Optional[float]:
            try:
                result = navmesh.query_closest_point(target=carb.Float3(x, y, z))
            except Exception:
                return None
            if result is None:
                return None
            cp, _ = result
            ex = float(cp.x) - x
            ez = float(cp.z) - z
            if (ex * ex + ez * ez) > tol2:
                return None
            fy = float(cp.y)
            return fy if abs(fy - y) <= _EDGE_MAX_STEP_M else None

        ax, az = float(a[0]), float(a[2])
        bx, bz = float(b[0]), float(b[2])
        # Node Y is authored by hand; the mesh height keeps adjacent legs
        # from bobbing at the node.
        ay = floor_y(ax, float(a[1]), az)
        by = floor_y(bx, float(b[1]), bz)
        if ay is None or by is None:
            return None
        steps = max(1, int(_xz_dist_m(a, b) / _EDGE_SAMPLE_M))
        prof: List[Vec3] = [(ax, ay, az)]
        prev_y = ay
        for i in range(1, steps):
            t = i / float(steps)
            sx = ax + (bx - ax) * t
            sz = az + (bz - az) * t
            y = floor_y(sx, prev_y, sz)
            if y is None:
                return None
            prof.append((sx, y, sz))
            prev_y = y
        if abs(by - prev_y) > _EDGE_MAX_STEP_M:
            return None
        prof.append((bx, by, bz))
        return prof

    def _graph_edge_leg(
        self, a: Vec3, b: Vec3, ctx: ComposeContext,
    ) -> Tuple[Optional[List[Vec3]], bool]:
        """Graph edge ``a → b`` and whether it is walked straight.

        Straight when the NavMesh agrees the chord is open floor, else the
        NavMesh polyline.
        """
        nav = self._navmesh_leg(a, b, ctx)
        if nav is None or len(nav) < 2:
            return nav, False
        nav_len = sum(_xz_dist_m(nav[i], nav[i + 1]) for i in range(len(nav) - 1))
        if nav_len > _xz_dist_m(a, b) * _EDGE_STRAIGHT_RATIO + _EDGE_STRAIGHT_SLACK_M:
            return nav, False
        prof = self._straight_edge_profile(a, b)
        if prof is None:
            return nav, False
        return _floor_vertices(prof), True

    def _navmesh_approach(
        self,
        start: Vec3,
        end: Vec3,
        ctx: ComposeContext,
        *,
        follow_nodemap: bool,
    ) -> Optional[List[Vec3]]:
        """NavMesh polyline from ``start`` to ``end``.

        Overview routes (``enable_corridor_routing``) walk the nodemap
        to an outside node so the path leaves through the plaza graph
        instead of a raw mesh chord. A failed stitch falls back to one
        direct NavMesh query.
        """
        if follow_nodemap and ctx.enable_corridor_routing:
            vias = self._plan_intra_island_via(start, end)
            if vias:
                stitched = self._stitch_navmesh_via_polyline(start, vias, end, ctx)
                if stitched is not None:
                    return stitched
        return self._navmesh_leg(start, end, ctx)

    def _stitch_navmesh_via_polyline(
        self,
        start: Vec3,
        via: List[Vec3],
        end: Vec3,
        ctx: ComposeContext,
    ) -> Optional[List[Vec3]]:
        """Concatenate NavMesh legs along graph vias. ``None`` if a leg fails."""
        seg_ctx = self._seg_ctx_for_stitch(ctx)
        anchors: List[Vec3] = [
            (float(start[0]), float(start[1]), float(start[2])),
        ]
        for p in via:
            pt = (float(p[0]), float(p[1]), float(p[2]))
            if _xz_dist_m(anchors[-1], pt) > _GRAPH_ENDPOINT_EPS_M:
                anchors.append(pt)
        end_pt = (float(end[0]), float(end[1]), float(end[2]))
        last_node = len(anchors) - 1
        if _xz_dist_m(anchors[-1], end_pt) > _GRAPH_ENDPOINT_EPS_M:
            anchors.append(end_pt)
        if len(anchors) < 2:
            return None

        out: List[Vec3] = []
        n_legs = len(anchors) - 1
        for i in range(n_legs):
            a = anchors[i]
            b = anchors[i + 1]
            if 1 <= i and i + 1 <= last_node:
                seg, _ = self._graph_edge_leg(a, b, seg_ctx)
            else:
                seg = self._navmesh_leg(a, b, seg_ctx)
            if seg is None:
                print(
                    "[route_composer] graph→osm bridge leg failed "
                    f"{i + 1}/{n_legs}: "
                    f"({a[0]:.0f},{a[1]:.0f},{a[2]:.0f}) -> "
                    f"({b[0]:.0f},{b[1]:.0f},{b[2]:.0f})"
                )
                return None
            if out:
                out.extend(seg[1:])
            else:
                out.extend(seg)
        return out if len(out) >= 2 else None

    def _plan_intra_island_via(
        self, start: Vec3, end: Vec3,
    ) -> List[Vec3]:
        """Navigation-graph via-points for an intra-island route, or ``[]``."""
        try:
            from ..navigation_graph.graph_route import plan_route_vias
        except Exception:
            return []
        try:
            return plan_route_vias(
                (float(start[0]), float(start[1]), float(start[2])),
                (float(end[0]), float(end[1]), float(end[2])),
                prune_from=(float(start[0]), float(start[1]), float(start[2])),
                prune_to=(float(end[0]), float(end[1]), float(end[2])),
            )
        except Exception:
            return []

    def _seg_ctx_for_stitch(self, ctx: ComposeContext) -> ComposeContext:
        return ComposeContext(
            camera_area_costs=ctx.camera_area_costs,
            sound_area_costs=ctx.sound_area_costs,
            via_points=None,
            enable_corridor_routing=bool(
                ctx.enable_corridor_routing or getattr(ctx, "corridor_section", None)
            ),
            corridor_section=getattr(ctx, "corridor_section", None),
            corridor_graph_end=getattr(ctx, "corridor_graph_end", None),
            apply_navmesh_validated_straighten=False,
            is_stale=ctx.is_stale,
            debug_log=ctx.debug_log,
        )

    def _build_multi_segment_navmesh_route(
        self,
        start: Vec3,
        end: Vec3,
        island: str,
        via: List[Vec3],
        ctx: ComposeContext,
        *,
        corridor_end: Optional[Vec3] = None,
        straight_edges: bool = True,
    ) -> Optional[ComposedRoute]:
        """NavMesh stitch along graph node coordinates: player → vias → destination.

        ``straight_edges`` is our graph: a node-to-node chord when the mesh
        agrees the floor is open. Gate vias pass False and query NavMesh
        between every returned coordinate.
        """
        _ = corridor_end
        via = list(via)
        seg_ctx = self._seg_ctx_for_stitch(ctx)

        anchors: List[Vec3] = [
            (float(start[0]), float(start[1]), float(start[2])),
        ]
        for p in via:
            pt = (float(p[0]), float(p[1]), float(p[2]))
            if _xz_dist_m(anchors[-1], pt) > _GRAPH_ENDPOINT_EPS_M:
                anchors.append(pt)

        end_pt = (float(end[0]), float(end[1]), float(end[2]))
        last_node = len(anchors) - 1
        if _xz_dist_m(anchors[-1], end_pt) > _GRAPH_ENDPOINT_EPS_M:
            anchors.append(end_pt)

        self._log_off_mesh_if_needed("dest endpoint", end_pt)

        if len(anchors) < 2:
            return None

        leg_points: List[List[Vec3]] = []
        n_legs = len(anchors) - 1
        n_straight = 0
        for i in range(n_legs):
            a = anchors[i]
            b = anchors[i + 1]
            if straight_edges and 1 <= i and i + 1 <= last_node:
                seg, straight = self._graph_edge_leg(a, b, seg_ctx)
                n_straight += int(straight)
            else:
                seg = self._navmesh_leg(a, b, seg_ctx)
            if seg is None:
                dest_tail = i == n_legs - 1
                print(
                    "[route_composer] graph→navmesh leg failed "
                    f"{i + 1}/{n_legs}: "
                    f"({a[0]:.0f},{a[1]:.0f},{a[2]:.0f}) -> "
                    f"({b[0]:.0f},{b[1]:.0f},{b[2]:.0f})"
                    + (" (dest tail)" if dest_tail else "")
                )
                print(f"[route_composer]   start {self._probe_navmesh_point(a)}")
                end_probe = self._probe_navmesh_point(b)
                print(f"[route_composer]   end   {end_probe}")
                if dest_tail:
                    if end_probe.startswith("OFF-MESH"):
                        print(
                            "[route_composer] dest endpoint is off NavMesh "
                            f"at ({b[0]:.1f},{b[1]:.1f},{b[2]:.1f})"
                        )
                    else:
                        print(
                            "[route_composer] dest endpoint is on NavMesh; "
                            "no walkable connection from last via (mesh hole)"
                        )
                return None
            leg_points.append(seg)

        legs = [ComposedLeg("navmesh", island, pts) for pts in leg_points]
        sec = getattr(ctx, "corridor_section", None) or "-"
        print(
            f"[nodemap] compose navmesh-stitch section={sec}: "
            f"{len(via)} graph vias, {n_legs} leg(s) "
            f"({n_straight} straight edge"
            f"{'' if straight_edges else ', gate navmesh-only'}), "
            f"{sum(len(leg.points) for leg in legs)} polyline pts"
        )
        return finalize_route(legs, island, island)

    def _navmesh_tail_leg(
        self,
        route_end: Vec3,
        end: Vec3,
        island: str,
        ctx: ComposeContext,
    ) -> Optional[ComposedLeg]:
        """NavMesh from a corridor terminal to exact destination (lift chains)."""
        if (
            abs(float(route_end[0]) - float(end[0])) < 1.0
            and abs(float(route_end[1]) - float(end[1])) < 1.0
            and abs(float(route_end[2]) - float(end[2])) < 1.0
        ):
            return None
        pts = self._navmesh_leg(route_end, end, ctx)
        if pts is None:
            print(
                "[route_composer] NavMesh tail failed "
                f"({route_end[0]:.0f},{route_end[1]:.0f},{route_end[2]:.0f}) -> "
                f"({end[0]:.0f},{end[1]:.0f},{end[2]:.0f})"
            )
            print(f"[route_composer]   start {self._probe_navmesh_point(route_end)}")
            print(f"[route_composer]   end   {self._probe_navmesh_point(end)}")
            self._log_off_mesh_if_needed("dest endpoint", end)
            return None
        return ComposedLeg("navmesh", island, pts)


__all__ = ["NavmeshMixin"]
