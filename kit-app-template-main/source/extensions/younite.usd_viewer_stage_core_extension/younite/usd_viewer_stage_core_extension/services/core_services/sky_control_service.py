import asyncio


class SkyControlService:
    """Sky control handler with defer-until-stage-ready queueing."""

    def __init__(self, *, stage_manager, stage_readiness, track_task_cb):
        self._stage_manager = stage_manager
        self._stage_readiness = stage_readiness
        self._track_task = track_task_cb or (lambda t: t)

        self._subs = []
        self._pending_sky_controls = []
        self._sky_flush_task = None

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
            if getattr(self, "_sky_flush_task", None) is not None:
                try:
                    self._sky_flush_task.cancel()
                except Exception:
                    pass
        except Exception:
            pass
        self._sky_flush_task = None
        self._pending_sky_controls = []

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

    def _ensure_sky_flush_update(self):
        try:
            if self._sky_flush_task is not None:
                return

            async def _periodic_flush():
                while True:
                    await asyncio.sleep(0.1)
                    try:
                        if self._is_stage_ready():
                            self._try_flush_pending_sky_controls()
                            if not self._pending_sky_controls:
                                self._sky_flush_task = None
                                break
                    except Exception:
                        pass

            self._sky_flush_task = self._track_task(asyncio.ensure_future(_periodic_flush()))
        except Exception:
            pass

    def _try_flush_pending_sky_controls(self):
        if not self._stage_manager or not self._pending_sky_controls:
            return
        pending = self._pending_sky_controls
        self._pending_sky_controls = []
        for payload in pending:
            try:
                class _Evt:
                    def __init__(self, p):
                        self.payload = p
                self._stage_manager._on_sky_control(_Evt(payload))
            except Exception:
                pass

    def _on_sky_control(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            raw_payload = getattr(event, "payload", None) or {}
            payload = normalize_event_payload(raw_payload)

            if not self._is_stage_ready():
                self._pending_sky_controls.append(payload)
                self._ensure_sky_flush_update()
                return

            if self._pending_sky_controls:
                self._try_flush_pending_sky_controls()

            class PayloadWrapper:
                def __init__(self, p):
                    self.payload = p

            if self._stage_manager:
                self._stage_manager._on_sky_control(PayloadWrapper(payload))
        except Exception:
            pass

