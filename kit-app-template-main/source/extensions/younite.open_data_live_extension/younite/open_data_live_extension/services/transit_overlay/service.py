"""
Live transit journey positions as USD vehicles.

**Default: Västtrafik Travel Planner v4** — ``GET /positions`` with a bbox around
``TRANSIT_LIVE_CENTER_*`` using OAuth2 client credentials
(``VASTTRAFIK_CLIENT_ID`` / ``VASTTRAFIK_CLIENT_SECRET``). Suitable for Göteborg /
Skandinavium. See https://developer.vasttrafik.se/

Requires GeoCoordinateService (CesiumGeoreference on stage).
"""

from __future__ import annotations

import asyncio
import math
import os
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .blending import TransitBlendMixin
from .constants import (
    BUS_COLOR,
    BUS_SCALE_M,
    PAYLOAD_ORCHESTRATOR_SOURCE,
    ROOT,
    TRAM_COLOR,
    TRAM_SCALE_M,
    VASTTRAFIK_PLANERA_BASE_DEFAULT,
)
from .math_utils import polyline_cumulative_len, sanitize_token
from .osm import TransitOsmMixin
from .vehicle import TransitVehicleMixin
from .vasttrafik import (
    center_latlon_from_env,
    init_tram_route_ids_from_env,
    radius_km_from_env_refresh,
    radius_km_from_env_unset_default,
    vasttrafik_env_creds_ok,
    TransitVasttrafikMixin,
)


