"""Subscribes to web `wasdLookDelta` and forwards pixels to the look controller.

The stream runs with a free cursor, so the page holds pointer lock on
`#remote-video` and sends `movementX` / `movementY` on this event.
"""

from __future__ import annotations

from typing import Callable, Optional


class WasdLookWiring:
    def __init__(self, on_delta: Callable[[float, float], None]):
        self._on_delta = on_delta
        self._sub: Optional[object] = None

    def start(self) -> None:
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(carb.events.type_from_string("wasdLookDelta"), "wasdLookDelta")
            except Exception:
                pass

            def _on_wasd_look(evt):
                try:
                    payload = getattr(evt, "payload", None) or {}
                    self._on_delta(float(payload.get("dx", 0.0)), float(payload.get("dy", 0.0)))
                except Exception:
                    pass

            self._sub = ed.observe_event(
                observer_name="younite.usd_viewer_player_core_extension/wasdLookDelta",
                event_name="wasdLookDelta",
                on_event=_on_wasd_look,
                order=0,
            )
        except Exception as e:
            print(f"[player_core] wasdLookDelta subscription failed: {e}")
            self._sub = None

    def stop(self) -> None:
        self._sub = None
