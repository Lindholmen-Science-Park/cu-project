"""Sync CMS ``kind: environmentalSound`` rows into the environmental sounds registry."""
from __future__ import annotations

from typing import Any, Dict, List

from .cms_environmental_sounds_registry import (
    clear_cms_environmental_sounds,
    set_cms_environmental_sounds,
)


def _resolve_media_file(media: dict) -> str:
    if not isinstance(media, dict):
        return ""
    for key in ("soundUrl", "mediaUrl", "file"):
        value = media.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def sync_cms_environmental_sounds_from_rows(rows: List[dict]) -> None:
    """Extract environmental bed overrides from manifest ``data[]`` and notify Kit listeners."""
    groups: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("kind") or "").strip() != "environmentalSound":
            continue
        if row.get("enabled") is False:
            continue
        group_id = str(row.get("group") or "").strip()
        if not group_id:
            print(
                f"[interactions] cms environmentalSound: skipping id={row.get('id')} — missing group"
            )
            continue
        media = row.get("media") if isinstance(row.get("media"), dict) else {}
        file_val = _resolve_media_file(media)
        if not file_val:
            print(
                f"[interactions] cms environmentalSound: skipping group={group_id!r} "
                f"id={row.get('id')} — missing media URL"
            )
            continue
        try:
            volume = float(row.get("volume", 1.0))
        except (TypeError, ValueError):
            volume = 1.0
        groups[group_id] = {"file": file_val, "volume": volume}

    if groups:
        set_cms_environmental_sounds(groups)
        print(
            f"[interactions] cms environmentalSound: {len(groups)} group(s) — "
            + ", ".join(sorted(groups.keys()))
        )
    else:
        clear_cms_environmental_sounds()
        print("[interactions] cms environmentalSound: none — beds disabled")

    _notify_environmental_sounds_changed()


def _notify_environmental_sounds_changed() -> None:
    try:
        from younite.messaging_core_extension.message_utils import dispatch_to_events2

        dispatch_to_events2("cmsEnvironmentalSoundsChanged", {})
    except Exception as exc:
        print(f"[interactions] cms environmentalSound notify failed: {exc}")
