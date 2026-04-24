"""
Live transit journey positions as USD cubes.

**Default: Västtrafik Travel Planner v4** — ``GET /positions`` with a bbox around
``TRANSIT_LIVE_CENTER_*`` using OAuth2 client credentials
(``VASTTRAFIK_CLIENT_ID`` / ``VASTTRAFIK_CLIENT_SECRET``). Suitable for Göteborg /
Skandinavium. See https://developer.vasttrafik.se/

Requires GeoCoordinateService (CesiumGeoreference on stage).

**Vertical placement:** When ``TRANSIT_LIVE_VEHICLE_Y_FROM_OSM`` is on (default), **Y** comes from
the nearest **OSM graph** node (same ``gothenburg_graph.json`` terrain-baked heights as the road
curves) plus ``TRANSIT_LIVE_VEHICLE_OSM_Y_OFFSET_CM`` — aligned with tile ground without PhysX.
If the graph is missing or no node is found, fall back to ellipsoid height +
``TRANSIT_LIVE_VEHICLE_POST_Y_LIFT_CM`` / ``TRANSIT_LIVE_VEHICLE_CLEARANCE_CM`` and optional
``TRANSIT_LIVE_SNAP_TO_GROUND`` (PhysX + NavMesh; off by default when tiles lack colliders).

**Motion:** Between polls, cubes **ease** along a polyline from the last pose to the new API
position (``TRANSIT_LIVE_MOVE_BLEND_SEC`` / ``TRANSIT_LIVE_MOVE_BLEND_MAX_JUMP_CM``). When
``TRANSIT_LIVE_OSM_ROUTE_BETWEEN_UPDATES`` is on (default), the polyline follows the **OSM road
graph** (``gothenburg_graph.json`` via ``OsmGraphService``, ``car`` mode by default) so vehicles
do not cut straight through blocks between sparse GPS ticks. Falls back to a straight segment if
routing fails.

Yaw uses bearing from the feed when present; otherwise it is inferred from successive (x, z)
samples, blended toward the target yaw near the end of the tween.
"""

from __future__ import annotations

import asyncio
import base64
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

_ROOT = "/World/TransitLiveOverlay"
_DEFAULT_CENTER = (57.69924, 11.98767)  # Skandinavium anchor (see cesium-geolocation topic)
# Tight default: stadium + inner city only — widen with ``TRANSIT_LIVE_RADIUS_KM`` if needed.
_DEFAULT_RADIUS_KM_VASTTRAFIK = 3.2
_VASTTRAFIK_TOKEN_URL = "https://ext-api.vasttrafik.se/token"
_VASTTRAFIK_PLANERA_BASE_DEFAULT = "https://ext-api.vasttrafik.se/pr/v4"


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _smoothstep01(t: float) -> float:
    t = min(1.0, max(0.0, float(t)))
    return t * t * (3.0 - 2.0 * t)


def _lerp_xyz(
    a: Tuple[float, float, float], b: Tuple[float, float, float], u: float
) -> Tuple[float, float, float]:
    return (
        a[0] + (b[0] - a[0]) * u,
        a[1] + (b[1] - a[1]) * u,
        a[2] + (b[2] - a[2]) * u,
    )


def _lerp_yaw_deg(y0: float, y1: float, u: float) -> float:
    d = ((float(y1) - float(y0) + 540.0) % 360.0) - 180.0
    return float(y0) + d * float(u)


def _polyline_cumulative_len(poly: List[Tuple[float, float, float]]) -> List[float]:
    cum: List[float] = [0.0]
    for i in range(1, len(poly)):
        ax, ay, az = poly[i - 1]
        bx, by, bz = poly[i]
        dx, dy, dz = bx - ax, by - ay, bz - az
        cum.append(cum[-1] + math.sqrt(dx * dx + dy * dy + dz * dz))
    return cum


def _sample_polyline(
    poly: List[Tuple[float, float, float]], cum: List[float], alpha: float
) -> Tuple[float, float, float]:
    """``alpha`` in [0,1] = fraction of total arc length."""
    if not poly:
        return (0.0, 0.0, 0.0)
    if len(poly) == 1:
        return poly[0]
    total = cum[-1]
    if total < 1e-6:
        return poly[-1]
    target = min(1.0, max(0.0, float(alpha))) * total
    for i in range(len(cum) - 1):
        if target <= cum[i + 1] or i == len(cum) - 2:
            seg = max(cum[i + 1] - cum[i], 1e-9)
            t = (target - cum[i]) / seg
            t = min(1.0, max(0.0, t))
            a, b = poly[i], poly[i + 1]
            return (
                a[0] + t * (b[0] - a[0]),
                a[1] + t * (b[1] - a[1]),
                a[2] + t * (b[2] - a[2]),
            )
    return poly[-1]


def _yaw_from_poly_at_alpha(
    poly: List[Tuple[float, float, float]],
    cum: List[float],
    alpha: float,
    y_fallback: float,
) -> float:
    if len(poly) < 2:
        return y_fallback
    total = cum[-1]
    if total < 1e-6:
        return y_fallback
    target = min(1.0, max(0.0, float(alpha))) * total
    for i in range(len(cum) - 1):
        if target <= cum[i + 1] or i == len(cum) - 2:
            a, b = poly[i], poly[i + 1]
            dx, dz = b[0] - a[0], b[2] - a[2]
            if dx * dx + dz * dz < 4.0:
                return y_fallback
            return math.degrees(math.atan2(dx, dz))
    return y_fallback


