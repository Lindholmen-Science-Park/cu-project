"""
:class:`RouteComposer` — unified A → B walkable path planning.

Given two world positions, compose a walkable route that can span
multiple NavMesh "islands" (independent walkable regions, e.g.
Scandinavium, Art Museum) and the OSM city graph between/around them.
Returns a single flat polyline + per-segment speed multipliers suitable
for the PointClickAutoMover, plus structured leg metadata for overlays.

Handles five cases:

    * same-island NavMesh → NavMesh
    * NavMesh → OSM            (inside start, outside end)
    * OSM → NavMesh            (outside start, inside end)
    * cross-island NavMesh → NavMesh   (via OSM bridge)
    * OSM → OSM                (both endpoints outside any island)

Island identification uses the nearest entrance waypoint — entrances
follow the ``nav_waypoint_entrance_<island>_<idx>`` convention with a
backwards-compatible ``nav_waypoint_entrance_<idx>`` → ``DEFAULT_ISLAND``
fallback so the existing Scandinavium entrances keep working.

Callers:

    * ``feature_commands_service._async_map_marker_directions_start``
      (directions-panel "Start Navigation" flow) — dispatches the
      composed polyline as ``navmeshRouteWaypoints`` to the
      PointClickAutoMover.
    * ``navmesh_route_extension.extension._on_bird_eye_route_request``
      (bird-eye preview) — pushes composed navmesh / OSM legs to
      ``BirdEyeRouteProjector`` for the overlay polylines.

Helpers live in sibling modules (``geometry``, ``types``) to keep
this file focused on the compose() orchestrator.
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .geometry import (
    dedupe_close,
    is_segment_on_navmesh,
    trim_leading_backtrack,
    trim_trailing_backtrack,
    xz_dist2,
)
from .types import (
    DEFAULT_ISLAND,
    ENTRANCE_PREFIX,
    NAVMESH_SEGMENT_SPEED,
    NAVMESH_TOLERANCE_CM,
    OSM_SEGMENT_SPEED,
    ComposedLeg,
    ComposedRoute,
    Vec3,
)


class RouteComposer:
    """Plan a walkable route between any two world positions.

    ``mode_cache`` is the NavMeshModeCache — passed so the composer
    queries the currently-active mode's mesh (walking vs wheelchair).
    Falls back to ``omni.anim.navigation.core.get_navmesh()`` when the
    cache is not attached.
    """

    # OSM entry-probe offset: when picking the OSM node to start the
    # path from, we probe a point this far (cm) forward of the bridge
    # toward the destination. `nearest_node` is pure Euclidean, so the
    # naive call at the bridge often snaps to a node slightly behind
    # the bridge relative to the pin — Dijkstra then has to retreat
    # one segment before turning forward, which shows as a 180° hook.
    # 5 m is enough to put `nearest_node` inside the forward cone of
    # any real-world OSM intersection spacing while keeping the
    # bridge → first-OSM-node connector short enough that it rarely
    # crosses a building footprint (which can happen when the probe
    # jumps over the arena shell to a road on the opposite side).
    _OSM_ENTRY_FORWARD_BIAS_CM = 500.0

    def __init__(self, *, mode_cache=None):
        self._mode_cache = mode_cache
        self._osm_graph = None
        self._osm_offset: Optional[Vec3] = None

    # ────────────────────────────────────────────────────────────
    # Public API
    # ────────────────────────────────────────────────────────────

    def compose(
        self,
        start_world: Sequence[float],
        end_world: Sequence[float],
    ) -> Optional[ComposedRoute]:
        """Return a :class:`ComposedRoute` or ``None`` if no walkable path exists."""
        start = (
            float(start_world[0]),
            float(start_world[1]),
            float(start_world[2]),
        )
        end = (
            float(end_world[0]),
            float(end_world[1]),
            float(end_world[2]),
        )

        start_island = self._identify_island(start)
        end_island = self._identify_island(end)

        print(
            f"[composer_dbg] compose: start={start} island={start_island} "
            f"end={end} island={end_island}"
        )

        if start_island and end_island:
            if start_island == end_island:
                r = self._same_navmesh(start, end, start_island)
            else:
                r = self._cross_navmesh(start, end, start_island, end_island)
        elif start_island and not end_island:
            r = self._navmesh_to_osm(start, end, start_island)
        elif (not start_island) and end_island:
            r = self._osm_to_navmesh(start, end, end_island)
        else:
            r = self._osm_to_osm(start, end)

        if r is None:
            print("[composer_dbg] compose returned None")
        else:
            print(
                f"[composer_dbg] compose result: legs={len(r.legs)} "
                f"polyline={len(r.polyline)} "
                f"nm_pts={len(r.navmesh_points)} osm_pts={len(r.osm_points)}"
            )
        return r

    # ────────────────────────────────────────────────────────────
    # Island identification
    # ────────────────────────────────────────────────────────────

    def _identify_island(self, pos: Vec3) -> Optional[str]:
        """Return the island name a position belongs to, or ``None`` if OSM.

        Uses the nearest entrance waypoint to resolve the island once
        ``_is_on_navmesh`` confirms the point is walkable. Falls back
        to ``DEFAULT_ISLAND`` if entrances exist but are unnamed.
        """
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
            # No mesh → treat everything as OSM so the composer falls
            # through to the OSM → OSM handler instead of silently
            # dropping the request.
            print("[composer_dbg] _is_on_navmesh: no active navmesh -> False")
            return False
        try:
            import carb

            target = carb.Float3(pos[0], pos[1], pos[2])
            result = navmesh.query_closest_point(target=target)
            if result is None:
                print(f"[composer_dbg] _is_on_navmesh({pos}): query returned None")
                return False
            cp, _ = result
            dx = float(cp.x) - pos[0]
            dz = float(cp.z) - pos[2]
            d2 = dx * dx + dz * dz
            inside = d2 <= (NAVMESH_TOLERANCE_CM * NAVMESH_TOLERANCE_CM)
            print(
                f"[composer_dbg] _is_on_navmesh({pos}): "
                f"closest=({cp.x:.1f},{cp.y:.1f},{cp.z:.1f}) "
                f"d2={d2:.1f} tol2={(NAVMESH_TOLERANCE_CM*NAVMESH_TOLERANCE_CM):.1f} inside={inside}"
            )
            return inside
        except Exception as exc:
            print(f"[composer_dbg] _is_on_navmesh exception: {exc}")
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

    # ────────────────────────────────────────────────────────────
    # Entrance scanning
    # ────────────────────────────────────────────────────────────

    def _scan_entrances(self) -> List[Tuple[str, str, Vec3]]:
        """Return ``[(island, name, pos), ...]`` for every entrance.

        Entrance naming:
            * ``nav_waypoint_entrance_<island>_<idx>`` — modern form
            * ``nav_waypoint_entrance_<idx>`` — legacy, maps to
              ``DEFAULT_ISLAND`` so Scandinavium keeps working without
              renaming a single prim.
        """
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

    # ────────────────────────────────────────────────────────────
    # NavMesh ↔ OSM bridge selection
    # ────────────────────────────────────────────────────────────

    def _nearest_navmesh_point(self, pos: Vec3) -> Optional[Vec3]:
        """Query the NavMesh for the closest walkable surface point to ``pos``.

        Used as the bridge between NavMesh and OSM legs: for an
        outside-the-building pin, this naturally snaps to wherever the
        NavMesh reaches out to (a door opening, a side path, etc.),
        which is always a better handover point than a predefined
        entrance waypoint that might sit on the wrong side of the
        arena shell.

        Returns ``None`` if no NavMesh is loaded or the query fails;
        callers then fall back to :meth:`_nearest_entrance`.
        """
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
        except Exception as exc:
            print(f"[route_composer] _nearest_navmesh_point failed: {exc}")
            return None

    def _candidate_bridges(
        self, outside_pos: Vec3, *, island: str,
    ) -> List[Tuple[str, Vec3]]:
        """Bridge candidates (best-first) for NavMesh↔OSM handover.

        The NavMesh can contain disconnected walkable "islands" (e.g.
        Scandinavium has a small isolated patch behind the arena that
        ``query_closest_point`` happily returns even though it is
        unreachable from the main concourse), and — more commonly —
        interior areas whose walls aren't modelled finely enough for
        ``query_shortest_path``'s native straightener to avoid. Both
        cases manifest as a 2-point straight line from the player to
        a bridge point, piercing through walls the user can see.

        Designated ``nav_waypoint_entrance_*`` waypoints are placed by
        hand at real door openings and therefore have known-good
        navmesh corridors to them from any interior spawn. They are
        always the safer bridge choice, so we try them first.

        Order:
            1. Every ``nav_waypoint_entrance_*`` for ``island``, sorted
               by proximity to ``outside_pos``. These are the primary
               handover points and virtually always produce a
               corridor-respecting NavMesh leg.
            2. Nearest NavMesh surface point to ``outside_pos`` — a
               fallback for islands that have no entrance waypoints or
               when every entrance leg fails. Validated against
               :meth:`_identify_island` to reject snaps onto a foreign
               island.

        Callers walk this list and try :meth:`_navmesh_leg` against
        each candidate; the first success is the bridge used.
        """
        cands: List[Tuple[str, Vec3]] = []

        entrances: List[Tuple[float, str, Vec3]] = []
        for item_island, name, epos in self._scan_entrances():
            if item_island != island:
                continue
            d2 = xz_dist2(epos, outside_pos)
            entrances.append((d2, name, epos))
        entrances.sort(key=lambda t: t[0])
        for _, name, epos in entrances:
            cands.append((f"entrance:{name}", epos))

        nm_pt = self._nearest_navmesh_point(outside_pos)
        print(f"[composer_dbg] _candidate_bridges outside={outside_pos} nm_pt={nm_pt}")
        if nm_pt is not None:
            pt_island = self._identify_island(nm_pt)
            if pt_island == island or pt_island is None:
                cands.append(("nm_closest", nm_pt))
            else:
                print(
                    f"[composer_dbg] nm_closest rejected: island={pt_island} expected={island}"
                )

        print(
            "[composer_dbg] _candidate_bridges -> "
            + ", ".join(f"{label}={pos}" for label, pos in cands)
        )
        return cands

    # ────────────────────────────────────────────────────────────
    # NavMesh leg
    # ────────────────────────────────────────────────────────────

    def _navmesh_leg(
        self, start: Vec3, end: Vec3,
    ) -> Optional[List[Vec3]]:
        """Compute a NavMesh polyline between two world positions.

        Uses single-segment validated straightening (same quality as
        the player / seat / exit routes). Returns ``None`` on any
        failure — the composer then aborts the whole route.
        """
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
            success, pts, error = calculate_path_points(
                list(start),
                list(end),
                start_use_ground=False,
                apply_navmesh_validated_straighten=True,
                navmesh_override=override,
            )
        except Exception as exc:
            print(f"[composer_dbg] _navmesh_leg query exception: {exc}")
            return None

        print(
            f"[composer_dbg] _navmesh_leg: start={start} end={end} "
            f"success={success} pts={len(pts) if pts else 0} error={error!r} "
            f"override={'yes' if override is not None else 'no'}"
        )

        if not success or not pts:
            return None

        poly = [(float(p[0]), float(p[1]), float(p[2])) for p in pts]

        # Off-navmesh straight-line guard. The native pathfinder will
        # silently return a 2-point fallback polyline ``[start, end]``
        # when the endpoints fall on disconnected navmesh components
        # (e.g. a small isolated patch behind Scandinavium). Visually
        # this shows up as a path that pierces straight through walls
        # to reach a bridge point on the other side. We can't tell
        # from the point count alone whether a 2-point path is "an
        # open hallway, fine" or "a fallback through walls", so we
        # sample the segment and call ``query_closest_point`` on each
        # sample: a real walkable straight line stays within tolerance
        # of the navmesh the whole way; a fallback through walls
        # measurably leaves the navmesh between the endpoints.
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
                    print(
                        "[composer_dbg] _navmesh_leg: 2-point path leaves "
                        f"navmesh between {poly[0]} and {poly[1]}; "
                        "treating as failure so the next candidate "
                        "bridge is tried"
                    )
                    return None
            except Exception as exc:
                # Validation must never break the happy path; on
                # failure assume the path is OK and continue.
                print(f"[composer_dbg] _navmesh_leg validate failed: {exc}")

        return poly

    # ────────────────────────────────────────────────────────────
    # OSM leg
    # ────────────────────────────────────────────────────────────

    def _ensure_osm_graph(self):
        if self._osm_graph is not None and getattr(
            self._osm_graph, "is_loaded", False,
        ):
            return self._osm_graph
        try:
            from younite.osm_navigation_extension.osm_graph_service import (
                OsmGraphService,
            )

            if self._osm_graph is None:
                self._osm_graph = OsmGraphService()
            self._osm_graph.load()
            return self._osm_graph if self._osm_graph.is_loaded else None
        except Exception as exc:
            print(f"[route_composer] OSM graph load failed: {exc}")
            return None

    def _osm_roads_offset(self) -> Vec3:
        if self._osm_offset is not None:
            return self._osm_offset
        try:
            import omni.usd
            from pxr import UsdGeom

            stage = omni.usd.get_context().get_stage()
            if stage is not None:
                prim = stage.GetPrimAtPath("/World/OSM_Roads")
                if prim and prim.IsValid():
                    xform = UsdGeom.Xformable(prim)
                    for op in xform.GetOrderedXformOps():
                        if op.GetOpName() == "xformOp:translate":
                            t = op.Get()
                            self._osm_offset = (
                                float(t[0]),
                                float(t[1]),
                                float(t[2]),
                            )
                            return self._osm_offset
        except Exception:
            pass
        self._osm_offset = (0.0, 0.0, 0.0)
        return self._osm_offset

    def _osm_leg(
        self, start: Vec3, end: Vec3,
    ) -> Optional[List[Vec3]]:
        """Plan an OSM polyline from ``start`` to ``end``.

        ``start`` is typically the NavMesh↔OSM bridge (an off-road
        point on the navmesh edge), not an OSM node itself. We bias
        the entry-node probe forward toward ``end`` so Dijkstra does
        not start on a node behind the bridge — see
        ``_OSM_ENTRY_FORWARD_BIAS_CM``.
        """
        graph = self._ensure_osm_graph()
        if graph is None:
            return None
        ox, _, oz = self._osm_roads_offset()
        try:
            # Bias BOTH endpoint probes inward along the start→end
            # axis so `nearest_node` picks OSM nodes on the "forward"
            # side of each terminal. Mirror application avoids the
            # backtrack hook at either the navmesh→OSM or OSM→navmesh
            # handover.
            dx = end[0] - start[0]
            dz = end[2] - start[2]
            dist_se = (dx * dx + dz * dz) ** 0.5
            if dist_se > self._OSM_ENTRY_FORWARD_BIAS_CM * 2.0:
                ux = dx / dist_se
                uz = dz / dist_se
                bias = self._OSM_ENTRY_FORWARD_BIAS_CM
                sx = start[0] + ux * bias
                sz = start[2] + uz * bias
                ex = end[0] - ux * bias
                ez = end[2] - uz * bias
            else:
                # Endpoints are too close to bias — use them as-is.
                sx, sz = start[0], start[2]
                ex, ez = end[0], end[2]
            sid = graph.nearest_node(sx - ox, sz - oz)
            eid = graph.nearest_node(ex - ox, ez - oz)
            if not sid or not eid:
                return None
            path_ids, dist_cm = graph.shortest_path(sid, eid)
            # No component-fallback. The OSM data contains small,
            # isolated sub-graphs (e.g. a parking lot loop disconnected
            # from the main road network); if either endpoint falls
            # closest to one of those, an honest "no route" is the
            # right answer. Forcing a main-component handover instead
            # produces visually broken routes (the polyline drops to
            # the foreign-component pin position which often sits
            # under the terrain that surrounds the isolated island)
            # and surprises the user, who sees the city-navigate flow
            # cleanly print "No path found" for the same click.
            if not path_ids or dist_cm <= 0.0:
                print(
                    "[composer_dbg] osm leg: no route between "
                    f"sid={sid} eid={eid} — returning failure (likely "
                    "endpoints in disconnected OSM components)"
                )
                return None
            coords = graph.path_to_coords(path_ids)
            if not coords:
                return None
            return [
                (float(x + ox), float(y), float(z + oz))
                for (x, y, z) in coords
            ]
        except Exception as exc:
            print(f"[route_composer] OSM plan failed: {exc}")
            return None

    # ────────────────────────────────────────────────────────────
    # Case handlers — one per start/end terrain combination
    # ────────────────────────────────────────────────────────────

    def _same_navmesh(
        self, start: Vec3, end: Vec3, island: str,
    ) -> Optional[ComposedRoute]:
        pts = self._navmesh_leg(start, end)
        if pts is None:
            return None
        legs = [ComposedLeg("navmesh", island, pts)]
        return self._finalize(legs, island, island)

    def _navmesh_to_osm(
        self, start: Vec3, end: Vec3, start_island: str,
    ) -> Optional[ComposedRoute]:
        # Walk the candidate list (entrances first, then nearest-nm
        # point) and pick the first bridge that actually yields a
        # walkable navmesh leg. `query_closest_point` can return a
        # point on a disconnected navmesh island (e.g. a patch behind
        # Scandinavium) that is on-mesh but unreachable from the
        # player — silently falling back to a main entrance keeps
        # the feature working for those cases.
        for label, bridge in self._candidate_bridges(end, island=start_island):
            nm = self._navmesh_leg(start, bridge)
            if nm is None:
                print(
                    f"[composer_dbg] navmesh→osm bridge {label}={bridge} "
                    "unreachable; trying next candidate"
                )
                continue
            osm = self._osm_leg(bridge, end)
            if osm is None:
                print(
                    f"[composer_dbg] navmesh→osm OSM leg failed for bridge "
                    f"{label}={bridge}; trying next candidate"
                )
                continue

            # Trim the OSM hook: `nearest_node(bridge)` can sit slightly
            # behind the bridge (navmesh edge is not on a road), so
            # Dijkstra starts by retreating before turning toward `end`.
            osm_trimmed = trim_leading_backtrack(osm, end)
            # Stitch: bridge (handover) → OSM nodes → exact pin. The
            # pin append ensures the final auto-mover waypoint sits
            # exactly at the user's chosen destination instead of on
            # the nearest OSM node ~15m away (the forward-bias probe
            # can push that node quite a bit inside the OSM network).
            # `_finalize` drops the bridge vertex as the shared leg
            # boundary so it isn't double-counted in the polyline.
            osm_stitched = dedupe_close([bridge] + osm_trimmed + [end])
            print(
                f"[composer_dbg] navmesh→osm selected bridge {label}={bridge} "
                f"(osm {len(osm)} → {len(osm_trimmed)}, "
                f"+bridge+end dedup → {len(osm_stitched)})"
            )
            legs = [
                ComposedLeg("navmesh", start_island, nm),
                ComposedLeg("osm", None, osm_stitched),
            ]
            return self._finalize(legs, start_island, None)

        print(
            f"[composer_dbg] navmesh→osm: no reachable bridge from {start} to OSM near {end}"
        )
        return None

    def _osm_to_navmesh(
        self, start: Vec3, end: Vec3, end_island: str,
    ) -> Optional[ComposedRoute]:
        # Mirror of navmesh→osm: iterate candidate bridges and pick
        # the first that yields a walkable navmesh leg back to `end`.
        for label, bridge in self._candidate_bridges(start, island=end_island):
            nm = self._navmesh_leg(bridge, end)
            if nm is None:
                print(
                    f"[composer_dbg] osm→navmesh bridge {label}={bridge} "
                    "unreachable; trying next candidate"
                )
                continue
            osm = self._osm_leg(start, bridge)
            if osm is None:
                print(
                    f"[composer_dbg] osm→navmesh OSM leg failed for bridge "
                    f"{label}={bridge}; trying next candidate"
                )
                continue

            osm_trimmed = trim_trailing_backtrack(osm, bridge)
            # Stitch: exact pin (player spawn) → OSM nodes → bridge
            # (handover). Pin prepend gives the user a sphere right at
            # their feet on teleport; bridge append hands off cleanly
            # to the navmesh leg.
            osm_stitched = dedupe_close([start] + osm_trimmed + [bridge])
            print(
                f"[composer_dbg] osm→navmesh selected bridge {label}={bridge} "
                f"(osm {len(osm)} → {len(osm_trimmed)}, "
                f"+start+bridge dedup → {len(osm_stitched)})"
            )
            legs = [
                ComposedLeg("osm", None, osm_stitched),
                ComposedLeg("navmesh", end_island, nm),
            ]
            return self._finalize(legs, None, end_island)

        print(
            f"[composer_dbg] osm→navmesh: no reachable bridge from OSM {start} to {end}"
        )
        return None

    def _cross_navmesh(
        self,
        start: Vec3,
        end: Vec3,
        start_island: str,
        end_island: str,
    ) -> Optional[ComposedRoute]:
        # Cross-island still needs an OSM connector on each side, so we
        # stick with the entrance waypoints — `query_closest_point` on
        # a multi-island mesh could snap onto the wrong island and
        # break the handover.
        start_ent = self._nearest_entrance(start, island=start_island)
        end_ent = self._nearest_entrance(end, island=end_island)
        if start_ent is None or end_ent is None:
            return None
        _, _, se_pos = start_ent
        _, _, ee_pos = end_ent
        nm_start = self._navmesh_leg(start, se_pos)
        osm_mid = self._osm_leg(se_pos, ee_pos)
        nm_end = self._navmesh_leg(ee_pos, end)
        if nm_start is None or osm_mid is None or nm_end is None:
            return None
        legs = [
            ComposedLeg("navmesh", start_island, nm_start),
            ComposedLeg("osm", None, osm_mid),
            ComposedLeg("navmesh", end_island, nm_end),
        ]
        return self._finalize(legs, start_island, end_island)

    def _osm_to_osm(
        self, start: Vec3, end: Vec3,
    ) -> Optional[ComposedRoute]:
        osm = self._osm_leg(start, end)
        if osm is None:
            return None
        # Same rationale as the navmesh<->osm cases: pad the polyline
        # with the exact player-start and pin-end positions so the
        # first/last auto-mover waypoint is at the user's feet /
        # chosen destination rather than on the nearest OSM node.
        osm_stitched = dedupe_close([start] + osm + [end])
        return self._finalize(
            [ComposedLeg("osm", None, osm_stitched)], None, None,
        )

    # ────────────────────────────────────────────────────────────
    # Leg stitching / finalization
    # ────────────────────────────────────────────────────────────

    def _finalize(
        self,
        legs: List[ComposedLeg],
        start_island: Optional[str],
        end_island: Optional[str],
    ) -> ComposedRoute:
        polyline: List[Vec3] = []
        speeds: List[float] = []
        for i, leg in enumerate(legs):
            pts = leg.points
            if not pts:
                continue
            if i == 0:
                polyline.extend(pts)
            else:
                # Drop the shared boundary vertex between legs.
                polyline.extend(pts[1:])
            seg_count = max(0, len(pts) - 1)
            speed = (
                OSM_SEGMENT_SPEED
                if leg.kind == "osm"
                else NAVMESH_SEGMENT_SPEED
            )
            speeds.extend([speed] * seg_count)

        # Handover speed: we intentionally keep the cross-kind segment
        # at the *outgoing* leg's speed (set by the extend loop above).
        # An earlier version retuned it down to NAVMESH_SEGMENT_SPEED
        # "so the transition feels continuous", but the bridge→first-
        # OSM-node segment is often 5-15 m long; walking it at 1× while
        # every adjacent OSM segment zipped by at 5× read as a hard
        # stop. Leaving the handover alone gives:
        #   navmesh → osm: bridge→O1 at OSM speed (fast, matches OSM)
        #   osm → navmesh: bridge→N1 at NavMesh speed (slow, matches
        #                   indoor walking — also the prior default)
        # — i.e. each transition inherits the speed of the terrain the
        # player is about to enter, which is what the user expects.

        # Defensive: if lengths desync (empty legs, one-point legs),
        # drop the speed table — the auto-mover then defaults to 1.0.
        if len(speeds) != max(0, len(polyline) - 1):
            speeds = []

        return ComposedRoute(
            legs=legs,
            polyline=polyline,
            segment_speeds=speeds,
            start_island=start_island,
            end_island=end_island,
        )


__all__ = ["RouteComposer"]
