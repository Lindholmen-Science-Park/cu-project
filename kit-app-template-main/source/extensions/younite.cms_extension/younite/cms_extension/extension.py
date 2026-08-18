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
        except Exception as exc:
            print(f"[cms] subscribe failed: {exc}")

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
