"""Sync heal-rebake contributor fingerprints from feature extensions."""
from __future__ import annotations

from typing import Iterable, Optional

from .navmesh_route_bridge import get_bake_orchestrator
from .services.kit_services.navmesh_bake_orchestrator.contributor_ids import (
    CONTRIBUTOR_CMS_EVENT_REBAKE,
)


def sync_heal_rebake_contributor(contributor_id: str, keys: Iterable[str]) -> bool:
    """Update one generic contributor; return True if heal rebake needed (set-diff rule)."""
    orchestrator = get_bake_orchestrator()
    if orchestrator is None:
        return False
    try:
        return bool(orchestrator.sync_heal_rebake_contributor(contributor_id, keys))
    except Exception as exc:
        print(f"[navmesh_heal] contributor sync failed ({contributor_id}): {exc}")
        return False


def sync_cms_event_heal_rebake_contributor(row_ids: Iterable[str]) -> bool:
    """CMS event apply: rebake when previous *or* new event had bake-request rows."""
    orchestrator = get_bake_orchestrator()
    if orchestrator is None:
        print("[interactions] cms bake policy: heal rebake=no (orchestrator not ready)")
        return False
    try:
        return bool(orchestrator.sync_cms_event_heal_rebake(row_ids))
    except Exception as exc:
        print(f"[navmesh_heal] CMS event rebake sync failed: {exc}")
        return False


def sync_all_heal_rebake_contributors(*, cms_row_ids: Optional[Iterable[str]] = None) -> bool:
    """CMS-only entry for manifest apply heal rebake (incidents excluded)."""
    if cms_row_ids is None:
        return False
    return sync_cms_event_heal_rebake_contributor(cms_row_ids)
