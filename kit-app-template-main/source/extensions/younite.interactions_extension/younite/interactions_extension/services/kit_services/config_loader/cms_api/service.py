"""Background CMS event catalog + detail fetch for Quick settings."""
from __future__ import annotations

import json
import threading
from typing import Any, Dict, List, Optional

from .adapter import adapt_api_event_to_manifest, summarize_event_for_log
from .catalog import (
    CatalogEntry,
    cms_events_for_world_state,
    find_default_event_id,
    normalize_event_catalog,
    pick_display_name,
)
from .client import CmsApiClient
from .http_client import CmsHttpError
from .settings import resolve_cms_api_settings


class CmsContentApiService:
    """Load CMS event catalog at startup; fetch event detail on selection."""

    def __init__(self, settings=None):
        self._settings_obj = settings
        self._client = CmsApiClient(resolve_cms_api_settings(settings))
        self._lock = threading.Lock()
        self._catalog_thread: Optional[threading.Thread] = None
        self._fetch_thread: Optional[threading.Thread] = None
        self._catalog: List[CatalogEntry] = []
        self._selected_event_id: Optional[str] = None
        self._last_event: Optional[Dict[str, Any]] = None
        self._last_error: str = ""

        if self._client.enabled:
            print(f"[interactions][cms_api] ready — base URL {self._client.base_url}")
        else:
            print("[interactions][cms_api] disabled — set CMS_API_BASE_URL in repo-root .env")

    @property
    def catalog(self) -> List[CatalogEntry]:
        return list(self._catalog)

    def shutdown(self) -> None:
        with self._lock:
            self._catalog_thread = None
            self._fetch_thread = None

    def refresh_event_catalog(self) -> None:
        """Fetch ``GET /events`` once on a background thread and sync to web."""
        if not self._client.enabled:
            return
        with self._lock:
            if self._catalog_thread and self._catalog_thread.is_alive():
                return
            thread = threading.Thread(
                target=self._catalog_worker,
                name="cms-event-catalog",
                daemon=True,
            )
            self._catalog_thread = thread
            thread.start()

    def select_event(self, cms_event_id: Optional[str]) -> None:
        """Update selected event in world state and fetch its detail (log-only)."""
        event_id = str(cms_event_id or "").strip() or None
        self._publish_world_state(
            cms_events=cms_events_for_world_state(self._catalog),
            selected_cms_event_id=event_id,
        )

        with self._lock:
            if self._fetch_thread and self._fetch_thread.is_alive():
                print("[interactions][cms_api] fetch already in progress — ignoring selection")
                return
            self._selected_event_id = event_id
            self._last_error = ""
            thread = threading.Thread(
                target=self._fetch_worker,
                args=(event_id,),
                name="cms-event-fetch",
                daemon=True,
            )
            self._fetch_thread = thread
            thread.start()

    def _catalog_worker(self) -> None:
        try:
            events = self._client.list_events()
            catalog = normalize_event_catalog(events)
            self._catalog = catalog
            self._publish_world_state(
                cms_events=cms_events_for_world_state(catalog),
                selected_cms_event_id=self._selected_event_id,
            )
            labels = [
                pick_display_name(row.get("name"), fallback=str(row.get("id") or ""))
                for row in catalog
            ]
            print(
                f"[interactions][cms_api] catalog loaded — {len(catalog)} event(s): "
                + ", ".join(f"'{label}'" for label in labels)
            )

            default_id = find_default_event_id(catalog)
            if default_id and not self._selected_event_id:
                print(
                    f"[interactions][cms_api] default event '{default_id}' — "
                    "fetching detail and selecting"
                )
                self.select_event(default_id)
        except (CmsHttpError, ValueError) as exc:
            self._last_error = str(exc)
            print(f"[interactions][cms_api] catalog load failed: {exc}")
        except Exception as exc:
            self._last_error = str(exc)
            print(f"[interactions][cms_api] catalog load failed unexpectedly: {exc}")

    def _fetch_worker(self, cms_event_id: Optional[str]) -> None:
        if not self._client.enabled:
            self._last_error = "CMS API disabled"
            print(f"[interactions][cms_api] {self._last_error}")
            return

        if not cms_event_id:
            self._last_event = None
            print("[interactions][cms_api] event selection cleared")
            return

        try:
            event = self._client.get_event(cms_event_id)
            self._last_event = event
            manifest_preview = adapt_api_event_to_manifest(event)
            event_label = pick_display_name(
                event.get("name"),
                fallback=str(event.get("id") or cms_event_id),
            )
            print(
                f"[interactions][cms_api] fetched event '{event_label}' "
                f"(id={event.get('id')}, rows={len(manifest_preview.get('data') or [])})"
            )
            print(f"[interactions][cms_api] payload summary:\n{summarize_event_for_log(event)}")
            preview_rows = manifest_preview.get("data") or []
            print(
                "[interactions][cms_api] manifest preview (not applied yet):\n"
                f"{json.dumps({'data': preview_rows}, ensure_ascii=False, indent=2)}"
            )
        except (CmsHttpError, ValueError) as exc:
            self._last_error = str(exc)
            print(f"[interactions][cms_api] fetch failed: {exc}")
        except Exception as exc:
            self._last_error = str(exc)
            print(f"[interactions][cms_api] fetch failed unexpectedly: {exc}")

    @staticmethod
    def _publish_world_state(
        *,
        cms_events: List[Dict[str, Any]],
        selected_cms_event_id: Optional[str],
    ) -> None:
        try:
            from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
                get_world_state_sync_service,
            )

            svc = get_world_state_sync_service()
            if svc is None:
                return
            svc.set_many(
                {
                    "cmsEvents": list(cms_events),
                    "selectedCmsEventId": selected_cms_event_id,
                }
            )
        except Exception as exc:
            print(f"[interactions][cms_api] world state publish failed: {exc}")
