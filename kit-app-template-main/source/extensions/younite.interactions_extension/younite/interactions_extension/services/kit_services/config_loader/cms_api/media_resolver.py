"""Resolve private CMS S3 object keys to temporary HTTPS URLs via ``/uploads/signed-url``."""
from __future__ import annotations

import copy
from typing import Any, Dict, Set

from .client import CmsApiClient


def _is_private_object_key(value: str) -> bool:
    raw = str(value or "").strip()
    if not raw:
        return False
    if raw.startswith("http://") or raw.startswith("https://"):
        return False
    return raw.startswith("media/") or raw.startswith("caption/")


def _collect_object_keys(manifest: Dict[str, Any]) -> Set[str]:
    keys: Set[str] = set()
    rows = manifest.get("data") if isinstance(manifest.get("data"), list) else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        media = row.get("media") if isinstance(row.get("media"), dict) else {}
        for field in ("soundUrl", "videoUrl", "mediaUrl"):
            value = media.get(field)
            if isinstance(value, str) and _is_private_object_key(value):
                keys.add(value.strip())
        captions = media.get("captionsUrl") or media.get("captionUrl")
        if isinstance(captions, str) and _is_private_object_key(captions):
            keys.add(captions.strip())
        elif isinstance(captions, dict):
            for value in captions.values():
                if isinstance(value, str) and _is_private_object_key(value):
                    keys.add(value.strip())
    return keys


def _resolve_keys(client: CmsApiClient, keys: Set[str]) -> Dict[str, str]:
    resolved: Dict[str, str] = {}
    for key in sorted(keys):
        try:
            payload = client.get_signed_url(key)
            url = str(payload.get("url") or "").strip()
            if url:
                resolved[key] = url
            else:
                print(f"[interactions][cms_api] signed-url empty for key '{key}'")
        except Exception as exc:
            print(f"[interactions][cms_api] signed-url failed for '{key}': {exc}")
    return resolved


def _replace_media_value(value: Any, lookup: Dict[str, str]) -> Any:
    if isinstance(value, str):
        key = value.strip()
        return lookup.get(key, value)
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for loc, raw in value.items():
            if isinstance(raw, str):
                k = raw.strip()
                out[str(loc)] = lookup.get(k, raw) if k else raw
            else:
                out[str(loc)] = raw
        return out
    return value


def resolve_manifest_media_urls(manifest: Dict[str, Any], client: CmsApiClient) -> Dict[str, Any]:
    """Return a copy of ``manifest`` with ``media/*`` / ``caption/*`` keys replaced by signed HTTPS URLs."""
    if not client.enabled:
        return manifest
    keys = _collect_object_keys(manifest)
    if not keys:
        return manifest
    lookup = _resolve_keys(client, keys)
    if not lookup:
        return manifest

    out = copy.deepcopy(manifest)
    rows = out.get("data") if isinstance(out.get("data"), list) else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        media = row.get("media")
        if not isinstance(media, dict):
            continue
        for field in ("soundUrl", "videoUrl", "mediaUrl", "captionsUrl", "captionUrl"):
            if field in media:
                media[field] = _replace_media_value(media.get(field), lookup)
    out["data"] = rows
    return out
