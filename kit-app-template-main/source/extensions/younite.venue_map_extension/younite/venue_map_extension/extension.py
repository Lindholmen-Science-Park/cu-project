import omni.ext


class VenueMapExtension(omni.ext.IExt):
    """CU static venue map — restroom pin positions for the web schematic overlay."""

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []

        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
                normalize_event_payload,
                register_outbound_events,
            )

            from .venue_map_service import collect_restroom_venue_map_markers

            register_outbound_events(["venueMapMarkersResult"])

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.venue_map_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            def _on_venue_map_markers_request(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                _ = payload
                try:
                    origin_xz, markers = collect_restroom_venue_map_markers()
                    result: dict = {"markers": markers}
                    if origin_xz is not None:
                        result["originXz"] = origin_xz
                    dispatch_to_events2("venueMapMarkersResult", result)
                except Exception as exc:
                    print(f"[venue_map] venueMapMarkersRequest failed: {exc}")
                    try:
                        dispatch_to_events2("venueMapMarkersResult", {
                            "markers": [],
                            "error": str(exc),
                        })
                    except Exception:
                        pass

            _observe("venueMapMarkersRequest", _on_venue_map_markers_request)
        except Exception as e:
            print(f"[venue_map] subscribe failed: {e}")

    def on_shutdown(self):
        if getattr(self, "_subs", None) is not None:
            self._subs.clear()
