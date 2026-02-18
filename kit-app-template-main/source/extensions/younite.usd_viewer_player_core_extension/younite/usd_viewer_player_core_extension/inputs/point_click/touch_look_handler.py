from __future__ import annotations

import time
from typing import Optional, Tuple


class TouchLookHandler:
    """
    Consumes ``touchLookDelta`` events from the web side (touch-drag or
    mouse-drag on the stream viewport) and accumulates yaw/pitch deltas.

    Used alongside point-and-click navigation: a quick tap triggers a pick
    request (handled on the web side), while a hold-and-drag sends pixel
    deltas here for camera rotation.
    """

    ACTIVE_TIMEOUT_S: float = 0.15  # consider drag "active" if a delta arrived within this window

    def __init__(self, *, sensitivity: float = 0.15):
        self._sensitivity = float(sensitivity)
        self._delta_yaw = 0.0
        self._delta_pitch = 0.0
        self._sub: Optional[object] = None
        self._last_delta_time: float = 0.0

    def start(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("touchLookDelta"),
                    "touchLookDelta",
                )
            except Exception:
                pass

            def _on_touch_look_delta(evt):
                try:
                    from younite.messaging_core_extension.message_utils import normalize_event_payload

                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    dx = float(payload.get("dx", 0.0))
                    dy = float(payload.get("dy", 0.0))
                    self._delta_yaw += -dx * self._sensitivity
                    self._delta_pitch += dy * self._sensitivity
                    self._last_delta_time = time.monotonic()
                except Exception:
                    pass

            self._sub = ed.observe_event(
                observer_name="younite.usd_viewer_player_core_extension/touchLookDelta",
                event_name="touchLookDelta",
                on_event=_on_touch_look_delta,
                order=0,
            )
        except Exception as e:
            print(f"[player_core] touchLookDelta subscription failed: {e}")
            self._sub = None

    def stop(self) -> None:
        if self._sub is not None:
            try:
                self._sub.unsubscribe()
            except Exception:
                pass
            self._sub = None

    def is_active(self) -> bool:
        """True if the user is currently dragging (delta received within ACTIVE_TIMEOUT_S)."""
        if self._last_delta_time == 0.0:
            return False
        return (time.monotonic() - self._last_delta_time) < self.ACTIVE_TIMEOUT_S

    def consume_delta(self) -> Tuple[float, float]:
        """Returns accumulated (yaw_delta, pitch_delta) and resets."""
        yaw = float(self._delta_yaw)
        pitch = float(self._delta_pitch)
        self._delta_yaw = 0.0
        self._delta_pitch = 0.0
        return yaw, pitch
