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
    resolve_startup_event_id,
)
from .client import CmsApiClient
from .http_client import CmsHttpError
from .media_resolver import resolve_manifest_media_urls
from .runtime_manifest import (
    enable_api_manifest_mode,
    request_config_reload_on_main,
    set_active_manifest,
)
from .settings import resolve_cms_api_settings, skip_cms_session_mount

# Allow payload orchestrator + skel bind to settle before declaring event-scene ready.
_BIND_SETTLE_FRAMES = 90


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
        self._event_scene_settle_task = None
        self._client_event_confirmed = False
        self._awaiting_client_event = False
        self._client_select_inflight = False
        self._join_hold_select_gen: Optional[int] = None

        enable_api_manifest_mode(empty=True)
        if skip_cms_session_mount():
            print("[cms] skipSessionMount=true — catalog only, no session placements")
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

    def note_late_join(self) -> bool:
        """Hold scene.loaded until the browser restores its CMS event.

        Kit auto-selects before any client exists. The first ``ui.ready`` must
        not dismiss the overlay until ``cmsEventSelect`` lands (same id is an
        ack; a different id remounts). Returns True when the hold is active.
        """
        if not self._client.enabled:
            return False
        with self._lock:
            if self._client_event_confirmed:
                return False
            self._awaiting_client_event = True
            self._join_hold_select_gen = self._select_gen
        return True

    def join_restore_remounted(self) -> bool:
        """True if the held late-join restore selected a different event (remount)."""
        with self._lock:
            baseline = self._join_hold_select_gen
            return baseline is not None and self._select_gen != baseline

    def confirm_client_event(self) -> None:
        """Browser sent ``cmsEventSelect`` (or the join-restore wait timed out)."""
        with self._lock:
            self._awaiting_client_event = False
            self._client_event_confirmed = True
            self._client_select_inflight = False

    def select_event(self, cms_event_id: Optional[str], *, from_client: bool = False) -> None:
        """Update selected event in world state and fetch its detail for runtime merge."""
        if from_client:
            with self._lock:
                self._awaiting_client_event = False
                self._client_event_confirmed = True
                self._client_select_inflight = True
        try:
            self._select_event_body(cms_event_id)
        finally:
            if from_client:
                with self._lock:
                    self._client_select_inflight = False

    def _select_event_body(self, cms_event_id: Optional[str]) -> None:
        if skip_cms_session_mount():
            event_id = str(cms_event_id or "").strip() or None
            with self._lock:
                if event_id == self._selected_event_id:
                    return
                self._selected_event_id = event_id
            print(
                f"[cms] skipSessionMount: ignore event detail mount "
                f"(catalog id={event_id!r})"
            )
            # Still ack the id so web restore does not retry.
            self._publish_world_state(
                cms_events=cms_events_for_world_state(self._catalog),
                selected_cms_event_id=event_id,
            )
            return
        event_id = str(cms_event_id or "").strip() or None
        with self._lock:
            fetch_alive = bool(self._fetch_thread and self._fetch_thread.is_alive())
            if (
                event_id == self._selected_event_id
                and self._last_event is not None
                and not fetch_alive
            ):
                self._publish_world_state(
                    cms_events=cms_events_for_world_state(self._catalog),
                    selected_cms_event_id=event_id,
                )
                if self._event_scene_bootstrap_pending(event_id):
                    self._schedule_event_scene_sync(force=False, reason="select_event(replay)")
                return
        self._publish_world_state(
            cms_events=cms_events_for_world_state(self._catalog),
            selected_cms_event_id=event_id,
        )

        with self._lock:
            self._select_gen += 1
            gen = self._select_gen
            self._selected_event_id = event_id
            self._last_error = ""
            fetch_deferred = bool(self._fetch_thread and self._fetch_thread.is_alive())
            if not fetch_deferred:
                self._start_fetch_locked(event_id, gen)

        self._schedule_event_scene_sync(force=True, reason="select_event", event_id=event_id)
        if fetch_deferred:
            print(
                "[cms] fetch in progress — will apply latest "
                f"selection when the current request finishes (gen={gen})"
            )

    def is_pre_lights_content_pending(self) -> bool:
        """True while catalog/fetch/manifest apply must finish before the IBL bake."""
        if not self._client.enabled:
            return False
        with self._lock:
            if self._catalog_thread and self._catalog_thread.is_alive():
                return True
            if self._fetch_thread and self._fetch_thread.is_alive():
                return True
            selected = self._selected_event_id
            catalog = list(self._catalog)
        try:
            from .runtime_manifest import peek_config_reload_pending

            if peek_config_reload_pending():
                return True
        except Exception:
            pass
        if selected is None and catalog and resolve_startup_event_id(catalog):
            return True
        return False

    def is_bootstrap_pending(self) -> bool:
        """True while startup/event fetch, config reload, or event-scene mount is in flight."""
        if not self._client.enabled:
            return False
        with self._lock:
            if self._awaiting_client_event or self._client_select_inflight:
                return True
            if self._fetch_thread and self._fetch_thread.is_alive():
                return True
            event_id = self._selected_event_id
            catalog = list(self._catalog)
        try:
            from .runtime_manifest import peek_config_reload_pending

            if peek_config_reload_pending():
                return True
        except Exception:
            pass
        if self._event_scene_settle_task is not None:
            return True
        return self._event_scene_bootstrap_pending(event_id, catalog)

    def _event_scene_bootstrap_pending(
        self,
        selected_event_id: Optional[str],
        catalog: Optional[List[CatalogEntry]] = None,
    ) -> bool:
        try:
            from ..event_scene_layers import event_scene_bootstrap_pending

            cat = catalog if catalog is not None else self._catalog
            return event_scene_bootstrap_pending(selected_event_id, cat)
        except Exception:
            return False

    def sync_event_scene_before_lights(self) -> None:
        """Mount the active event pack on this thread, before the UsdLux IBL bake."""
        with self._lock:
            event_id = self._selected_event_id
            catalog = list(self._catalog)
        if event_id is None and catalog:
            event_id = resolve_startup_event_id(catalog)
            if event_id:
                print(f"[cms] preLights — startup event '{event_id}' (selection not set yet)")
        self._sync_event_scene_layers(event_id, force=True)
        self._try_schedule_event_scene_settle(reason="preLights")

    def schedule_event_scene_sync_for_current(self, *, force: bool = False, reason: str = "") -> None:
        """Main-thread event-scene sync for the current CMS selection."""
        with self._lock:
            event_id = self._selected_event_id
        if event_id or force:
            self._schedule_event_scene_sync(force=force, reason=reason, event_id=event_id)

    def _schedule_event_scene_sync(
        self,
        *,
        force: bool = False,
        reason: str = "",
        event_id: Optional[str] = None,
    ) -> None:
        def _run() -> None:
            with self._lock:
                selected = event_id if event_id is not None else self._selected_event_id
            if not selected and not force:
                return
            self._sync_event_scene_layers(selected, force=force)
            self._try_schedule_event_scene_settle(reason=reason)

        self._schedule_on_main(_run)

    def _try_schedule_event_scene_settle(self, *, reason: str = "") -> None:
        """No-op unless called from the running Kit asyncio loop (main thread)."""
        try:
            import asyncio

            asyncio.get_running_loop()
        except RuntimeError:
            return
        self._schedule_event_scene_settle(reason=reason)

    def _schedule_event_scene_settle(self, *, reason: str = "") -> None:
        """Schedule settle coroutine on the Kit main loop (caller must be on main thread)."""
        prev = self._event_scene_settle_task
        if prev is not None:
            try:
                prev.cancel()
            except Exception:
                pass

        async def _settle() -> None:
            import omni.kit.app

            app = omni.kit.app.get_app()
            for _ in range(_BIND_SETTLE_FRAMES):
                await app.next_update_async()
            self._event_scene_settle_task = None
            if not self._event_scene_bootstrap_pending(self._selected_event_id):
                self._dispatch_event_scene_ready(reason=reason)

        try:
            import asyncio

            self._event_scene_settle_task = asyncio.ensure_future(_settle())
        except Exception as exc:
            print(f"[cms] event scene settle schedule failed: {exc}")

    @staticmethod
    def _dispatch_event_scene_ready(*, reason: str = "") -> None:
        try:
            import carb.eventdispatcher as _ed
            import omni.kit.app as kit_app
            import carb

            kit_app.register_event_alias(
                carb.events.type_from_string("younite.cms.eventSceneReady"),
                "younite.cms.eventSceneReady",
            )
            _ed.get_eventdispatcher().dispatch_event(
                "younite.cms.eventSceneReady",
                {"success": True, "reason": reason or ""},
            )
        except Exception:
            pass

    @staticmethod
    def _schedule_on_main(fn) -> None:
        try:
            import asyncio

            loop = asyncio.get_event_loop()
            loop.call_soon_threadsafe(fn)
            return
        except Exception:
            pass
        try:
            fn()
        except Exception:
            pass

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

    async def wait_until_join_restore_composed(self, app, *, timeout_sec: float = 25.0) -> None:
        """Hold until client ``cmsEventSelect`` applied and CMS/event payloads composed."""
        import time

        from ..startup_payload_ready import startup_meshes_still_loading

        quiet = 0
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            stage = None
            try:
                import omni.usd

                stage = omni.usd.get_context().get_stage()
            except Exception:
                stage = None
            busy = self.is_bootstrap_pending() or startup_meshes_still_loading(stage)
            if not busy:
                quiet += 1
                if quiet >= 8:
                    return
            else:
                quiet = 0
            await app.next_update_async()
        self.confirm_client_event()
        print("[cms] client CMS restore wait timed out")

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
                catalog_ready=True,
            )
            if self._selected_event_id:
                event_id = self._selected_event_id
                self._schedule_event_scene_sync(
                    force=False,
                    reason="catalog",
                    event_id=event_id,
                )
            labels = [
                pick_display_name(row.get("name"), fallback=str(row.get("id") or ""))
                for row in catalog
            ]
            print(
                f"[cms] catalog loaded — {len(catalog)} event(s): "
                + ", ".join(f"'{label}'" for label in labels)
            )
            if self._selected_event_id is None:
                self._schedule_startup_auto_select(catalog)
        except (CmsHttpError, ValueError) as exc:
            self._last_error = str(exc)
            print(f"[cms] catalog load failed: {exc}")
            self._publish_catalog_ready_even_if_empty()
        except Exception as exc:
            self._last_error = str(exc)
            print(f"[cms] catalog load failed unexpectedly: {exc}")
            self._publish_catalog_ready_even_if_empty()

    def _schedule_startup_auto_select(self, catalog: List[CatalogEntry]) -> None:
        """Pick default/first enabled event during Kit-only boot (no web client yet)."""

        def _run() -> None:
            if self._selected_event_id is not None:
                return
            with self._lock:
                # Web already joined: wait for cmsEventSelect (saved pref or first-visit default).
                # Auto-selecting the CMS default here races restore and can load the wrong event.
                if self._awaiting_client_event:
                    print(
                        "[cms] startup auto-select skipped — waiting for client cmsEventSelect"
                    )
                    return
            startup_id = resolve_startup_event_id(catalog)
            if startup_id:
                print(
                    f"[cms] startup auto-select '{startup_id}' (no client connected yet)"
                )
                self.select_event(startup_id)
            else:
                print("[cms] startup auto-select skipped — no enabled CMS events")
                self._notify_cms_ready(rebake=False)

        self._schedule_on_main(_run)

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

    def _publish_catalog_ready_even_if_empty(self) -> None:
        """Mark GET /events finished so web restore does not wait forever on failure."""
        self._publish_world_state(
            cms_events=cms_events_for_world_state(self._catalog),
            selected_cms_event_id=self._selected_event_id,
            catalog_ready=True,
        )

    @staticmethod
    def _publish_world_state(
        *,
        cms_events: List[Dict[str, Any]],
        selected_cms_event_id: Optional[str],
        catalog_ready: Optional[bool] = None,
    ) -> None:
        try:
            from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
                get_world_state_sync_service,
            )

            svc = get_world_state_sync_service()
            if svc is None:
                return
            payload = {
                "cmsEvents": list(cms_events),
                "selectedCmsEventId": selected_cms_event_id,
            }
            if catalog_ready is not None:
                payload["cmsCatalogReady"] = bool(catalog_ready)
            svc.set_many(payload)
        except Exception as exc:
            print(f"[cms] world state publish failed: {exc}")

    def _sync_event_scene_layers(self, selected_event_id: Optional[str], *, force: bool = False) -> None:
        try:
            from ..event_scene_layers import sync_event_scene_layers

            sync_event_scene_layers(selected_event_id, self._catalog, force=force)
        except Exception as exc:
            print(f"[cms] event scene layer sync failed: {exc}")
