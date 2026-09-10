"""Dev-only animation spikes. Not the AnimationRuntime service."""
from __future__ import annotations

import omni.ext

from . import spike
from .fabric_player import FabricClipPlayer, probe_fabric

_INBOUND = "devSkelJointSpike"
_OUTBOUND = "devSkelJointSpikeResult"


class AnimSkelJointSpikeExtension(omni.ext.IExt):
    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._fabric = FabricClipPlayer()
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import (
                register_outbound_events,
            )

            register_outbound_events([_OUTBOUND])
            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string(_INBOUND), _INBOUND
                )
            except Exception:
                pass
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.anim_skeljoint_spike_extension/inbound",
                    event_name=_INBOUND,
                    on_event=self._on_inbound,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.anim_skeljoint_spike_extension/update",
                    event_name=kit_app.GLOBAL_EVENT_UPDATE,
                    on_event=self._on_update,
                    order=0,
                )
            )
            print(
                f"{spike.LOG} ready. {_INBOUND} "
                "{ action: probe|playIdle|probeFabric|playFabricIdle|stop }"
            )
        except Exception as exc:
            print(f"{spike.LOG} startup failed: {exc}")

    def on_shutdown(self):
        try:
            self._fabric.stop()
        except Exception:
            pass
        try:
            spike.stop()
        except Exception:
            pass
        self._subs.clear()

    def _on_update(self, event) -> None:
        if not self._fabric.playing:
            return
        dt = 0.0
        try:
            payload = getattr(event, "payload", None) or {}
            if isinstance(payload, dict):
                dt = float(payload.get("dt", 0.0))
        except Exception:
            dt = 0.0
        self._fabric.tick(dt)

    def _on_inbound(self, evt) -> None:
        from younite.messaging_core_extension.message_utils import (
            dispatch_to_events2,
            normalize_event_payload,
        )

        payload = normalize_event_payload(getattr(evt, "payload", None) or {})
        action = str(payload.get("action") or "probe").strip()
        try:
            if action == "stop":
                result = self._fabric.stop()
            elif action in ("playFabricIdle", "fabricIdle", "fabric"):
                result = self._fabric.start_idle()
                if result.get("ok") is False and "retry" in str(result.get("message") or "").lower():
                    self._retry_after_compose("playFabricIdle")
            elif action == "probeFabric":
                result = probe_fabric()
            elif action in ("playIdle", "play", "idle"):
                result = spike.mount_and_try_idle()
                if result.get("ok") is False and "retry" in str(result.get("message") or "").lower():
                    self._retry_after_compose("playIdle")
            else:
                result = spike.probe()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            result = {"ok": False, "action": action, "message": str(exc)}
        dispatch_to_events2(_OUTBOUND, result)

    def _retry_after_compose(self, action: str) -> None:
        import asyncio

        import omni.kit.app as kit_app

        async def _retry():
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
            )

            app = kit_app.get_app()
            for _ in range(45):
                await app.next_update_async()
            if action == "playFabricIdle":
                retry = self._fabric.start_idle()
            else:
                retry = spike.mount_and_try_idle()
            dispatch_to_events2(_OUTBOUND, retry)

        asyncio.ensure_future(_retry())