def _sanitize_token(raw: str, max_len: int = 48) -> str:
    t = re.sub(r"[^a-zA-Z0-9_]", "_", (raw or "v")[:max_len])
    return t if t else "v"


def _vasttrafik_env_creds_ok() -> bool:
    return bool(
        os.environ.get("VASTTRAFIK_CLIENT_ID", "").strip()
        and os.environ.get("VASTTRAFIK_CLIENT_SECRET", "").strip()
    )


def _vasttrafik_api_error_detail(http_code: int, err_txt: str) -> str:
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


def _bbox_from_center_radius_km(clat: float, clon: float, radius_km: float) -> tuple[float, float, float, float]:
    """South-west corner, then north-east (degrees WGS84) for Västtrafik /positions."""
    dlat = radius_km / 111.0
    cos_lat = max(0.25, abs(math.cos(math.radians(clat))))
    dlon = radius_km / (111.0 * cos_lat)
    ll_lat = clat - dlat
    ll_lon = clon - dlon
    ur_lat = clat + dlat
    ur_lon = clon + dlon
    return (ll_lat, ll_lon, ur_lat, ur_lon)


class TransitOverlayService:
    """Background fetch + main-thread USD updates."""

    def __init__(self, on_status: Optional[Callable[[Dict[str, Any]], None]] = None):
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="transit_rt")
        self._poll_task: Optional[asyncio.Future] = None
        self._enabled = False
        self._source = "vasttrafik"
        self._vt_access_token: str = ""
        self._vt_token_expires_at: float = 0.0
        self._interval_s = float(os.environ.get("TRANSIT_LIVE_POLL_SEC", "20"))
        self._max_vehicles = int(os.environ.get("TRANSIT_LIVE_MAX_VEHICLES", "72"))
        clat = float(os.environ.get("TRANSIT_LIVE_CENTER_LAT", str(_DEFAULT_CENTER[0])))
        clon = float(os.environ.get("TRANSIT_LIVE_CENTER_LON", str(_DEFAULT_CENTER[1])))
        self._center_latlon = (clat, clon)
        self._radius_km = self._radius_km_from_env_unset_default()
        print(
            "[transit_live] Västtrafik Planera Resa v4 — "
            f"VASTTRAFIK_CLIENT={'set' if _vasttrafik_env_creds_ok() else 'unset'}"
        )
        base = os.environ.get("VASTTRAFIK_PLANERA_BASE", _VASTTRAFIK_PLANERA_BASE_DEFAULT).rstrip("/")
        print(f"[transit_live] Planera Resa base: {base}")
        print(
            f"[transit_live] geo filter: center_latlon=({self._center_latlon[0]:.5f}, "
            f"{self._center_latlon[1]:.5f}) radius_km={self._radius_km}"
        )
        raw_tram = os.environ.get("TRANSIT_LIVE_TRAM_ROUTE_IDS", "")
        self._tram_route_ids: Set[str] = {
            x.strip() for x in raw_tram.split(",") if x.strip()
        }
        self._known_prim_paths: Dict[str, str] = {}
        self._last_error: Optional[str] = None
        self._last_vehicle_count = 0
        self._last_fetch_ms: int = 0
        self._on_status = on_status
        self._warned_radius_empty = False
        # Smooth motion between polls (GLOBAL_EVENT_UPDATE)
        self._update_sub: Optional[Any] = None
        self._blend: Dict[str, Dict[str, Any]] = {}
        self._prev_target_xz: Dict[str, Tuple[float, float]] = {}
        self._last_yaw: Dict[str, float] = {}
        self._osm_graph: Optional[Any] = None
        self._osm_graph_load_failed = False
        # Spatial hash for OSM nodes (avoids scanning ~20k nodes per nearest lookup).
        self._osm_node_bins: Optional[Dict[Tuple[int, int], List[Tuple[str, float, float, float]]]] = None
        self._osm_grid_cell_cm: float = 30_000.0
        self._osm_spatial_key: str = ""
        self._last_vehicle_dev_list: List[Dict[str, Any]] = []

    def _dev_vehicle_list_max(self) -> int:
        raw = os.environ.get("TRANSIT_LIVE_DEV_VEHICLE_LIST_MAX", "").strip()
        if raw:
            return max(1, min(200, int(raw)))
        return 64

    def _vasttrafik_dev_extras(self, raw: Dict[str, Any], route_id: str, journey_name: str) -> Dict[str, Any]:
        """Small JSON-safe strings/numbers for dev UI (subset of /positions row)."""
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

    def _refresh_perf_settings_from_env(self) -> None:
        """Re-read poll / cap from env so .env edits apply without restarting Kit."""
        try:
            self._interval_s = float(os.environ.get("TRANSIT_LIVE_POLL_SEC", "20"))
        except (TypeError, ValueError):
            self._interval_s = 20.0
        try:
            self._max_vehicles = int(os.environ.get("TRANSIT_LIVE_MAX_VEHICLES", "72"))
        except (TypeError, ValueError):
            self._max_vehicles = 72
        self._max_vehicles = max(1, min(200, self._max_vehicles))

    def _invalidate_osm_spatial_index(self) -> None:
        self._osm_node_bins = None
        self._osm_spatial_key = ""

    def _scene_focus_radius_sq_cm(self) -> Optional[float]:
        """Drop vehicles whose scene (x,z) is farther than this from the stadium anchor — ``None`` = off."""
        raw = (os.environ.get("TRANSIT_LIVE_SCENE_RADIUS_CM") or "").strip()
        if raw and raw.lower() in ("0", "off", "none", "false"):
            return None
        if raw:
            try:
                r = float(raw)
                return (r * r) if r > 0 else None
            except (TypeError, ValueError):
                return None
        # ~2.6 km horizontal radius around ``TRANSIT_LIVE_CENTER_*`` (scene cm).
        return 260_000.0**2

    def _radius_km_from_env_unset_default(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_RADIUS_KM")
        if raw is not None and str(raw).strip() != "":
            return float(raw)
        return _DEFAULT_RADIUS_KM_VASTTRAFIK

    def _radius_km_from_env_refresh(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_RADIUS_KM")
        if raw is not None and str(raw).strip() != "":
            return float(raw)
        return _DEFAULT_RADIUS_KM_VASTTRAFIK

    def _refresh_geo_filter_from_env(self) -> None:
        self._radius_km = self._radius_km_from_env_refresh()
        clat = float(os.environ.get("TRANSIT_LIVE_CENTER_LAT", str(_DEFAULT_CENTER[0])))
        clon = float(os.environ.get("TRANSIT_LIVE_CENTER_LON", str(_DEFAULT_CENTER[1])))
        self._center_latlon = (clat, clon)

    def _emit_status(self):
        if self._on_status:
            try:
                self._on_status(self.status_payload())
            except Exception:
                pass

    def shutdown(self):
        self.set_enabled(False)
        try:
            self._executor.shutdown(wait=False, cancel_futures=True)
        except TypeError:
            self._executor.shutdown(wait=False)

    def set_enabled(self, enabled: bool, api_key_override: Optional[str] = None) -> str:
        """Start/stop polling. Returns human-readable status for logging."""
        self._source = "vasttrafik"
        _ = api_key_override  # legacy web payload field; Västtrafik uses env OAuth only

        self._enabled = bool(enabled)
        if self._enabled:
            if not _vasttrafik_env_creds_ok():
                self._enabled = False
                self._emit_status()
                return "missing_vasttrafik_credentials"

        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
            self._poll_task = None

        if not self._enabled:
            self._clear_stage_vehicles()
            self._emit_status()
            return "disabled"

        try:
            import omni.kit.app as kit_app

            self._ensure_update_sub()
            self._poll_task = asyncio.ensure_future(
                self._poll_loop(kit_app.get_app())
            )
        except Exception as e:
            self._last_error = str(e)
            self._emit_status()
            return f"start_error:{e}"
        self._emit_status()
        return "enabled"

    def _ensure_update_sub(self) -> None:
        if self._update_sub is not None:
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._update_sub = ed.observe_event(
                observer_name="younite.transit_live_overlay_extension/update_blend",
                event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update_frame,
                order=0,
            )
        except Exception as e:
            print(f"[transit_live] blend update subscription failed: {e}")
            self._update_sub = None

    def _stop_update_sub(self) -> None:
        self._update_sub = None
        self._blend.clear()

    def _on_update_frame(self, _event=None) -> None:
        if not self._enabled or not self._blend:
            return
        try:
            self._tick_vehicle_blends()
        except Exception:
            pass

    def _blend_duration_s(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_MOVE_BLEND_SEC", "").strip()
        if raw:
            return max(0.12, float(raw))
        return max(3.0, min(14.0, float(self._interval_s) * 0.92))

    def _blend_max_jump_cm(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_MOVE_BLEND_MAX_JUMP_CM", "").strip()
        if raw:
            return max(0.0, float(raw))
        return 250_000.0

    def _transit_osm_routing_enabled(self) -> bool:
        raw = (os.environ.get("TRANSIT_LIVE_OSM_ROUTE_BETWEEN_UPDATES") or "1").strip().lower()
        return raw not in ("0", "false", "no", "off")

    def _transit_osm_route_mode(self) -> str:
        m = (os.environ.get("TRANSIT_LIVE_OSM_ROUTE_MODE") or "car").strip().lower()
        if m not in ("walking", "wheelchair", "car"):
            return "car"
        return m

    def _osm_route_max_per_poll(self) -> int:
        raw = os.environ.get("TRANSIT_LIVE_OSM_ROUTE_MAX_PER_POLL", "").strip()
        if raw:
            return max(0, int(raw))
        return 24

    def _osm_main_component_only(self) -> bool:
        raw = (os.environ.get("TRANSIT_LIVE_OSM_MAIN_COMPONENT_ONLY") or "1").strip().lower()
        return raw not in ("0", "false", "no", "off")

    def _ensure_osm_graph(self) -> bool:
        if self._osm_graph is not None and bool(getattr(self._osm_graph, "is_loaded", False)):
            return True
        if self._osm_graph_load_failed:
            return False
        try:
            from younite.osm_navigation_extension.osm_graph_service import OsmGraphService

            g = OsmGraphService()
            gp = os.environ.get("TRANSIT_LIVE_OSM_GRAPH_PATH", "").strip()
            if not g.load(gp or None):
                self._osm_graph_load_failed = True
                self._invalidate_osm_spatial_index()
                print(
                    "[transit_live] OSM graph not found or invalid — "
                    "using straight blends (see gothenburg_graph.json / TRANSIT_LIVE_OSM_GRAPH_PATH)."
                )
                return False
            self._osm_graph = g
            self._invalidate_osm_spatial_index()
            self._build_osm_spatial_index()
            print("[transit_live] OSM graph loaded for road-following blends (+ spatial index)")
            return True
        except Exception as e:
            self._osm_graph_load_failed = True
            self._invalidate_osm_spatial_index()
            print(f"[transit_live] OSM graph unavailable ({e}) — straight blends")
            return False

    def _build_osm_spatial_index(self) -> None:
        """Bucket OSM nodes for O(1)-ish nearest lookup (full scan was dominating poll time)."""
        if not self._osm_graph or not getattr(self._osm_graph, "is_loaded", False):
            return
        g = self._osm_graph
        mode = self._transit_osm_route_mode()
        valid = getattr(g, "_valid_nodes_by_mode", {}).get(mode) or set()
        nodes: Dict[str, Any] = getattr(g, "_nodes", {}) or {}
        if not valid or not nodes:
            self._osm_node_bins = {}
            self._osm_spatial_key = f"{mode}|empty"
            return
        main_comp: Optional[int] = None
        comps: Optional[Dict[str, int]] = None
        if self._osm_main_component_only():
            try:
                main_comp = g.main_component_id(mode)
            except Exception:
                main_comp = None
            if main_comp is not None:
                comps = getattr(g, "_components_by_mode", {}).get(mode)
        try:
            cell = float(os.environ.get("TRANSIT_LIVE_OSM_GRID_CELL_CM", "").strip() or "30000")
        except (TypeError, ValueError):
            cell = 30_000.0
        self._osm_grid_cell_cm = max(8000.0, min(cell, 120_000.0))
        key = f"{mode}|{main_comp}|{self._osm_grid_cell_cm}"
        bins: Dict[Tuple[int, int], List[Tuple[str, float, float, float]]] = {}
        for nid in valid:
            if comps is not None and main_comp is not None:
                if comps.get(nid) != main_comp:
                    continue
            c = nodes.get(nid)
            if not c or len(c) < 3:
                continue
            gx, gy, gz = float(c[0]), float(c[1]), float(c[2])
            ix = int(gx // self._osm_grid_cell_cm)
            iz = int(gz // self._osm_grid_cell_cm)
            bins.setdefault((ix, iz), []).append((str(nid), gx, gy, gz))
        self._osm_node_bins = bins
        self._osm_spatial_key = key

    def _osm_nearest_node_id_fast(
        self,
        graph: Any,
        gx: float,
        gz: float,
        mode: str,
        main_comp: Optional[int],
    ) -> Optional[str]:
        want = f"{mode}|{main_comp}|{self._osm_grid_cell_cm}"
        if self._osm_node_bins is None or self._osm_spatial_key != want:
            self._build_osm_spatial_index()
        if not self._osm_node_bins:
            if main_comp is not None:
                return graph.nearest_node(gx, gz, mode=mode, component=main_comp)
            return graph.nearest_node(gx, gz, mode=mode)
        cell = self._osm_grid_cell_cm
        ix, iz = int(gx // cell), int(gz // cell)
        best_id: Optional[str] = None
        best_d2 = float("inf")
        for dix in (-1, 0, 1):
            for diz in (-1, 0, 1):
                for row in self._osm_node_bins.get((ix + dix, iz + diz), ()):
                    nid, nx, _ny, nz = row
                    dd = (nx - gx) ** 2 + (nz - gz) ** 2
                    if dd < best_d2:
                        best_d2 = dd
                        best_id = nid
        if best_id is None:
            if main_comp is not None:
                return graph.nearest_node(gx, gz, mode=mode, component=main_comp)
            return graph.nearest_node(gx, gz, mode=mode)
        # If the 3×3 neighbourhood is still far, fall back to exact scan (rare at cell edges).
        if best_d2 > (2.2 * cell) ** 2:
            if main_comp is not None:
                return graph.nearest_node(gx, gz, mode=mode, component=main_comp)
            return graph.nearest_node(gx, gz, mode=mode)
        return best_id

    def _get_osm_roads_offset(self, stage) -> Tuple[float, float, float]:
        """Match ``younite.osm_navigation_extension`` — graph nodes are under ``/World/OSM_Roads`` space."""
        try:
            from pxr import UsdGeom

            prim = stage.GetPrimAtPath("/World/OSM_Roads")
            if not prim or not prim.IsValid():
                return (0.0, 0.0, 0.0)
            xform = UsdGeom.Xformable(prim)
            for op in xform.GetOrderedXformOps():
                if op.GetOpName() == "xformOp:translate":
                    t = op.Get()
                    return (float(t[0]), float(t[1]), float(t[2]))
        except Exception:
            pass
        return (0.0, 0.0, 0.0)

    def _transit_osm_y_from_road_enabled(self) -> bool:
        raw = (os.environ.get("TRANSIT_LIVE_VEHICLE_Y_FROM_OSM") or "1").strip().lower()
        return raw not in ("0", "false", "no", "off")

    def _osm_y_offset_cm(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_VEHICLE_OSM_Y_OFFSET_CM", "").strip()
        if raw:
            return float(raw)
        return 90.0

    def _osm_terrain_y_at_world(self, stage, wx: float, wz: float) -> Optional[float]:
        """World-space Y on the road surface from the terrain-baked OSM graph (nearest car node)."""
        if not self._ensure_osm_graph() or self._osm_graph is None:
            return None
        graph = self._osm_graph
        ox, oy, oz = self._get_osm_roads_offset(stage)
        gx = float(wx) - ox
        gz = float(wz) - oz
        mode = self._transit_osm_route_mode()
        main_comp: Optional[int] = None
        if self._osm_main_component_only():
            try:
                main_comp = graph.main_component_id(mode)
            except Exception:
                main_comp = None
        try:
            nid = self._osm_nearest_node_id_fast(graph, gx, gz, mode, main_comp)
            if not nid:
                return None
            nc = graph.node_coords(nid)
            if not nc:
                return None
            return float(nc[1]) + oy
        except Exception:
            return None

    def _try_build_osm_polyline_world(
        self,
        graph: Any,
        ox: float,
        oz: float,
        mode: str,
        p0: Tuple[float, float, float],
        p1: Tuple[float, float, float],
        main_comp: Optional[int],
    ) -> Optional[Tuple[List[Tuple[float, float, float]], List[float]]]:
        """Return (polyline_world_xyz, cumulative_lengths) or None."""
        x0, y0, z0 = p0
        x1, y1, z1 = p1
        gx0, gz0 = x0 - ox, z0 - oz
        gx1, gz1 = x1 - ox, z1 - oz
        n0 = self._osm_nearest_node_id_fast(graph, gx0, gz0, mode, main_comp)
        n1 = self._osm_nearest_node_id_fast(graph, gx1, gz1, mode, main_comp)
        if not n0 or not n1:
            return None
        path, _ = graph.shortest_path(n0, n1, mode=mode)
        if len(path) < 2:
            return None
        coords = graph.path_to_coords(path)
        if len(coords) < 2:
            return None
        shifted = [(float(x) + ox, float(y), float(z) + oz) for x, y, z in coords]
        poly: List[Tuple[float, float, float]] = [p0]
        if shifted:
            s0x, s0y, s0z = shifted[0]
            if (s0x - x0) ** 2 + (s0z - z0) ** 2 > 400.0:
                poly.append((s0x, s0y, s0z))
            for sx, sy, sz in shifted[1:]:
                poly.append((sx, sy, sz))
        if poly:
            lx, ly, lz = poly[-1]
            if (lx - x1) ** 2 + (lz - z1) ** 2 > 400.0:
                poly.append((x1, y1, z1))
        dedup: List[Tuple[float, float, float]] = [poly[0]]
        for pt in poly[1:]:
            px, py, pz = pt
            qx, qy, qz = dedup[-1]
            if (px - qx) ** 2 + (py - qy) ** 2 + (pz - qz) ** 2 > 25.0:
                dedup.append(pt)
        if len(dedup) < 2:
            return None
        return (dedup, _polyline_cumulative_len(dedup))

    def _clear_stage_vehicles(self):
        self._stop_update_sub()
        self._prev_target_xz.clear()
        self._last_yaw.clear()
        try:
            import omni.usd
            from younite.payload_orchestrator_core_extension import hide

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            root = stage.GetPrimAtPath(_ROOT)
            if root and root.IsValid():
                for child in root.GetChildren():
                    try:
                        p = str(child.GetPath())
                        stage.RemovePrim(p)
                    except Exception:
                        pass
            hide(_ROOT, source="transit_live_overlay")
        except Exception:
            pass
        self._known_prim_paths.clear()
        self._last_vehicle_count = 0
        self._last_vehicle_dev_list = []

    def _credentials_ok(self) -> bool:
        return _vasttrafik_env_creds_ok()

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
            _VASTTRAFIK_TOKEN_URL,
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
            dist_km = _haversine_km(clat, clon, lat, lon)
            if dist_km > self._radius_km:
                continue
            ref = raw.get("detailsReference") or raw.get("DetailsReference")
            name = raw.get("name") or raw.get("Name") or ""
            vid = str(ref or name or f"row{i}")[:96]
            sk = _sanitize_token(vid)
            line = raw.get("line") or raw.get("Line")
            route_id = ""
            if isinstance(line, dict):
                route_id = str(
                    line.get("designation")
                    or line.get("Designation")
                    or line.get("name")
                    or line.get("Name")
                    or ""
                )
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
                        "is_tram": False,
                        "dev": self._vasttrafik_dev_extras(raw, route_id, str(name)),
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
        """BBox for ``/positions`` query — cap so ``limit=200`` is dense near the scene anchor."""
        raw = os.environ.get("TRANSIT_LIVE_VASTTRAFIK_BBOX_RADIUS_KM", "").strip()
        if raw:
            return max(0.5, float(raw))
        return max(0.5, min(float(self._radius_km), 2.5))

    def _fetch_parse_vasttrafik_blocking(self) -> List[Dict[str, Any]]:
        self._refresh_geo_filter_from_env()
        token = self._ensure_vasttrafik_token_blocking()
        planera = os.environ.get("VASTTRAFIK_PLANERA_BASE", _VASTTRAFIK_PLANERA_BASE_DEFAULT).rstrip(
            "/"
        )
        bbox_km = self._vasttrafik_positions_bbox_half_extent_km()
        ll_lat, ll_lon, ur_lat, ur_lon = _bbox_from_center_radius_km(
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
                detail = _vasttrafik_api_error_detail(int(e.code), err_txt)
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

    def _bearing_to_yaw_deg(self, bearing_deg: float) -> float:
        """GTFS bearing: degrees clockwise from north. Scene: +X east, +Z south, north = -Z."""
        rad = math.radians(bearing_deg)
        fx = math.sin(rad)
        fz = -math.cos(rad)
        return math.degrees(math.atan2(fx, fz))

    def _read_vehicle_xform(self, prim) -> Optional[Tuple[float, float, float, float]]:
        from pxr import UsdGeom

        try:
            xf = UsdGeom.Xformable(prim)
            ops = xf.GetOrderedXformOps()
            if not ops:
                return None
            tr = ops[0].Get()
            if tr is None:
                return None
            x, y, z = float(tr[0]), float(tr[1]), float(tr[2])
            yaw = 0.0
            if len(ops) >= 2:
                rv = ops[1].Get()
                yaw = float(rv) if rv is not None else 0.0
            return (x, y, z, yaw)
        except Exception:
            return None

    def _write_vehicle_xform(
        self,
        stage,
        prim_path: str,
        xyz: Tuple[float, float, float],
        yaw: float,
        size: float,
        color: Tuple[float, float, float],
    ) -> None:
        from pxr import Gf, UsdGeom

        x, y, z = xyz
        xf_prim = stage.GetPrimAtPath(prim_path)
        if not xf_prim or not xf_prim.IsValid():
            return
        xf = UsdGeom.Xformable(xf_prim)
        ops = xf.GetOrderedXformOps()
        if len(ops) >= 2:
            ops[0].Set(Gf.Vec3d(x, y, z))
            ops[1].Set(yaw)
        cube_prim = stage.GetPrimAtPath(f"{prim_path}/body")
        if cube_prim and cube_prim.IsValid():
            c = UsdGeom.Cube(cube_prim)
            c.GetSizeAttr().Set(size)
            c.GetDisplayColorAttr().Set([Gf.Vec3f(*color)])

    def _create_vehicle_prim(
        self,
        stage,
        prim_path: str,
        xyz: Tuple[float, float, float],
        yaw: float,
        size: float,
        color: Tuple[float, float, float],
    ) -> None:
        from pxr import Gf, UsdGeom

        x, y, z = xyz
        xform = UsdGeom.Xform.Define(stage, prim_path)
        xf = UsdGeom.Xformable(xform)
        xf.ClearXformOpOrder()
        xf.AddTranslateOp(precision=UsdGeom.XformOp.PrecisionDouble).Set(Gf.Vec3d(x, y, z))
        xf.AddRotateYOp(precision=UsdGeom.XformOp.PrecisionDouble).Set(yaw)
        cube = UsdGeom.Cube.Define(stage, f"{prim_path}/body")
        cube.CreateSizeAttr(size)
        cube.GetDisplayColorAttr().Set([Gf.Vec3f(*color)])

    def _tick_vehicle_blends(self) -> None:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        now = time.time()
        for vid in list(self._blend.keys()):
            b = self._blend.get(vid)
            if not b:
                continue
            prim_path = self._known_prim_paths.get(vid)
            if not prim_path:
                self._blend.pop(vid, None)
                continue
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                self._blend.pop(vid, None)
                continue
            poly = b.get("poly")
            cum = b.get("cum")
            y0 = float(b["y0"])
            y1 = float(b["y1"])
            t0 = float(b["t0"])
            dur = max(1e-6, float(b["dur"]))
            u = (now - t0) / dur
            sm = _smoothstep01(u)
            if isinstance(poly, list) and isinstance(cum, list) and len(poly) >= 2 and len(cum) >= 2:
                xyz = _sample_polyline(poly, cum, sm)
                y_seg = _yaw_from_poly_at_alpha(poly, cum, sm, y1)
                if sm < 0.06:
                    yaw = _lerp_yaw_deg(y0, y_seg, sm / 0.06)
                elif sm < 0.9:
                    yaw = y_seg
                else:
                    mix = (sm - 0.9) / 0.1
                    yaw = _lerp_yaw_deg(y_seg, y1, mix)
            else:
                p0 = b.get("p0")
                p1 = b.get("p1")
                if (
                    isinstance(p0, tuple)
                    and isinstance(p1, tuple)
                    and len(p0) == 3
                    and len(p1) == 3
                ):
                    xyz = _lerp_xyz(p0, p1, sm)
                    yaw = _lerp_yaw_deg(y0, y1, sm)
                else:
                    self._blend.pop(vid, None)
                    continue
            self._write_vehicle_xform(
                stage, prim_path, xyz, yaw, float(b["size"]), b["color"]
            )
            if u >= 1.0:
                self._blend.pop(vid, None)

    def _apply_vehicles(self, vehicles: List[Dict[str, Any]]):
        from pxr import UsdGeom
        import omni.usd
        from younite.usd_viewer_stage_core_extension import get_geo_coordinate_service
        from younite.usd_viewer_stage_core_extension.services.core_services.geo_teleport_transform import (
            snap_geo_scene_position_to_ground,
        )
        from younite.payload_orchestrator_core_extension import show

        stage = omni.usd.get_context().get_stage()
        if not stage:
            self._last_error = "no_stage"
            return
        geo = get_geo_coordinate_service()
        if not geo or not geo.ready:
            self._last_error = "geo_not_ready"
            return

        world = stage.GetPrimAtPath("/World")
        if not world or not world.IsValid():
            self._last_error = "no_world"
            return

        root = stage.GetPrimAtPath(_ROOT)
        if not root or not root.IsValid():
            UsdGeom.Xform.Define(stage, _ROOT)
        show(_ROOT, source="transit_live_overlay")

        self._refresh_perf_settings_from_env()

        # ``latlon_to_usd`` third arg is **WGS84 height (m)**, same as CesiumGeoreference origin — not
        # "meters above local ground". A constant like 4m is far below origin when h≈100m → prims under tiles.
        raw_abs_h = os.environ.get("TRANSIT_LIVE_VEHICLE_WGS84_HEIGHT_M", "").strip()
        if raw_abs_h:
            default_wgs84_h = float(raw_abs_h)
        else:
            oh = float(geo.origin[2])
            off = float(os.environ.get("TRANSIT_LIVE_VEHICLE_ALT_OFFSET_M", "12"))
            default_wgs84_h = oh + off

        snap_raw = (os.environ.get("TRANSIT_LIVE_SNAP_TO_GROUND") or "0").strip().lower()
        snap_to_ground = snap_raw not in ("0", "false", "no", "off")
        # Extra scene Y (cm) after lat/lon → USD; default when snap is off so cubes clear tiles
        # without PhysX hits. Same units as geo.latlon_to_usd (cm when metersPerUnit 0.01).
        _post_raw = os.environ.get("TRANSIT_LIVE_VEHICLE_POST_Y_LIFT_CM")
        if _post_raw is not None and str(_post_raw).strip() != "":
            post_y_lift_cm = float(str(_post_raw).strip())
        elif not snap_to_ground:
            post_y_lift_cm = 580.0
        else:
            post_y_lift_cm = 0.0

        _clr_raw = os.environ.get("TRANSIT_LIVE_VEHICLE_CLEARANCE_CM", "").strip()
        if _clr_raw:
            clearance_cm = float(_clr_raw)
        else:
            clearance_cm = 140.0 if not snap_to_ground else 50.0

        max_jump_sq = self._blend_max_jump_cm() ** 2
        near_sq = 90.0 * 90.0  # skip tween when movement < ~90 cm
        blend_dur = self._blend_duration_s()

        scene_r2 = self._scene_focus_radius_sq_cm()
        anchor_xyz: Optional[Tuple[float, float, float]] = None
        if scene_r2 is not None:
            ac = geo.latlon_to_usd(self._center_latlon[0], self._center_latlon[1], default_wgs84_h)
            if ac:
                anchor_xyz = (float(ac[0]), float(ac[1]), float(ac[2]))

        targets: Dict[str, Dict[str, Any]] = {}
        seen: Set[str] = set()
        for v in vehicles:
            vid = _sanitize_token(str(v["id"]))
            lat = float(v["lat"])
            lon = float(v["lon"])
            wgs84_h = default_wgs84_h
            wh = v.get("wgs84_height_m")
            if wh is not None:
                try:
                    wgs84_h = float(wh)
                except (TypeError, ValueError):
                    wgs84_h = default_wgs84_h
            coords = geo.latlon_to_usd(lat, lon, wgs84_h)
            if not coords:
                continue
            x, y, z = float(coords[0]), float(coords[1]), float(coords[2])
            used_osm_y = False
            if self._transit_osm_y_from_road_enabled():
                y_osm = self._osm_terrain_y_at_world(stage, x, z)
                if y_osm is not None:
                    y = y_osm + self._osm_y_offset_cm()
                    used_osm_y = True
            if not used_osm_y:
                y += post_y_lift_cm + clearance_cm
            if snap_to_ground and not used_osm_y:
                try:
                    x, y, z = snap_geo_scene_position_to_ground(x, y, z, quiet=True)
                except Exception:
                    pass
            if anchor_xyz is not None and scene_r2 is not None:
                ax, _ay, az = anchor_xyz
                dxs, dzs = x - ax, z - az
                if dxs * dxs + dzs * dzs > scene_r2:
                    continue
            prim_path = f"{_ROOT}/{vid}"
            is_tram = bool(v.get("is_tram"))
            size = 2200.0 if is_tram else 900.0
            color = (0.15, 0.85, 0.35) if is_tram else (0.2, 0.45, 1.0)
            bearing = v.get("bearing")
            last_xz = self._prev_target_xz.get(vid)
            if bearing is not None:
                try:
                    yaw = self._bearing_to_yaw_deg(float(bearing))
                except (TypeError, ValueError):
                    yaw = self._last_yaw.get(vid, 0.0)
            elif last_xz is not None:
                lx, lz = last_xz
                dx, dz = x - lx, z - lz
                if dx * dx + dz * dz > 400.0:
                    yaw = math.degrees(math.atan2(dx, dz))
                else:
                    yaw = self._last_yaw.get(vid, 0.0)
            else:
                yaw = 0.0
            self._last_yaw[vid] = yaw
            self._prev_target_xz[vid] = (x, z)

            feed_meta: Dict[str, Any] = {
                "feedId": str(v["id"])[:96],
                "lat": lat,
                "lon": lon,
                "routeId": str(v.get("route_id") or ""),
                "bearing": v.get("bearing"),
                "isTram": bool(is_tram),
            }
            for k, val in (v.get("dev") or {}).items():
                if isinstance(val, (str, int, float, bool)) or val is None:
                    if k not in feed_meta:
                        feed_meta[k] = val

            targets[vid] = {
                "path": prim_path,
                "xyz": (x, y, z),
                "yaw": yaw,
                "size": size,
                "color": color,
                "feedMeta": feed_meta,
            }
            seen.add(vid)

        to_remove = [k for k in self._known_prim_paths if k not in seen]
        for k in to_remove:
            self._blend.pop(k, None)
            self._prev_target_xz.pop(k, None)
            self._last_yaw.pop(k, None)
            p = self._known_prim_paths.pop(k, None)
            if p:
                try:
                    stage.RemovePrim(p)
                except Exception:
                    pass

        t_now = time.time()
        blend_queue: List[Tuple[str, Dict[str, Any], Tuple[float, float, float, float], float]] = []
        for vid, t in targets.items():
            prim_path = t["path"]
            tx, ty, tz = t["xyz"]
            yaw = float(t["yaw"])
            size = float(t["size"])
            color = t["color"]
            xf_prim = stage.GetPrimAtPath(prim_path)

            if not xf_prim or not xf_prim.IsValid():
                self._create_vehicle_prim(
                    stage, prim_path, (tx, ty, tz), yaw, size, color
                )
                self._known_prim_paths[vid] = prim_path
                self._blend.pop(vid, None)
                continue

            cur = self._read_vehicle_xform(xf_prim)
            if cur is None:
                self._write_vehicle_xform(
                    stage, prim_path, (tx, ty, tz), yaw, size, color
                )
                self._known_prim_paths[vid] = prim_path
                self._blend.pop(vid, None)
                continue

            cx, cy, cz, cyaw = cur
            dx = tx - cx
            dy = ty - cy
            dz = tz - cz
            dist_sq = dx * dx + dy * dy + dz * dz
            jump_sq = dx * dx + dz * dz
            if dist_sq <= near_sq:
                self._write_vehicle_xform(
                    stage, prim_path, (tx, ty, tz), yaw, size, color
                )
                self._known_prim_paths[vid] = prim_path
                self._blend.pop(vid, None)
                continue

            if jump_sq > max_jump_sq:
                self._write_vehicle_xform(
                    stage, prim_path, (tx, ty, tz), yaw, size, color
                )
                self._known_prim_paths[vid] = prim_path
                self._blend.pop(vid, None)
                continue

            blend_queue.append((vid, t, (cx, cy, cz, cyaw), float(jump_sq)))

        graph: Optional[Any] = None
        if self._transit_osm_routing_enabled() and blend_queue and self._ensure_osm_graph():
            graph = self._osm_graph
        ox, oy, oz = (0.0, 0.0, 0.0)
        main_comp: Optional[int] = None
        mode = self._transit_osm_route_mode()
        if graph is not None:
            ox, _oy, oz = self._get_osm_roads_offset(stage)
            if self._osm_main_component_only():
                try:
                    main_comp = graph.main_component_id(mode)
                except Exception:
                    main_comp = None
        budget = self._osm_route_max_per_poll() if graph is not None else 0
        blend_queue.sort(key=lambda row: -row[3])

        for vid, t, cur4, _jq in blend_queue:
            cx, cy, cz, cyaw = cur4
            tx, ty, tz = t["xyz"]
            yaw = float(t["yaw"])
            size = float(t["size"])
            color = t["color"]
            prim_path = t["path"]
            p0w = (cx, cy, cz)
            p1w = (tx, ty, tz)
            poly: List[Tuple[float, float, float]] = [p0w, p1w]
            cum = _polyline_cumulative_len(poly)
            if graph is not None and budget > 0:
                alt = self._try_build_osm_polyline_world(
                    graph, ox, oz, mode, p0w, p1w, main_comp
                )
                if alt:
                    poly, cum = alt
                    budget -= 1
            self._blend[vid] = {
                "poly": poly,
                "cum": cum,
                "y0": cyaw,
                "y1": yaw,
                "t0": t_now,
                "dur": blend_dur,
                "size": size,
                "color": color,
            }
            self._known_prim_paths[vid] = prim_path

        lim_dev = self._dev_vehicle_list_max()
        dev_list: List[Dict[str, Any]] = []
        for vid in sorted(seen)[:lim_dev]:
            t = targets.get(vid)
            if not t:
                continue
            tx, ty, tz = t["xyz"]
            yaw = float(t["yaw"])
            row: Dict[str, Any] = {
                "token": vid,
                "sceneXyzCm": [round(tx, 1), round(ty, 1), round(tz, 1)],
                "yawDeg": round(yaw, 1),
            }
            fm = t.get("feedMeta")
            if isinstance(fm, dict):
                for k, val in fm.items():
                    if isinstance(val, (str, int, float, bool)) or val is None:
                        row[k] = val
            dev_list.append(row)
        self._last_vehicle_dev_list = dev_list

        self._last_vehicle_count = len(seen)
        self._last_error = None
        self._emit_status()

    async def _poll_loop(self, app):
        loop = asyncio.get_event_loop()
        while self._enabled:
            try:
                self._refresh_perf_settings_from_env()
                self._source = "vasttrafik"
                vehicles = await loop.run_in_executor(
                    self._executor, self._fetch_parse_vasttrafik_blocking
                )
                await app.next_update_async()
                self._apply_vehicles(vehicles)
                self._last_fetch_ms = int(time.time() * 1000)
            except asyncio.CancelledError:
                break
            except urllib.error.HTTPError as e:
                self._last_error = f"http_{e.code}"
                self._emit_status()
            except Exception as e:
                self._last_error = str(e)[:200]
                self._emit_status()
            try:
                await asyncio.sleep(max(5.0, self._interval_s))
            except asyncio.CancelledError:
                break

    def status_payload(self) -> Dict[str, Any]:
        hint = self._status_hint()
        return {
            "enabled": self._enabled,
            "vehicleCount": self._last_vehicle_count,
            "lastError": self._last_error,
            "lastFetchEpochMs": self._last_fetch_ms,
            "hasApiKey": self._credentials_ok(),
            "transitSource": self._source,
            "vehicles": list(self._last_vehicle_dev_list),
            **({"hint": hint} if hint else {}),
        }
