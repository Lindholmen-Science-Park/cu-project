"""Hooks for sibling extensions that need the dual-mode cache + rebake scheduler.

Populated by ``NavMeshRouteExtension`` after the bake orchestrator exists; cleared on
shutdown. Used by ``younite.navmesh_dev_overlays_extension`` (dev streaming only)
and ``younite.interactions_extension`` (CMS session placements + heal-rebake contributors).
"""
from __future__ import annotations

from typing import Any, Callable, Optional

_mode_cache: Optional[Any] = None
_schedule_rebake_if_idle: Optional[Callable[[], None]] = None
_bake_orchestrator: Optional[Any] = None
_cms_placed_handler: Optional[Callable[[bool], None]] = None
_cms_placed_pending: Optional[bool] = None


def set_navmesh_route_dev_hooks(mode_cache: Any, schedule_rebake_if_idle: Callable[[], None]) -> None:
    global _mode_cache, _schedule_rebake_if_idle
    _mode_cache = mode_cache
    _schedule_rebake_if_idle = schedule_rebake_if_idle


def set_bake_orchestrator(orchestrator: Any) -> None:
    global _bake_orchestrator
    _bake_orchestrator = orchestrator


def get_bake_orchestrator() -> Optional[Any]:
    return _bake_orchestrator


def clear_navmesh_route_dev_hooks() -> None:
    global _mode_cache, _schedule_rebake_if_idle, _bake_orchestrator
    _mode_cache = None
    _schedule_rebake_if_idle = None
    _bake_orchestrator = None


def get_navmesh_mode_cache_for_dev() -> Optional[Any]:
    return _mode_cache


def is_dual_mode_navmesh_ready() -> bool:
    """True when walking + wheelchair cached handles exist (post-initial dual bake)."""
    mode_cache = _mode_cache
    return mode_cache is not None and mode_cache.is_ready()


def schedule_navmesh_rebake_if_idle() -> None:
    """Request a dual-mode NavMesh rebake via the bake orchestrator.

    Sibling extensions (incidents, camera depth, maintenance bots) call this
    instead of dispatching Kit events. No-op until the CMS rich-media gate has
    cleared and no initial bake task is in flight.
    """
    fn = _schedule_rebake_if_idle
    if fn is None:
        return
    try:
        fn()
    except Exception as exc:
        print(f"[navmesh_route_bridge] schedule rebake failed: {exc}")


def set_cms_rich_media_placed_handler(handler: Optional[Callable[[bool], None]]) -> None:
    """Register the navmesh-side callback for CMS widget placement (or clear)."""
    global _cms_placed_handler, _cms_placed_pending
    _cms_placed_handler = handler
    pending = _cms_placed_pending
    _cms_placed_pending = None
    if handler is not None and pending is not None:
        try:
            handler(bool(pending))
        except Exception as exc:
            print(f"[navmesh_route_bridge] pending CMS placed handler failed: {exc}")


def notify_cms_rich_media_placed(*, rebake: bool = True) -> None:
    """CMS rich-media prims (or an empty selection) are on stage.

    ``rebake=False`` unblocks the initial bake / view-transition overlay without a
    heal dual-mode bake when the mesh is already current (ignore-only event swap,
    or orchestrator not ready yet on first apply).
    """
    global _cms_placed_pending
    handler = _cms_placed_handler
    if handler is None:
        _cms_placed_pending = bool(rebake)
        return
    try:
        handler(bool(rebake))
    except Exception as exc:
        print(f"[navmesh_route_bridge] CMS placed notify failed: {exc}")
