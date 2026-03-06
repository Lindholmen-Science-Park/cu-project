from __future__ import annotations

import omni.ext
import omni.usd
import carb

from .payload_orchestrator import PayloadOrchestrator


class PayloadOrchestratorExtension(omni.ext.IExt):

    def on_startup(self, ext_id: str) -> None:
        self._ext_id = ext_id
        self._orchestrator = PayloadOrchestrator()
        PayloadOrchestrator._instance = self._orchestrator

        self._stage_event_sub = (
            omni.usd.get_context()
            .get_stage_event_stream()
            .create_subscription_to_pop(self._on_stage_event, name="PayloadOrchestrator.StageEvent")
        )

        if omni.usd.get_context().get_stage():
            self._orchestrator.start(lambda: omni.usd.get_context().get_stage())

        carb.log_info("[PayloadOrchestratorExtension] Started")

    def on_shutdown(self) -> None:
        self._orchestrator.stop()
        PayloadOrchestrator._instance = None
        self._stage_event_sub = None
        carb.log_info("[PayloadOrchestratorExtension] Shutdown")

    def _on_stage_event(self, event) -> None:
        if event.type == int(omni.usd.StageEventType.OPENED):
            self._orchestrator.start(lambda: omni.usd.get_context().get_stage())
        elif event.type == int(omni.usd.StageEventType.CLOSED):
            self._orchestrator.stop()
