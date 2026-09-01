"""Normalize CMS list payloads into catalog entries for world state + web UI."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Union


CatalogEntry = Dict[str, Any]
CmsLocalizedName = Union[str, Dict[str, str]]


def normalize_event_name(value: Any, *, fallback: str) -> CmsLocalizedName:
    """Keep inline locale maps for the web; plain strings pass through."""
    if isinstance(value, dict):
        cleaned: Dict[str, str] = {}
        for key, raw in value.items():
            if not isinstance(raw, str):
                continue
            text = raw.strip()
            if text:
                cleaned[str(key).lower()] = text
        if cleaned:
            return cleaned
    if isinstance(value, str):
        text = value.strip()
        if text:
            return text
    return fallback


def pick_display_name(name: Any, *, locale: str = "en", fallback: str = "") -> str:
    """Single-line label for Kit logs (prefers ``locale``, then ``en``)."""
    if isinstance(name, dict):
        loc = str(locale or "en").split("-")[0].lower() or "en"
        for key in (loc, "en"):
            value = name.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        for value in name.values():
            if isinstance(value, str) and value.strip():
                return value.strip()
        return fallback
    if isinstance(name, str) and name.strip():
        return name.strip()
    return fallback


def normalize_event_catalog(events: List[Dict[str, Any]]) -> List[CatalogEntry]:
    """Return ``[{ id, name, default, enabled }, ...]`` from ``GET /events`` items."""
    out: List[CatalogEntry] = []
    seen: set[str] = set()
    for event in events:
        if not isinstance(event, dict):
            continue
        event_id = str(event.get("id") or "").strip()
        if not event_id or event_id in seen:
            continue
        name = normalize_event_name(event.get("name"), fallback=event_id)
        enabled_raw = event.get("enabled")
        enabled = enabled_raw is not False
        out.append(
            {
                "id": event_id,
                "name": name,
                "default": bool(event.get("default")),
                "enabled": enabled,
            }
        )
        seen.add(event_id)
    return out


def cms_events_for_world_state(catalog: List[CatalogEntry]) -> List[Dict[str, Any]]:
    """World-state payload for the Quick settings dropdown (id + localized name)."""
    rows: List[Dict[str, Any]] = []
    for entry in catalog:
        event_id = str(entry.get("id") or "").strip()
        if not event_id:
            continue
        rows.append(
            {
                "id": event_id,
                "name": entry.get("name") or event_id,
                "default": bool(entry.get("default")),
                "enabled": entry.get("enabled") is not False,
            }
        )
    return rows


def find_default_event_id(catalog: List[CatalogEntry]) -> Optional[str]:
    """First event with ``default: true``, if any."""
    defaults = [
        str(row.get("id") or "").strip()
        for row in catalog
        if row.get("default") and str(row.get("id") or "").strip()
    ]
    if len(defaults) > 1:
        print(
            f"[cms] multiple default events — using '{defaults[0]}' "
            f"({len(defaults)} marked default)"
        )
    return defaults[0] if defaults else None


def find_first_enabled_event_id(catalog: List[CatalogEntry]) -> Optional[str]:
    """First catalog row with ``enabled !== false``."""
    for row in catalog:
        if row.get("enabled") is False:
            continue
        event_id = str(row.get("id") or "").strip()
        if event_id:
            return event_id
    return None


def resolve_startup_event_id(catalog: List[CatalogEntry]) -> Optional[str]:
    """Kit-only boot selection (no web localStorage): default → first enabled → null."""
    return find_default_event_id(catalog) or find_first_enabled_event_id(catalog)
