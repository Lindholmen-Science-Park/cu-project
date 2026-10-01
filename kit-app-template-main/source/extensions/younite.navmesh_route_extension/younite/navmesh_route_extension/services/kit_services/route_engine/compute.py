"""Synchronous path computation for non-player routes."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ....scripts.navmesh_shortest_path import smooth_path_xz
from ..route_composer import compose_with_measure, get_route_composer
from ..route_composer.types import OSM_PATH_CLASSES, OSM_SEGMENT_SPEED, island_label
from ..route_measure import DEFAULT_WALK_SPEED_M_PER_S, RouteMeasure
from ..route_measure.guided_route_progress import (
    GUIDED_REJOIN_MAX_LATERAL_M,
    GUIDED_REJOIN_ROUTE_IDS,
    REJOIN_AT_POINT_M,
    player_lateral_error_m,
    polyline_rejoin_from_player,
    walk_only_plan_from_vias,
)
from .constants import ENABLE_VALIDATED_STRAIGHTEN_CALCULATED_ROUTES
from .types import Vec3

def _path_has_osm(classes: Optional[List[str]]) -> bool:
    return any(c in OSM_PATH_CLASSES for c in (classes or []))


class RouteInstanceComputeMixin:
    """Composer-driven `_compute_path` and measure wrapping."""

    def _draw_path_curve(
        self, points: List[Vec3], segment_classes: Optional[List[str]] = None,
    ) -> None:
        """Draw sphere trail for ``points``, trimming the portion already walked."""
        if not self._cfg.draw_path or len(points) < 2:
            return
        from pxr import Gf

        from ....scripts.navmesh_shortest_path import draw_path_curve

        pts_gf = [Gf.Vec3f(float(p[0]), float(p[1]), float(p[2])) for p in points]
        classes = segment_classes
        if classes is not None and len(classes) != len(points) - 1:
            classes = None
        trim_from = self._resolve_player_world_pos()
        ok, draw_err = draw_path_curve(
            pts_gf,
            path_prim=self._cfg.path_prim,
            curve_width=self._cfg.curve_width,
            trim_from_pos=trim_from,
            segment_classes=classes,
        )
        if not ok:
            print(f"[NAVMESH_ROUTE:{self._cfg.route_id}] Draw failed: {draw_err}")

    def _fetch_cached_guided_plan(
        self,
        start_t: Vec3,
        end_t: Vec3,
    ):
        if self._cfg.route_id not in GUIDED_REJOIN_ROUTE_IDS:
            return None
        try:
            from ..route_measure import guided_route_cache

            plan = guided_route_cache.get(
                self._cfg.route_id, start_t, end_t,
            )
            if plan is not None:
                return plan
            if isinstance(self._cfg.start_ref, str):
                return guided_route_cache.get(
                    self._cfg.route_id,
                    self._cfg.start_ref,
                    end_t,
                )
            return None
        except Exception:
            return None

    def _guided_plan_for_stitch(
        self,
        start_t: Vec3,
        end_t: Vec3,
        via_points: Optional[List[Vec3]],
    ):
        """Graph-phase plan from cache, or a walk-only plan from corridor vias."""
        plan = self._fetch_cached_guided_plan(start_t, end_t)
        if plan is not None:
            return plan
        if via_points:
            return walk_only_plan_from_vias(
                via_points,
                corridor_section=getattr(self._cfg, "corridor_section", None),
            )
        return None

    def apply_precomputed_path(
        self,
        points: List[Vec3],
        measure: Optional[RouteMeasure] = None,
        *,
        segment_speeds: Optional[List[float]] = None,
        segment_classes: Optional[List[str]] = None,
    ) -> Tuple[bool, List[Vec3], Optional[str], Optional[RouteMeasure]]:
        """Adopt a polyline from the POI-list cache without re-running pathfinding."""
        if len(points) < 2:
            return False, [], "cached path too short", None

        self._navmesh_area_label = ""
        self._draw_path_curve(points, segment_classes)

        self._last_path_points = list(points)
        self._sync_arrival_aabb_from_path()
        n_seg = max(0, len(points) - 1)
        if (
            segment_speeds
            and len(segment_speeds) == n_seg
        ):
            self._last_segment_speeds = list(segment_speeds)
        else:
            self._last_segment_speeds = []
        if (
            segment_classes
            and len(segment_classes) == n_seg
        ):
            self._last_segment_classes = list(segment_classes)
        else:
            self._last_segment_classes = []
        self._cache_positions()
        self._dirty = False
        return True, list(points), None, measure

    def _compute_path(self) -> Tuple[bool, List[Vec3], Optional[str], Optional[RouteMeasure]]:
        """Single composer-driven path computation for every non-player route."""
        self._last_segment_speeds = []
        self._last_segment_classes = []
        self._navmesh_area_label = ""

        start_t, end_t, err = self._resolve_endpoints()
        if err or start_t is None or end_t is None:
            return False, [], err or "endpoint resolve failed", None

        via_points: Optional[List[Vec3]] = None
        route_id = str(self._cfg.route_id)
        _prune_vias = (
            not self._cfg.use_composer
            or route_id in ("seat_nav", "poi_nav", "quiet_zone_nav")
        )
        # Composer-owned routes (bird-eye pin / map-marker) must not reuse
        # restroom corridor vias or the guided graph cache — those paths are
        # NavMesh-only and cannot reach OSM-snapped outside destinations.
        if self._cfg.via_points and _prune_vias:
            via_points = self._prune_passed_via_points(
                start_t,
                list(self._cfg.via_points),
                end_t,
            )

        sec = getattr(self._cfg, "corridor_section", None)

        target_seat_id = None
        if route_id == "seat_nav":
            try:
                from ....seat_nav_target_bridge import get_seat_nav_target_seat_id

                target_seat_id = get_seat_nav_target_seat_id()
            except Exception:
                pass

        if (
            sec
            and str(self._cfg.route_id) == "seat_nav"
            and not via_points
            and end_t is not None
            and self._fetch_cached_guided_plan(start_t, end_t) is None
        ):
            try:
                from ..navigation_graph.nodemap_route import plan_nodemap_route

                end_pt = (
                    float(end_t[0]),
                    float(end_t[1]),
                    float(end_t[2]),
                )
                route = plan_nodemap_route(
                    (float(start_t[0]), float(start_t[1]), float(start_t[2])),
                    end_pt,
                    corridor_section=str(sec).strip(),
                    target_seat_id=target_seat_id,
                )
                if route and route.vias:
                    via_points = [
                        (float(p[0]), float(p[1]), float(p[2])) for p in route.vias
                    ]
            except Exception:
                pass

        if via_points is None:
            via_points = (
                list(self._cfg.via_points) if self._cfg.via_points else None
            )

        if via_points is not None and _prune_vias:
            via_points = self._prune_passed_via_points(
                start_t,
                list(via_points),
                end_t,
            )

        if route_id == "seat_nav" and end_t is not None:
            guided_plan_cached = self._fetch_cached_guided_plan(start_t, end_t)
            if guided_plan_cached is None and via_points:
                pass  # already have vias from phase-1 plan
            elif guided_plan_cached is None:
                try:
                    from ..navigation_graph.via_enrichment import enrich_guided_vias

                    has_shortcut = False
                    if route_id == "seat_nav" and target_seat_id is None:
                        try:
                            from ....seat_nav_target_bridge import (
                                get_seat_nav_target_seat_id,
                            )

                            target_seat_id = get_seat_nav_target_seat_id()
                        except Exception:
                            pass
                    via_points = enrich_guided_vias(
                        (float(start_t[0]), float(start_t[1]), float(start_t[2])),
                        (float(end_t[0]), float(end_t[1]), float(end_t[2])),
                        list(via_points or []),
                        route_id=route_id,
                        corridor_section=getattr(self._cfg, "corridor_section", None),
                        target_seat_id=target_seat_id,
                        has_shortcut=False,
                    )
                except Exception as exc:
                    print(f"[nav_graph] recalc enrich failed: {exc}")

        guided_plan = self._guided_plan_for_stitch(start_t, end_t, via_points)

        cam_costs = self._get_camera_area_costs() or {}
        snd_costs = self._get_sound_area_costs() or {}
        do_measure = self._get_route_measure_enabled()

        composer = get_route_composer()

        apply_validated = (
            ENABLE_VALIDATED_STRAIGHTEN_CALCULATED_ROUTES
            and not bool(via_points)
        )

        use_corridor_routing = bool(self._cfg.use_composer)

        if guided_plan is not None:
            composed, measure = self._compose_guided_stitch(
                composer,
                start_t,
                end_t,
                guided_plan,
                cam_costs,
                snd_costs,
                do_measure,
            )
            if composed is None:
                composed, measure, guided_plan = self._retry_guided_wheelchair_stitch(
                    composer,
                    start_t,
                    end_t,
                    guided_plan,
                    cam_costs,
                    snd_costs,
                    do_measure,
                )
                if composed is None:
                    return False, [], "no walkable route", None
        elif do_measure:
            composed, measure_dict = compose_with_measure(
                composer,
                start_t,
                end_t,
                camera_area_costs=cam_costs if cam_costs else None,
                sound_area_costs=snd_costs if snd_costs else None,
                via_points=via_points,
                enable_corridor_routing=use_corridor_routing,
                enable_shortcuts=bool(self._cfg.use_shortcuts),
                prefer_shortcuts=bool(self._cfg.prefer_shortcuts),
                shortcut_eval_always=bool(
                    getattr(self._cfg, "shortcut_eval_always", False)
                ),
                corridor_section=getattr(self._cfg, "corridor_section", None),
                speed_m_per_s=DEFAULT_WALK_SPEED_M_PER_S,
                apply_navmesh_validated_straighten=apply_validated,
            )
            if composed is None or len(composed.polyline) < 2:
                return False, [], "no walkable route", None
            measure = self._build_measure(measure_dict)
        else:
            composed = composer.compose(
                start_t,
                end_t,
                camera_area_costs=cam_costs if cam_costs else None,
                sound_area_costs=snd_costs if snd_costs else None,
                via_points=via_points,
                enable_corridor_routing=use_corridor_routing,
                enable_shortcuts=bool(self._cfg.use_shortcuts),
                prefer_shortcuts=bool(self._cfg.prefer_shortcuts),
                shortcut_eval_always=bool(
                    getattr(self._cfg, "shortcut_eval_always", False)
                ),
                corridor_section=getattr(self._cfg, "corridor_section", None),
                apply_navmesh_validated_straighten=apply_validated,
            )
            if composed is None or len(composed.polyline) < 2:
                return False, [], "no walkable route", None
            measure = None

        return self._finalize_composed_route(
            composed,
            start_t,
            end_t,
            measure,
            via_points=via_points,
            log_compare=True,
        )

    def _retry_guided_wheelchair_stitch(
        self,
        composer,
        start_t: Vec3,
        end_t: Vec3,
        guided_plan,
        cam_costs: Dict,
        snd_costs: Dict,
        do_measure: bool,
    ):
        """Re-run phase 1 with lift preference when walk-only stitch fails in wheelchair mode."""
        try:
            from ..route_measure.guided_route_planner import (
                replan_guided_route_for_wheelchair,
            )
            from ..route_measure import guided_route_cache
        except Exception:
            return None, None, guided_plan

        if guided_plan.has_shortcut:
            return None, None, guided_plan

        sec = getattr(self._cfg, "corridor_section", None)
        target_seat_id = None
        if str(self._cfg.route_id) == "seat_nav":
            try:
                from ....seat_nav_target_bridge import get_seat_nav_target_seat_id

                target_seat_id = get_seat_nav_target_seat_id()
            except Exception:
                target_seat_id = None
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            stage = None

        alt = replan_guided_route_for_wheelchair(
            start_t,
            end_t,
            corridor_section=sec,
            stage=stage,
            target_seat_id=target_seat_id,
        )
        if alt is None:
            return None, None, guided_plan
        # Accessible walk vias are enough — a lift hop is not required.

        try:
            guided_route_cache.store(
                self._cfg.route_id,
                start_t,
                end_t,
                alt,
            )
        except Exception:
            pass

        composed, measure = self._compose_guided_stitch(
            composer,
            start_t,
            end_t,
            alt,
            cam_costs,
            snd_costs,
            do_measure,
            rejoin=False,
        )
        return composed, measure, alt

    def _compose_guided_stitch(
        self,
        composer,
        start_t: Vec3,
        end_t: Vec3,
        guided_plan,
        cam_costs: Dict,
        snd_costs: Dict,
        do_measure: bool,
        *,
        rejoin: bool = False,
    ):
        if not rejoin:
            print(
                f"[guided_route] NavMesh stitch only for {self._cfg.route_id} "
                f"(graph_plan: {guided_plan.chain_hops} lift(s), "
                f"has_shortcut={guided_plan.has_shortcut})"
            )
        else:
            print(
                f"[guided_route] Rejoin stitch for {self._cfg.route_id} "
                f"(trimmed vias, lifts={guided_plan.chain_hops})"
            )
        from ..route_composer.measure import compose_guided_with_measure

        if do_measure:
            composed, measure_dict = compose_guided_with_measure(
                composer,
                start_t,
                end_t,
                guided_plan,
                camera_area_costs=cam_costs if cam_costs else None,
                sound_area_costs=snd_costs if snd_costs else None,
            )
            if composed is None or len(composed.polyline) < 2:
                return None, None
            return composed, self._build_measure(measure_dict)
        composed = composer.compose_from_guided_plan(
            start_t,
            end_t,
            guided_plan,
            camera_area_costs=cam_costs if cam_costs else None,
            sound_area_costs=snd_costs if snd_costs else None,
            apply_navmesh_validated_straighten=False,
            prune_progress=True,
        )
        if composed is None or len(composed.polyline) < 2:
            return None, None
        return composed, None

    def _finalize_composed_route(
        self,
        composed,
        start_t: Vec3,
        end_t: Vec3,
        measure: Optional[RouteMeasure],
        *,
        via_points: Optional[List[Vec3]] = None,
        log_compare: bool = False,
    ) -> Tuple[bool, List[Vec3], Optional[str], Optional[RouteMeasure]]:
        points: List[Vec3] = [
            (float(p[0]), float(p[1]), float(p[2])) for p in composed.polyline
        ]
        if points and not composed.has_osm and not composed.has_shortcut and not via_points:
            points = smooth_path_xz(points)

        if points:
            self._draw_path_curve(
                points,
                list(composed.segment_classes) if composed.segment_classes else None,
            )

        self._last_path_points = points
        self._sync_arrival_aabb_from_path()
        self._last_segment_speeds = (
            list(composed.segment_speeds) if composed.segment_speeds else []
        )
        self._last_segment_classes = (
            list(composed.segment_classes) if composed.segment_classes else []
        )
        self._navmesh_area_label = island_label(
            composed.end_island or composed.start_island,
        )
        self._cache_positions()
        self._dirty = False

        if log_compare and measure is not None and self._cfg.route_id in (
            "poi_nav",
            "quiet_zone_nav",
            "seat_nav",
        ):
            try:
                import omni.usd

                from ..route_measure.corridor_graph_estimate import (
                    log_graph_vs_navmesh_comparison,
                    log_seat_shortcut_comparison,
                    prim_xform_id,
                )

                shortcuts_kw = dict(
                    shortcuts_enabled=bool(self._cfg.use_shortcuts),
                    prefer_shortcuts=bool(self._cfg.prefer_shortcuts),
                    shortcut_eval_always=bool(
                        getattr(self._cfg, "shortcut_eval_always", False)
                    ),
                )
                player_pos = (
                    float(start_t[0]),
                    float(start_t[1]),
                    float(start_t[2]),
                )
                dest_pos = (
                    float(end_t[0]),
                    float(end_t[1]),
                    float(end_t[2]),
                )
                via_shortcut = bool(composed.has_shortcut)

                if self._cfg.route_id == "seat_nav":
                    seat_id = ""
                    try:
                        from ....seat_nav_target_bridge import (
                            get_seat_nav_target_seat_id,
                        )

                        seat_id = str(get_seat_nav_target_seat_id() or "")
                    except Exception:
                        pass
                    log_seat_shortcut_comparison(
                        seat_id=seat_id,
                        corridor_section=getattr(
                            self._cfg, "corridor_section", None,
                        ),
                        via_waypoint_count=len(self._cfg.via_points or []),
                        player_pos=player_pos,
                        dest_pos=dest_pos,
                        measure=measure,
                        via_shortcut=via_shortcut,
                        stage=omni.usd.get_context().get_stage(),
                        stitch_vias=[
                            (float(p[0]), float(p[1]), float(p[2]))
                            for p in (via_points or [])
                        ],
                        **shortcuts_kw,
                    )
                else:
                    stage = omni.usd.get_context().get_stage()
                    xform_id = (
                        prim_xform_id(self._cfg.end_ref)
                        if isinstance(self._cfg.end_ref, str)
                        else ""
                    )
                    poi_type = (
                        "restroom"
                        if self._cfg.route_id == "poi_nav"
                        else "quiet_zone"
                    )
                    log_graph_vs_navmesh_comparison(
                        poi_type=poi_type,
                        route_id=self._cfg.route_id,
                        xform_id=xform_id,
                        player_pos=player_pos,
                        dest_pos=dest_pos,
                        graph_fields=None,
                        measure=measure,
                        via_shortcut=via_shortcut,
                        stage=stage,
                        stitch_vias=[
                            (float(p[0]), float(p[1]), float(p[2]))
                            for p in (via_points or [])
                        ],
                        corridor_section=getattr(
                            self._cfg, "corridor_section", None,
                        ),
                        **shortcuts_kw,
                    )
            except Exception as exc:
                print(f"[POI_ESTIMATE_COMPARE] comparison log failed: {exc}")

        return True, points, None, measure

    def _navmesh_bridge_points(
        self,
        start: Vec3,
        end: Vec3,
        cam_costs: Dict,
        snd_costs: Dict,
    ) -> Optional[List[Vec3]]:
        """Single NavMesh leg for polyline rejoin (respects incidents / area costs)."""
        try:
            from ....scripts.navmesh_shortest_path import calculate_path_points
        except Exception:
            return None

        merged = dict(cam_costs)
        merged.update(snd_costs)

        override = self._resolve_navmesh_override()
        try:
            success, pts, _err = calculate_path_points(
                list(start),
                list(end),
                start_use_ground=False,
                camera_area_costs=merged if merged else None,
                apply_navmesh_validated_straighten=False,
                navmesh_override=override,
            )
        except Exception:
            return None
        if not success or not pts or len(pts) < 2:
            return None
        return [(float(p[0]), float(p[1]), float(p[2])) for p in pts]

    @staticmethod
    def _measure_from_polyline(points: List[Vec3]) -> RouteMeasure:
        total_m = 0.0
        for i in range(len(points) - 1):
            a, b = points[i], points[i + 1]
            dx = float(b[0]) - float(a[0])
            dy = float(b[1]) - float(a[1])
            dz = float(b[2]) - float(a[2])
            total_m += (dx * dx + dy * dy + dz * dz) ** 0.5
        total_m = total_m
        eta = total_m / DEFAULT_WALK_SPEED_M_PER_S if DEFAULT_WALK_SPEED_M_PER_S > 0 else 0.0
        return RouteMeasure(
            distance_meters_base=total_m,
            estimated_time_seconds_base=eta,
            distance_meters_actual=total_m,
            estimated_time_seconds_actual=eta,
        )

    def _finalize_raw_path(
        self,
        points: List[Vec3],
        start_t: Vec3,
        end_t: Vec3,
        measure: Optional[RouteMeasure],
        *,
        segment_speeds: Optional[List[float]] = None,
        segment_classes: Optional[List[str]] = None,
    ) -> Tuple[bool, List[Vec3], Optional[str], Optional[RouteMeasure]]:
        if len(points) < 2:
            return False, [], "rejoin path too short", None

        self._draw_path_curve(points, segment_classes)

        self._last_path_points = list(points)
        self._sync_arrival_aabb_from_path()
        n_seg = max(0, len(points) - 1)
        if segment_speeds and len(segment_speeds) == n_seg:
            self._last_segment_speeds = list(segment_speeds)
        else:
            self._last_segment_speeds = []
        if segment_classes and len(segment_classes) == n_seg:
            self._last_segment_classes = list(segment_classes)
        else:
            self._last_segment_classes = []
        self._cache_positions()
        self._dirty = False
        return True, list(points), None, measure

    def _can_guided_rejoin(self, start_t: Vec3, end_t: Vec3) -> bool:
        if self._cfg.route_id not in GUIDED_REJOIN_ROUTE_IDS:
            return False
        if len(self._last_path_points) < 2:
            return False
        lateral = player_lateral_error_m(start_t, self._last_path_points)
        if lateral > GUIDED_REJOIN_MAX_LATERAL_M:
            print(
                f"[guided_route] Rejoin skipped for {self._cfg.route_id}: "
                f"player {lateral:.1f} m off path (max {GUIDED_REJOIN_MAX_LATERAL_M:.1f})"
            )
            return False
        return True

    def _try_guided_rejoin_recalc(
        self,
    ) -> Optional[Tuple[bool, List[Vec3], Optional[str], Optional[RouteMeasure]]]:
        """Trim the committed polyline and bridge player → tail (no corridor replan)."""
        start_t, end_t, err = self._resolve_endpoints()
        if err or start_t is None or end_t is None:
            return None
        if not self._can_guided_rejoin(start_t, end_t):
            return None

        # Always trim passed vertices. Skip the NavMesh bridge when already
        # on the polyline (polyline_rejoin_from_player); do not skip trim —
        # that redispatched the original start and auto-move crawled toward
        # waypoint 0 at ease-in min speed.
        lateral = player_lateral_error_m(start_t, self._last_path_points)

        cam_costs = self._get_camera_area_costs() or {}
        snd_costs = self._get_sound_area_costs() or {}

        def _bridge(a: Vec3, b: Vec3) -> Optional[List[Vec3]]:
            return self._navmesh_bridge_points(a, b, cam_costs, snd_costs)

        before_pts = len(self._last_path_points)
        speeds = self._last_segment_speeds or None
        classes = self._last_segment_classes or None
        stitched = polyline_rejoin_from_player(
            start_t,
            self._last_path_points,
            bridge_fn=_bridge,
            segment_speeds=speeds,
            segment_classes=classes,
        )
        # Off the bake, the NavMesh connector fails and the old path still
        # starts at the route origin. Walk a straight street-pace bridge to
        # the forward attach (the OSM line) instead of crawling back there.
        if stitched is None and _path_has_osm(self._last_segment_classes):
            stitched = polyline_rejoin_from_player(
                start_t,
                self._last_path_points,
                bridge_fn=lambda a, b: [a, b],
                segment_speeds=speeds,
                segment_classes=classes,
                bridge_speed=OSM_SEGMENT_SPEED,
                bridge_class="bridge",
            )
        if stitched is None:
            print(
                f"[guided_route] Polyline rejoin returned no tail for "
                f"{self._cfg.route_id} (bridge failed or near goal)"
            )
            return None

        points, seg_speeds, seg_classes = stitched
        kind = (
            "trim, on-path"
            if lateral <= REJOIN_AT_POINT_M
            else "trim + bridge"
        )
        print(
            f"[guided_route] Polyline rejoin for {self._cfg.route_id}: "
            f"{before_pts} → {len(points)} pts ({kind}, corridor preserved)"
        )

        measure = (
            self._measure_from_polyline(points)
            if self._get_route_measure_enabled()
            else None
        )

        return self._finalize_raw_path(
            points,
            start_t,
            end_t,
            measure,
            segment_speeds=seg_speeds,
            segment_classes=seg_classes,
        )

    @staticmethod
    def _build_measure(measure_dict: Optional[Dict[str, Optional[float]]]) -> Optional[RouteMeasure]:
        """Convert :func:`compose_with_measure`'s dict into a ``RouteMeasure``."""
        if not measure_dict:
            return None
        return RouteMeasure(
            distance_meters_base=float(measure_dict.get("distance_meters_base") or 0.0),
            estimated_time_seconds_base=float(measure_dict.get("estimated_time_seconds_base") or 0.0),
            distance_meters_actual=measure_dict.get("distance_meters_actual"),
            estimated_time_seconds_actual=measure_dict.get("estimated_time_seconds_actual"),
            distance_meters_crowd_delta=measure_dict.get("distance_meters_crowd_delta"),
            estimated_time_seconds_crowd_delta=measure_dict.get("estimated_time_seconds_crowd_delta"),
            distance_meters_sound_delta=measure_dict.get("distance_meters_sound_delta"),
            estimated_time_seconds_sound_delta=measure_dict.get("estimated_time_seconds_sound_delta"),
        )
