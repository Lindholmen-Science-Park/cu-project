"""Typed CMS API endpoints: events list/detail and signed upload URLs."""
from __future__ import annotations

import json
from typing import Any, Dict, List

from .http_client import get_json, join_url
from .settings import CmsApiSettings


def _log_avatar_rows(payload: Dict[str, Any]) -> None:
    """Dump each ``kind: avatar`` row only — chat lives on that row, not a sibling kind."""
    rows = payload.get("data") if isinstance(payload.get("data"), list) else []
    avatars = [
        row for row in rows
        if isinstance(row, dict) and str(row.get("kind") or "").strip().lower() == "avatar"
    ]
    if not avatars:
        print("[cms] avatar: none in this event")
        return
    for row in avatars:
        try:
            body = json.dumps(row, indent=2, ensure_ascii=False, default=str)
        except Exception:
            body = repr(row)
        print(f"[cms] kind=avatar:\n{body}")


class CmsApiClient:
    """Thin wrapper around the CMS REST API."""

    def __init__(self, settings: CmsApiSettings):
        self._settings = settings

    @property
    def base_url(self) -> str:
        return self._settings.base_url

    @property
    def enabled(self) -> bool:
        return bool(self._settings.enabled)

    def list_events(self, *, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        url = join_url(
            self._settings.base_url,
            "events",
            query={"limit": str(max(1, int(limit))), "offset": str(max(0, int(offset)))},
        )
        payload = get_json(url, timeout_sec=self._settings.timeout_sec)
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        if isinstance(payload, dict):
            items = payload.get("items")
            if isinstance(items, list):
                return [row for row in items if isinstance(row, dict)]
        return []

    def get_event(self, event_id: str) -> Dict[str, Any]:
        event_id = str(event_id or "").strip()
        if not event_id:
            raise ValueError("event_id is required")
        url = join_url(self._settings.base_url, f"events/{event_id}")
        payload = get_json(url, timeout_sec=self._settings.timeout_sec)
        if not isinstance(payload, dict):
            raise ValueError("CMS event response must be a JSON object")
        _log_avatar_rows(payload)
        return payload

    def get_signed_url(self, object_key: str) -> Dict[str, Any]:
        """Resolve a private S3 object key to a temporary HTTPS URL."""
        key = str(object_key or "").strip()
        if not key:
            raise ValueError("object_key is required")
        url = join_url(
            self._settings.base_url,
            "uploads/signed-url",
            query={"key": key},
        )
        payload = get_json(url, timeout_sec=self._settings.timeout_sec)
        if not isinstance(payload, dict):
            raise ValueError("signed-url response must be a JSON object")
        return payload
