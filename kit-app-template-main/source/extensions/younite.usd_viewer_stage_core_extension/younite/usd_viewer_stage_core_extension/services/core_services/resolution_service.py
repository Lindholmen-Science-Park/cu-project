MIN_RESOLUTION = (640, 360)
MAX_RESOLUTION = (1920, 1080)
WIDTH_ALIGNMENT = 32


def _clamp_even(value: float, min_value: int, max_value: int) -> int:
    clamped = int(round(value))
    clamped = max(min_value, min(max_value, clamped))
    return clamped if clamped % 2 == 0 else clamped - 1


def _clamp_width_aligned(value: float, min_value: int, max_value: int) -> int:
    clamped = int(round(value))
    clamped = max(min_value, min(max_value, clamped))
    return (clamped // WIDTH_ALIGNMENT) * WIDTH_ALIGNMENT


class ResolutionService:
    """Handles runtime resolution change requests."""

    def __init__(self, *, settings):
        self._settings = settings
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

            _observe("changeResolutionRequest", self._on_change_resolution_request)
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

    def _on_change_resolution_request(self, event):
        """
        Payload: { width: number, height: number }
        """
        try:
            if not self._settings:
                return
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            try:
                print(f"[resolution] request payload: {payload}")
            except Exception:
                pass
            width = float(payload.get("width", 0))
            height = float(payload.get("height", 0))
            if width <= 0 or height <= 0:
                try:
                    print(f"[resolution] ignored invalid size: {width}x{height}")
                except Exception:
                    pass
                return

            target_width = _clamp_width_aligned(width, MIN_RESOLUTION[0], MAX_RESOLUTION[0])
            target_height = _clamp_even(height, MIN_RESOLUTION[1], MAX_RESOLUTION[1])
            try:
                print(f"[resolution] apply {target_width}x{target_height}")
            except Exception:
                pass

            try:
                self._settings.set("/app/window/width", int(target_width))
                self._settings.set("/app/window/height", int(target_height))
                self._settings.set("/app/renderer/resolution/width", int(target_width))
                self._settings.set("/app/renderer/resolution/height", int(target_height))
            except Exception:
                pass

            try:
                import carb.eventdispatcher as _ed
                _ed.get_eventdispatcher().dispatch_event(
                    "changeResolutionConfirmation",
                    {
                        "result": "success",
                        "width": int(target_width),
                        "height": int(target_height),
                        "resolution": f"{int(target_width)}x{int(target_height)}",
                    },
                )
                try:
                    print(f"[resolution] confirmation sent: {target_width}x{target_height}")
                except Exception:
                    pass
            except Exception:
                pass
        except Exception:
            try:
                import carb.eventdispatcher as _ed
                _ed.get_eventdispatcher().dispatch_event(
                    "changeResolutionConfirmation",
                    {"result": "error", "error": "failed to change resolution"},
                )
            except Exception:
                pass
