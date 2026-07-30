"""HTTP client for the Gate AI CU Wayfinding API."""

from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

_DEFAULT_ROUTE_URL = "https://citylab.gate-ai.eu/wayfinding/api/route"
_LOG_TAG = "[external_wayfind]"


class WayfindingAPIError(Exception):
    """Raised when the external wayfinding API call fails."""

    def __init__(self, message: str, *, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


def _ssl_verify_enabled() -> bool:
    raw = os.getenv("GATE_WAYFINDING_SSL_VERIFY", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _ssl_context() -> ssl.SSLContext:
    """
    Kit's embedded Python on Windows often has no CA bundle (CERTIFICATE_VERIFY_FAILED).

    Order: respect GATE_WAYFINDING_SSL_VERIFY → certifi → GATE_WAYFINDING_CA_BUNDLE
    → system default.
    """
    if not _ssl_verify_enabled():
        print(f"{_LOG_TAG} SSL verification disabled (GATE_WAYFINDING_SSL_VERIFY)")
        return ssl._create_unverified_context()

    ctx = ssl.create_default_context()

    bundle = os.getenv("GATE_WAYFINDING_CA_BUNDLE", "").strip()
    if bundle and os.path.isfile(bundle):
        try:
            ctx.load_verify_locations(bundle)
            return ctx
        except Exception as exc:
            print(f"{_LOG_TAG} could not load GATE_WAYFINDING_CA_BUNDLE: {exc}")

    try:
        import certifi

        ctx.load_verify_locations(certifi.where())
        return ctx
    except ImportError:
        pass
    except Exception as exc:
        print(f"{_LOG_TAG} certifi load failed: {exc}")

    return ctx


def _route_url() -> str:
    return os.getenv("GATE_WAYFINDING_API_URL", _DEFAULT_ROUTE_URL).strip() or _DEFAULT_ROUTE_URL


def _api_key() -> str:
    return os.getenv("GATE_WAYFINDING_API_KEY", "").strip()


def _log_json(label: str, obj: Any, *, max_len: int = 12000) -> None:
    try:
        text = json.dumps(obj, indent=2, ensure_ascii=False)
    except Exception:
        text = repr(obj)
    if len(text) > max_len:
        text = text[:max_len] + f"\n… ({len(text) - max_len} chars truncated)"
    print(f"{_LOG_TAG} {label}:\n{text}")


def fetch_coordinate_route(
    start: Dict[str, float],
    destination: Dict[str, float],
    *,
    accessible_route: bool = False,
    prefer_elevator: bool = False,
    model: str = "enriched",
    timeout_sec: int = 30,
) -> Dict[str, Any]:
    """
    POST /wayfinding/api/route.

    ``start`` / ``destination`` use API convention: x=lon, y=lat, z=elevation (m).
    """
    key = _api_key()
    if not key:
        raise WayfindingAPIError(
            "GATE_WAYFINDING_API_KEY is not set — add it to the repo-root .env file"
        )

    body = {
        "start": start,
        "destination": destination,
        "options": {
            "accessibleRoute": bool(accessible_route),
            "preferElevator": bool(prefer_elevator),
        },
        "model": str(model or "enriched"),
    }
    _log_json("API request payload", body)
    payload = json.dumps(body).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-API-Key": key,
    }
    req = urllib.request.Request(_route_url(), data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec, context=_ssl_context()) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            pass
        raise WayfindingAPIError(
            f"HTTP {exc.code}: {detail or exc.reason}",
            status_code=int(exc.code),
        ) from exc
    except urllib.error.URLError as exc:
        raise WayfindingAPIError(f"Network error: {exc.reason}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise WayfindingAPIError(f"Invalid JSON response: {exc}") from exc

    _log_json("API response", data)

    if not isinstance(data, dict):
        raise WayfindingAPIError("Unexpected response shape (not an object)")

    waypoints = data.get("waypoints")
    if not isinstance(waypoints, list):
        raise WayfindingAPIError("Response missing waypoints array")

    print(
        f"{_LOG_TAG} API ok — {len(waypoints)} waypoints, "
        f"{data.get('distanceMeters')} m, "
        f"{data.get('estimatedDurationSeconds')} s"
    )
    return data
