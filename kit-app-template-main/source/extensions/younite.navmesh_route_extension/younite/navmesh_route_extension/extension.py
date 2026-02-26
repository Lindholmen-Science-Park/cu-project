import asyncio

import omni.ext


class NavMeshRouteExtension(omni.ext.IExt):
    """Navmesh route feature extension."""

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._camera_data_calc_active = False

        from .services.kit_services.navmesh_route_service import NavMeshRouteService
        self._svc = NavMeshRouteService()

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import normalize_event_payload, register_outbound_events

            register_outbound_events(["seatNavigateResult", "seatLayoutChanged"])

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshRouteCalculate"), "navmeshRouteCalculate")
            except Exception:
                pass

            # Pre-bake navmesh when player is ready (point-and-click is the default mode)
            def _on_player_ready(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    if bool(payload.get("success", True)):
                        print("[navmesh_route] Player ready -> ensuring navmesh baked...")
                        asyncio.ensure_future(self._svc.ensure_navmesh_ready())
                except Exception as e:
                    print(f"[navmesh_route] Pre-bake trigger failed: {e}")

            try:
                kit_app.register_event_alias(carb.events.type_from_string("younite.player.ready"), "younite.player.ready")
            except Exception:
                pass
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/younite.player.ready",
                    event_name="younite.player.ready",
                    on_event=_on_player_ready,
                    order=0,
                )
            )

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
                        # Accept {x,y,z} or {X,Y,Z}
                        x = v.get("x", v.get("X"))
                        y = v.get("y", v.get("Y"))
                        z = v.get("z", v.get("Z"))
                        if x is not None and y is not None and z is not None:
                            try:
                                return (float(x), float(y), float(z))
                            except Exception:
                                continue
                return None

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
                    # Default draw behavior:
                    # - legacy/default route draws by default
                    # - non-default (e.g. NPC) routes do NOT draw unless explicitly requested
                    draw_path = (route_id == "default")
                enable_periodic_recalc = payload.get("enablePeriodicRecalc")
                if enable_periodic_recalc is None:
                    enable_periodic_recalc = True
                start_use_ground = payload.get("startUseGround")
                if start_use_ground is None:
                    start_use_ground = True
                camera_area_costs = payload.get("cameraAreaCosts")
                if isinstance(camera_area_costs, dict):
                    self._svc.update_camera_area_costs_batch(camera_area_costs)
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
                    self._svc.stop_all_routes()
                    return
                route_id = payload.get("routeId") or payload.get("route_id")
                if route_id:
                    self._svc.stop_route(str(route_id))
                else:
                    self._svc.stop_route_calculation()

            def _on_mode_set(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                mode = str(payload.get("mode") or "").strip().lower()
                STEP_HEIGHTS = {"wheelchair": 5.0, "walking": 45.0}
                step_height = STEP_HEIGHTS.get(mode)
                if step_height is None:
                    step_height = payload.get("stepHeight")
                    if step_height is None:
                        return
                    step_height = float(step_height)

                async def _do():
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2 as d2e
                    if self._camera_data_calc_active:
                        from .scripts.camera_navmesh_areas import apply_navmesh_api_to_areas
                        apply_navmesh_api_to_areas()
                    d2e("navmeshModeStatus", {"mode": mode or "custom", "stepHeight": step_height, "status": "baking"})
                    ok = await self._svc.change_step_height_and_rebake(step_height)
                    if self._camera_data_calc_active:
                        from .scripts.camera_navmesh_areas import set_camera_area_cubes_visible
                        set_camera_area_cubes_visible(False)
                    d2e("navmeshModeStatus", {
                        "mode": mode or "custom",
                        "stepHeight": step_height,
                        "status": "ready" if ok else "error",
                    })

                asyncio.ensure_future(_do())

            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshRouteStop"), "navmeshRouteStop")
            except Exception:
                pass
            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshCameraAreaCostUpdate"), "navmeshCameraAreaCostUpdate")
            except Exception:
                pass
            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshModeSet"), "navmeshModeSet")
            except Exception:
                pass
            try:
                kit_app.register_event_alias(carb.events.type_from_string("showNavmeshCameraAreasRequest"), "showNavmeshCameraAreasRequest")
            except Exception:
                pass
            try:
                kit_app.register_event_alias(carb.events.type_from_string("cameraDataCalcToggle"), "cameraDataCalcToggle")
            except Exception:
                pass
            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshRebakeRequest"), "navmeshRebakeRequest")
            except Exception:
                pass

            def _on_rebake_request(evt):
                """Rebake NavMesh (e.g. after adding/removing incidents)."""
                async def _do():
                    ok = await self._svc.rebake_navmesh()
                    if not ok:
                        print("[navmesh_route] navmeshRebakeRequest rebake failed")
                asyncio.ensure_future(_do())

            try:
                kit_app.register_event_alias(carb.events.type_from_string("seatNavigate"), "seatNavigate")
            except Exception:
                pass

            def _on_seat_navigate(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                seat_number = str(payload.get("seatNumber") or payload.get("seat_number") or "").strip()
                if not seat_number:
                    return

                action = str(payload.get("action", "navigate")).lower()
                route_id = "seat_nav"

                if action == "stop":
                    self._svc.stop_route(route_id)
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

                print(f"[navmesh_route] Navigating to seat {seat_number} at ({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f})")
                self._svc.set_route_for_id(
                    route_id,
                    "/World/PlayerCharacter",
                    pos,
                    draw_path=True,
                    enable_periodic_recalc=True,
                    start_use_ground=True,
                    recalc_now_if_active=True,
                )
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2("seatNavigateResult", {"seatNumber": seat_number, "success": True, "position": list(pos)})
                except Exception:
                    pass

            def _on_camera_data_calc_toggle(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    active = bool(payload.get("active", False))
                    self._camera_data_calc_active = active

                    async def _do():
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2 as d2e
                        from .scripts.camera_navmesh_areas import (
                            apply_navmesh_api_to_areas,
                            remove_navmesh_api_from_areas,
                            set_camera_area_cubes_visible,
                            get_camera_area_names,
                        )

                        area_names = list(get_camera_area_names().values())
                        d2e("cameraDataCalcStatus", {
                            "active": active,
                            "status": "baking",
                            "areaNames": area_names,
                        })

                        if active:
                            apply_navmesh_api_to_areas()
                            ok = await self._svc.rebake_navmesh()
                            set_camera_area_cubes_visible(False)
                        else:
                            remove_navmesh_api_from_areas()
                            ok = await self._svc.rebake_navmesh()
                            set_camera_area_cubes_visible(False)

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
                    from .scripts.camera_navmesh_areas import set_camera_area_cubes_visible
                    set_camera_area_cubes_visible(visible)
                    print(f"[navmesh_route] Camera area cubes visibility: {visible}")
                except Exception as e:
                    print(f"[navmesh_route] showNavmeshCameraAreasRequest failed: {e}")

            def _on_route_measure_set(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    enabled = payload.get("enabled", True)
                    self._svc.set_route_measure_enabled(bool(enabled))
                except Exception as e:
                    print(f"[navmesh_route] routeMeasureSet failed: {e}")

            def _discover_exit_points():
                """Find all /World/exit_point_* Xform prims on the current stage."""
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
                        if name.startswith("exit_point_") and child.IsValid():
                            refs.append(child.GetPath().pathString)
                    refs.sort()
                    return refs
                except Exception as e:
                    print(f"[navmesh_route] _discover_exit_points error: {e}")
                    return []

            MAX_EXIT_ROUTES = 5

            def _on_routes_to_exits_request(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    exit_refs = payload.get("exitRefs") or payload.get("exit_refs") or []
                    if not isinstance(exit_refs, (list, tuple)):
                        exit_refs = [exit_refs]
                    if not exit_refs:
                        exit_refs = _discover_exit_points()
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    results = self._svc.compute_routes_to_exits(list(exit_refs))
                    dispatch_to_events2("navmeshRoutesToExitsResult", {"results": results[:MAX_EXIT_ROUTES]})
                except Exception as e:
                    print(f"[navmesh_route] navmeshRoutesToExitsRequest failed: {e}")
                    try:
                        from younite.messaging_core_extension.message_utils import dispatch_to_events2
                        dispatch_to_events2("navmeshRoutesToExitsResult", {"results": [], "error": str(e)})
                    except Exception:
                        pass

            try:
                kit_app.register_event_alias(carb.events.type_from_string("routeMeasureSet"), "routeMeasureSet")
            except Exception:
                pass
            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshRoutesToExitsRequest"), "navmeshRoutesToExitsRequest")
            except Exception:
                pass

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/navmeshRouteCalculate",
                    event_name="navmeshRouteCalculate",
                    on_event=_on_calc,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/navmeshRouteStop",
                    event_name="navmeshRouteStop",
                    on_event=_on_stop,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/navmeshCameraAreaCostUpdate",
                    event_name="navmeshCameraAreaCostUpdate",
                    on_event=_on_camera_area_cost,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/navmeshModeSet",
                    event_name="navmeshModeSet",
                    on_event=_on_mode_set,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/showNavmeshCameraAreasRequest",
                    event_name="showNavmeshCameraAreasRequest",
                    on_event=_on_show_camera_areas,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/cameraDataCalcToggle",
                    event_name="cameraDataCalcToggle",
                    on_event=_on_camera_data_calc_toggle,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/navmeshRebakeRequest",
                    event_name="navmeshRebakeRequest",
                    on_event=_on_rebake_request,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/seatNavigate",
                    event_name="seatNavigate",
                    on_event=_on_seat_navigate,
                    order=0,
                )
            )

            # ── Seat layout variant switching ──
            try:
                kit_app.register_event_alias(carb.events.type_from_string("seatLayoutChange"), "seatLayoutChange")
            except Exception:
                pass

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

                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2("seatLayoutChanged", {
                        "variant": variant_name,
                        "success": True,
                        "variants": list(available_variants.keys()) if available_variants else [],
                    })
                except Exception as e:
                    print(f"[navmesh_route] Variant switch error: {e}")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/seatLayoutChange",
                    event_name="seatLayoutChange",
                    on_event=_on_seat_layout_change,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/routeMeasureSet",
                    event_name="routeMeasureSet",
                    on_event=_on_route_measure_set,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/navmeshRoutesToExitsRequest",
                    event_name="navmeshRoutesToExitsRequest",
                    on_event=_on_routes_to_exits_request,
                    order=0,
                )
            )
        except Exception as e:
            print(f"[navmesh_route] subscribe failed: {e}")

    def on_shutdown(self):
        try:
            from .services.kit_services.seat_lookup import reload as reload_seats
            reload_seats()
        except Exception:
            pass
        if getattr(self, "_camera_data_calc_active", False):
            try:
                from .scripts.camera_navmesh_areas import remove_navmesh_api_from_areas
                remove_navmesh_api_from_areas()
            except Exception:
                pass
        try:
            if getattr(self, "_svc", None):
                self._svc.stop_route_calculation()
        except Exception:
            pass
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []
        self._svc = None

