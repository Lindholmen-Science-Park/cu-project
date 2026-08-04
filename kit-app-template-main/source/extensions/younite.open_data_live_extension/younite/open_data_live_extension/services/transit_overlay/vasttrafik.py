"""Västtrafik Travel Planner v4 API client helpers."""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .constants import (
    DEFAULT_CENTER,
    DEFAULT_RADIUS_KM_VASTTRAFIK,
    DEFAULT_TRAM_ROUTE_IDS_GOTHENBURG,
    TRAM_TRANSPORT_MODE_HINTS,
    VASTTRAFIK_PLANERA_BASE_DEFAULT,
    VASTTRAFIK_TOKEN_URL,
)
from .math_utils import bbox_from_center_radius_km, haversine_km, sanitize_token


def vasttrafik_env_creds_ok() -> bool:
    return bool(
        os.environ.get("VASTTRAFIK_CLIENT_ID", "").strip()
        and os.environ.get("VASTTRAFIK_CLIENT_SECRET", "").strip()
    )


def vasttrafik_api_error_detail(http_code: int, err_txt: str) -> str:
    """Turn Västtrafik fault JSON into a short message (often subscription-related)."""
    t = (err_txt or "").strip()
    if http_code == 403 and "900908" in t:
        return (
            "HTTP 403 fault 900908: your OAuth app is not allowed to call this API. "
            "In developer.vasttrafik.se open your **Application** and use **Prenumerera på API / "
            "Subscribe** to add **Travel Planner v4**, then request a new token (restart Kit)."
        )
    if http_code == 403 and "Resource forbidden" in t:
        return (
            "HTTP 403 Resource forbidden — confirm the app is subscribed to **Travel Planner v4** "
            "(same place you created client id/secret)."
        )
    one = t.replace("\n", " ")[:220]
    return f"HTTP {http_code} {one}" if one else f"HTTP {http_code}"


