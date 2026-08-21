"""CMS manifest row NavMesh / event-rebake flags (API contract until schema is final).

Rows opt in to a dual-mode **heal rebake** on CMS event change by setting one of
``CMS_EVENT_REBAKE_ROW_KEYS`` to ``true``. Missing keys, ``false``, or absent rows
mean no event-change rebake (default).

Future bake-affecting 3D assets on ``/World/CmsPlacements/*`` should use the same
session mount + pick-collider tree (``session_cms_placement.mount_cms_session_asset``)
and set an event-rebake flag when placement changes must refresh the NavMesh bake.
"""
from __future__ import annotations

from typing import Dict, Iterable, Optional, Set

# Suggested canonical CMS API name (TBD). Earlier aliases remain accepted.
CMS_EVENT_REBAKE_ROW_KEYS: tuple[str, ...] = (
    "requestEventRebake",
    "requestBake",
    "requireBake",
)


def row_event_rebake_key(row: dict) -> Optional[str]:
    """Return the first present event-rebake key on ``row``, or ``None``."""
    if not isinstance(row, dict):
        return None
    for key in CMS_EVENT_REBAKE_ROW_KEYS:
        if key in row:
            return key
    return None


def row_requests_event_rebake(row: dict) -> bool:
    """True when a CMS row explicitly opts into NavMesh heal rebake on event change."""
    if not isinstance(row, dict) or not row.get("enabled", True):
        return False
    key = row_event_rebake_key(row)
    if key is None:
        return False
    return row.get(key) is True


def copy_event_rebake_fields(source: dict, target: dict) -> None:
    """Copy event-rebake flags from API row into adapted manifest row."""
    if not isinstance(source, dict) or not isinstance(target, dict):
        return
    for key in CMS_EVENT_REBAKE_ROW_KEYS:
        if key in source:
            target[key] = source[key]


def classify_event_rebake_row_ids(
    rows: Iterable[dict],
) -> Set[str]:
    """Row ids with an explicit event-rebake opt-in among ``rows``."""
    ids: Set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or not row_requests_event_rebake(row):
            continue
        row_id = str(row.get("id") or "").strip()
        if row_id:
            ids.add(row_id)
    return ids
