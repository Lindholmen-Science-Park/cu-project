"""Typed CMS API endpoints: events list/detail and signed upload URLs."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .http_client import get_json, join_url
from .settings import CmsApiSettings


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
