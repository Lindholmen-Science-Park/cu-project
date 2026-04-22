"""
NavMesh route service — multi-route manager, cost areas, event dispatch.

Manages multiple RouteInstance objects keyed by route_id.  Route calculation
and lifecycle logic lives in route_engine.py; baking utilities live in
navmesh_bake_utils.py.
"""
from __future__ import annotations

from typing import Optional, Tuple, Dict, Sequence, Union, Any, List

from .route_engine import (
    RouteConfig,
    RouteInstance,
    Vec3Ref,
    _safe_prim_name,
)
from .route_measure_service import (
    RouteMeasure,
    compute_routes_to_exits as compute_routes_to_exits_impl,
    DEFAULT_WALK_SPEED_M_PER_S,
)
from .navmesh_bake_utils import (
    wait_for_navmesh_ready,
    change_agent_settings_and_rebake as _change_agent_settings_and_rebake,
    rebake_navmesh as _rebake_navmesh,
)
from younite.messaging_core_extension.message_utils import dispatch_to_events2

# Routes that get a turn-by-turn guide for the web UI.
_NAV_GUIDE_ROUTE_IDS = frozenset({"seat_nav", "exit_nav", "poi_nav", "quiet_zone_nav"})
_NAV_GUIDE_DESTINATION_KIND = {
    "seat_nav": "seat",
    "exit_nav": "exit",
    "poi_nav": "poi",
    "quiet_zone_nav": "quiet_zone",
}

# Default camera area traffic costs: light=1.0, medium=5, heavy=10+
DEFAULT_CAMERA_AREA_COSTS = {"cctv1_navmesh_area": 1.0}


