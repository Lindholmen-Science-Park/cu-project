import asyncio

import omni.ext


class NavMeshRouteExtension(omni.ext.IExt):
    """Navmesh route feature extension."""

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._initial_bake_task = None

        from .services.kit_services.navmesh_route_service import NavMeshRouteService
        from .services.kit_services.navmesh_bake_orchestrator import (
            NavMeshBakeOrchestrator,
            CameraAreaProvider,
            IncidentAreaProvider,
            SoundAreaProvider,
            CameraDepthObstacleProvider,
        )
        from .services.kit_services.navmesh_mode_cache import NavMeshModeCache
        from .navmesh_route_bridge import set_navmesh_route_dev_hooks, clear_navmesh_route_dev_hooks
        from .services.kit_services.bird_eye_route_projector import BirdEyeRouteProjector
        from .services.kit_services.bird_eye_pin_service import BirdEyePinService
        from .services.kit_services.osm_route_overlay_service import OsmRouteOverlayService
        from .services.kit_services.route_composer import RouteComposer
        from .services.kit_services.shortcut_router import (
            ShortcutRouter,
            set_shortcut_router,
        )
        from .services.kit_services.shortcut_traversal_service import (
            ShortcutTraversalService,
        )

        self._svc = NavMeshRouteService()
        self._bird_eye_route = BirdEyeRouteProjector()
        self._bird_eye_route.start()

        # -- Dual-mode NavMesh cache --
        # Caches baked INavMesh handles for walking + wheelchair so mode
        # switches are instant pointer swaps, not 10-20 s rebakes.
        self._mode_cache = NavMeshModeCache()
        self._svc.set_mode_cache(self._mode_cache)

        # Unified route composer. Shared by the bird-eye preview and
        # the map-marker directions flow (via the cross-extension
        # accessor below) so both drive identical A → B logic covering
        # same-island NavMesh, OSM bridges, and cross-island routes.
        self._route_composer = RouteComposer(mode_cache=self._mode_cache)
        try:
            from .services.kit_services.route_composer import (
                set_route_composer,
                set_route_service,
            )

            set_route_composer(self._route_composer)
            set_route_service(self._svc)
        except Exception:
            pass

        # -- Shortcut routing (elevators + future shortcut types) --
        # Lazy-loaded; no USD scan or config read happens until the
        # first compose() call with ``enable_shortcuts=True``.
        self._shortcut_router = ShortcutRouter()
        set_shortcut_router(self._shortcut_router)
        self._shortcut_traversal = ShortcutTraversalService(
            get_router=lambda: self._shortcut_router,
            get_route_service=lambda: self._svc,
        )
        self._shortcut_traversal.start()

        # Bird-eye pin service — listens for `younite.pick.result` with
        # intent `birdEyePin`, snaps to nearest waypoint/spawn magnet
        # when inside the navmesh, or bridges via OSM when outside.
        self._bird_eye_pin = BirdEyePinService(
            mode_cache=self._mode_cache,
            route_projector=self._bird_eye_route,
        )
        self._bird_eye_pin.start()

        self._osm_route_overlay = OsmRouteOverlayService(
            mode_cache=self._mode_cache,
            navmesh_route_service=self._svc,
        )
        self._osm_route_overlay.start()

        overlay_svc = self._osm_route_overlay

        def _player_compose_may_use_osm_bridge() -> bool:
            try:
                import carb

                if (
                    str(carb.settings.get_settings().get("/younite/camera/viewType") or "")
                    == "birdEye"
                ):
                    return True
            except Exception:
                pass
            try:
                return bool(overlay_svc.is_overlay_visible())
            except Exception:
                return False

        self._svc.set_player_osm_bridge_policy(_player_compose_may_use_osm_bridge)

        # -- Bake orchestrator + providers --
        self._camera_provider = CameraAreaProvider()
        self._incident_provider = IncidentAreaProvider()
        self._sound_provider = SoundAreaProvider()
        self._camera_depth_provider = CameraDepthObstacleProvider()

        # Both orchestrator entry points fan out to bake_both_modes so every
        # area-provider rebake (incidents, camera areas, sound areas, camera
        # depth obstacles) refreshes BOTH walking and wheelchair meshes in
        # serial. The passed agent_settings are intentionally ignored — the
        # cache uses its own per-mode settings via the orchestrator's
        # get_agent_settings_for_mode().
        async def _orchestrator_dual_bake(*_args, **_kwargs) -> bool:
            ok = await self._mode_cache.bake_both_modes()
            if ok:
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2

                    dispatch_to_events2("navmeshDualBakeComplete", {"success": True})
                except Exception as exc:
                    print(f"[navmesh_route] navmeshDualBakeComplete dispatch failed: {exc}")
            return ok

        self._orchestrator = NavMeshBakeOrchestrator(
            do_rebake=_orchestrator_dual_bake,
            do_settings_rebake=_orchestrator_dual_bake,
            recalc_routes=self._svc.recalc_all_routes,
        )
        self._mode_cache.attach_orchestrator(self._orchestrator)
        self._orchestrator.register_provider(self._camera_provider)
        self._orchestrator.register_provider(self._incident_provider)
        self._orchestrator.register_provider(self._sound_provider)
        self._orchestrator.register_provider(self._camera_depth_provider)

        def _schedule_rebake_if_idle() -> None:
            try:
                if self._initial_bake_task is None or self._initial_bake_task.done():
                    self._initial_bake_task = asyncio.ensure_future(
                        self._orchestrator.request_rebake()
                    )
            except Exception as exc:
                print(f"[navmesh_route] schedule rebake if idle failed: {exc}")

        set_navmesh_route_dev_hooks(self._mode_cache, _schedule_rebake_if_idle)

        try:
            from younite.usd_viewer_stage_core_extension.first_person_navmesh_bridge import (
                set_first_person_navmesh_prepare,
            )

            async def _ensure_dual_mode_ready() -> bool:
                """Wait for the dual-mode bake to finish; trigger one only if none is in flight.

                Called both during FP cold entry from bird's-eye AND from
                ``stage_core._finalize_scene_load`` (which blocks ``scene.loaded``
                until both meshes are cached). The initial bake is normally
                kicked off by ``_on_player_ready`` — this helper joins that
                in-flight task instead of starting a second one.
                """
                if self._mode_cache.is_ready():
                    return True
                task = self._initial_bake_task
                if task is not None and not task.done():
                    try:
                        await task
                    except Exception:
                        pass
                    return self._mode_cache.is_ready()
                return await self._orchestrator.request_rebake()

            set_first_person_navmesh_prepare(_ensure_dual_mode_ready)
        except Exception as e:
            print(f"[navmesh_route] first-person navmesh bridge registration failed: {e}")

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import normalize_event_payload, register_outbound_events
            register_outbound_events([
                "seatNavigateResult",
                "seatTeleportResult",
                "seatLayoutChanged",
                "poiTeleportResult",
                "geoTeleportResult",
                "navmeshRouteError",
                "navmeshRouteReady",
                "birdEyeRouteOverlay",
                "shortcutTraversalBegin",
                "shortcutTraversalComplete",
                "shortcutTraversalError",
                "shortcutsStatus",
                "shortcutsPreferStatus",
            ])

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _alias(name):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass

            def _observe(name, handler):
                _alias(name)
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.navmesh_route_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            _STREAM_SETTLE_FRAMES = 4

            def _dispatch_view_transition_ready(success: bool) -> None:
                try:
                    ed.dispatch_event("viewTransitionReady", {
                        "result": "success" if success else "error",
                    })
                except Exception:
                    pass

            async def _dispatch_view_transition_ready_after_settle(success: bool) -> None:
                try:
                    import omni.kit.app as kit_app
                    for _ in range(_STREAM_SETTLE_FRAMES):
                        await kit_app.get_app().next_update_async()
                except Exception:
                    pass
                _dispatch_view_transition_ready(success)

            # ── Player ready: pre-bake only when not in bird's-eye (navmesh unused there) ──

            def _camera_view_type_is_bird_eye() -> bool:
                try:
                    s = carb.settings.get_settings()
                    vt = str(s.get("/younite/camera/viewType") or "firstPerson")
                    return vt == "birdEye"
                except Exception:
                    return False

            def _on_player_ready(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    if not bool(payload.get("success", True)):
                        return
                    if _camera_view_type_is_bird_eye():
                        print(
                            "[navmesh_route] Player ready -> skip navmesh pre-bake (bird's-eye); "
                            "first FP spawn will bake via stage_core"
                        )
                        return
                    if self._mode_cache.is_ready():
                        # Already baked in this session (e.g. FP re-entry from bird's-eye).
                        print("[navmesh_route] Player ready -> dual-mode cache already ready, skipping")
                        return
                    print("[navmesh_route] Player ready -> baking dual-mode navmeshes (wheelchair + walking)...")
                    # Track the task so stage_core's _finalize_scene_load can
                    # await the SAME bake (via the first-person navmesh bridge)
                    # and hold the loading screen / onboarding until both meshes
                    # are cached — rather than redundantly kicking off a second
                    # bake.
                    if self._initial_bake_task is None or self._initial_bake_task.done():
                        self._initial_bake_task = asyncio.ensure_future(
                            self._orchestrator.request_rebake()
                        )
                except Exception as e:
                    print(f"[navmesh_route] Pre-bake trigger failed: {e}")

            _observe("younite.player.ready", _on_player_ready)

            # ── Route calculation ──

            def _parse_vec3(payload: dict, keys: list[str]):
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

            def _compute_poi_waypoints(start_ref, end_ref):
                """Compute corridor waypoints for a POI route. Returns list or None."""
                try:
                    import omni.usd
                    from .services.kit_services import waypoint_router
                    from .scripts.navmesh_shortest_path import resolve_position
                    ctx = omni.usd.get_context()
                    stage = ctx.get_stage() if ctx else None
                    if not stage:
                        return []
                    ref = start_ref if isinstance(start_ref, str) else "/World/PlayerCharacter"
                    player_gf = resolve_position(stage, ref, use_ground=True)
                    player_t = (float(player_gf[0]), float(player_gf[1]), float(player_gf[2]))
                    if isinstance(end_ref, str):
                        end_gf = resolve_position(stage, end_ref, use_ground=False)
                        target_t = (float(end_gf[0]), float(end_gf[1]), float(end_gf[2]))
                    else:
                        target_t = (float(end_ref[0]), float(end_ref[1]), float(end_ref[2]))
                    return waypoint_router.plan_route_to_position(player_t, target_t)
                except Exception as e:
                    print(f"[navmesh_route] POI waypoint routing failed, using direct path: {e}")
                    return []

            def _on_calc(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                route_id = str(payload.get("routeId") or payload.get("route_id") or "default")
                start_pos = _parse_vec3(payload, ["startPos", "startPosition", "startWorldPos", "startPoint"])
                end_pos = _parse_vec3(payload, ["endPos", "endPosition", "endWorldPos", "endPoint", "targetPos", "targetPosition"])

                start = start_pos if start_pos is not None else str(
                    payload.get("startpointPath") or payload.get("start") or "/World/PlayerCharacter"
                )
                end = end_pos if end_pos is not None else str(
                    payload.get("endpointPath") or payload.get("end") or "/World/EndPoint_Cube"
                )

                path_prim = payload.get("pathPrim") or payload.get("path_prim")
                curve_width = payload.get("curveWidth") or payload.get("curve_width")
                draw_path = payload.get("drawPath")
                if draw_path is None:
                    draw_path = payload.get("showPath")
                if draw_path is None:
                    draw_path = False

                enable_periodic_recalc = payload.get("enablePeriodicRecalc")
                if enable_periodic_recalc is None:
                    enable_periodic_recalc = True
                start_use_ground = payload.get("startUseGround")
                if start_use_ground is None:
                    start_use_ground = True
                camera_area_costs = payload.get("cameraAreaCosts")
                if isinstance(camera_area_costs, dict):
                    self._svc.update_camera_area_costs_batch(camera_area_costs)
                is_user_route = route_id not in ("player", "default")
                auto_move = bool(payload.get("autoMove", False))

                via_points = None
                # Allow the caller to pre-compute via-points (e.g. bird-eye
                # seat directions, which needs section-aware + optionally
                # reversed waypoints that `_compute_poi_waypoints` can't
                # produce). Explicit list takes priority over auto lookup.
                explicit_via = payload.get("viaPoints") or payload.get("via_points")
                if isinstance(explicit_via, (list, tuple)):
                    parsed_via: list[tuple[float, float, float]] = []
                    for entry in explicit_via:
                        if isinstance(entry, (list, tuple)) and len(entry) >= 3:
                            try:
                                parsed_via.append((float(entry[0]), float(entry[1]), float(entry[2])))
                            except Exception:
                                continue
                    if parsed_via:
                        via_points = parsed_via
                if via_points is None and route_id in _waypoint_route_ids:
                    via_points = _compute_poi_waypoints(start, end)

                use_composer = bool(payload.get("useComposer", False))

                raw_sec = payload.get("corridorSection") or payload.get(
                    "corridor_section",
                )
                corridor_section_payload = (
                    str(raw_sec).strip() or None
                    if isinstance(raw_sec, str)
                    else None
                )

                self._svc.set_route_for_id(
                    route_id,
                    start,
                    end,
                    path_prim=str(path_prim) if path_prim else None,
                    curve_width=float(curve_width) if curve_width is not None else None,
                    enable_periodic_recalc=bool(enable_periodic_recalc),
                    start_use_ground=bool(start_use_ground),
                    draw_path=bool(draw_path),
                    recalc_now_if_active=True,
                    face_direction=is_user_route,
                    auto_move=auto_move,
                    via_points=via_points if via_points else None,
                    use_composer=use_composer,
                    corridor_section=corridor_section_payload,
                )

            def _on_camera_area_cost(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                area_name = payload.get("areaName") or payload.get("area_name")
                cost = payload.get("cost")
                if area_name is not None and cost is not None:
                    self._svc.update_camera_area_costs(str(area_name), float(cost))

            def _on_stop(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                if bool(payload.get("all")):
                    from .seat_nav_target_bridge import set_seat_nav_target_seat_id

                    set_seat_nav_target_seat_id(None)
                    self._svc.stop_all_routes()
                    return
                route_id = payload.get("routeId") or payload.get("route_id")
                if route_id:
                    rid = str(route_id)
                    if rid == "seat_nav":
                        from .seat_nav_target_bridge import set_seat_nav_target_seat_id

                        set_seat_nav_target_seat_id(None)
                    self._svc.stop_route(rid)
                else:
                    self._svc.stop_route_calculation()

            def _on_auto_move_status(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                route_id = str(payload.get("routeId") or "")
                active = bool(payload.get("active", False))
                if route_id:
                    self._svc.set_auto_move(route_id, active)
                    if not active:
                        route = self._svc._routes.get(route_id)
                        if route is not None:
                            route.recalc_now()

            _observe("navmeshRouteCalculate", _on_calc)
            _observe("navmeshRouteStop", _on_stop)
            _observe("navmeshCameraAreaCostUpdate", _on_camera_area_cost)
            _observe("autoMoveStatus", _on_auto_move_status)

            # ── Walking / Wheelchair mode ──
            # Both meshes live in the NavMeshModeCache after the initial dual
            # bake; switching is an instant handle swap, not a rebake.

            def _on_mode_set(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                mode = str(payload.get("mode") or "").strip().lower()
                from younite.messaging_core_extension.message_utils import dispatch_to_events2 as d2e

                if mode not in ("walking", "wheelchair"):
                    print(f"[navmesh_route] Ignoring unknown mode '{mode}'")
                    return

                if not self._mode_cache.is_ready():
                    print(
                        f"[navmesh_route] Mode switch to '{mode}' rejected: "
                        "dual-mode cache not ready (initial bake still pending or failed)"
                    )
                    d2e("navmeshModeStatus", {"mode": mode, "status": "error"})
                    return

                ok = self._mode_cache.set_active_mode(mode)
                if ok:
                    # Recalculate active routes against the new mode's mesh so
                    # the web UI sees an immediate update.
                    self._svc.recalc_all_routes()
                d2e("navmeshModeStatus", {
                    "mode": mode,
                    "status": "ready" if ok else "error",
                })

            _observe("navmeshModeSet", _on_mode_set)

            # ── Camera data calc toggle ──

            def _on_camera_data_calc_toggle(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    active = bool(payload.get("active", False))
                    self._camera_provider.set_active(active)

                    async def _do():
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2 as d2e
                        from .scripts.camera_navmesh_areas import get_camera_area_names

                        area_names = list(get_camera_area_names().values())
                        d2e("cameraDataCalcStatus", {
                            "active": active,
                            "status": "baking",
                            "areaNames": area_names,
                        })

                        if not active:
                            self._camera_provider.remove_areas()

                        ok = await self._orchestrator.request_rebake()

                        d2e("cameraDataCalcStatus", {
                            "active": active,
                            "status": "ready" if ok else "error",
                            "areaNames": area_names if active else [],
                        })

                    asyncio.ensure_future(_do())
                except Exception as e:
                    print(f"[navmesh_route] cameraDataCalcToggle failed: {e}")

            def _on_show_camera_areas(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    visible = bool(payload.get("visible", True))
                    self._camera_provider.set_show_areas(visible)
                    print(f"[navmesh_route] Camera area cubes visibility: {visible}")
                except Exception as e:
                    print(f"[navmesh_route] showNavmeshCameraAreasRequest failed: {e}")

            _observe("showNavmeshCameraAreasRequest", _on_show_camera_areas)
            _observe("cameraDataCalcToggle", _on_camera_data_calc_toggle)

            # ── Sound area controls (mirrors camera pattern) ──

            def _on_show_sound_areas(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    visible = bool(payload.get("visible", True))
                    self._sound_provider.set_show_areas(visible)
                    print(f"[navmesh_route] Sound area visibility: {visible}")
                except Exception as e:
                    print(f"[navmesh_route] showSoundAreasRequest failed: {e}")

            def _on_sound_data_calc_toggle(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    active = bool(payload.get("active", False))
                    self._sound_provider.set_active(active)

                    async def _do():
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2 as d2e
                        from younite.sound_area_extension.scripts.sound_navmesh_areas import get_sound_location_names

                        area_names = list(get_sound_location_names().values())
                        d2e("soundDataCalcStatus", {
                            "active": active,
                            "status": "baking",
                            "areaNames": area_names,
                        })

                        if not active:
                            self._sound_provider.remove_areas()

                        ok = await self._orchestrator.request_rebake()

                        d2e("soundDataCalcStatus", {
                            "active": active,
                            "status": "ready" if ok else "error",
                            "areaNames": area_names if active else [],
                        })

                    asyncio.ensure_future(_do())
                except Exception as e:
                    print(f"[navmesh_route] soundDataCalcToggle failed: {e}")

            def _on_sound_area_cost(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                area_name = payload.get("areaName") or payload.get("area_name")
                cost = payload.get("cost")
                if area_name is not None and cost is not None:
                    self._svc.update_sound_area_costs(str(area_name), float(cost))

            _observe("showSoundAreasRequest", _on_show_sound_areas)
            _observe("soundDataCalcToggle", _on_sound_data_calc_toggle)
            _observe("soundAreaCostUpdate", _on_sound_area_cost)

            # ── Cost category toggle (crowd/sound inclusion in pathfinding) ──

            def _on_cost_category_toggle(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    category = str(payload.get("category", "")).lower()
                    active = bool(payload.get("active", False))
                    self._svc.set_cost_category_active(category, active)
                except Exception as e:
                    print(f"[navmesh_route] navmeshCostCategoryToggle failed: {e}")

            _observe("navmeshCostCategoryToggle", _on_cost_category_toggle)

            # ── Camera depth obstacle area visibility ──

            def _on_show_camera_depth_areas(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    visible = bool(payload.get("visible", True))
                    self._camera_depth_provider.set_show_areas(visible)
                    print(f"[navmesh_route] Camera depth areas visibility: {visible}")
                except Exception as e:
                    print(f"[navmesh_route] showCameraDepthAreasRequest failed: {e}")

            _observe("showCameraDepthAreasRequest", _on_show_camera_depth_areas)

            # ── Generic rebake request (from incidents, etc.) ──

            def _on_rebake_request(evt):
                asyncio.ensure_future(self._orchestrator.request_rebake())

            _observe("navmeshRebakeRequest", _on_rebake_request)

            # ── Seat navigation ──

            def _resolve_seat_number(payload):
                """Build seat ID from structured {section, row, seat} or legacy seatNumber string."""
                section = str(payload.get("section") or "").strip().upper()
                row = str(payload.get("row") or "").strip().upper()
                seat = str(payload.get("seat") or "").strip()
                if section and row and seat:
                    return f"{section}-{row}-{seat}"
                return str(payload.get("seatNumber") or payload.get("seat_number") or "").strip()

            def _on_seat_navigate(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                seat_number = _resolve_seat_number(payload)
                if not seat_number:
                    return

                action = str(payload.get("action", "navigate")).lower()
                route_id = "seat_nav"

                if action == "stop":
                    from .seat_nav_target_bridge import set_seat_nav_target_seat_id

                    set_seat_nav_target_seat_id(None)
                    self._svc.stop_route(route_id)
                    self._svc.stop_route("player")
                    try:
                        from .services.kit_services import seat_highlight
                        seat_highlight.unhighlight_seat()
                    except Exception:
                        pass
                    dispatch_to_events2 = None
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    except Exception:
                        pass
                    if dispatch_to_events2:
                        dispatch_to_events2("seatNavigateResult", {"seatNumber": seat_number, "success": True, "action": "stop"})
                    return

                from .services.kit_services.seat_lookup import get_seat_position, is_seat_available
                pos = get_seat_position(seat_number)
                if not pos:
                    print(f"[navmesh_route] Seat '{seat_number}' not found in lookup")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("seatNavigateResult", {"seatNumber": seat_number, "success": False, "error": "not_found"})
                    except Exception:
                        pass
                    return

                if is_seat_available(seat_number) is False:
                    print(f"[navmesh_route] Seat '{seat_number}' exists but is not available for this event")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("seatNavigateResult", {"seatNumber": seat_number, "success": False, "error": "not_available"})
                        print(f"[navmesh_route] Dispatched not_available result for seat '{seat_number}'")
                    except Exception as e:
                        print(f"[navmesh_route] Failed to dispatch not_available: {e}")
                    return

                try:
                    from .services.kit_services import seat_highlight
                    seat_highlight.highlight_seat(seat_number)
                except Exception as e:
                    print(f"[navmesh_route] Seat highlight failed: {e}")

                use_waypoints = payload.get("useWaypoints", True)
                if isinstance(use_waypoints, str):
                    use_waypoints = use_waypoints.lower() not in ("false", "0", "no")
                section = str(payload.get("section") or "").strip()

                via_points = []
                if use_waypoints and section:
                    try:
                        import omni.usd
                        from .services.kit_services import waypoint_router
                        from .scripts.navmesh_shortest_path import resolve_position
                        ctx = omni.usd.get_context()
                        stage = ctx.get_stage() if ctx else None
                        if stage:
                            player_pos_gf = resolve_position(stage, "/World/PlayerCharacter", use_ground=True)
                            player_pos_t = (float(player_pos_gf[0]), float(player_pos_gf[1]), float(player_pos_gf[2]))
                            via_points = waypoint_router.plan_route(player_pos_t, pos, section)
                    except Exception as e:
                        print(f"[navmesh_route] Waypoint routing failed, using direct path: {e}")
                        via_points = []

                print(f"[navmesh_route] Navigating to seat {seat_number} at ({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f}), via {len(via_points)} waypoints (useWaypoints={use_waypoints})")
                from .seat_nav_target_bridge import set_seat_nav_target_seat_id

                set_seat_nav_target_seat_id(seat_number, pos)
                corridor_sec = (
                    section.strip() or None
                    if (use_waypoints and section)
                    else None
                )
                self._svc.set_route_for_id(
                    route_id,
                    "/World/PlayerCharacter",
                    pos,
                    draw_path=True,
                    enable_periodic_recalc=True,
                    start_use_ground=True,
                    recalc_now_if_active=True,
                    face_direction=True,
                    via_points=via_points if via_points else None,
                    corridor_section=corridor_sec,
                )
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2("seatNavigateResult", {"seatNumber": seat_number, "success": True, "position": list(pos)})
                except Exception:
                    pass

            _observe("seatNavigate", _on_seat_navigate)

            # ── Relay seat/exit/restroom route failures to the web UI ──

            def _on_route_waypoints(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                route_id = str(payload.get("routeId") or payload.get("route_id") or "")
                success = payload.get("success", True)
                pts = payload.get("points")
                pt_count = len(pts) if isinstance(pts, list) else 0
                print(
                    f"[ready_dbg] navmeshRouteWaypoints observed: "
                    f"routeId={route_id!r} success={success} pts={pt_count}"
                )
                # Success branch: relay a lightweight `navmeshRouteReady` ping
                # so the web side knows the route is *drawable* (waypoints
                # generated). The web uses this to gate the "play" auto-move
                # FAB and the bird-eye → first-person fade-in — without it
                # both would activate optimistically before the route is
                # confirmed and flicker on failure. Limited to user-facing
                # named routes to keep the channel quiet (transient `bird_eye`
                # / `default` / `player` routes are spammy and irrelevant).
                if success:
                    if route_id in ("seat_nav", "poi_nav", "quiet_zone_nav", "exit_nav"):
                        try:
                            from younite.messaging_core_extension.message_utils import dispatch_to_events2
                            print(f"[ready_dbg] dispatching navmeshRouteReady routeId={route_id!r}")
                            dispatch_to_events2("navmeshRouteReady", {"routeId": route_id})
                        except Exception as exc:
                            print(f"[ready_dbg] navmeshRouteReady dispatch failed: {exc}")
                    return
                error_msg = str(payload.get("error") or "Route calculation failed")
                if error_msg in ("stopped", "recalculating"):
                    return
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2("navmeshRouteError", {"routeId": route_id, "error": error_msg})
                except Exception:
                    pass

            _observe("navmeshRouteWaypoints", _on_route_waypoints)

            # ── Seat teleport (instant jump) ──

            def _on_seat_teleport(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                seat_number = _resolve_seat_number(payload)
                if not seat_number:
                    return

                from .seat_nav_target_bridge import set_seat_nav_target_seat_id

                set_seat_nav_target_seat_id(None)

                from .services.kit_services.seat_lookup import (
                    get_seat_position,
                    is_seat_available,
                    get_seat_positions_bbox_center_xz,
                    camera_local_yaw_to_face_world_xz,
                )
                pos = get_seat_position(seat_number)
                if not pos:
                    print(f"[navmesh_route] Seat teleport: '{seat_number}' not found")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("seatTeleportResult", {"seatNumber": seat_number, "success": False, "error": "not_found"})
                    except Exception:
                        pass
                    _dispatch_view_transition_ready(False)
                    return

                if is_seat_available(seat_number) is False:
                    print(f"[navmesh_route] Seat teleport: '{seat_number}' not available")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("seatTeleportResult", {"seatNumber": seat_number, "success": False, "error": "not_available"})
                    except Exception:
                        pass
                    _dispatch_view_transition_ready(False)
                    return

                teleported = False
                camera_yaw = None
                try:
                    import omni.usd

                    stage = omni.usd.get_context().get_stage()
                    if stage:
                        player_prim = stage.GetPrimAtPath("/World/PlayerCharacter")
                        if player_prim and player_prim.IsValid():
                            ctr = get_seat_positions_bbox_center_xz()
                            if ctr:
                                y_calc = camera_local_yaw_to_face_world_xz(
                                    player_prim,
                                    float(pos[0]),
                                    float(pos[2]),
                                    float(ctr[0]),
                                    float(ctr[1]),
                                )
                                if y_calc is not None:
                                    camera_yaw = y_calc
                except Exception:
                    camera_yaw = None

                try:
                    from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

                    tp = get_teleport_service()
                    if tp:
                        if camera_yaw is not None:
                            teleported = tp.teleport_to_coordinates(
                                float(pos[0]),
                                float(pos[1]),
                                float(pos[2]),
                                camera_local_yaw_deg=camera_yaw,
                            )
                        else:
                            teleported = tp.teleport_to_coordinates(float(pos[0]), float(pos[1]), float(pos[2]))
                    else:
                        print("[navmesh_route] Seat teleport: TeleportService not available")
                except Exception as e:
                    print(f"[navmesh_route] Seat teleport failed: {e}")

                if teleported:
                    self._svc.stop_route("seat_nav")
                    self._svc.stop_route("player")
                    try:
                        from .services.kit_services import seat_highlight
                        seat_highlight.unhighlight_seat()
                    except Exception:
                        pass
                    y_note = f", yaw={camera_yaw:.1f}" if camera_yaw is not None else ""
                    print(
                        f"[navmesh_route] Teleported to seat {seat_number} at "
                        f"({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f}){y_note}"
                    )

                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2("seatTeleportResult", {"seatNumber": seat_number, "success": teleported, "position": list(pos)})
                except Exception:
                    pass
                if teleported:
                    import asyncio
                    asyncio.ensure_future(_dispatch_view_transition_ready_after_settle(True))
                else:
                    _dispatch_view_transition_ready(False)

            _observe("seatTeleport", _on_seat_teleport)

            def _on_player_face_stadium_center(_evt):
                """Seat-arrival UI asks Kit to yaw toward seating bbox center (XZ)."""
                try:
                    from .services.kit_services import seat_lookup
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2

                    c = seat_lookup.get_seat_positions_bbox_center_xz()
                    if c is None:
                        return
                    dispatch_to_events2("playerFaceWorldXZ", {"x": float(c[0]), "z": float(c[1])})
                except Exception:
                    pass

            _observe("playerFaceStadiumCenter", _on_player_face_stadium_center)

            # ── Seat layout variant switching ──

            def _on_seat_layout_change(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                variant_name = str(payload.get("variant") or payload.get("layout") or "").strip()

                try:
                    from .services.kit_services import seat_lookup
                    available_variants = seat_lookup.get_available_variants()

                    if not variant_name:
                        current = seat_lookup.get_active_variant()
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("seatLayoutChanged", {
                            "variant": current or (list(available_variants.keys())[0] if available_variants else ""),
                            "success": True,
                            "variants": list(available_variants.keys()) if available_variants else [],
                        })
                        return

                    if available_variants and variant_name not in available_variants:
                        print(f"[navmesh_route] Unknown seating variant '{variant_name}'. "
                              f"Available: {list(available_variants.keys())}")
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("seatLayoutChanged", {
                            "variant": variant_name, "success": False, "error": "unknown_variant"
                        })
                        return

                    ctx = omni.usd.get_context()
                    stage = ctx.get_stage()
                    if not stage:
                        return

                    instancer_prim = stage.GetPrimAtPath(
                        "/World/Skandinavium/seats_instanced/SeatInstancer"
                    )
                    if not instancer_prim or not instancer_prim.IsValid():
                        print("[navmesh_route] SeatInstancer prim not found for variant switch")
                        return

                    vsets = instancer_prim.GetVariantSets()
                    if "seating" not in vsets.GetNames():
                        print("[navmesh_route] No 'seating' VariantSet on SeatInstancer")
                        return

                    vset = vsets.GetVariantSet("seating")
                    old_variant = vset.GetVariantSelection()

                    try:
                        from .services.kit_services import seat_highlight
                        seat_highlight.unhighlight_seat()
                    except Exception:
                        pass

                    vset.SetVariantSelection(variant_name)
                    print(f"[navmesh_route] Seating variant: '{old_variant}' -> '{variant_name}'")

                    seat_lookup.set_active_variant(variant_name)

                    try:
                        from .services.kit_services import seat_highlight
                        seat_highlight.invalidate_cache()
                    except Exception:
                        pass

                    # Variant flip rewrites baseline protoIndices on the
                    # SeatInstancer — re-flush any active session-layer
                    # overrides (highlight + fold-state) against the new
                    # baseline, then re-derive Down-state from the
                    # current crowd density.
                    try:
                        from .services.kit_services import (
                            seat_proto_override, seat_fold_state)
                        seat_proto_override.reapply()
                        seat_fold_state.refresh()
                    except Exception as _e:
                        print(f"[navmesh_route] Re-flush after seating "
                              f"variant flip failed: {_e}")

                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2("seatLayoutChanged", {
                        "variant": variant_name,
                        "success": True,
                        "variants": list(available_variants.keys()) if available_variants else [],
                    })
                except Exception as e:
                    print(f"[navmesh_route] Variant switch error: {e}")

            _observe("seatLayoutChange", _on_seat_layout_change)

            # ── Seated-crowd density variant change → (a) re-apply the
            #    per-seat character hide so a highlighted nav-target seat
            #    stays visible after the user (or CU "Display crowd"
            #    toggle) flips `crowd_density` while a seat route is
            #    active, and (b) recompute the seat fold-state so
            #    occupied seats render Down and empty seats Up. Both run
            #    on the same event because they read the same baseline
            #    (the crowd's `invisibleIds` for the new density). The
            #    fold-state pass is a silent no-op when the seated-crowd
            #    payload has not loaded yet (early startup) — the next
            #    density change retries.
            def _on_seated_crowd_layout_changed(evt):
                try:
                    from .services.kit_services import seated_crowd_highlight
                    seated_crowd_highlight.on_variant_changed()
                except Exception as e:
                    print(f"[navmesh_route] seated crowd variant reapply failed: {e}")
                try:
                    from .services.kit_services import seat_fold_state
                    seat_fold_state.refresh()
                except Exception as e:
                    print(f"[navmesh_route] seat fold-state refresh failed: {e}")

            _observe("seatedCrowdLayoutChanged", _on_seated_crowd_layout_changed)

            # ── Route measure + POI routes (exits, restrooms, etc.) ──

            def _on_route_measure_set(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    enabled = payload.get("enabled", True)
                    self._svc.set_route_measure_enabled(bool(enabled))
                except Exception as e:
                    print(f"[navmesh_route] routeMeasureSet failed: {e}")

            # ── Data-driven POI pipeline ──

            import json as _json
            import os

            _MARKER_FILE = "restroom_data.json"

            def _find_data_dir():
                """Locate source/data/ using the same anchor strategy as interactions_extension."""
                from pathlib import Path
                probe = Path(__file__).resolve().parent
                for _ in range(12):
                    if probe.name.lower() == "source" and (probe / "data" / _MARKER_FILE).exists():
                        return str(probe / "data")
                    if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data" / _MARKER_FILE).exists():
                        return str(probe / "source" / "data")
                    # also check data/ and source/data/ as siblings at each level
                    for sub in ("data", os.path.join("source", "data")):
                        c = probe / sub
                        if c.is_dir() and (c / _MARKER_FILE).exists():
                            return str(c)
                    if probe.parent == probe:
                        break
                    probe = probe.parent
                # fallback: CWD-relative (scene_switch_extension uses ./source/data/)
                cwd_candidate = os.path.normpath(os.path.join(os.getcwd(), "source", "data"))
                if os.path.isfile(os.path.join(cwd_candidate, _MARKER_FILE)):
                    return cwd_candidate
                return None

            _DATA_DIR = _find_data_dir()
            if _DATA_DIR:
                print(f"[navmesh_route] POI data directory: {_DATA_DIR}")
            else:
                print(f"[navmesh_route] WARNING: Could not find POI data directory "
                      f"(__file__={__file__}, cwd={os.getcwd()})")

            try:
                from .scripts.navmesh_shortest_path import set_route_flag_data_root
                set_route_flag_data_root(_DATA_DIR)
            except Exception as _e:
                print(f"[navmesh_route] route flag data root wiring failed: {_e}")

            def _load_poi_data(filename):
                """Load source/data/<filename> -> {xform_id: {full entry dict}}."""
                if not _DATA_DIR:
                    return {}
                path = os.path.join(_DATA_DIR, filename)
                if not os.path.isfile(path):
                    print(f"[navmesh_route] POI data file not found: {path}")
                    return {}
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        entries = _json.load(f)
                    if not isinstance(entries, list):
                        print(f"[navmesh_route] POI data file is not a JSON array: {path}")
                        return {}
                    lookup = {}
                    for entry in entries:
                        xid = entry.get("xform_id")
                        if xid:
                            lookup[xid] = entry
                    print(f"[navmesh_route] Loaded {len(lookup)} POI entries from {filename}")
                    return lookup
                except Exception as e:
                    print(f"[navmesh_route] Failed to load POI data {path}: {e}")
                    return {}

            POI_CONFIGS = {
                "exit": {
                    "prefix": "exit_point_",
                    "route_id": "exit_nav",
                    "max_results": 10,
                    "data_file": "exit_data.json",
                },
                "restroom": {
                    "prefix": "restroom_",
                    "route_id": "poi_nav",
                    "max_results": 10,
                    "use_waypoints": True,
                    "data_file": "restroom_data.json",
                },
                "quiet_zone": {
                    "prefix": "quiet_zone_",
                    "route_id": "quiet_zone_nav",
                    "max_results": 10,
                    "use_waypoints": True,
                    "data_file": "quiet_zone_data.json",
                },
            }

            for _cfg in POI_CONFIGS.values():
                df = _cfg.get("data_file")
                if df:
                    _cfg["_data_lookup"] = _load_poi_data(df)

            _waypoint_route_ids = frozenset(
                cfg["route_id"] for cfg in POI_CONFIGS.values()
                if cfg.get("use_waypoints") and "route_id" in cfg
            )

            def _discover_pois(prefix, data_lookup=None):
                """Discover /World prims by name prefix, gated by data lookup.

                When data_lookup is provided:
                  - Only prims with a matching data entry are included
                  - Entries with in_use=False are skipped
                  - Orphan prims (no data entry) are logged as warnings
                """
                try:
                    import omni.usd
                    ctx = omni.usd.get_context()
                    stage = ctx.get_stage() if ctx else None
                    if not stage:
                        return []
                    world_prim = stage.GetPrimAtPath("/World")
                    if not world_prim or not world_prim.IsValid():
                        return []
                    refs = []
                    for child in world_prim.GetChildren():
                        name = child.GetName()
                        if not name.startswith(prefix) or not child.IsValid():
                            continue
                        if data_lookup is not None:
                            entry = data_lookup.get(name)
                            if entry is None:
                                print(f"[navmesh_route] WARNING: orphan xForm '/World/{name}' "
                                      f"has no data entry — consider removing from layer")
                                continue
                            if not entry.get("in_use", True):
                                continue
                        refs.append(child.GetPath().pathString)
                    refs.sort()
                    return refs
                except Exception as e:
                    print(f"[navmesh_route] _discover_pois error: {e}")
                    return []

            def _enrich_results(results, data_lookup):
                """Attach metadata from data lookup to route result entries."""
                if not data_lookup:
                    return results
                for entry in results:
                    prim_path = entry.get("exitRef", "")
                    prim_name = prim_path.rsplit("/", 1)[-1] if isinstance(prim_path, str) else ""
                    meta = data_lookup.get(prim_name)
                    if meta:
                        entry["metadata"] = dict(meta)
                return results

            def _on_routes_to_exits_request(evt):
                """Exit route handler with data-gating."""
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    exit_refs = payload.get("exitRefs") or payload.get("exit_refs") or []
                    if not isinstance(exit_refs, (list, tuple)):
                        exit_refs = [exit_refs]
                    if not exit_refs:
                        cfg = POI_CONFIGS["exit"]
                        exit_refs = _discover_pois(cfg["prefix"], data_lookup=cfg.get("_data_lookup"))
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    use_wp = POI_CONFIGS["exit"].get("use_waypoints", False)
                    results = self._svc.compute_routes_to_exits(list(exit_refs), use_waypoints=use_wp)
                    _enrich_results(results, POI_CONFIGS["exit"].get("_data_lookup"))
                    dispatch_to_events2("navmeshRoutesToExitsResult", {"results": results[:POI_CONFIGS["exit"]["max_results"]]})
                except Exception as e:
                    print(f"[navmesh_route] navmeshRoutesToExitsRequest failed: {e}")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("navmeshRoutesToExitsResult", {"results": [], "error": str(e)})
                    except Exception:
                        pass

            def _resolve_player_ref_for_poi_lists():
                """Pick the player position to measure POI routes from.

                In bird-eye view ``/World/PlayerCharacter`` is the orbit
                camera, which is not on the navmesh — every measure would
                fail with "Segment failed in multi-segment measure". Fall
                back to the stored last first-person position when bird-eye
                is active so search-card distance/time previews keep
                working from where the user actually is in the world.
                """
                try:
                    s = carb.settings.get_settings()
                    view_type = str(s.get("/younite/camera/viewType") or "firstPerson")
                    if view_type == "birdEye" and s.get("/younite/player/lastFpPosValid"):
                        return (
                            float(s.get("/younite/player/lastFpPosX") or 0),
                            float(s.get("/younite/player/lastFpPosY") or 0),
                            float(s.get("/younite/player/lastFpPosZ") or 0),
                        )
                except Exception:
                    pass
                return "/World/PlayerCharacter"

            def _on_routes_to_pois_request(evt):
                """Generic POI route handler. Payload: { poiType }"""
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    poi_type = payload.get("poiType") or payload.get("poi_type") or ""
                    cfg = POI_CONFIGS.get(poi_type)
                    if not cfg:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("navmeshRoutesToPoisResult", {
                            "poiType": poi_type, "results": [], "error": f"Unknown poiType: {poi_type}"
                        })
                        return
                    refs = _discover_pois(cfg["prefix"], data_lookup=cfg.get("_data_lookup"))
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    use_wp = cfg.get("use_waypoints", False)
                    player_ref = _resolve_player_ref_for_poi_lists()
                    results = self._svc.compute_routes_to_exits(
                        list(refs), player_ref=player_ref, use_waypoints=use_wp,
                    )
                    _enrich_results(results, cfg.get("_data_lookup"))
                    max_results = cfg.get("max_results", 10)
                    dispatch_to_events2("navmeshRoutesToPoisResult", {
                        "poiType": poi_type, "results": results[:max_results]
                    })
                except Exception as e:
                    print(f"[navmesh_route] navmeshRoutesToPoisRequest failed: {e}")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("navmeshRoutesToPoisResult", {
                            "poiType": payload.get("poiType", ""), "results": [], "error": str(e)
                        })
                    except Exception:
                        pass

            _observe("routeMeasureSet", _on_route_measure_set)
            _observe("navmeshRoutesToExitsRequest", _on_routes_to_exits_request)
            _observe("navmeshRoutesToPoisRequest", _on_routes_to_pois_request)

            # ── Generic POI teleport (exits, restrooms, kiosks, etc.) ──

            def _on_poi_teleport(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                prim_path = str(payload.get("primPath") or payload.get("prim_path") or "").strip()
                if not prim_path:
                    return

                try:
                    import omni.usd
                    from pxr import UsdGeom, Gf

                    stage = omni.usd.get_context().get_stage()
                    if not stage:
                        raise RuntimeError("No USD stage")

                    prim = stage.GetPrimAtPath(prim_path)
                    if not prim or not prim.IsValid():
                        raise RuntimeError(f"Prim not found: {prim_path}")

                    xformable = UsdGeom.Xformable(prim)
                    world_mtx = xformable.ComputeLocalToWorldTransform(0)
                    pos = world_mtx.ExtractTranslation()

                    from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service
                    tp = get_teleport_service()
                    if not tp:
                        raise RuntimeError("TeleportService not available")

                    ok = tp.teleport_to_coordinates(float(pos[0]), float(pos[1]), float(pos[2]))
                    if not ok:
                        raise RuntimeError("teleport_to_coordinates returned False")

                    print(f"[navmesh_route] POI teleport to {prim_path} at ({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f})")
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2("poiTeleportResult", {"primPath": prim_path, "success": True})
                    import asyncio
                    asyncio.ensure_future(_dispatch_view_transition_ready_after_settle(True))
                except Exception as e:
                    print(f"[navmesh_route] POI teleport failed: {e}")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("poiTeleportResult", {"primPath": prim_path, "success": False, "error": str(e)})
                    except Exception:
                        pass
                    _dispatch_view_transition_ready(False)

            _observe("poiTeleport", _on_poi_teleport)

            # ── Bird's-eye route overlay ──

            def _resolve_bird_eye_start(payload):
                """Resolve start reference from payload or stored FP position."""
                start_pos = _parse_vec3(payload, ["startPos"])
                if start_pos:
                    return start_pos
                start_sp = payload.get("startSpawnPoint")
                if start_sp:
                    leaf = str(start_sp).strip()
                    try:
                        import omni.usd
                        from .scripts.navmesh_shortest_path.position_resolve import (
                            resolve_spawn_prim_path_by_leaf_name,
                        )

                        stage = omni.usd.get_context().get_stage()
                        if stage:
                            resolved = resolve_spawn_prim_path_by_leaf_name(stage, leaf)
                            if resolved:
                                return resolved
                    except Exception:
                        pass
                    return f"/World/{leaf}"
                try:
                    s = carb.settings.get_settings()
                    if s.get("/younite/player/lastFpPosValid"):
                        return (
                            float(s.get("/younite/player/lastFpPosX") or 0),
                            float(s.get("/younite/player/lastFpPosY") or 0),
                            float(s.get("/younite/player/lastFpPosZ") or 0),
                        )
                except Exception:
                    pass
                return "/World/PlayerCharacter"

            def _resolve_bird_eye_world(ref):
                """Resolve a ref (tuple Vec3 or prim path str) to a world Vec3.

                Composer needs concrete world positions. Bird-eye start /
                end refs are a mix of explicit ``[x, y, z]`` tuples (pin-
                anywhere, stored FP), prim paths (``/World/<spawn>``,
                POI prims), or already-resolved tuples (seat lookup).
                """
                if isinstance(ref, tuple):
                    return (float(ref[0]), float(ref[1]), float(ref[2]))
                if isinstance(ref, (list,)) and len(ref) >= 3:
                    return (float(ref[0]), float(ref[1]), float(ref[2]))
                if isinstance(ref, str):
                    try:
                        import omni.usd
                        from .scripts.navmesh_shortest_path import resolve_position

                        stage = omni.usd.get_context().get_stage()
                        if stage is None:
                            return None
                        gf = resolve_position(stage, ref, use_ground=False)
                        return (float(gf[0]), float(gf[1]), float(gf[2]))
                    except Exception as exc:
                        print(f"[navmesh_route] bird_eye_route: resolve ref '{ref}' failed: {exc}")
                        return None
                return None

            def _on_bird_eye_route_request(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})

                # Any full route request replaces the solo pin marker —
                # the overlay's route bubbles provide their own endpoint
                # icons so the stand-alone pin flag would double up with
                # the destination bubble.
                try:
                    self._bird_eye_route.clear_pin_marker()
                except Exception:
                    pass

                # Any prior bird-eye route in the engine is from a
                # pre-composer world and the engine's periodic recalc
                # can still dispatch stale `navmeshRouteWaypoints` for
                # ``bird_eye``. Stop it so the projector is driven
                # solely by the composed result below.
                try:
                    self._svc.stop_route("bird_eye")
                except Exception:
                    pass

                start_ref = _resolve_bird_eye_start(payload)
                start_world = _resolve_bird_eye_world(start_ref)

                end_pos = _parse_vec3(payload, ["endPos"])
                end_sp = payload.get("endSpawnPoint")
                end_seat = payload.get("endSeatNumber")
                use_waypoints = payload.get("useWaypoints", False)

                if end_pos:
                    end_ref = end_pos
                elif end_seat:
                    from .services.kit_services.seat_lookup import get_seat_position
                    seat_pos = get_seat_position(str(end_seat))
                    if not seat_pos:
                        print(f"[navmesh_route] bird_eye_route: seat '{end_seat}' not found")
                        return
                    end_ref = seat_pos
                    # Note: no seat highlight here. Bird-eye uses the light
                    # LOD which deactivates `seats_instanced/SeatInstancer`,
                    # so a session-layer protoIndices override wouldn't be
                    # visible. The highlight is applied after the LOD swap
                    # back to full inside `_async_seat_directions_start`.
                elif end_sp:
                    leaf = str(end_sp).strip()
                    try:
                        import omni.usd
                        from .scripts.navmesh_shortest_path.position_resolve import (
                            resolve_spawn_prim_path_by_leaf_name,
                        )

                        stage = omni.usd.get_context().get_stage()
                        if stage:
                            resolved = resolve_spawn_prim_path_by_leaf_name(stage, leaf)
                            end_ref = resolved if resolved else f"/World/{leaf}"
                        else:
                            end_ref = f"/World/{leaf}"
                    except Exception:
                        end_ref = f"/World/{leaf}"
                elif payload.get("endpointPath"):
                    end_ref = str(payload.get("endpointPath")).strip()
                else:
                    end_ref = "/World/PlayerCharacter"

                end_world = _resolve_bird_eye_world(end_ref)

                print(
                    f"[birdeye_dbg] request: start_ref={start_ref!r} end_ref={end_ref!r} "
                    f"start_world={start_world!r} end_world={end_world!r} "
                    f"useWaypoints={use_waypoints}"
                )

                if start_world is None or end_world is None:
                    print("[birdeye_dbg] aborting: start_world or end_world is None")
                    try:
                        self._bird_eye_route.clear_route()
                        self._bird_eye_route.clear_osm_segment()
                        self._bird_eye_route.clear_route_endpoints()
                    except Exception:
                        pass
                    return

                # Waypoint corridor mode (seat routing with `useWaypoints`)
                # is a different algorithm (multi-leg corridor ring) that
                # the composer does not model. Keep the legacy route-engine
                # path for this one case — it already works, and the
                # corridor plan's leg quality is important for seat UX.
                if use_waypoints:
                    via_points = _compute_bird_eye_waypoints(start_ref, end_ref, payload)
                    # Single navmesh leg, no OSM segment.
                    try:
                        self._bird_eye_route.clear_osm_segment()
                    except Exception:
                        pass
                    # The route engine will push its own polyline via
                    # ``_on_bird_eye_waypoints`` below. Seed the endpoint
                    # anchors from the requested start/end so the first
                    # frame already has correct bubble positions even
                    # before the engine finishes a round trip.
                    try:
                        self._bird_eye_route.set_route_endpoints(start_world, end_world)
                    except Exception:
                        pass
                    self._svc.set_route_for_id(
                        "bird_eye",
                        start_ref,
                        end_ref,
                        draw_path=False,
                        auto_move=False,
                        enable_periodic_recalc=True,
                        start_use_ground=True,
                        face_direction=False,
                        via_points=via_points if via_points else None,
                    )
                    return

                # Unified composer path: same-island → single navmesh leg,
                # cross-OSM → OSM leg(s), cross-island → navmesh + OSM +
                # navmesh. The projector accepts a single polyline per
                # channel, so we concatenate any multi-leg results.
                composer = getattr(self, "_route_composer", None)
                if composer is None:
                    print("[navmesh_route] bird_eye_route: composer unavailable")
                    try:
                        self._bird_eye_route.clear_route()
                        self._bird_eye_route.clear_osm_segment()
                        self._bird_eye_route.clear_route_endpoints()
                    except Exception:
                        pass
                    return

                # Match the engine: bird-eye / poi_nav routes opt into
                # corridor auto-routing for intra-island previews so
                # the projected line follows the same waypoints the
                # actual auto-mover will walk after "Start Navigation".
                composed = composer.compose(
                    start_world,
                    end_world,
                    enable_corridor_routing=True,
                )
                if composed is None or not composed.polyline:
                    print(
                        f"[birdeye_dbg] composer returned no route "
                        f"(composed={composed is not None})"
                    )
                    try:
                        self._bird_eye_route.clear_route()
                        self._bird_eye_route.clear_osm_segment()
                        self._bird_eye_route.clear_route_endpoints()
                    except Exception:
                        pass
                    return

                nm_pts = composed.navmesh_points
                osm_pts = composed.osm_points
                print(
                    f"[birdeye_dbg] composed ok: legs={len(composed.legs)} "
                    f"polyline={len(composed.polyline)} "
                    f"nm_pts={len(nm_pts)} osm_pts={len(osm_pts)} "
                    f"start_island={composed.start_island} end_island={composed.end_island}"
                )

                try:
                    if nm_pts:
                        self._bird_eye_route.on_route_computed(nm_pts)
                    else:
                        self._bird_eye_route.clear_route()
                    if osm_pts:
                        self._bird_eye_route.set_osm_segment(osm_pts)
                    else:
                        self._bird_eye_route.clear_osm_segment()
                    # Endpoint bubbles — the overlay otherwise picks
                    # ``navmesh_points[0]`` as the "start" anchor, which
                    # is the bridge vertex (shared between legs) rather
                    # than the user's actual start position for
                    # OSM→NavMesh and cross-island routes. Pass the
                    # composed polyline's first / last vertex explicitly
                    # so the flag + map-pin bubbles sit on the true
                    # endpoints regardless of leg ordering.
                    poly = composed.polyline
                    if poly and len(poly) >= 2:
                        self._bird_eye_route.set_route_endpoints(poly[0], poly[-1])
                    else:
                        self._bird_eye_route.clear_route_endpoints()
                except Exception as exc:
                    print(f"[navmesh_route] bird_eye_route: projector push failed: {exc}")

                # Route measurement so the POI directions panel can show
                # distance / ETA. We dispatch against ``poi_nav`` (not
                # ``bird_eye``) because that is the route id the web
                # panel listens to; the preview and the eventually-
                # started route share the same destination so the values
                # carry over verbatim.
                try:
                    from younite.messaging_core_extension.message_utils import (
                        dispatch_to_events2 as _d2e,
                    )
                    _d2e("navmeshRouteMeasure", {
                        "routeId": "poi_nav",
                        "success": True,
                        "distanceMetersBase": composed.distance_meters,
                        "estimatedTimeSecondsBase": composed.estimated_time_seconds,
                        "distanceMetersActual": composed.distance_meters,
                        "estimatedTimeSecondsActual": composed.estimated_time_seconds,
                    })
                except Exception:
                    pass

            def _compute_bird_eye_waypoints(start_ref, end_ref, payload):
                """Compute corridor waypoints for bird's-eye route."""
                try:
                    import omni.usd
                    from .services.kit_services import waypoint_router
                    from .scripts.navmesh_shortest_path import resolve_position

                    ctx = omni.usd.get_context()
                    stage = ctx.get_stage() if ctx else None
                    if not stage:
                        return None

                    if isinstance(start_ref, (tuple, list)):
                        player_t = (float(start_ref[0]), float(start_ref[1]), float(start_ref[2]))
                    else:
                        gf = resolve_position(stage, start_ref, use_ground=True)
                        player_t = (float(gf[0]), float(gf[1]), float(gf[2]))

                    if isinstance(end_ref, (tuple, list)):
                        target_t = (float(end_ref[0]), float(end_ref[1]), float(end_ref[2]))
                    else:
                        gf = resolve_position(stage, end_ref, use_ground=False)
                        target_t = (float(gf[0]), float(gf[1]), float(gf[2]))

                    section = str(payload.get("section") or "").strip().upper()
                    if section:
                        wps = waypoint_router.plan_route(player_t, target_t, section)
                    else:
                        wps = waypoint_router.plan_route_to_position(player_t, target_t)

                    return wps if wps else None
                except Exception as e:
                    print(f"[navmesh_route] bird_eye_route waypoint calc failed: {e}")
                    return None

            def _on_bird_eye_route_clear(evt):
                self._svc.stop_route("bird_eye")
                self._bird_eye_route.clear_route()
                # Bird-eye pin anywhere cleanup — any dismiss / route-wipe
                # from the web should also drop the pin marker, OSM
                # preview, and endpoint anchors, otherwise they'd linger
                # as the user pans around.
                try:
                    self._bird_eye_route.clear_pin_marker()
                except Exception:
                    pass
                try:
                    self._bird_eye_route.clear_osm_segment()
                except Exception:
                    pass
                try:
                    self._bird_eye_route.clear_route_endpoints()
                except Exception:
                    pass

            def _on_bird_eye_waypoints(evt):
                """Internal: intercept navmeshRouteWaypoints for bird_eye routeId."""
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                rid = str(payload.get("routeId") or "")
                if rid != "bird_eye":
                    return
                if not payload.get("success", False):
                    self._bird_eye_route.clear_route()
                    return
                raw_pts = payload.get("points") or []
                pts_3d = [(float(p[0]), float(p[1]), float(p[2])) for p in raw_pts if len(p) >= 3]
                if pts_3d:
                    self._bird_eye_route.on_route_computed(pts_3d)

            def _on_bird_eye_pin_show_at_prim(evt):
                """Show the bird-eye flag bubble at a known POI prim's xform.

                Used by the search-card flow (restrooms / quiet zones) so
                the user gets a visual anchor on the bird-eye map for the
                selected POI before they commit to "Get directions". The
                marker uses the same projector channel as the pin-anywhere
                flag, so the bubble tracks the world position as the user
                pans / zooms. Cleared by ``birdEyeRouteClear`` (fired on
                sheet dismiss) or replaced by the route's destination
                bubble when "Get directions" runs (every
                ``birdEyeRouteRequest`` clears the pin marker first).
                """
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    prim_path = str(payload.get("primPath") or payload.get("prim_path") or "").strip()
                    if not prim_path:
                        return
                    import omni.usd
                    from pxr import UsdGeom
                    stage = omni.usd.get_context().get_stage()
                    if not stage:
                        return
                    prim = stage.GetPrimAtPath(prim_path)
                    if not prim or not prim.IsValid():
                        return
                    xformable = UsdGeom.Xformable(prim)
                    world_mtx = xformable.ComputeLocalToWorldTransform(0)
                    pos = world_mtx.ExtractTranslation()
                    self._bird_eye_route.set_pin_marker((float(pos[0]), float(pos[1]), float(pos[2])))
                except Exception as e:
                    print(f"[navmesh_route] birdEyePinShowAtPrim failed: {e}")

            _observe("birdEyeRouteRequest", _on_bird_eye_route_request)
            _observe("birdEyeRouteClear", _on_bird_eye_route_clear)
            _observe("birdEyePinShowAtPrim", _on_bird_eye_pin_show_at_prim)

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/birdEyeWaypoints",
                    event_name="navmeshRouteWaypoints",
                    on_event=_on_bird_eye_waypoints,
                    order=0,
                )
            )

            # ── WGS84 geo teleport (Chrome extension / ?geo= deep link) ──

            def _on_geo_teleport(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                try:
                    lat = float(payload.get("latitude") if payload.get("latitude") is not None else payload.get("lat") or 0.0)
                    lon = float(payload.get("longitude") if payload.get("longitude") is not None else payload.get("lon") or 0.0)
                except (TypeError, ValueError):
                    lat, lon = 0.0, 0.0
                try:
                    height = float(payload.get("height") if payload.get("height") is not None else payload.get("altitude") or 0.0)
                except (TypeError, ValueError):
                    height = 0.0

                if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                    print(f"[navmesh_route] geoTeleport rejected: invalid lat/lon ({lat}, {lon})")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2(
                            "geoTeleportResult",
                            {"success": False, "latitude": lat, "longitude": lon, "error": "invalid_lat_lon"},
                        )
                    except Exception:
                        pass
                    _dispatch_view_transition_ready(False)
                    return

                try:
                    from younite.usd_viewer_stage_core_extension import latlon_to_scene_xyz_for_teleport
                    from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

                    x, y, z = latlon_to_scene_xyz_for_teleport(lat, lon, height)
                    tp = get_teleport_service()
                    if not tp:
                        raise RuntimeError("TeleportService not available")

                    ok = tp.teleport_to_coordinates(float(x), float(y), float(z))
                    if not ok:
                        raise RuntimeError("teleport_to_coordinates returned False")

                    print(
                        f"[navmesh_route] geoTeleport applied TeleportService.teleport_to_coordinates "
                        f"(scene cm): lat/lon=({lat:.6f},{lon:.6f}) h_m={height} → xyz=({x:.2f},{y:.2f},{z:.2f})"
                    )
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2(
                        "geoTeleportResult",
                        {
                            "success": True,
                            "latitude": lat,
                            "longitude": lon,
                            "height": height,
                            "position": [float(x), float(y), float(z)],
                        },
                    )
                    import asyncio
                    asyncio.ensure_future(_dispatch_view_transition_ready_after_settle(True))
                except Exception as e:
                    print(f"[navmesh_route] geoTeleport failed: {e}")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2(
                            "geoTeleportResult",
                            {"success": False, "latitude": lat, "longitude": lon, "error": str(e)},
                        )
                    except Exception:
                        pass
                    _dispatch_view_transition_ready(False)

            _observe("geoTeleport", _on_geo_teleport)

            # ── Shortcut routing toggle (dev-only entry point) ──

            def _on_shortcuts_toggle(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    active = bool(payload.get("active", False))
                    if self._shortcut_router is not None:
                        if active:
                            try:
                                self._shortcut_router.reload()
                            except Exception:
                                pass
                        self._shortcut_router.set_enabled(active)
                        if active:
                            try:
                                groups = self._shortcut_router.get_groups()
                                node_count = sum(len(g.nodes) for g in groups)
                                print(
                                    f"[navmesh_route] shortcuts ENABLED "
                                    f"({len(groups)} groups, {node_count} nodes)"
                                )
                                for g in groups:
                                    for n in g.nodes:
                                        print(
                                            f"[navmesh_route]   {g.group_id}/{n.node_id} "
                                            f"@ ({n.pos[0]:.1f}, {n.pos[1]:.1f}, {n.pos[2]:.1f})"
                                        )
                            except Exception:
                                pass
                        else:
                            print("[navmesh_route] shortcuts DISABLED")
                    self._svc.set_shortcuts_active(active)
                    from younite.messaging_core_extension.message_utils import (
                        dispatch_to_events2 as _d2e,
                    )
                    _d2e("shortcutsStatus", {"active": active})
                except Exception as e:
                    print(f"[navmesh_route] shortcutsToggle failed: {e}")

            _observe("shortcutsToggle", _on_shortcuts_toggle)

            # ── Prefer-elevators sub-toggle (dev-only) ──
            # When ON (and shortcuts are also ON), guided routes use
            # the cheapest **valid** elevator hop regardless of direct
            # walk length. Vertical filters in ShortcutRouter still
            # gate validity (no basement-dip / wrong-way / same-band-
            # dip rides). Lets us test the future CU "Prefer
            # elevators" UX before wiring PreferencesGrids.tsx.

            def _on_shortcuts_prefer_toggle(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    active = bool(payload.get("active", False))
                    self._svc.set_prefer_shortcuts(active)
                    from younite.messaging_core_extension.message_utils import (
                        dispatch_to_events2 as _d2e,
                    )
                    _d2e("shortcutsPreferStatus", {"active": active})
                except Exception as e:
                    print(f"[navmesh_route] shortcutsPreferToggle failed: {e}")

            _observe("shortcutsPreferToggle", _on_shortcuts_prefer_toggle)

        except Exception as e:
            print(f"[navmesh_route] subscribe failed: {e}")

    def on_shutdown(self):
        try:
            from .navmesh_route_bridge import clear_navmesh_route_dev_hooks

            clear_navmesh_route_dev_hooks()
        except Exception:
            pass
        try:
            from younite.usd_viewer_stage_core_extension.first_person_navmesh_bridge import (
                set_first_person_navmesh_prepare,
            )

            set_first_person_navmesh_prepare(None)
        except Exception:
            pass
        try:
            from .services.kit_services.route_composer import (
                set_route_composer,
                set_route_service,
            )

            set_route_composer(None)
            set_route_service(None)
        except Exception:
            pass
        try:
            from .services.kit_services.shortcut_router import set_shortcut_router

            set_shortcut_router(None)
        except Exception:
            pass
        try:
            if getattr(self, "_shortcut_traversal", None):
                self._shortcut_traversal.stop()
        except Exception:
            pass
        self._shortcut_traversal = None
        self._shortcut_router = None
        try:
            from .services.kit_services.seat_lookup import reload as reload_seats
            reload_seats()
        except Exception:
            pass
        cam = getattr(self, "_camera_provider", None)
        if cam and cam.is_active():
            try:
                cam.remove_areas()
            except Exception:
                pass
        snd = getattr(self, "_sound_provider", None)
        if snd and snd.is_active():
            try:
                snd.remove_areas()
            except Exception:
                pass
        cdp = getattr(self, "_camera_depth_provider", None)
        if cdp and cdp.is_active():
            try:
                cdp.remove_areas()
            except Exception:
                pass
        try:
            if getattr(self, "_bird_eye_route", None):
                self._bird_eye_route.shutdown()
        except Exception:
            pass
        self._bird_eye_route = None
        try:
            if getattr(self, "_bird_eye_pin", None):
                self._bird_eye_pin.stop()
        except Exception:
            pass
        self._bird_eye_pin = None
        try:
            if getattr(self, "_osm_route_overlay", None):
                self._osm_route_overlay.stop()
        except Exception:
            pass
        self._osm_route_overlay = None
        try:
            if getattr(self, "_svc", None):
                self._svc.stop_route_calculation()
        except Exception:
            pass
        self._subs.clear()
        self._svc = None
        self._orchestrator = None
        self._mode_cache = None
