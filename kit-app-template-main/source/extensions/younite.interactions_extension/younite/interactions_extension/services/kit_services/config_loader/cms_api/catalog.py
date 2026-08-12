"""Normalize CMS list/detail payloads into catalog entries for world state + web UI."""
from __future__ import annotations

from typing import Any, Dict, List


def normalize_event_catalog(events: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Return ``[{ id, name }, ...]`` for Quick settings dropdown labels."""
    out: List[Dict[str, str]] = []
    seen: set[str] = set()
    for event in events:
        if not isinstance(event, dict):
            continue
        event_id = str(event.get("id") or "").strip()
        if not event_id or event_id in seen:
            continue
        name = str(event.get("name") or event_id).strip() or event_id
        out.append({"id": event_id, "name": name})
        seen.add(event_id)
    return out
