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

Single pathfinder for all routes:

    * The ``RouteEngine`` always calls ``compose()`` regardless of route
      type — point-and-click ``player`` routes, ``seat_nav``,
      ``find_toilets``, ``poi_nav``, etc. The composer accepts cost
      dicts (``camera_area_costs`` / ``sound_area_costs``), explicit
      ``via_points`` (for corridor-routed POI / seat flows) and an
      ``is_stale`` cancellation callback (for thread-cancelable player
      compute). All previous engine branches collapse to a single
      ``composer.compose(...)`` call.

Implementation is split across sibling modules:

    * ``context`` — per-call :class:`ComposeContext` options bundle
    * ``navmesh`` — NavMesh queries, island ID, entrance scan, legs
    * ``bridges`` — NavMesh ↔ OSM bridge candidate selection
    * ``cases`` — per-terrain case handlers (same / hybrid / cross)
    * ``shortcuts`` — elevator shortcut pre-pass + chain assembly
    * ``finalize`` — leg stitching into :class:`ComposedRoute`
    * ``osm_classes`` — OSM edge-class recovery after trim/stitch
    * ``geometry`` — pure polyline / sampling helpers
    * ``types`` — data classes + tunables
    * ``osm`` — OSM graph + offset wrapper, OSM leg planner
    * ``measure`` — base / actual / crowd-delta / sound-delta breakdown
