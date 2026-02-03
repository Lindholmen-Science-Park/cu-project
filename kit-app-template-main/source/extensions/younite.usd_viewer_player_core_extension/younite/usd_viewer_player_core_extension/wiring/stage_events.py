from __future__ import annotations

from typing import Any, Optional

from ..runtime.player_runtime_state import reset_runtime_state


class StageEventWiring:
    """Wires Kit stage OPENED/CLOSED events to runtime state reset."""

    def __init__(self, host: Any):
        self._h = host
        self._stage_subscription: Optional[Any] = None

    def start(self) -> None:
        try:
            import omni.usd

            usd_context = omni.usd.get_context()
            self._stage_subscription = usd_context.get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event, name="PlayerCore Stage Event Watcher"
            )
        except Exception as e:
            print(f"[player_core] Failed to subscribe stage events: {e}")
            self._stage_subscription = None

    def stop(self) -> None:
        try:
            sub = getattr(self, "_stage_subscription", None)
            if sub is not None and hasattr(sub, "unsubscribe"):
                sub.unsubscribe()
        except Exception:
            pass
        self._stage_subscription = None

    def _on_stage_event(self, event) -> None:
        """Handle Kit stage events to support scene switching."""
        try:
            import omni.usd

            event_type = event.type if hasattr(event, "type") else None
            if event_type is None:
                return

            if event_type == int(omni.usd.StageEventType.CLOSED):
                print("[player_core] [STAGE] Stage CLOSED -> resetting player state")
                reset_runtime_state(self._h)
                try:
                    pls = getattr(self._h, "_player_location_service", None)
                    if pls and hasattr(pls, "reset"):
                        pls.reset()
                except Exception:
                    pass

            if event_type == int(omni.usd.StageEventType.OPENED):
                print("[player_core] [STAGE] Stage OPENED -> ensuring fresh init on readyForPlayer")
                reset_runtime_state(self._h)
                try:
                    pls = getattr(self._h, "_player_location_service", None)
                    if pls and hasattr(pls, "reset"):
                        pls.reset()
                except Exception:
                    pass
        except Exception:
            pass

