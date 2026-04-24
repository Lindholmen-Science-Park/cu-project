import omni.ext


class TransitLiveOverlayExtension(omni.ext.IExt):
    """Dev-only live transit vehicles (Västtrafik Planera Resa v4 /positions) as USD cubes."""

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._usd_sub = None
        self._svc = None

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
                normalize_event_payload,
            )

            def _notify(payload):
                dispatch_to_events2("transitLiveOverlayStatus", payload)

            from .transit_overlay_service import TransitOverlayService, _vasttrafik_env_creds_ok

            self._svc = TransitOverlayService(on_status=_notify)

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_request(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                enabled = bool(payload.get("enabled", False))
                api_key = payload.get("apiKey") or payload.get("api_key")
                if self._svc:
                    st = self._svc.set_enabled(enabled, api_key_override=api_key)
                    print(f"[transit_live] overlay request enabled={enabled} -> {st}")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.transit_live_overlay_extension/request",
                    event_name="transitLiveOverlayRequest",
                    on_event=_on_request,
                    order=0,
                )
            )

            def _on_stage_event(e):
                try:
                    et = int(getattr(e, "type", 0))
                    from omni.usd import StageEventType

                    if et == int(StageEventType.CLOSED) or et == int(StageEventType.OPENED):
                        if self._svc:
                            self._svc.set_enabled(False)
                except Exception:
                    pass

            self._usd_sub = ed.observe_event(
                observer_name="younite.transit_live_overlay_extension/stage_events",
                event_name="omni.usd@stage_event",
                on_event=_on_stage_event,
                order=0,
            )

            async def _announce():
                from .transit_overlay_service import _vasttrafik_env_creds_ok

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
                _notify(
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

            import asyncio

            asyncio.ensure_future(_announce())

            if _vasttrafik_env_creds_ok():
                print(
                    "[transit_live] Extension started (disabled). "
                    "With VASTTRAFIK_* set: also **subscribe** the OAuth app to Travel Planner v4 "
                    "on developer.vasttrafik.se or GET /positions returns 403 (900908)."
                )
            else:
                print(
                    "[transit_live] Extension started (disabled). "
                    "Set VASTTRAFIK_CLIENT_ID and VASTTRAFIK_CLIENT_SECRET for Planera Resa v4 /positions."
                )
        except Exception as e:
            print(f"[transit_live] startup failed: {e}")

    def on_shutdown(self):
        try:
            if self._svc:
                self._svc.shutdown()
        except Exception:
            pass
        self._svc = None
        if getattr(self, "_usd_sub", None):
            self._usd_sub = None
        if getattr(self, "_subs", None):
            self._subs.clear()
        print("[transit_live] Extension shut down")
