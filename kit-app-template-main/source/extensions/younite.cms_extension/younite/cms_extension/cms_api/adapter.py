"""Adapt CMS API event payloads toward internal manifest ``{ data: [...] }`` rows."""
from __future__ import annotations

from typing import Any, Dict, List


def _adapt_placement_block(placement: dict) -> Dict[str, Any]:
    return {
        "mode": "transform",
        "position": placement.get("position") or [0, 0, 0],
        "rotationEulerDeg": placement.get("rotation") or placement.get("rotationEulerDeg") or [0, 0, 0],
        **({"offset": placement["offset"]} if isinstance(placement.get("offset"), list) else {}),
    }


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
            print(f"[cms] adapter: skipping data[{idx}] — missing row id")
            continue

        adapted_placement = _adapt_placement_block(placement)

        if kind == "toilet":
            icons_out: List[Dict[str, Any]] = []
            icons_raw = row.get("icons") if isinstance(row.get("icons"), list) else []
            for icon in icons_raw:
                if not isinstance(icon, dict):
                    continue
                icon_placement = icon.get("placement") if isinstance(icon.get("placement"), dict) else {}
                icons_out.append(
                    {
                        "type": str(icon.get("type") or "").strip(),
                        "placement": _adapt_placement_block(icon_placement),
                    }
                )
            toilet_row: Dict[str, Any] = {
                "id": row_id,
                "kind": kind,
                "enabled": bool(row.get("enabled", True)),
                "placement": adapted_placement,
            }
            if icons_out:
                toilet_row["icons"] = icons_out
            for key in (
                "name",
                "forMen",
                "forWomen",
                "isUnisex",
                "isAccessible",
                "hasChangingTable",
                "toiletSeats",
                "cleaningSchedule",
                "fee",
            ):
                if key in row:
                    toilet_row[key] = row[key]
            nested = row.get("metadata")
            if isinstance(nested, dict):
                toilet_row["metadata"] = nested
            out_rows.append(toilet_row)
            continue

        if kind == "kiosk":
            icons_out: List[Dict[str, Any]] = []
            icons_raw = row.get("icons") if isinstance(row.get("icons"), list) else []
            for icon in icons_raw:
                if not isinstance(icon, dict):
                    continue
                icon_placement = icon.get("placement") if isinstance(icon.get("placement"), dict) else {}
                icons_out.append(
                    {
                        "type": str(icon.get("type") or "").strip(),
                        "placement": _adapt_placement_block(icon_placement),
                    }
                )
            kiosk_row: Dict[str, Any] = {
                "id": row_id,
                "kind": kind,
                "enabled": bool(row.get("enabled", True)),
                "placement": adapted_placement,
            }
            if icons_out:
                kiosk_row["icons"] = icons_out
            nested = row.get("metadata")
            if isinstance(nested, dict):
                kiosk_row["metadata"] = nested
            out_rows.append(kiosk_row)
            continue

        if kind == "ticketOffice":
            icons_out: List[Dict[str, Any]] = []
            icons_raw = row.get("icons") if isinstance(row.get("icons"), list) else []
            for icon in icons_raw:
                if not isinstance(icon, dict):
                    continue
                icon_placement = icon.get("placement") if isinstance(icon.get("placement"), dict) else {}
                icons_out.append(
                    {
                        "type": str(icon.get("type") or "").strip(),
                        "placement": _adapt_placement_block(icon_placement),
                    }
                )
            ticket_office_row: Dict[str, Any] = {
                "id": row_id,
                "kind": kind,
                "enabled": bool(row.get("enabled", True)),
                "placement": adapted_placement,
            }
            if icons_out:
                ticket_office_row["icons"] = icons_out
            nested = row.get("metadata")
            if isinstance(nested, dict):
                ticket_office_row["metadata"] = nested
            out_rows.append(ticket_office_row)
            continue

        if kind == "emergencyExit":
            icons_out: List[Dict[str, Any]] = []
            icons_raw = row.get("icons") if isinstance(row.get("icons"), list) else []
            for icon in icons_raw:
                if not isinstance(icon, dict):
                    continue
                icon_placement = icon.get("placement") if isinstance(icon.get("placement"), dict) else {}
                icons_out.append(
                    {
                        "type": str(icon.get("type") or "").strip(),
                        "placement": _adapt_placement_block(icon_placement),
                    }
                )
            exit_row: Dict[str, Any] = {
                "id": row_id,
                "kind": kind,
                "enabled": bool(row.get("enabled", True)),
                "placement": adapted_placement,
            }
            if icons_out:
                exit_row["icons"] = icons_out
            nested = row.get("metadata")
            if isinstance(nested, dict):
                exit_row["metadata"] = nested
            out_rows.append(exit_row)
            continue

        if kind == "quietArea":
            icons_out: List[Dict[str, Any]] = []
            icons_raw = row.get("icons") if isinstance(row.get("icons"), list) else []
            for icon in icons_raw:
                if not isinstance(icon, dict):
                    continue
                icon_placement = icon.get("placement") if isinstance(icon.get("placement"), dict) else {}
                icons_out.append(
                    {
                        "type": str(icon.get("type") or "").strip(),
                        "placement": _adapt_placement_block(icon_placement),
                    }
                )
            quiet_row: Dict[str, Any] = {
                "id": row_id,
                "kind": kind,
                "enabled": bool(row.get("enabled", True)),
                "placement": adapted_placement,
            }
            if icons_out:
                quiet_row["icons"] = icons_out
            for key in ("name", "isAccessible", "cleaningSchedule", "fee"):
                if key in row:
                    quiet_row[key] = row[key]
            nested = row.get("metadata")
            if isinstance(nested, dict):
                quiet_row["metadata"] = nested
            out_rows.append(quiet_row)
            continue

        if kind == "environmentalSound":
            adapted_media: Dict[str, Any] = {}
            media_url = str(media.get("mediaUrl") or "").strip()
            if media_url:
                adapted_media["soundUrl"] = media_url
            env_row: Dict[str, Any] = {
                "id": row_id,
                "kind": kind,
                "enabled": bool(row.get("enabled", True)),
                "group": str(row.get("group") or "").strip(),
            }
            if row.get("volume") is not None:
                env_row["volume"] = row.get("volume")
            if adapted_media:
                env_row["media"] = adapted_media
            out_rows.append(env_row)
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
