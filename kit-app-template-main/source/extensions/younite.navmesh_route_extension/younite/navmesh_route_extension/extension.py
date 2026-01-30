import omni.ext


class NavMeshRouteExtension(omni.ext.IExt):
    """Navmesh route feature extension."""

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []

        from .services.kit_services.navmesh_route_service import NavMeshRouteService
        self._svc = NavMeshRouteService()

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshRouteCalculate"), "navmeshRouteCalculate")
            except Exception:
                pass

            def _on_calc(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                start = str(payload.get("startpointPath") or payload.get("start") or "/World/PlayerCharacter")
                end = str(payload.get("endpointPath") or payload.get("end") or "/World/EndPoint_Cube")
                camera_area_costs = payload.get("cameraAreaCosts")
                if isinstance(camera_area_costs, dict):
                    self._svc.update_camera_area_costs_batch(camera_area_costs)
                self._svc.start_route_calculation(start, end)

            def _on_camera_area_cost(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                area_name = payload.get("areaName") or payload.get("area_name")
                cost = payload.get("cost")
                if area_name is not None and cost is not None:
                    self._svc.update_camera_area_costs(str(area_name), float(cost))

            def _on_stop(evt):
                self._svc.stop_route_calculation()

            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshRouteStop"), "navmeshRouteStop")
            except Exception:
                pass
            try:
                kit_app.register_event_alias(carb.events.type_from_string("navmeshCameraAreaCostUpdate"), "navmeshCameraAreaCostUpdate")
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
        except Exception as e:
            print(f"[navmesh_route] subscribe failed: {e}")

    def on_shutdown(self):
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

