"""Background CMS event catalog + detail fetch for Quick settings."""
from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

from .adapter import adapt_api_event_to_manifest
from .catalog import (
    CatalogEntry,
    cms_events_for_world_state,
    normalize_event_catalog,
    pick_display_name,
)
from .client import CmsApiClient
from .http_client import CmsHttpError
from .media_resolver import resolve_manifest_media_urls
from .runtime_manifest import (
    enable_api_manifest_mode,
    request_config_reload_on_main,
    set_active_manifest,
)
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
        self._select_gen: int = 0
        self._last_event: Optional[Dict[str, Any]] = None
        self._last_error: str = ""

        enable_api_manifest_mode(empty=True)
        if self._client.enabled:
            print(f"[cms] ready — base URL {self._client.base_url}")
        else:
            print("[cms] disabled — set CMS_API_BASE_URL in repo-root .env")

    @property
    def catalog(self) -> List[CatalogEntry]:
        return list(self._catalog)

    def shutdown(self) -> None:
        with self._lock:
            self._catalog_thread = None
            self._fetch_thread = None
        set_active_manifest({"data": []})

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
        """Update selected event in world state and fetch its detail for runtime merge."""
        event_id = str(cms_event_id or "").strip() or None
        self._publish_world_state(
            cms_events=cms_events_for_world_state(self._catalog),
            selected_cms_event_id=event_id,
        )
        self._sync_event_scene_layers(event_id)

        with self._lock:
            self._select_gen += 1
            gen = self._select_gen
            self._selected_event_id = event_id
            self._last_error = ""
            if self._fetch_thread and self._fetch_thread.is_alive():
                print(
                    "[cms] fetch in progress — will apply latest "
                    f"selection when the current request finishes (gen={gen})"
                )
                return
            self._start_fetch_locked(event_id, gen)

    def _selection_is_stale(self, gen: int) -> bool:
        with self._lock:
            return gen != self._select_gen

    def _start_fetch_locked(self, event_id: Optional[str], gen: int) -> None:
        thread = threading.Thread(
            target=self._fetch_worker,
            args=(event_id, gen),
            name="cms-event-fetch",
            daemon=True,
        )
        self._fetch_thread = thread
        thread.start()

    @staticmethod
    def _notify_cms_ready(*, rebake: bool) -> None:
        try:
            from younite.navmesh_route_extension.navmesh_route_bridge import (
                notify_cms_rich_media_placed,
            )

            notify_cms_rich_media_placed(rebake=rebake)
        except Exception as exc:
            print(f"[cms] cms ready notify failed: {exc}")

    def _catalog_worker(self) -> None:
        try:
            events = self._client.list_events()
            catalog = normalize_event_catalog(events)
            self._catalog = catalog
            self._publish_world_state(
                cms_events=cms_events_for_world_state(catalog),
                selected_cms_event_id=self._selected_event_id,
            )
            if self._selected_event_id:
                self._sync_event_scene_layers(self._selected_event_id)
            labels = [
                pick_display_name(row.get("name"), fallback=str(row.get("id") or ""))
                for row in catalog
            ]
            print(
                f"[cms] catalog loaded — {len(catalog)} event(s): "
                + ", ".join(f"'{label}'" for label in labels)
            )
        except (CmsHttpError, ValueError) as exc:
            self._last_error = str(exc)
            print(f"[cms] catalog load failed: {exc}")
        except Exception as exc:
            self._last_error = str(exc)
            print(f"[cms] catalog load failed unexpectedly: {exc}")

    def _fetch_worker(self, cms_event_id: Optional[str], gen: int) -> None:
        applied = False
        try:
            if not self._client.enabled:
                self._last_error = "CMS API disabled"
                print(f"[cms] {self._last_error}")
                return

            if self._selection_is_stale(gen):
                return

            if not cms_event_id:
                self._last_event = None
                self._apply_manifest({"data": []})
                applied = True
                print("[cms] event selection cleared — rich media unloaded")
                return

            try:
                event = self._client.get_event(cms_event_id)
                if self._selection_is_stale(gen):
                    return
                self._last_event = event
                manifest = adapt_api_event_to_manifest(event)
                manifest = resolve_manifest_media_urls(manifest, self._client)
                row_count = len(manifest.get("data") or [])
                event_label = pick_display_name(
                    event.get("name"),
                    fallback=str(event.get("id") or cms_event_id),
                )
                print(
                    f"[cms] fetched event '{event_label}' "
                    f"(id={event.get('id')}, rows={row_count})"
                )
                self._apply_manifest(manifest)
                applied = True
            except (CmsHttpError, ValueError) as exc:
                self._last_error = str(exc)
                print(f"[cms] fetch failed: {exc}")
            except Exception as exc:
                self._last_error = str(exc)
                print(f"[cms] fetch failed unexpectedly: {exc}")
        finally:
            chain = False
            with self._lock:
                if self._select_gen != gen:
                    chain = True
                    print(
                        "[cms] starting fetch for superseded "
                        f"selection (gen={self._select_gen})"
                    )
                    self._start_fetch_locked(self._selected_event_id, self._select_gen)
                else:
                    self._fetch_thread = None
            if not chain and not applied:
                self._notify_cms_ready(rebake=False)

    def _apply_manifest(self, manifest: Dict[str, Any]) -> None:
        set_active_manifest(manifest)
        # Never touch USD from cms-event-fetch — schedule reload on the Kit main thread.
        request_config_reload_on_main()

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
            print(f"[cms] world state publish failed: {exc}")

    def _sync_event_scene_layers(self, selected_event_id: Optional[str], *, force: bool = False) -> None:
        try:
            from ..event_scene_layers import sync_event_scene_layers

            sync_event_scene_layers(selected_event_id, self._catalog, force=force)
        except Exception as exc:
            print(f"[cms] event scene layer sync failed: {exc}")
