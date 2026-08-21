"""CMS NavMesh heal rebake policy — ``requestBake`` rows only.

All CMS placements default to ignore-bake (NavMeshVolume holes + session
``NavMeshExcludeAPI`` on coins). A dual-mode heal rebake runs on event change
only when the ``requestBake: true`` row-id set changes and at least one side
(old or new event) had such a row.

Call :func:`apply_cms_manifest_navmesh_sync` once after each CMS config apply.
"""
from __future__ import annotations

from typing import Optional, Set


def row_requests_bake(row: dict) -> bool:
    """True when a CMS row explicitly opts into NavMesh heal rebake."""
    if not isinstance(row, dict) or not row.get("enabled", True):
        return False
    return row.get("requestBake") is True


def classify_request_bake_row_ids_from_manifest(
    manifest: Optional[dict] = None,
) -> Set[str]:
    """CMS row ids with ``requestBake: true`` in the active manifest."""
    ids: Set[str] = set()
    try:
        if manifest is None:
            from younite.cms_extension.cms_api.runtime_manifest import (
                get_active_manifest,
            )

            manifest = get_active_manifest() or {}
        rows = manifest.get("data") or []
        if not isinstance(rows, list):
            return ids
        for row in rows:
            if not isinstance(row, dict) or not row_requests_bake(row):
                continue
            row_id = str(row.get("id") or "").strip()
            if row_id:
                ids.add(row_id)
    except Exception as exc:
        print(f"[interactions] cms bake policy: requestBake classify failed: {exc}")
    return ids


def sync_cms_request_bake_pool() -> bool:
    """Refresh orchestrator pool; return True when an event-change heal rebake is needed."""
    row_ids = classify_request_bake_row_ids_from_manifest()
    try:
        from younite.navmesh_route_extension.navmesh_route_bridge import (
            get_bake_orchestrator,
        )

        orchestrator = get_bake_orchestrator()
        if orchestrator is None:
            print("[interactions] cms bake policy: heal rebake=no (orchestrator not ready)")
            return False

        rebake_needed = orchestrator.sync_request_bake_pool(row_ids)
        print(
            f"[interactions] cms bake policy: heal rebake="
            f"{'yes' if rebake_needed else 'no'} (requestBake={len(row_ids)})"
        )
        return rebake_needed
    except Exception as exc:
        print(f"[interactions] cms bake policy sync failed: {exc}")
        return False


def should_author_cms_nav_exclusions(*, rebake_needed: bool) -> bool:
    """True when NavMeshVolume holes should be written to ``navigation_layer``."""
    if rebake_needed:
        return True
    try:
        from younite.navmesh_route_extension.navmesh_route_bridge import (
            is_dual_mode_navmesh_ready,
        )

        return not is_dual_mode_navmesh_ready()
    except Exception:
        return True


def apply_cms_manifest_navmesh_sync(icon_registry: Optional[dict]) -> None:
    """Sync CMS widget holes, refresh ``requestBake`` pool, notify navmesh gate."""
    from .cms_media_nav_exclusion import (
        rich_media_prim_paths_from_icon_registry,
        sync_cms_media_nav_exclusions,
    )
    from younite.navmesh_route_extension.navmesh_route_bridge import (
        notify_cms_rich_media_placed,
    )

    paths = rich_media_prim_paths_from_icon_registry(icon_registry)
    rebake_needed = sync_cms_request_bake_pool()
    author_volumes = should_author_cms_nav_exclusions(rebake_needed=rebake_needed)
    sync_cms_media_nav_exclusions(paths, author_volumes=author_volumes)
    notify_cms_rich_media_placed(rebake=rebake_needed)
