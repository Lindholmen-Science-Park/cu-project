"""CMS NavMesh heal rebake policy — ``requestBake`` rows only.

All CMS placements default to ignore-bake (NavMeshVolume holes + session
``NavMeshExcludeAPI`` on coins). A dual-mode heal rebake runs on event change
only when the ``requestBake: true`` row-id set changes and at least one side
(old or new event) had such a row.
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
            return False

        rebake_needed = orchestrator.sync_request_bake_pool(row_ids)
        if rebake_needed:
            print(
                f"[interactions] cms bake policy: requestBake heal rebake "
                f"({len(row_ids)} row(s))"
            )
        return rebake_needed
    except Exception as exc:
        print(f"[interactions] cms bake policy sync failed: {exc}")
        return False