class TransitVasttrafikMixin:
    """OAuth token + /positions fetch and row parsing."""

    def _classify_is_tram_from(self, mode_hint: str, route_id: str) -> bool:
        m = (mode_hint or "").strip().lower()
        if m:
            return any(kw in m for kw in TRAM_TRANSPORT_MODE_HINTS)
        rid = (route_id or "").strip()
        return bool(rid) and rid in self._tram_route_ids

    def _vasttrafik_dev_extras(self, raw: Dict[str, Any], route_id: str, journey_name: str) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "line": (route_id or "")[:64],
            "journeyName": str(journey_name or "")[:120],
        }
        dir_ = raw.get("direction") if raw.get("direction") is not None else raw.get("Direction")
        if dir_ is not None and str(dir_).strip():
            out["direction"] = str(dir_).strip()[:80]
        st = raw.get("state") if raw.get("state") is not None else raw.get("State")
        if st is not None and str(st).strip():
            out["state"] = str(st).strip()[:48]
        delay = raw.get("delay") if raw.get("delay") is not None else raw.get("Delay")
        if delay is not None:
            try:
                out["delayMinutes"] = float(delay)
            except (TypeError, ValueError):
                pass
        return out

    def _credentials_ok(self) -> bool:
        return vasttrafik_env_creds_ok()

    def _status_hint(self) -> Optional[str]:
        if self._credentials_ok():
            return None
        return (
            "Add VASTTRAFIK_CLIENT_ID and VASTTRAFIK_CLIENT_SECRET, and subscribe the OAuth "
            "application to **Travel Planner v4** on developer.vasttrafik.se (otherwise /positions returns 403)."
        )

    def _ensure_vasttrafik_token_blocking(self, force: bool = False) -> str:
        now = time.time()
        if (
            not force
            and self._vt_access_token
            and now < self._vt_token_expires_at
        ):
            return self._vt_access_token
        cid = os.environ.get("VASTTRAFIK_CLIENT_ID", "").strip()
        sec = os.environ.get("VASTTRAFIK_CLIENT_SECRET", "").strip()
        if not cid or not sec:
            raise RuntimeError("missing_vasttrafik_credentials")
        basic = base64.b64encode(f"{cid}:{sec}".encode("utf-8")).decode("ascii")
        body = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode("utf-8")
        req = urllib.request.Request(
            VASTTRAFIK_TOKEN_URL,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": f"Basic {basic}",
                "Accept": "application/json",
            },
        )
        print("[transit_live] Västtrafik OAuth token request …")
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        tok = str(payload.get("access_token") or "").strip()
        if not tok:
            raise RuntimeError("vasttrafik_token_empty")
        exp_in = int(payload.get("expires_in") or 3600)
        self._vt_access_token = tok
        self._vt_token_expires_at = now + max(120.0, float(exp_in) - 90.0)
        print(f"[transit_live] Västtrafik token OK (expires_in≈{exp_in}s)")
        return tok

    def _vj_latlon(self, obj: Dict[str, Any]) -> tuple[Optional[float], Optional[float]]:
        lat = obj.get("latitude", obj.get("Latitude"))
        lon = obj.get("longitude", obj.get("Longitude"))
        try:
            if lat is None or lon is None:
                return None, None
            return float(lat), float(lon)
        except (TypeError, ValueError):
            return None, None

    def _vehicles_from_vasttrafik_rows(self, rows: List[Any]) -> List[Dict[str, Any]]:
        self._refresh_geo_filter_from_env()
        clat, clon = self._center_latlon
        scored: List[Tuple[float, str, str, Dict[str, Any]]] = []
        for i, raw in enumerate(rows):
            if not isinstance(raw, dict):
                continue
            lat, lon = self._vj_latlon(raw)
            if lat is None or lon is None:
                continue
            dist_km = haversine_km(clat, clon, lat, lon)
            if dist_km > self._radius_km:
                continue
            ref = raw.get("detailsReference") or raw.get("DetailsReference")
            name = raw.get("name") or raw.get("Name") or ""
            vid = str(ref or name or f"row{i}")[:96]
            sk = sanitize_token(vid)
            line = raw.get("line") or raw.get("Line")
            route_id = ""
            mode_hint = ""
            if isinstance(line, dict):
                route_id = str(
                    line.get("designation")
                    or line.get("Designation")
                    or line.get("name")
                    or line.get("Name")
                    or ""
                )
                for key in (
                    "transportMode",
                    "TransportMode",
                    "productCategory",
                    "ProductCategory",
                    "mode",
                    "Mode",
                ):
                    v = line.get(key)
                    if v:
                        mode_hint = str(v).strip()
                        if mode_hint:
                            break
            is_tram = self._classify_is_tram_from(mode_hint, route_id)
            dev_extras = self._vasttrafik_dev_extras(raw, route_id, str(name))
            if mode_hint:
                dev_extras["transportMode"] = mode_hint[:48]
            scored.append(
                (
                    dist_km,
                    sk,
                    vid,
                    {
                        "id": vid,
                        "lat": lat,
                        "lon": lon,
                        "bearing": None,
                        "route_id": route_id,
                        "is_tram": is_tram,
                        "dev": dev_extras,
                    },
                )
            )
        scored.sort(key=lambda t: t[0])
        by_id: Dict[str, Dict[str, Any]] = {}
        for _dist_km, sk, _vid, payload in scored:
            if sk in by_id:
                continue
            by_id[sk] = payload
            if len(by_id) >= self._max_vehicles:
                break
        out = list(by_id.values())
        if not out and len(rows) > 5 and not self._warned_radius_empty:
            self._warned_radius_empty = True
            print(
                f"[transit_live] Västtrafik returned {len(rows)} rows but none within "
                f"radius_km={self._radius_km} of center — try increasing TRANSIT_LIVE_RADIUS_KM."
            )
        if out:
            self._warned_radius_empty = False
        return out

    def _vasttrafik_positions_bbox_half_extent_km(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_VASTTRAFIK_BBOX_RADIUS_KM", "").strip()
        if raw:
            return max(0.5, float(raw))
        return max(0.5, min(float(self._radius_km), 2.5))

    def _fetch_parse_vasttrafik_blocking(self) -> List[Dict[str, Any]]:
        self._refresh_geo_filter_from_env()
        token = self._ensure_vasttrafik_token_blocking()
        planera = os.environ.get("VASTTRAFIK_PLANERA_BASE", VASTTRAFIK_PLANERA_BASE_DEFAULT).rstrip("/")
        bbox_km = self._vasttrafik_positions_bbox_half_extent_km()
        ll_lat, ll_lon, ur_lat, ur_lon = bbox_from_center_radius_km(
            self._center_latlon[0], self._center_latlon[1], bbox_km
        )
        print(
            f"[transit_live] Västtrafik /positions bbox half-extent_km={bbox_km:.2f} "
            f"(filter radius_km={self._radius_km:.2f})"
        )
        lim = min(200, max(1, self._max_vehicles))
        q = urllib.parse.urlencode(
            {
                "lowerLeftLat": f"{ll_lat:.6f}",
                "lowerLeftLong": f"{ll_lon:.6f}",
                "upperRightLat": f"{ur_lat:.6f}",
                "upperRightLong": f"{ur_lon:.6f}",
                "limit": str(lim),
            }
        )
        url = f"{planera}/positions?{q}"
        headers: Dict[str, str] = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "GoteverseTransitLiveOverlay/0.1",
        }

        def _get_json(retry_on_401: bool) -> Any:
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    return json.loads(resp.read().decode("utf-8", errors="replace"))
            except urllib.error.HTTPError as e:
                if e.code == 401 and retry_on_401:
                    return None
                try:
                    err_txt = e.read().decode("utf-8", errors="replace")[:800]
                except Exception:
                    err_txt = ""
                detail = vasttrafik_api_error_detail(int(e.code), err_txt)
                print(f"[transit_live] Västtrafik /positions failed: {detail}")
                if int(e.code) == 403 and "900908" in err_txt:
                    raise RuntimeError(
                        "vasttrafik_403_not_subscribed (subscribe app to Travel Planner v4 on developer.vasttrafik.se)"
                    ) from e
                raise RuntimeError(f"vasttrafik_{detail}") from e

        data = _get_json(True)
        if data is None:
            token = self._ensure_vasttrafik_token_blocking(force=True)
            headers["Authorization"] = f"Bearer {token}"
            data = _get_json(False)
        rows = data
        if isinstance(data, dict):
            for key in ("results", "positions", "data", "value", "journeys"):
                v = data.get(key)
                if isinstance(v, list):
                    rows = v
                    break
            else:
                rows = []
        if not isinstance(rows, list):
            rows = []
        print(f"[transit_live] Västtrafik /positions → {len(rows)} journey rows (limit={lim})")
        return self._vehicles_from_vasttrafik_rows(rows)


def init_tram_route_ids_from_env() -> set[str]:
    raw_tram = os.environ.get("TRANSIT_LIVE_TRAM_ROUTE_IDS")
    if raw_tram is None:
        return set(DEFAULT_TRAM_ROUTE_IDS_GOTHENBURG)
    return {x.strip() for x in raw_tram.split(",") if x.strip()}


def radius_km_from_env_unset_default() -> float:
    raw = os.environ.get("TRANSIT_LIVE_RADIUS_KM")
    if raw is not None and str(raw).strip() != "":
        return float(raw)
    return DEFAULT_RADIUS_KM_VASTTRAFIK


def radius_km_from_env_refresh() -> float:
    raw = os.environ.get("TRANSIT_LIVE_RADIUS_KM")
    if raw is not None and str(raw).strip() != "":
        return float(raw)
    return DEFAULT_RADIUS_KM_VASTTRAFIK


def center_latlon_from_env() -> tuple[float, float]:
    clat = float(os.environ.get("TRANSIT_LIVE_CENTER_LAT", str(DEFAULT_CENTER[0])))
    clon = float(os.environ.get("TRANSIT_LIVE_CENTER_LON", str(DEFAULT_CENTER[1])))
    return (clat, clon)
