"""CmsExtension — CMS API client, event catalog, and manifest lifecycle."""
from __future__ import annotations

import omni.ext

_instance = None


def get_cms_api_service():
    """Return the live ``CmsContentApiService`` when the extension is running."""
    inst = _instance
    return getattr(inst, "_cms_api_service", None) if inst is not None else None


class CmsExtension(omni.ext.IExt):
    def on_startup(self, ext_id: str):
        global _instance
        _instance = self
        self._ext_id = ext_id
        self._subs: list = []
        self._settings = None
        self._cms_api_service = None

        try:
            import carb.settings as carb_settings

            self._settings = carb_settings.get_settings()
        except Exception:
            pass

        from .cms_api import CmsContentApiService

        self._cms_api_service = CmsContentApiService(settings=self._settings)
        self._cms_api_service.refresh_event_catalog()
        self._subscribe_events()

        try:
            print("[cms] extension started")
        except Exception:
            pass

    def on_shutdown(self):
        global _instance
        try:
            from .event_scene_layers import reset_event_scene_layer_cache

            reset_event_scene_layer_cache()
        except Exception:
            pass
        for sub in self._subs:
            try:
                sub = None
            except Exception:
                pass
        self._subs.clear()

        if getattr(self, "_cms_api_service", None):
            try:
                self._cms_api_service.shutdown()
            except Exception as exc:
                print(f"[cms] shutdown api: {exc}")
        self._cms_api_service = None
        self._settings = None
        _instance = None

    def _subscribe_events(self) -> None:
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(name), name
                    )
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.cms_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            _observe("cmsEventSelect", self._on_cms_event_select)
            self._subscribe_stage_events()
            self._subscribe_pre_scene_loaded()
            self._subscribe_ui_ready()
        except Exception as exc:
            print(f"[cms] subscribe failed: {exc}")

    def _subscribe_ui_ready(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(carb.events.type_from_string("ui.ready"), "ui.ready")
            except Exception:
                pass
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.cms_extension/ui.ready",
                    event_name="ui.ready",
                    on_event=self._on_ui_ready,
                    order=0,
                )
            )
        except Exception as exc:
            print(f"[cms] ui.ready subscribe failed: {exc}")

    def _on_ui_ready(self, _event) -> None:
        """Start deferred event-scene clip from the beginning when the client connects."""
        try:
            from .event_clip_player import start_event_clip_for_client

            start_event_clip_for_client()
        except Exception as exc:
            print(f"[cms] event clip client start failed: {exc}")

    def _subscribe_pre_scene_loaded(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("younite.stage.preSceneLoaded"),
                    "younite.stage.preSceneLoaded",
                )
            except Exception:
                pass
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.cms_extension/preSceneLoaded",
                    event_name="younite.stage.preSceneLoaded",
                    on_event=self._on_pre_scene_loaded,
                    order=0,
                )
            )
        except Exception as exc:
            print(f"[cms] preSceneLoaded subscribe failed: {exc}")

    def _on_pre_scene_loaded(self, _event) -> None:
        """Mount event-scene payloads during boot before scene.loaded dismisses the overlay."""
        svc = self._cms_api_service
        if svc is None:
            return
        svc.schedule_event_scene_sync_for_current(force=True, reason="preSceneLoaded")

    def _subscribe_stage_events(self) -> None:
        try:
            import carb.eventdispatcher

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_stage_event(e):
                try:
                    from omni.usd import StageEventType

                    if int(getattr(e, "type", 0)) != int(StageEventType.OPENED):
                        return
                    from .event_scene_layers import reset_event_scene_layer_cache

                    reset_event_scene_layer_cache()
                    svc = self._cms_api_service
                    if svc is None:
                        return
                    svc.schedule_event_scene_sync_for_current(force=True, reason="stage.opened")
                except Exception as exc:
                    print(f"[cms] stage opened scene-layer sync failed: {exc}")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.cms_extension/stage_event",
                    event_name="omni.usd@stage_event",
                    on_event=_on_stage_event,
                    order=0,
                )
            )
        except Exception as exc:
            print(f"[cms] stage event subscribe failed: {exc}")

    def _on_cms_event_select(self, evt) -> None:
        try:
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
            )

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            cms_event_id = payload.get("cmsEventId")
            if cms_event_id is None and payload.get("quickEventId") == "none":
                cms_event_id = None
            elif cms_event_id is not None:
                cms_event_id = str(cms_event_id).strip() or None
            else:
                cms_event_id = str(payload.get("eventId") or "").strip() or None

            svc = self._cms_api_service
            if svc is None:
                print("[cms] cmsEventSelect — service unavailable")
                return
            svc.select_event(cms_event_id)
        except Exception as exc:
            print(f"[cms] cmsEventSelect handler failed: {exc}")
