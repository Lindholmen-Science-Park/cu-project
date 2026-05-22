from __future__ import annotations

import math
import time
from typing import List, Optional, Tuple


class TouchLookHandler:
    """
    Consumes ``touchLookDelta`` events from the web side (touch-drag or
    mouse-drag on the stream viewport) and accumulates yaw/pitch deltas.

    Used alongside point-and-click navigation: a quick tap triggers a pick
    request (handled on the web side), while a hold-and-drag sends pixel
    deltas here for camera rotation.

    ``touchLookEnd`` (sent on pointer-up after a drag) arms exponential
    velocity decay so first-person look eases to a stop instead of snapping.
    """

    ACTIVE_TIMEOUT_S: float = 0.15  # drag "active" if a delta arrived within this window
    COAST_DECAY_PER_SEC: float = 22.5  # higher = faster stop (~1/3 prior coast length at 7.5)
    COAST_STOP_VEL: float = 0.35  # deg/s — below this, coast ends

    def __init__(self, *, sensitivity: float = 0.15):
        self._sensitivity = float(sensitivity)
        self._delta_yaw = 0.0
        self._delta_pitch = 0.0
        self._subs: List[object] = []
        self._last_delta_time: float = 0.0
        self._coast_vel_yaw: float = 0.0
        self._coast_vel_pitch: float = 0.0
        self._coast_armed: bool = False

    def start(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _register_alias(name: str) -> None:
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(name),
                        name,
                    )
                except Exception:
                    pass

            _register_alias("touchLookDelta")
            _register_alias("touchLookEnd")

            def _on_touch_look_delta(evt):
                try:
                    from younite.messaging_core_extension.message_utils import normalize_event_payload

                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    dx = float(payload.get("dx", 0.0))
                    dy = float(payload.get("dy", 0.0))
                    self._delta_yaw += -dx * self._sensitivity
                    self._delta_pitch += dy * self._sensitivity
                    self._last_delta_time = time.monotonic()
                    if abs(dx) > 1e-6 or abs(dy) > 1e-6:
                        self._coast_armed = False
                        self._coast_vel_yaw = 0.0
                        self._coast_vel_pitch = 0.0
                except Exception:
                    pass

            def _on_touch_look_end(_evt):
                self._coast_armed = True

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.usd_viewer_player_core_extension/touchLookDelta",
                    event_name="touchLookDelta",
                    on_event=_on_touch_look_delta,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.usd_viewer_player_core_extension/touchLookEnd",
                    event_name="touchLookEnd",
                    on_event=_on_touch_look_end,
                    order=0,
                )
            )
        except Exception as e:
            print(f"[player_core] touchLookDelta subscription failed: {e}")
            self._subs = []

    def stop(self) -> None:
        self._subs = []
        self._clear_coast()
        self._coast_armed = False

    def _clear_coast(self) -> None:
        self._coast_vel_yaw = 0.0
        self._coast_vel_pitch = 0.0

    def is_coasting(self) -> bool:
        return (
            self._coast_armed
            and (
                abs(self._coast_vel_yaw) > self.COAST_STOP_VEL
                or abs(self._coast_vel_pitch) > self.COAST_STOP_VEL
            )
        )

    def is_active(self) -> bool:
        """True while dragging or while release coast is still running."""
        if self._last_delta_time == 0.0:
            return self.is_coasting()
        dragging = (time.monotonic() - self._last_delta_time) < self.ACTIVE_TIMEOUT_S
        return dragging or self.is_coasting()

    def consume_delta(self) -> Tuple[float, float]:
        """
        Returns accumulated (yaw_delta, pitch_delta) and resets drag accumulators.
        Does not apply release coast — use for bird-eye pan only.
        """
        yaw = float(self._delta_yaw)
        pitch = float(self._delta_pitch)
        self._delta_yaw = 0.0
        self._delta_pitch = 0.0
        return yaw, pitch

    def tick(self, dt: float) -> Tuple[float, float]:
        """
        First-person look: drag deltas this frame plus optional post-release coast.
        """
        dt = max(float(dt or 0.0), 1.0 / 240.0)

        drag_yaw = float(self._delta_yaw)
        drag_pitch = float(self._delta_pitch)
        self._delta_yaw = 0.0
        self._delta_pitch = 0.0

        if abs(drag_yaw) > 1e-6 or abs(drag_pitch) > 1e-6:
            self._coast_vel_yaw = drag_yaw / dt
            self._coast_vel_pitch = drag_pitch / dt
            return drag_yaw, drag_pitch

        if not self._coast_armed or not self.is_coasting():
            return 0.0, 0.0

        coast_yaw = self._coast_vel_yaw * dt
        coast_pitch = self._coast_vel_pitch * dt
        decay = math.exp(-float(self.COAST_DECAY_PER_SEC) * dt)
        self._coast_vel_yaw *= decay
        self._coast_vel_pitch *= decay
        if abs(self._coast_vel_yaw) < self.COAST_STOP_VEL:
            self._coast_vel_yaw = 0.0
        if abs(self._coast_vel_pitch) < self.COAST_STOP_VEL:
            self._coast_vel_pitch = 0.0
        if not self.is_coasting():
            self._coast_armed = False
        return coast_yaw, coast_pitch
