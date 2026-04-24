import omni.ext


class OpenDataLiveExtension(omni.ext.IExt):
    """Dev: IoT air-quality USD markers + live transit overlay (Västtrafik), as separate services."""

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._usd_sub = None
        self._air_svc = None
        self._transit_svc = None
        self._air_visible = False

        try:
            import asyncio
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
                normalize_event_payload,
            )

            from .services.air_quality_stations import AirQualityStationsService
            from .services.transit_overlay import TransitOverlayService, _vasttrafik_env_creds_ok

            for alias in (
                "iotAirQualityStations",
                "iotAirQualityToggle",
                "iotAirQualityFocusStation",
                "iotAirQualityHighlightStation",
            ):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(alias), alias)
                except Exception:
                    pass

            self._air_svc = AirQualityStationsService()

            def _notify_transit(payload):
                dispatch_to_events2("transitLiveOverlayStatus", payload)

            self._transit_svc = TransitOverlayService(on_status=_notify_transit)

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_stations(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                stations = payload.get("stations")
                if not isinstance(stations, list):
                    return
                try:
                    n = self._air_svc.sync_stations(stations)
                    self._air_visible = n > 0
                    if self._air_svc:
                        self._air_svc.set_group_visible(self._air_visible)
                except Exception:
                    pass

            def _on_toggle(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._air_visible = bool(payload.get("enabled", True))
                try:
                    if self._air_svc:
                        self._air_svc.set_group_visible(self._air_visible)
                except Exception:
                    pass

            def _on_focus_station(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                try:
                    lat = float(payload.get("lat"))
                    lon = float(payload.get("lon"))
                except (TypeError, ValueError):
                    return
                try:
                    import carb
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    from younite.usd_viewer_stage_core_extension import latlon_to_scene_xyz_for_teleport
                    from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

                    x, y_base, z = latlon_to_scene_xyz_for_teleport(lat, lon, 0.0, snap_to_ground=False)

                    view_type = str(carb.settings.get_settings().get("/younite/camera/viewType") or "")
                    if view_type == "birdEye":
                        # Same path as web transit: player_core handles pan (no duplicate math here).
                        dispatch_to_events2("birdEyeRouteClear", {})
                        dispatch_to_events2(
                            "birdEyePanFocusWorld",
                            {"worldPos": [float(x), float(y_base), float(z)]},
                        )
                        return

                    xg, yg, zg = latlon_to_scene_xyz_for_teleport(lat, lon, 0.0)
                    ts = get_teleport_service()
                    if ts:
                        ts.teleport_to_coordinates(xg, yg, zg)
                except Exception:
                    pass

            def _on_highlight_station(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                raw = payload.get("id")
                sid = None
                if raw is None or raw is False:
                    sid = None
                else:
                    sid = str(raw).strip() or None
                try:
                    if self._air_svc:
                        self._air_svc.set_highlight_station_id(sid)
                except Exception:
                    pass

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.open_data_live_extension/iotAirQualityStations",
                    event_name="iotAirQualityStations",
                    on_event=_on_stations,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.open_data_live_extension/iotAirQualityToggle",
                    event_name="iotAirQualityToggle",
                    on_event=_on_toggle,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.open_data_live_extension/iotAirQualityFocusStation",
                    event_name="iotAirQualityFocusStation",
                    on_event=_on_focus_station,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.open_data_live_extension/iotAirQualityHighlightStation",
                    event_name="iotAirQualityHighlightStation",
                    on_event=_on_highlight_station,
                    order=0,
                )
            )

            def _on_transit_request(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                enabled = bool(payload.get("enabled", False))
                api_key = payload.get("apiKey") or payload.get("api_key")
                if self._transit_svc:
                    st = self._transit_svc.set_enabled(enabled, api_key_override=api_key)
                    print(f"[open_data_live] transit overlay enabled={enabled} -> {st}")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.open_data_live_extension/transitRequest",
                    event_name="transitLiveOverlayRequest",
                    on_event=_on_transit_request,
                    order=0,
                )
            )

            def _on_stage_event(e):
                try:
                    et = int(getattr(e, "type", 0))
                    from omni.usd import StageEventType

                    if et in (int(StageEventType.CLOSED), int(StageEventType.OPENED)):
                        if self._air_svc:
                            self._air_svc.clear()
                        if self._transit_svc:
                            self._transit_svc.set_enabled(False)
                except Exception:
                    pass

            self._usd_sub = ed.observe_event(
                observer_name="younite.open_data_live_extension/stage",
                event_name="omni.usd@stage_event",
                on_event=_on_stage_event,
                order=0,
            )

            async def _announce_transit():
                try:
                    await kit_app.get_app().next_update_async()
                except Exception:
                    pass
                vt_ok = _vasttrafik_env_creds_ok()
                hint = (
                    None
                    if vt_ok
                    else "Set VASTTRAFIK_CLIENT_ID and VASTTRAFIK_CLIENT_SECRET; subscribe app to Travel Planner v4."
                )
                _notify_transit(
                    {
                        "enabled": False,
                        "vehicleCount": 0,
                        "lastError": None,
                        "lastFetchEpochMs": 0,
                        "hasApiKey": vt_ok,
                        "transitSource": "vasttrafik",
                        "vehicles": [],
                        **({"hint": hint} if hint else {}),
                    }
                )

            asyncio.ensure_future(_announce_transit())

            if _vasttrafik_env_creds_ok():
                print(
                    "[open_data_live] Started. Transit overlay off until web enables it. "
                    "With VASTTRAFIK_* set: subscribe the OAuth app to Travel Planner v4 "
                    "or GET /positions returns 403 (900908)."
                )
            else:
                print(
                    "[open_data_live] Started. "
                    "Set VASTTRAFIK_CLIENT_ID and VASTTRAFIK_CLIENT_SECRET for live transit."
                )
        except Exception as e:
            print(f"[open_data_live] startup failed: {e}")

    def on_shutdown(self):
        try:
            if self._transit_svc:
                self._transit_svc.shutdown()
        except Exception:
            pass
        self._transit_svc = None
        self._air_svc = None
        if getattr(self, "_usd_sub", None):
            self._usd_sub = None
        if getattr(self, "_subs", None):
            self._subs.clear()
        print("[open_data_live] Extension shut down")