class NavMeshRouteService:
    """Manager for multiple NavMesh routes (routeId keyed)."""

    def __init__(self):
        self._routes: Dict[str, RouteInstance] = {}
        self._camera_area_costs: Dict[str, float] = dict(DEFAULT_CAMERA_AREA_COSTS)
        self._sound_area_costs: Dict[str, float] = {}
        self._route_measure_enabled: bool = True
        self._crowd_costs_active: bool = False
        self._sound_costs_active: bool = False
        self._player_costs_active: bool = False
        self._face_pending_routes: set = set()
        # Dual-mode NavMesh cache (walking + wheelchair). Set by the extension at startup.
        self._mode_cache = None

    # --------- Mode cache wiring ---------

    def set_mode_cache(self, mode_cache) -> None:
        """Attach the dual-mode NavMesh cache so all routes query the active mode's mesh."""
        self._mode_cache = mode_cache

    def _navmesh_override_for_route(self, route_id: str) -> Optional[object]:
        """Return the cached INavMesh handle the given route should query.

        All routes — including player point-and-click — respect the active
        mode so a wheelchair user's path-and-click also uses the wheelchair
        mesh (unreachable stairs etc.).
        """
        if self._mode_cache is None:
            return None
        return self._mode_cache.get_active_navmesh()

    def _navmesh_mode_name(self) -> Optional[str]:
        """Return the currently-active mode name ('walking'/'wheelchair') for logging."""
        if self._mode_cache is None:
            return None
        try:
            return self._mode_cache.get_active_mode()
        except Exception:
            return None

    # --------- Cost management ---------

    def set_route_measure_enabled(self, enabled: bool) -> None:
        """Toggle route measure calculation (for 'move to x' only; point-and-click never measured)."""
        self._route_measure_enabled = bool(enabled)

    def get_route_measure_enabled(self) -> bool:
        return self._route_measure_enabled

    def set_cost_category_active(self, category: str, active: bool) -> None:
        """Toggle whether a cost category (crowd/sound) is included in pathfinding."""
        changed = False
        if category == "crowd":
            changed = self._crowd_costs_active != active
            self._crowd_costs_active = active
        elif category == "sound":
            changed = self._sound_costs_active != active
            self._sound_costs_active = active
        elif category == "player":
            changed = self._player_costs_active != active
            self._player_costs_active = active
        else:
            print(f"[NAVMESH_ROUTE] Unknown cost category: {category}")
            return
        if changed:
            print(f"[NAVMESH_ROUTE] Cost category '{category}' active: {active}")
            for r in list(self._routes.values()):
                try:
                    r.recalc_now()
                except Exception:
                    pass

    def update_camera_area_costs(self, area_name: str, cost: float) -> None:
        """Update the cost for a camera area. Higher cost = avoid area."""
        self._camera_area_costs[area_name] = float(cost)
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

    def update_camera_area_costs_batch(self, costs: Dict[str, float]) -> None:
        """Update multiple camera area costs at once."""
        self._camera_area_costs.update({k: float(v) for k, v in costs.items()})
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

    def update_sound_area_costs(self, area_name: str, cost: float) -> None:
        """Update the cost for a sound area. Higher cost = avoid area."""
        self._sound_area_costs[area_name] = float(cost)
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

    def update_sound_area_costs_batch(self, costs: Dict[str, float]) -> None:
        """Update multiple sound area costs at once."""
        self._sound_area_costs.update({k: float(v) for k, v in costs.items()})
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

    # --------- NavMesh baking (delegated) ---------

    async def ensure_navmesh_ready(self) -> bool:
        return await wait_for_navmesh_ready(log_prefix="NAVMESH_ROUTE")

    async def change_agent_settings_and_rebake(self, agent_settings: dict) -> bool:
        return await _change_agent_settings_and_rebake(agent_settings)

    async def rebake_navmesh(self) -> bool:
        return await _rebake_navmesh()

    def recalc_all_routes(self) -> None:
        """Recalculate all active routes (called by the orchestrator after a bake)."""
        for r in list(self._routes.values()):
            try:
                r.recalc_now()
            except Exception:
                pass

    # --------- Backward compatible single-route API (uses routeId="default") ---------

    def start_route_calculation(self, startpoint_path: str, endpoint_path: str,
                               path_prim: Optional[str] = None,
                               curve_width: Optional[float] = None,
                               enable_periodic_recalc: bool = True) -> bool:
        return self.set_route_for_id(
            "default",
            startpoint_path,
            endpoint_path,
            path_prim=path_prim,
            curve_width=curve_width,
            enable_periodic_recalc=enable_periodic_recalc,
            start_use_ground=True,
            draw_path=False,
            recalc_now_if_active=True,
        )

    @staticmethod
    def _is_prim_path(ref: Any) -> bool:
        return isinstance(ref, str)

    @staticmethod
    def _normalize_vec3_ref(ref: Any) -> Vec3Ref:
        if isinstance(ref, str):
            return ref
        if isinstance(ref, (list, tuple)) and len(ref) >= 3:
            return (float(ref[0]), float(ref[1]), float(ref[2]))
        raise TypeError(f"Unsupported start/end reference type: {type(ref)}")

    def set_route(
        self,
        start_ref: Any,
        end_ref: Any,
        *,
        path_prim: Optional[str] = None,
        curve_width: Optional[float] = None,
        enable_periodic_recalc: bool = True,
        start_use_ground: Optional[bool] = None,
        draw_path: Optional[bool] = None,
        recalc_now_if_active: bool = True,
    ) -> bool:
        """Backward compatible: set default route."""
        return self.set_route_for_id(
            "default",
            start_ref,
            end_ref,
            path_prim=path_prim,
            curve_width=curve_width,
            enable_periodic_recalc=enable_periodic_recalc,
            start_use_ground=start_use_ground,
            draw_path=draw_path,
            recalc_now_if_active=recalc_now_if_active,
        )

    # --------- Multi-route API ---------

    def set_auto_move(self, route_id: str, active: bool) -> None:
        """Toggle the auto-move flag on a route instance."""
        route = self._routes.get(route_id)
        if route is not None:
            route._auto_move_active = active

    def set_route_for_id(
        self,
        route_id: str,
        start_ref: Any,
        end_ref: Any,
        *,
        path_prim: Optional[str] = None,
        curve_width: Optional[float] = None,
        enable_periodic_recalc: bool = True,
        start_use_ground: Optional[bool] = None,
        draw_path: Optional[bool] = None,
        recalc_now_if_active: bool = True,
        recalc_interval: Optional[float] = None,
        position_recalc_threshold: Optional[float] = None,
        face_direction: bool = False,
        via_points: Optional[List[Tuple[float, float, float]]] = None,
        auto_move: bool = False,
    ) -> bool:
        """Create/update a route identified by route_id.

        start_ref/end_ref can be USD prim paths (str) or world positions (x,y,z).
        """
        try:
            rid = str(route_id or "default")
            new_start = self._normalize_vec3_ref(start_ref)
            new_end = self._normalize_vec3_ref(end_ref)

            if face_direction:
                self._face_pending_routes.add(rid)

            if not path_prim:
                if rid == "default":
                    path_prim = "/World/ShortestPathCurve"
                else:
                    path_prim = f"/World/NavmeshRoutes/{_safe_prim_name(rid)}"

            existing_route = self._routes.get(rid)
            if via_points is not None:
                resolved_via = list(via_points)
            elif existing_route is not None:
                resolved_via = list(existing_route._cfg.via_points)
            else:
                resolved_via = []

            cfg = RouteConfig(
                route_id=rid,
                start_ref=new_start,
                end_ref=new_end,
                start_use_ground=bool(start_use_ground) if start_use_ground is not None else True,
                draw_path=bool(draw_path) if draw_path is not None else True,
                path_prim=str(path_prim),
                curve_width=float(curve_width) if curve_width is not None else 10.0,
                enable_periodic_recalc=bool(enable_periodic_recalc),
                recalc_interval=float(recalc_interval) if recalc_interval is not None else 5.0,
                position_recalc_threshold=float(position_recalc_threshold) if position_recalc_threshold is not None else 10.0,
                via_points=resolved_via,
                get_navmesh_override=lambda _rid=rid: self._navmesh_override_for_route(_rid),
                get_navmesh_mode=lambda: self._navmesh_mode_name(),
            )

            route = existing_route
            is_player_route = rid in ("player", "default")
            if route is None:
                route = RouteInstance(
                    config=cfg,
                    get_camera_area_costs=lambda _p=is_player_route: dict(self._camera_area_costs) if (self._player_costs_active if _p else self._crowd_costs_active) else {},
                    get_sound_area_costs=lambda _p=is_player_route: dict(self._sound_area_costs) if (self._player_costs_active if _p else self._sound_costs_active) else {},
                    get_route_measure_enabled=lambda: self._route_measure_enabled,
                    dispatch_waypoints=self._dispatch_waypoints,
                )
                route._auto_move_active = auto_move
                self._routes[rid] = route
                route.start()
                dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": True})
                return True

            route._auto_move_active = auto_move
            route.update_config(cfg=cfg)
            if recalc_now_if_active:
                route.recalc_now()
            dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": True})
            return True
        except Exception as e:
            print(f"[NAVMESH_ROUTE] set_route_for_id error: {e}")
            return False

    def set_route_with_preset(
        self,
        route_id: str,
        polyline: List[Tuple[float, float, float]],
        *,
        segment_speeds: Optional[List[float]] = None,
        distance_meters: Optional[float] = None,
        estimated_time_seconds: Optional[float] = None,
        path_prim: Optional[str] = None,
        curve_width: Optional[float] = None,
        draw_path: bool = True,
        face_direction: bool = True,
        auto_move: bool = False,
    ) -> bool:
        """Create/update a route using a *pre-computed* polyline.

        This is the integration point for hybrid-navigation callers (the
        bird-eye directions composer, mainly) that produce a route from
        outside the NavMesh-only pathfinder but still want the full route
        engine experience: waypoint dispatch to the auto-mover, measure
        events for the web badge, lightweight arrival detection, draw
        path curve, face-direction on first dispatch.

        The engine bypasses NavMesh queries entirely — periodic recalc
        is disabled since there's no underlying source to re-resolve
        against. Play / Pause is handled the same way as NavMesh-only
        routes (``navigationStateSet`` → auto-mover flips ``_auto_move``
        and reactivates from its cached waypoints; see
        ``auto_mover.on_navigation_state``).

        Args:
            route_id: Route key (e.g. ``"poi_nav"``). Reused across
                Play / Pause cycles.
            polyline: World-space path points (cm), length ≥ 2.
            segment_speeds: Optional per-segment speed multipliers.
                Length must equal ``len(polyline) - 1``; shorter / longer
                lists are dropped silently (auto-mover then uses 1.0
                everywhere).
            distance_meters / estimated_time_seconds: Pre-computed
                measure; surfaces in ``navmeshRouteMeasure`` for the
                web UI. Omit to suppress the badge.
            face_direction: On first dispatch, ask the orchestrator to
                rotate the player toward the first segment. Same flag
                ``set_route_for_id`` uses.
            auto_move: Initial auto-move state. Normally the directions
                flow creates the route with ``False`` (draw only; user
                clicks Play to start walking).
        """
        try:
            rid = str(route_id or "default")
            if not polyline or len(polyline) < 2:
                print(f"[NAVMESH_ROUTE] set_route_with_preset: polyline too short ({len(polyline or [])})")
                return False

            norm_poly = [(float(p[0]), float(p[1]), float(p[2])) for p in polyline]
            norm_speeds: Optional[List[float]] = None
            if segment_speeds is not None:
                expected = len(norm_poly) - 1
                if len(segment_speeds) == expected:
                    norm_speeds = [max(0.01, float(s)) for s in segment_speeds]

            if face_direction:
                self._face_pending_routes.add(rid)

            if not path_prim:
                path_prim = f"/World/NavmeshRoutes/{_safe_prim_name(rid)}"

            # Start ref stays on the live player prim so arrival tracking
            # works off the player's current position, not the polyline
            # start (which is set at route creation time and never
            # updated). End ref mirrors the polyline terminus as a tuple.
            start_ref: Vec3Ref = "/World/PlayerCharacter"
            end_ref: Vec3Ref = norm_poly[-1]

            cfg = RouteConfig(
                route_id=rid,
                start_ref=start_ref,
                end_ref=end_ref,
                start_use_ground=True,
                draw_path=bool(draw_path),
                path_prim=str(path_prim),
                curve_width=float(curve_width) if curve_width is not None else 10.0,
                # No NavMesh source → nothing to periodically recompute
                # against. Play / Pause reactivates the auto-mover from
                # cached waypoints without bouncing through the engine.
                enable_periodic_recalc=False,
                # Keep the default lightweight-measure interval + position
                # threshold; the engine still runs the measure loop to
                # emit remaining-distance updates and detect arrival.
                recalc_interval=5.0,
                position_recalc_threshold=10.0,
                via_points=[],
                get_navmesh_override=lambda _rid=rid: self._navmesh_override_for_route(_rid),
                get_navmesh_mode=lambda: self._navmesh_mode_name(),
                preset_polyline=norm_poly,
                preset_segment_speeds=norm_speeds,
                preset_distance_meters=distance_meters,
                preset_estimated_time_seconds=estimated_time_seconds,
            )

            existing_route = self._routes.get(rid)
            route = existing_route
            is_player_route = rid in ("player", "default")
            if route is None:
                route = RouteInstance(
                    config=cfg,
                    get_camera_area_costs=lambda _p=is_player_route: dict(self._camera_area_costs) if (self._player_costs_active if _p else self._crowd_costs_active) else {},
                    get_sound_area_costs=lambda _p=is_player_route: dict(self._sound_area_costs) if (self._player_costs_active if _p else self._sound_costs_active) else {},
                    get_route_measure_enabled=lambda: self._route_measure_enabled,
                    dispatch_waypoints=self._dispatch_waypoints,
                )
                route._auto_move_active = bool(auto_move)
                self._routes[rid] = route
                route.start()
                dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": True})
                return True

            route._auto_move_active = bool(auto_move)
            route.update_config(cfg=cfg)
            # Force immediate dispatch so the web UI sees the preset
            # right away (no periodic loop for preset routes).
            route.recalc_now()
            dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": True})
            return True
        except Exception as e:
            print(f"[NAVMESH_ROUTE] set_route_with_preset error: {e}")
            return False

    # --------- Event dispatch ---------

    def _dispatch_waypoints(
        self,
        route_id: str,
        success: bool,
        points: List[Tuple[float, float, float]],
        error: Optional[str],
        measure: Optional[RouteMeasure] = None,
    ) -> None:
        """Publish waypoints to Events2 so other extensions can consume them; also emit measure for web UI."""
        rid = str(route_id)
        pts = points or []
        route_inst = self._routes.get(rid)
        if route_inst is not None:
            if rid == "seat_nav" and success and len(pts) >= 2:
                route_inst._seat_proximity_toast_sent = False
            route_inst.clear_navigation_runtime()
            if success and len(pts) >= 2 and rid in _NAV_GUIDE_ROUTE_IDS:
                try:
                    from .navigation_guide import build_navigation_guide

                    dest = _NAV_GUIDE_DESTINATION_KIND.get(rid, "unknown")
                    guide = build_navigation_guide(pts, dest)
                    if guide:
                        route_inst.set_navigation_runtime(guide)
                except Exception:
                    pass

        payload: Dict[str, Any] = {
            "routeId": route_id,
            "success": bool(success),
            "points": [[p[0], p[1], p[2]] for p in pts],
        }
        # Per-segment speed multipliers (preset routes only). Attached to
        # the same event so auto_mover.on_route_waypoints picks them up
        # atomically with the waypoints — avoids a window where it walks
        # with stale speeds.
        if (
            success
            and route_inst is not None
            and route_inst._last_segment_speeds
            and len(route_inst._last_segment_speeds) == max(0, len(pts) - 1)
        ):
            payload["segmentSpeeds"] = list(route_inst._last_segment_speeds)
        if error:
            payload["error"] = str(error)
        if success and route_id in self._face_pending_routes:
            self._face_pending_routes.discard(route_id)
            payload["faceDirection"] = True
        elif not success:
            self._face_pending_routes.discard(route_id)
        if measure is not None:
            payload["distanceMetersBase"] = measure.distance_meters_base
            payload["estimatedTimeSecondsBase"] = measure.estimated_time_seconds_base
            if measure.distance_meters_actual is not None:
                payload["distanceMetersActual"] = measure.distance_meters_actual
            if measure.estimated_time_seconds_actual is not None:
                payload["estimatedTimeSecondsActual"] = measure.estimated_time_seconds_actual
        try:
            dispatch_to_events2("navmeshRouteWaypoints", payload)
        except Exception:
            pass

        if route_inst is not None and route_inst._nav_guide_public and success:
            try:
                guide_payload: Dict[str, Any] = {
                    "routeId": route_id,
                    "success": True,
                    **route_inst._nav_guide_public,
                }
                dispatch_to_events2("navmeshRouteGuide", guide_payload)
            except Exception:
                pass

        if measure is not None:
            try:
                measure_payload: Dict[str, Any] = {
                    "routeId": route_id,
                    "success": bool(success),
                    "distanceMetersBase": measure.distance_meters_base,
                    "estimatedTimeSecondsBase": measure.estimated_time_seconds_base,
                }
                if error:
                    measure_payload["error"] = str(error)
                if measure.distance_meters_actual is not None:
                    measure_payload["distanceMetersActual"] = measure.distance_meters_actual
                if measure.estimated_time_seconds_actual is not None:
                    measure_payload["estimatedTimeSecondsActual"] = measure.estimated_time_seconds_actual
                if measure.distance_meters_crowd_delta is not None:
                    measure_payload["distanceMetersCrowdDelta"] = measure.distance_meters_crowd_delta
                if measure.estimated_time_seconds_crowd_delta is not None:
                    measure_payload["estimatedTimeSecondsCrowdDelta"] = measure.estimated_time_seconds_crowd_delta
                if measure.distance_meters_sound_delta is not None:
                    measure_payload["distanceMetersSoundDelta"] = measure.distance_meters_sound_delta
                if measure.estimated_time_seconds_sound_delta is not None:
                    measure_payload["estimatedTimeSecondsSoundDelta"] = measure.estimated_time_seconds_sound_delta
                if route_inst is not None:
                    measure_payload.update(route_inst.navigation_measure_extras())
                dispatch_to_events2("navmeshRouteMeasure", measure_payload)
            except Exception:
                pass

    # --------- Route stop / query ---------

    def stop_route_calculation(self) -> None:
        """Backward compatible: stop default route."""
        self.stop_route("default")

    def stop_route(self, route_id: str) -> None:
        rid = str(route_id or "default")
        route = self._routes.pop(rid, None)
        if not route:
            return
        try:
            route.stop()
        finally:
            dispatch_to_events2("navmeshRouteStatus", {"routeId": rid, "active": False})

    def stop_all_routes(self) -> None:
        for rid in list(self._routes.keys()):
            try:
                self.stop_route(rid)
            except Exception:
                pass

    def get_last_path_points(self, route_id: str = "default") -> List[Tuple[float, float, float]]:
        """Return last computed path points for a routeId."""
        route = self._routes.get(str(route_id or "default"))
        if not route:
            return []
        return route.get_last_path_points()

    def compute_routes_to_exits(
        self,
        exit_refs: List[Union[str, Tuple[float, float, float]]],
        player_ref: Any = "/World/PlayerCharacter",
        use_waypoints: bool = False,
    ) -> List[Dict[str, Any]]:
        """Delegate to route measure service; one-shot player->exits for exit widget."""
        override = self._navmesh_override_for_route("exit_nav")
        return compute_routes_to_exits_impl(
            player_ref,
            exit_refs,
            camera_area_costs=dict(self._camera_area_costs) if self._crowd_costs_active else {},
            sound_area_costs=dict(self._sound_area_costs) if self._sound_costs_active else {},
            speed_m_per_s=DEFAULT_WALK_SPEED_M_PER_S,
            use_waypoints=use_waypoints,
            navmesh_override=override,
        )
