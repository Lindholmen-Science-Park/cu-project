"""
Tile Management Extension — entry point.

Listens for ``scene.loaded``, discovers city tile prims, then (when enabled)
manages them via distance culling in first-person and show-all in bird's-eye,
routed through the Payload Orchestrator.

No web UI toggle. Flip ``CULLING_ENABLED`` in ``tile_manager.py`` to activate.
"""

from __future__ import annotations

import omni.ext


class DistanceCullingExtension(omni.ext.IExt):

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._scene_loaded_sub = None
        self._manager = None

        self._subscribe_scene_loaded()
        self._try_bootstrap_if_stage_ready()

    def _subscribe_scene_loaded(self) -> None:
        try:
            import carb.eventdispatcher
            self._scene_loaded_sub = carb.eventdispatcher.get_eventdispatcher().observe_event(
                observer_name="younite.distance_culling_extension/scene_loaded",
                event_name="scene.loaded",
                on_event=self._on_scene_loaded,
                order=0,
            )
        except Exception:
            pass

    def _try_bootstrap_if_stage_ready(self) -> None:
        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if stage is not None:
                self._on_scene_loaded(None)
        except Exception:
            pass

    def _on_scene_loaded(self, _event) -> None:
        from .tile_manager import CULLING_ENABLED, TileManager

        if self._manager is not None and self._manager.is_running():
            return

        if self._manager is not None:
            self._manager.stop()
            self._manager = None

        if not CULLING_ENABLED:
            return

        self._manager = TileManager(
            player_location_service=self._get_player_location_service())
        if self._manager.discover() > 0:
            self._manager.start()

    @staticmethod
    def _get_player_location_service():
        try:
            from younite.usd_viewer_player_core_extension import extension as _pc
            instance = getattr(_pc, "_instance", None)
            if instance:
                return instance.get_player_location_service()
        except Exception:
            pass
        return None

    def on_shutdown(self):
        if self._manager:
            self._manager.stop()
            self._manager = None
        self._scene_loaded_sub = None
