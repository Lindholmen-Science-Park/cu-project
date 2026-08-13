"""Adapt CMS API event payloads toward internal manifest ``{ data: [...] }`` rows."""
from __future__ import annotations

from typing import Any, Dict, List


def adapt_api_event_to_manifest(event: Dict[str, Any]) -> Dict[str, Any]:
    """Translate a CMS event object toward internal manifest ``{ data: [...] }`` shape."""
    rows = event.get("data") if isinstance(event.get("data"), list) else []
    out_rows: List[Dict[str, Any]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        kind = str(row.get("kind") or "").strip()
        media = row.get("media") if isinstance(row.get("media"), dict) else {}
        placement = row.get("placement") if isinstance(row.get("placement"), dict) else {}
        row_id = str(row.get("id") or "").strip()
        if not row_id:
            print(f"[interactions][cms_api] adapter: skipping data[{idx}] — missing row id")
            continue

        adapted_media: Dict[str, Any] = {}
        media_url = str(media.get("mediaUrl") or "").strip()
        caption_url = media.get("captionUrl")
        if kind == "spatialSound":
            if media_url:
                adapted_media["soundUrl"] = media_url
        elif kind in ("video360", "videobook"):
            if media_url:
                adapted_media["videoUrl"] = media_url
        if isinstance(caption_url, dict):
            cleaned: Dict[str, str] = {}
            for key, raw in caption_url.items():
                if isinstance(raw, str) and raw.strip():
                    cleaned[str(key).lower()] = raw.strip()
            if cleaned:
                adapted_media["captionsUrl"] = cleaned
        elif isinstance(caption_url, str) and caption_url.strip():
            adapted_media["captionsUrl"] = caption_url.strip()
        if isinstance(media.get("chapters"), list):
            adapted_media["chapters"] = media["chapters"]

        title = media.get("title")
        presentation: Dict[str, Any] = {}
        if isinstance(title, dict):
            strings = {"title": title}
            if kind == "spatialSound":
                strings["soundTitle"] = title
            elif kind == "video360":
                strings["videoTitle"] = title
            presentation["strings"] = strings

        adapted_placement = {
            "mode": "transform",
            "position": placement.get("position") or [0, 0, 0],
            "rotationEulerDeg": placement.get("rotation") or placement.get("rotationEulerDeg") or [0, 0, 0],
        }
        if isinstance(placement.get("offset"), list):
            adapted_placement["offset"] = placement["offset"]

        out_rows.append(
            {
                "id": row_id,
                "kind": kind,
                "enabled": bool(row.get("enabled", True)),
                "placement": adapted_placement,
                "media": adapted_media,
                "presentation": presentation,
            }
        )

    return {"data": out_rows}