class TransitOverlayService(
    TransitBlendMixin,
    TransitVehicleMixin,
    TransitOsmMixin,
    TransitVasttrafikMixin,
):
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
        self._center_latlon = center_latlon_from_env()
        self._radius_km = radius_km_from_env_unset_default()
        print(
            "[transit_live] Västtrafik Planera Resa v4 — "
            f"VASTTRAFIK_CLIENT={'set' if vasttrafik_env_creds_ok() else 'unset'}"
        )
        base = os.environ.get("VASTTRAFIK_PLANERA_BASE", VASTTRAFIK_PLANERA_BASE_DEFAULT).rstrip("/")
        print(f"[transit_live] Planera Resa base: {base}")
        print(
            f"[transit_live] geo filter: center_latlon=({self._center_latlon[0]:.5f}, "
            f"{self._center_latlon[1]:.5f}) radius_km={self._radius_km}"
        )
        self._tram_route_ids: Set[str] = init_tram_route_ids_from_env()
        self._known_prim_paths: Dict[str, str] = {}
        self._vehicle_handles: Dict[str, Dict[str, Any]] = {}
        self._last_error: Optional[str] = None
        self._last_vehicle_count = 0
        self._last_fetch_ms: int = 0
        self._on_status = on_status
        self._warned_radius_empty = False
        self._update_sub: Optional[Any] = None
        self._blend: Dict[str, Dict[str, Any]] = {}
        self._prev_target_xz: Dict[str, Tuple[float, float]] = {}
        self._last_yaw: Dict[str, float] = {}
        self._osm_graph: Optional[Any] = None
        self._osm_graph_load_failed = False
        self._osm_spatial_by_mode: Dict[str, Dict[Tuple[int, int], List[Tuple[str, float, float, float]]]] = {}
        self._osm_spatial_key_by_mode: Dict[str, str] = {}
        self._osm_grid_cell_m: float = 30_000.0
        self._last_vehicle_dev_list: List[Dict[str, Any]] = []
        self._last_apply_monotonic: Optional[float] = None
        self._cadence_ema_s: Optional[float] = None
        self._smoothed_yaw: Dict[str, float] = {}
        self._last_tick_monotonic: Optional[float] = None
        self._free_slots: List[str] = []
        self._slot_counter: int = 0

    def _dev_vehicle_list_max(self) -> int:
        raw = os.environ.get("TRANSIT_LIVE_DEV_VEHICLE_LIST_MAX", "").strip()
        if raw:
            return max(1, min(200, int(raw)))
        return 64

    def _refresh_perf_settings_from_env(self) -> None:
        try:
            self._interval_s = float(os.environ.get("TRANSIT_LIVE_POLL_SEC", "20"))
        except (TypeError, ValueError):
            self._interval_s = 20.0
        try:
            self._max_vehicles = int(os.environ.get("TRANSIT_LIVE_MAX_VEHICLES", "72"))
        except (TypeError, ValueError):
            self._max_vehicles = 72
        self._max_vehicles = max(1, min(200, self._max_vehicles))

    def _scene_focus_radius_sq_m(self) -> Optional[float]:
        raw = (os.environ.get("TRANSIT_LIVE_SCENE_RADIUS_M") or "").strip()
        if raw and raw.lower() in ("0", "off", "none", "false"):
            return None
        if raw:
            try:
                r = float(raw)
                return (r * r) if r > 0 else None
            except (TypeError, ValueError):
                return None
        return 2600.0**2

    def _refresh_geo_filter_from_env(self) -> None:
        self._radius_km = radius_km_from_env_refresh()
        self._center_latlon = center_latlon_from_env()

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
        self._source = "vasttrafik"
        _ = api_key_override

        self._enabled = bool(enabled)
        if self._enabled:
            if not vasttrafik_env_creds_ok():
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

        root = stage.GetPrimAtPath(ROOT)
        if not root or not root.IsValid():
            UsdGeom.Xform.Define(stage, ROOT)
        show(ROOT, source=PAYLOAD_ORCHESTRATOR_SOURCE)

        self._refresh_perf_settings_from_env()

        raw_abs_h = os.environ.get("TRANSIT_LIVE_VEHICLE_WGS84_HEIGHT_M", "").strip()
        if raw_abs_h:
            default_wgs84_h = float(raw_abs_h)
        else:
            oh = float(geo.origin[2])
            off = float(os.environ.get("TRANSIT_LIVE_VEHICLE_ALT_OFFSET_M", "12"))
            default_wgs84_h = oh + off

        snap_raw = (os.environ.get("TRANSIT_LIVE_SNAP_TO_GROUND") or "0").strip().lower()
        snap_to_ground = snap_raw not in ("0", "false", "no", "off")
        _post_raw = os.environ.get("TRANSIT_LIVE_VEHICLE_POST_Y_LIFT_M")
        if _post_raw is not None and str(_post_raw).strip() != "":
            post_y_lift_m = float(str(_post_raw).strip())
        elif not snap_to_ground:
            post_y_lift_m = 5.80
        else:
            post_y_lift_m = 0.0

        _clr_raw = os.environ.get("TRANSIT_LIVE_VEHICLE_CLEARANCE_M", "").strip()
        if _clr_raw:
            clearance_m = float(_clr_raw)
        else:
            # Legacy cm-stage numbers (140 / 50) became 140 m / 50 m on metre scenes.
            clearance_m = 1.40 if not snap_to_ground else 0.50

        max_jump_sq = self._blend_max_jump_m() ** 2
        near_sq = 90.0 * 90.0

        apply_now = time.monotonic()
        if self._last_apply_monotonic is not None:
            dt = apply_now - self._last_apply_monotonic
            if 1.0 <= dt <= 120.0:
                if self._cadence_ema_s is None:
                    self._cadence_ema_s = dt
                else:
                    self._cadence_ema_s = 0.35 * dt + 0.65 * self._cadence_ema_s
        self._last_apply_monotonic = apply_now

        blend_dur = self._blend_duration_s()

        scene_r2 = self._scene_focus_radius_sq_m()
        anchor_xyz: Optional[Tuple[float, float, float]] = None
        if scene_r2 is not None:
            ac = geo.latlon_to_usd(self._center_latlon[0], self._center_latlon[1], default_wgs84_h)
            if ac:
                anchor_xyz = (float(ac[0]), float(ac[1]), float(ac[2]))

        targets: Dict[str, Dict[str, Any]] = {}
        seen: Set[str] = set()
        for v in vehicles:
            vid = sanitize_token(str(v["id"]))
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
                    y = y_osm + self._osm_y_offset_m()
                    used_osm_y = True
            if not used_osm_y:
                y += post_y_lift_m + clearance_m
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
            is_tram = bool(v.get("is_tram"))
            scale_m = TRAM_SCALE_M if is_tram else BUS_SCALE_M
            color = TRAM_COLOR if is_tram else BUS_COLOR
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
                "xyz": (x, y, z),
                "yaw": yaw,
                "scale_m": scale_m,
                "color": color,
                "is_tram": is_tram,
                "feedMeta": feed_meta,
            }
            seen.add(vid)

        from younite.payload_orchestrator_core_extension import hide as _hide

        to_remove = [k for k in self._known_prim_paths if k not in seen]
        for k in to_remove:
            self._blend.pop(k, None)
            self._prev_target_xz.pop(k, None)
            self._last_yaw.pop(k, None)
            self._smoothed_yaw.pop(k, None)
            self._vehicle_handles.pop(k, None)
            p = self._known_prim_paths.pop(k, None)
            if p:
                try:
                    _hide(p, source=PAYLOAD_ORCHESTRATOR_SOURCE)
                except Exception:
                    pass
                self._free_slots.append(p)

        t_now = time.monotonic()
        blend_queue: List[Tuple[str, Dict[str, Any], Tuple[float, float, float, float], float]] = []
        for vid, t in targets.items():
            tx, ty, tz = t["xyz"]
            yaw = float(t["yaw"])
            scale_m = t["scale_m"]
            color = t["color"]
            is_tram = bool(t.get("is_tram"))

            prim_path = self._known_prim_paths.get(vid)
            if prim_path is None:
                self._acquire_slot_for_new_vehicle(
                    stage, vid, (tx, ty, tz), yaw, scale_m, color, is_tram=is_tram
                )
                self._blend.pop(vid, None)
                continue

            xf_prim = stage.GetPrimAtPath(prim_path)
            if not xf_prim or not xf_prim.IsValid():
                handles = self._create_vehicle_prim(
                    stage, prim_path, (tx, ty, tz), yaw, scale_m, color, is_tram=is_tram
                )
                self._vehicle_handles[vid] = handles
                self._blend.pop(vid, None)
                continue

            handles = self._ensure_handles(stage, vid, prim_path)
            if handles is None:
                handles = self._create_vehicle_prim(
                    stage, prim_path, (tx, ty, tz), yaw, scale_m, color, is_tram=is_tram
                )
                self._vehicle_handles[vid] = handles
                self._blend.pop(vid, None)
                continue

            cur = self._read_pose_from_handles(handles)
            if cur is None:
                self._write_pose(handles, (tx, ty, tz), yaw)
                self._blend.pop(vid, None)
                continue

            cx, cy, cz, cyaw = cur
            dx = tx - cx
            dy = ty - cy
            dz = tz - cz
            dist_sq = dx * dx + dy * dy + dz * dz
            jump_sq = dx * dx + dz * dz
            if dist_sq <= near_sq or jump_sq > max_jump_sq:
                self._write_pose(handles, (tx, ty, tz), yaw)
                self._blend.pop(vid, None)
                continue

            blend_queue.append((vid, t, (cx, cy, cz, cyaw), float(jump_sq)))

        graph: Optional[Any] = None
        if self._transit_osm_routing_enabled() and blend_queue and self._ensure_osm_graph():
            graph = self._osm_graph
        ox, oy, oz = (0.0, 0.0, 0.0)
        if graph is not None:
            ox, _oy, oz = self._get_osm_roads_offset(stage)
        budget = self._osm_route_max_per_poll() if graph is not None else 0
        use_main_comp = self._osm_main_component_only()
        blend_queue.sort(key=lambda row: -row[3])

        for vid, t, cur4, _jq in blend_queue:
            cx, cy, cz, cyaw = cur4
            tx, ty, tz = t["xyz"]
            yaw = float(t["yaw"])
            is_tram = bool(t.get("is_tram"))
            mode_veh = self._transit_osm_route_mode_for_vehicle(is_tram)
            main_comp: Optional[int] = None
            if graph is not None and use_main_comp:
                try:
                    main_comp = graph.main_component_id(mode_veh)
                except Exception:
                    main_comp = None
            p0w = (cx, cy, cz)
            p1w = (tx, ty, tz)
            poly: List[Tuple[float, float, float]] = [p0w, p1w]
            cum = polyline_cumulative_len(poly)
            routed = False
            if graph is not None and budget > 0:
                alt = self._try_build_osm_polyline_world(
                    graph, ox, oz, mode_veh, p0w, p1w, main_comp
                )
                if alt:
                    poly, cum = alt
                    budget -= 1
                    routed = True
            if not routed:
                sub = self._subdivide_straight_with_osm_y(stage, p0w, p1w)
                if sub:
                    poly, cum = sub
            self._blend[vid] = {
                "poly": poly,
                "cum": cum,
                "y0": cyaw,
                "y1": yaw,
                "t0": t_now,
                "dur": blend_dur,
                "seg_idx": 0,
            }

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
