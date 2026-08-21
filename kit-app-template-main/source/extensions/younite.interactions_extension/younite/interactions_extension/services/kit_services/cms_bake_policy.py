"""CMS NavMesh sync after manifest apply — CMS event heal rebake + placement gate.

Heal rebake on CMS event apply is **CMS-only** (incidents do not participate).
Rebake when the **previous or new** event had any row with an event-rebake opt-in
(``requestEventRebake`` / aliases). Neither side having opt-in rows → no heal rebake.

Call :func:`apply_cms_manifest_navmesh_sync` once after each CMS config apply.
"""
from __future__ import annotations

from typing import Optional, Set

from younite.cms_extension.cms_row_navmesh import (
    classify_event_rebake_row_ids,
    row_requests_event_rebake,
)


def row_requests_bake(row: dict) -> bool:
    """Backward-compatible alias for :func:`row_requests_event_rebake`."""
    return row_requests_event_rebake(row)


def classify_request_bake_row_ids_from_manifest(
    manifest: Optional[dict] = None,
) -> Set[str]:
    """CMS row ids that opt into NavMesh heal rebake on event change."""
    try:
        if manifest is None:
            from younite.cms_extension.cms_api.runtime_manifest import (
                get_active_manifest,
            )

            manifest = get_active_manifest() or {}
        rows = manifest.get("data") or []
        if not isinstance(rows, list):
            return set()
        return classify_event_rebake_row_ids(rows)
    except Exception as exc:
        print(f"[interactions] cms bake policy: event rebake classify failed: {exc}")
        return set()


def sync_cms_event_rebake_pool() -> bool:
    """Refresh CMS event-rebake contributor; rebake if prev or new event had opt-in rows."""
    row_ids = classify_request_bake_row_ids_from_manifest()
    try:
        from younite.navmesh_route_extension.navmesh_heal_sync import (
            sync_cms_event_heal_rebake_contributor,
        )

        rebake_needed = sync_cms_event_heal_rebake_contributor(row_ids)
        print(
            f"[interactions] cms bake policy: heal rebake="
            f"{'yes' if rebake_needed else 'no'} "
            f"(cmsEventRebake={len(row_ids)})"
        )
        return rebake_needed
    except Exception as exc:
        print(f"[interactions] cms bake policy sync failed: {exc}")
        return False


def sync_cms_request_bake_pool() -> bool:
    """Backward-compatible alias for :func:`sync_cms_event_rebake_pool`."""
    return sync_cms_event_rebake_pool()


def apply_cms_manifest_navmesh_sync() -> None:
    """Purge legacy nav-layer holes, evaluate CMS event heal rebake, notify gate."""
    try:
        import omni.usd

        from .navmesh_exclude_volume import purge_cms_media_nav_exclusions
        from younite.navmesh_route_extension.navmesh_route_bridge import (
            notify_cms_rich_media_placed,
        )

        stage = omni.usd.get_context().get_stage()
        legacy_purged = 0
        if stage:
            legacy_purged = purge_cms_media_nav_exclusions(stage)

        rebake_needed = sync_cms_event_rebake_pool()
        if legacy_purged > 0:
            if not rebake_needed:
                print("[interactions] cms bake policy: heal rebake=yes (legacy hole purge)")
            rebake_needed = True
        notify_cms_rich_media_placed(rebake=rebake_needed)
    except Exception as exc:
        print(f"[interactions] cms manifest navmesh sync failed: {exc}")