"""
from __future__ import annotations

from typing import Callable, Dict, Optional, Sequence

from .bridges import BridgesMixin
from .cases import CasesMixin
from .context import ComposeContext
from .navmesh import NavmeshMixin
from .osm import OsmLegPlanner
from .shortcuts import ShortcutsMixin
from .types import ComposedRoute, Vec3


class RouteComposer(
    ShortcutsMixin,
    CasesMixin,
    BridgesMixin,
    NavmeshMixin,
):
    """Plan a walkable route between any two world positions.

    ``mode_cache`` is the NavMeshModeCache — passed so the composer
    queries the currently-active mode's mesh (walking vs wheelchair).
    Falls back to ``omni.anim.navigation.core.get_navmesh()`` when the
    cache is not attached.
    """

    # OSM entry-probe offset: when picking the OSM node to start the
    # path from, we probe a point this far (metres) forward of the bridge
    # toward the destination. `nearest_node` is pure Euclidean, so the
    # naive call at the bridge often snaps to a node slightly behind
    # the bridge relative to the pin — Dijkstra then has to retreat
    # one segment before turning forward, which shows as a 180° hook.
    _OSM_ENTRY_FORWARD_BIAS_M = 5.0

    def __init__(self, *, mode_cache=None):
        self._mode_cache = mode_cache
        self._osm = OsmLegPlanner(forward_bias_m=self._OSM_ENTRY_FORWARD_BIAS_M)

    def compose(
        self,
        start_world: Sequence[float],
        end_world: Sequence[float],
        *,
        camera_area_costs: Optional[Dict[str, float]] = None,
        sound_area_costs: Optional[Dict[str, float]] = None,
        via_points: Optional[Sequence[Sequence[float]]] = None,
        enable_corridor_routing: bool = False,
        corridor_section: Optional[str] = None,
        enable_shortcuts: bool = False,
        prefer_shortcuts: bool = False,
        shortcut_eval_always: bool = False,
        apply_navmesh_validated_straighten: bool = True,
        is_stale: Optional[Callable[[], bool]] = None,
        debug_log: bool = False,
        allow_osm_bridge: bool = True,
    ) -> Optional[ComposedRoute]:
        """Plan a walkable route from ``start_world`` to ``end_world``."""
        ctx = ComposeContext(
            camera_area_costs=dict(camera_area_costs) if camera_area_costs else None,
            sound_area_costs=dict(sound_area_costs) if sound_area_costs else None,
            via_points=(
                [(float(p[0]), float(p[1]), float(p[2])) for p in via_points]
                if via_points
                else None
            ),
            enable_corridor_routing=bool(enable_corridor_routing),
            corridor_section=(
                (str(corridor_section).strip() or None)
                if corridor_section is not None
                else None
            ),
            enable_shortcuts=bool(enable_shortcuts),
            prefer_shortcuts=bool(prefer_shortcuts),
            shortcut_eval_always=bool(shortcut_eval_always),
            apply_navmesh_validated_straighten=bool(apply_navmesh_validated_straighten),
            is_stale=is_stale,
            debug_log=bool(debug_log),
            allow_osm_bridge=bool(allow_osm_bridge),
        )

        start: Vec3 = (
            float(start_world[0]),
            float(start_world[1]),
            float(start_world[2]),
        )
        end: Vec3 = (
            float(end_world[0]),
            float(end_world[1]),
            float(end_world[2]),
        )

        corridor_graph_end: Optional[Vec3] = None
        if ctx.corridor_section:
            try:
                import omni.usd

                from ..route_measure.corridor_shortcut_plan import (
                    corridor_graph_end_point,
                )

                stage = omni.usd.get_context().get_stage()
                if stage is not None:
                    ge = corridor_graph_end_point(
                        end,
                        corridor_section=ctx.corridor_section,
                        stage=stage,
                    )
                    corridor_graph_end = (
                        float(ge[0]),
                        float(ge[1]),
                        float(ge[2]),
                    )
            except Exception:
                corridor_graph_end = None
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
            corridor_graph_end=corridor_graph_end,
        )

        if ctx.stale():
            return None

        start_island = self._identify_island(start)
        end_island = self._identify_island(end)

        if ctx.debug_log:
            print(
                f"[composer_dbg] compose: start={start} island={start_island} "
                f"end={end} island={end_island}"
            )

        if ctx.stale():
            return None

        bowl_vias_active = False
        if ctx.via_points:
            try:
                max_y = max(float(p[1]) for p in ctx.via_points)
                # Graph node Y is still centimetre stadium-local (~2200–2400).
                # Divide this threshold only when navigation_graph.json is in world metres.
                bowl_vias_active = max_y > 3500.0
            except Exception:
                bowl_vias_active = False

        if ctx.enable_shortcuts and not bowl_vias_active:
            shortcut_route = self._try_shortcut_route(start, end, ctx)
            if shortcut_route is not None:
                print(
                    "[shortcut_router] route accepted "
                    f"(legs={len(shortcut_route.legs)}, "
                    f"polyline_distance_cm={shortcut_route.distance_cm:.0f})"
                )
                return shortcut_route

        if not ctx.allow_osm_bridge:
            if start_island and end_island and start_island == end_island:
                r = self._same_navmesh(start, end, start_island, ctx)
                if ctx.debug_log:
                    if r is None:
                        print(
                            "[composer_dbg] compose (navmesh-only policy): "
                            f"same_island failed island={start_island}"
                        )
                    else:
                        print(
                            "[composer_dbg] compose (navmesh-only policy): "
                            f"ok legs={len(r.legs)} poly={len(r.polyline)}"
                        )
                elif r is None:
                    print(
                        "[composer] no route (navmesh-only policy, intra-island) "
                        f"island={start_island} "
                        f"start=({start[0]:.1f},{start[1]:.1f},{start[2]:.1f}) "
                        f"end=({end[0]:.1f},{end[1]:.1f},{end[2]:.1f})"
                    )
                else:
                    if ctx.debug_log:
                        print(
                            f"[composer_dbg] compose result: legs={len(r.legs)} "
                            f"polyline={len(r.polyline)} "
                            f"nm_pts={len(r.navmesh_points)} osm_pts={len(r.osm_points)}"
                        )
                return r
            if ctx.debug_log:
                print(
                    "[composer_dbg] compose: blocked OSM/hybrid branches "
                    f"(navmesh-only policy) start_island={start_island} "
                    f"end_island={end_island}"
                )
            else:
                print(
                    "[composer] no route: OSM bridge disabled for this call "
                    f"(start_island={start_island} end_island={end_island})"
                )
            return None

        if start_island and end_island:
            if start_island == end_island:
                variant = "same_navmesh"
                r = self._same_navmesh(start, end, start_island, ctx)
            else:
                variant = "cross_navmesh"
                r = self._cross_navmesh(start, end, start_island, end_island, ctx)
        elif start_island and not end_island:
            variant = "navmesh_to_osm"
            r = self._navmesh_to_osm(start, end, start_island, ctx)
        elif (not start_island) and end_island:
            variant = "osm_to_navmesh"
            r = self._osm_to_navmesh(start, end, end_island, ctx)
        else:
            variant = "osm_to_osm"
            r = self._osm_to_osm(start, end, ctx)

        if ctx.debug_log:
            if r is None:
                print(f"[composer_dbg] compose returned None variant={variant}")
            else:
                print(
                    f"[composer_dbg] compose result: legs={len(r.legs)} "
                    f"polyline={len(r.polyline)} "
                    f"nm_pts={len(r.navmesh_points)} osm_pts={len(r.osm_points)}"
                )
        elif r is None:
            print(
                f"[composer] no route variant={variant} "
                f"start_island={start_island} end_island={end_island} "
                f"start=({start[0]:.0f},{start[2]:.0f}) "
                f"end=({end[0]:.0f},{end[2]:.0f})"
            )
        return r


__all__ = ["RouteComposer"]
