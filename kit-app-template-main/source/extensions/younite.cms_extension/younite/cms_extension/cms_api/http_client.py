"""Minimal JSON HTTP GET helper for the CMS API."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional


class CmsHttpError(Exception):
    """Raised when a CMS HTTP request fails."""

    def __init__(self, message: str, *, status: Optional[int] = None, url: str = ""):
        super().__init__(message)
        self.status = status
        self.url = url


def get_json(
    url: str,
    *,
    timeout_sec: float = 30.0,
    headers: Optional[Dict[str, str]] = None,
) -> Any:
    """Perform a GET request and decode the JSON response body."""
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", **(headers or {})},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        detail = body.strip() or str(exc.reason or exc)
        raise CmsHttpError(
            f"HTTP {exc.code}: {detail}",
            status=int(exc.code),
            url=url,
        ) from exc
    except urllib.error.URLError as exc:
        raise CmsHttpError(f"Network error: {exc.reason}", url=url) from exc

    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise CmsHttpError(f"Invalid JSON response: {exc}", url=url) from exc


def join_url(base_url: str, path: str, *, query: Optional[Dict[str, str]] = None) -> str:
    base = str(base_url or "").rstrip("/")
    suffix = str(path or "").lstrip("/")
    url = f"{base}/{suffix}" if suffix else base
    if query:
        filtered = {k: v for k, v in query.items() if v is not None and str(v) != ""}
        if filtered:
            url = f"{url}?{urllib.parse.urlencode(filtered)}"
    return url
