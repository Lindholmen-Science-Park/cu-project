"""Adapt CMS API event payloads toward Goteverse manifest rows (fetch-only for now)."""
from __future__ import annotations

import json
from typing import Any, Dict, List


def summarize_event_for_log(event: Dict[str, Any]) -> str:
    """Return a compact, human-readable summary for Kit terminal logging."""
    rows = event.get("data") if isinstance(event.get("data"), list) else []
    summary_rows: List[Dict[str, Any]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        placement = row.get("placement") if isinstance(row.get("placement"), dict) else {}
        media = row.get("media") if isinstance(row.get("media"), dict) else {}
        summary_rows.append(
            {
                "index": idx,
                "id": row.get("id"),
                "kind": row.get("kind"),
                "enabled": row.get("enabled"),
                "placement": {
                    "position": placement.get("position"),
                    "rotation": placement.get("rotation"),
                    "offset": placement.get("offset"),
                },
                "media": {
                    "title": media.get("title"),
                    "mediaUrl": media.get("mediaUrl"),
                    "captionUrl": media.get("captionUrl"),
                    "chapterCount": len(media.get("chapters") or [])
                    if isinstance(media.get("chapters"), list)
                    else 0,
                },
            }
        )

    payload = {
        "id": event.get("id"),
        "name": event.get("name"),
        "venueId": event.get("venueId"),
        "updatedAt": event.get("updatedAt"),
        "rowCount": len(summary_rows),
        "rows": summary_rows,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def adapt_api_event_to_manifest(event: Dict[str, Any]) -> Dict[str, Any]:
    """Translate a CMS event object toward our manifest ``{ data: [...] }`` shape.

    Not wired into merge yet — kept here so Phase 6 can plug in normalization
    without reshaping the service layer.
    """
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
        if isinstance(caption_url, str) and caption_url.strip():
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
