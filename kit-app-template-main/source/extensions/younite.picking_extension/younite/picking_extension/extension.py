import omni.ext


class PickingExtension(omni.ext.IExt):
    """
    Intent-based picking:
    - listens to `younite.pick.request`
    - emits `younite.pick.response` with requestId+intent and hit info
    - also emits legacy `younite.pick.result` for backward compatibility

    Diagnostics: use print() (carb logs not reliably visible).
    """

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []

        # Init RTX raycast interface (fallback) and our raycast helper
        self._raycast_interface = None
        try:
            import omni.kit.raycast.query as rcq
            self._raycast_interface = rcq.acquire_raycast_query_interface()
            print("[picking] ✓ raycast interface acquired")
        except Exception as e:
            print(f"[picking] ⚠️ raycast interface not available: {e}")

        from .raycast_service import RaycastService
        self._raycast_service = RaycastService(self._raycast_interface)

        # Subscribe to events
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.picking_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            _observe("younite.pick.request", self._on_pick_request)
        except Exception as e:
            print(f"[picking] subscribe failed: {e}")

    def _on_pick_request(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            request_id = str(payload.get("requestId") or "")
            intent = str(payload.get("intent") or "")
            ndc_x = float(payload.get("ndcX", 0.0))
            ndc_y = float(payload.get("ndcY", 0.0))
            if not request_id:
                request_id = "missing_requestId"
            if not intent:
                # Robust default: if marker mode is enabled, treat clicks as marker intent
                try:
                    import carb.settings as carb_settings
                    s = carb_settings.get_settings()
                    if bool(s.get("/younite/markers/enabled")):
                        intent = "marker"
                except Exception:
                    pass
            if not intent:
                intent = "unknown"
            self._handle_pick(ndc_x, ndc_y, request_id=request_id, intent=intent)
        except Exception:
            pass

    def _handle_pick(self, ndc_x: float, ndc_y: float, *, request_id: str, intent: str):
        try:
            world_pos, normal = self._raycast_service.raycast_from_ndc(ndc_x, ndc_y)

            hit = None
            if world_pos:
                hit = {
                    "world": {"x": float(world_pos[0]), "y": float(world_pos[1]), "z": float(world_pos[2])},
                }
                if normal:
                    hit["normal"] = {"x": float(normal[0]), "y": float(normal[1]), "z": float(normal[2])}

            # Emit new contract
            try:
                import carb.eventdispatcher as _ed
                payload = {
                    "requestId": request_id,
                    "intent": intent,
                    "hit": hit,
                }
                # New response event
                _ed.get_eventdispatcher().dispatch_event("younite.pick.response", payload)
                # Legacy event (keep existing consumers working)
                _ed.get_eventdispatcher().dispatch_event("younite.pick.result", payload)
            except Exception:
                pass

        except Exception as e:
            print(f"[picking] pick handle error: {e}")

    def on_shutdown(self):
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []

