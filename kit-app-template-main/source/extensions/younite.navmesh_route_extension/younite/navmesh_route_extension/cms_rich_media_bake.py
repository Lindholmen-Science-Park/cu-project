"""Gate the initial dual-mode bake on CMS session placements.

Interactions notifies via ``notify_cms_rich_media_placed`` after session-layer
assets (rich media today; more CMS kinds later) are on stage. Event-change
overlays wait for ``viewTransitionReady`` from this path.
"""
from __future__ import annotations

import asyncio
import os

CMS_RICH_MEDIA_WAIT_SEC = 45.0
STREAM_SETTLE_FRAMES = 4


def cms_api_enabled() -> bool:
    try:
        from younite.cms_extension.cms_api.settings import (
            resolve_cms_api_settings,
            skip_cms_session_mount,
        )

        settings = None
        try:
            import carb

            settings = carb.settings.get_settings()
        except Exception:
            settings = None
        if skip_cms_session_mount(settings):
            return False
        return resolve_cms_api_settings(settings).enabled
    except Exception:
        return bool(str(os.getenv("CMS_API_BASE_URL") or "").strip())


def install_cms_rich_media_bake_gate(ext) -> None:
    """Attach ready-event, generation counter, and placement handler on ``ext``."""
    from .navmesh_route_bridge import set_cms_rich_media_placed_handler

    ext._cms_media_ready = not cms_api_enabled()
    ext._cms_media_ready_event = asyncio.Event()
    ext._cms_update_gen = 0
    if ext._cms_media_ready:
        ext._cms_media_ready_event.set()
        print("[navmesh_route] CMS API off — initial bake will not wait for rich media")
        _dispatch_cms_bootstrap_ready()
    else:
        print("[navmesh_route] CMS API on — initial bake waits for rich-media placements")

    set_cms_rich_media_placed_handler(lambda rebake: _on_cms_rich_media_placed(ext, rebake))


def uninstall_cms_rich_media_bake_gate() -> None:
    from .navmesh_route_bridge import set_cms_rich_media_placed_handler

    set_cms_rich_media_placed_handler(None)


async def wait_for_cms_rich_media_if_needed(ext) -> None:
    """Block first-person navmesh prepare until CMS widgets are placed (or timeout)."""
    if getattr(ext, "_cms_media_ready", True):
        return
    print("[navmesh_route] waiting for CMS rich-media placements before bake...")
    try:
        await asyncio.wait_for(
            ext._cms_media_ready_event.wait(),
            timeout=CMS_RICH_MEDIA_WAIT_SEC,
        )
    except asyncio.TimeoutError:
        print(
            f"[navmesh_route] CMS rich-media wait timed out "
            f"({CMS_RICH_MEDIA_WAIT_SEC:.0f}s) — baking without it"
        )
        ext._cms_media_ready = True
        ext._cms_media_ready_event.set()


def _call_on_kit_loop(fn) -> None:
    try:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.call_soon_threadsafe(fn)
        else:
            fn()
    except Exception as exc:
        print(f"[navmesh_route] CMS placed handler schedule failed: {exc}")


async def _signal_view_transition(ext, gen: int, *, success: bool) -> None:
    if gen != ext._cms_update_gen:
        return
    try:
        import omni.kit.app as kit_app
        from younite.messaging_core_extension.message_utils import dispatch_to_events2

        for _ in range(STREAM_SETTLE_FRAMES):
            await kit_app.get_app().next_update_async()
        if gen != ext._cms_update_gen:
            return
        dispatch_to_events2(
            "viewTransitionReady",
            {"result": "success" if success else "error"},
        )
        _dispatch_cms_bootstrap_ready()
    except Exception as exc:
        print(f"[navmesh_route] CMS viewTransitionReady failed: {exc}")


def _dispatch_cms_bootstrap_ready() -> None:
    try:
        import carb.eventdispatcher as _ed

        _ed.get_eventdispatcher().dispatch_event("younite.cms.bootstrapReady", {"success": True})
    except Exception:
        pass


async def _rebake_then_signal(ext, gen: int) -> bool:
    ok = False
    try:
        ok = await ext._orchestrator.request_rebake()
    except Exception as exc:
        print(f"[navmesh_route] CMS rich-media rebake failed: {exc}")
    await _signal_view_transition(ext, gen, success=ok)
    return ok


def _on_cms_rich_media_placed(ext, rebake: bool) -> None:
    def _run() -> None:
        ext._cms_media_ready = True
        ext._cms_media_ready_event.set()
        # CMS API off (or skipSessionMount): player.ready already starts the
        # initial bake. ConfigLoader still notifies; do not start a second GPU job.
        if not cms_api_enabled():
            return
        ext._cms_update_gen += 1
        gen = ext._cms_update_gen
        if not rebake and ext._mode_cache.is_ready():
            asyncio.ensure_future(_signal_view_transition(ext, gen, success=True))
            return
        in_flight = ext._initial_bake_task is not None and not ext._initial_bake_task.done()
        if in_flight:
            print(
                "[navmesh_route] CMS placed notify skipped — dual-mode bake already in flight"
            )
            return
        print(
            "[navmesh_route] CMS rich-media placements ready — "
            f"{'rebaking' if ext._mode_cache.is_ready() else 'starting initial bake'}"
        )
        ext._initial_bake_task = asyncio.ensure_future(_rebake_then_signal(ext, gen))

    _call_on_kit_loop(_run)
