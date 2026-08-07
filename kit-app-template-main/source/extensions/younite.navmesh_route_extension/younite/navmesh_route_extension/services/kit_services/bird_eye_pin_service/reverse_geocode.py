"""Nominatim reverse geocode for bird-eye OSM pin labels (street + house number).

Public instance — identify the app (User-Agent), ≤1 req/s, no bulk use.
Attribution: © OpenStreetMap contributors (ODbL).
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional, Tuple

_NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
_USER_AGENT = "GoteverseBirdEyePin/1.0 (younite; research digital twin)"
_TIMEOUT_S = 4.0
# Public Nominatim usage policy: ≤1 request/second.
_MIN_INTERVAL_S = 1.05

_ROAD_KEYS = (
    "road",
    "pedestrian",
    "footway",
    "path",
    "cycleway",
    "square",
    "place",
)
_AREA_FALLBACK_KEYS = (
    "neighbourhood",
    "suburb",
    "city_district",
    "quarter",
)

_last_request_mono: float = 0.0


def reverse_geocode_street_label(
    world: Tuple[float, float, float],
) -> Optional[str]:
    """Return ``\"Street 12\"`` (or street / area only) for a scene-world pin, or None."""
    latlon = _world_to_latlon(world)
    if latlon is None:
        return None
    raw = _nominatim_reverse(latlon[0], latlon[1])
    if not raw:
        return None
    return _format_address(raw.get("address") or {})


def _world_to_latlon(world: Tuple[float, float, float]) -> Optional[Tuple[float, float]]:
    try:
        from younite.usd_viewer_stage_core_extension import get_geo_coordinate_service

        geo = get_geo_coordinate_service()
        if geo is None or not geo.ready:
            return None
        ll = geo.usd_to_latlon(float(world[0]), float(world[1]), float(world[2]))
        if not ll:
            return None
        return (float(ll[0]), float(ll[1]))
    except Exception as e:
        print(f"[bird_eye_pin] usd_to_latlon failed: {e}")
        return None


def _throttle() -> None:
    global _last_request_mono
    wait = _MIN_INTERVAL_S - (time.monotonic() - _last_request_mono)
    if wait > 0:
        time.sleep(wait)


def _mark_request() -> None:
    global _last_request_mono
    _last_request_mono = time.monotonic()


def _nominatim_reverse(lat: float, lon: float) -> Optional[dict[str, Any]]:
    _throttle()
    query = urllib.parse.urlencode(
        {
            "lat": f"{lat:.7f}",
            "lon": f"{lon:.7f}",
            "format": "json",
            "addressdetails": "1",
            "zoom": "18",
        }
    )
    req = urllib.request.Request(
        f"{_NOMINATIM_URL}?{query}",
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "application/json",
            "Accept-Language": "sv,en",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data if isinstance(data, dict) else None
    except urllib.error.HTTPError as e:
        print(f"[bird_eye_pin] Nominatim HTTP {e.code}: {e.reason}")
        return None
    except Exception as e:
        print(f"[bird_eye_pin] Nominatim reverse failed: {e}")
        return None
    finally:
        _mark_request()


def _format_address(addr: Any) -> Optional[str]:
    if not isinstance(addr, dict):
        return None
    road = _first_tag(addr, _ROAD_KEYS)
    house = _str_tag(addr, "house_number")
    if road and house:
        return f"{road} {house}"
    if road:
        return road
    return _first_tag(addr, _AREA_FALLBACK_KEYS)


def _first_tag(addr: dict[str, Any], keys: tuple[str, ...]) -> Optional[str]:
    for key in keys:
        val = _str_tag(addr, key)
        if val:
            return val
    return None


def _str_tag(addr: dict[str, Any], key: str) -> Optional[str]:
    val = addr.get(key)
    if val is None:
        return None
    s = str(val).strip()
    return s[:120] if s else None
