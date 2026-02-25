class SkyControlService:
    """Forwards skyControlRequest to stage manager when stage is ready. No queue/retry (like test_scene)."""

    def __init__(self, *, stage_manager, stage_readiness, track_task_cb):
        self._stage_manager = stage_manager
        self._stage_readiness = stage_readiness
        self._track_task = track_task_cb or (lambda t: t)
        self._subs = []

    def start(self):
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
                try:
                    self._subs.append(
                        ed.observe_event(
                            observer_name=f"younite.usd_viewer_stage_core_extension/{name}",
                            event_name=name,
                            on_event=handler,
                            order=0,
                        )
                    )
                except Exception:
                    pass

            _observe("skyControlRequest", self._on_sky_control)
        except Exception:
            pass

    def stop(self):
        try:
            for sub in getattr(self, "_subs", []) or []:
                try:
                    sub.unsubscribe()
                except Exception:
                    pass
        except Exception:
            pass
        self._subs = []

    def _is_stage_ready(self) -> bool:
        try:
            return bool(self._stage_readiness.is_stage_ready())
        except Exception:
            return False

    def _on_sky_control(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            raw_payload = getattr(event, "payload", None)
            if raw_payload is None and isinstance(event, (tuple, list)) and len(event) > 0 and isinstance(event[0], dict):
                raw_payload = event[0]
            elif raw_payload is None and isinstance(event, dict):
                raw_payload = event
            raw_payload = raw_payload or {}
            payload = normalize_event_payload(raw_payload)
            if not isinstance(payload, dict):
                return
            if not self._is_stage_ready():
                return
            class _Evt:
                def __init__(self, p):
                    self.payload = p
            self._stage_manager._on_sky_control(_Evt(payload))
        except Exception:
            pass
