"""
Geospatial coordinate conversion between WGS84 (lat/lon/height) and USD scene coordinates.

Reads the CesiumGeoreferencePrim origin and the CesiumTileset translate from the
stage, then provides bidirectional conversion using a local tangent plane (ENU)
approximation — accurate to <1 m within ~10 km of the origin.

When the tileset translate is unset, composed city tiles sit at CBO false-origin
metres (~4 km from Cesium ENU origin). ``load_from_stage`` then adds that CBO XZ
so ``latlon_to_usd`` / ``usd_to_latlon`` match the city — IoT, transit, GPS, and
teleports inherit it. Offline OSM bake uses the same offset in ``generate_roads.py``.

Axis mapping (Y-up scene with metersPerUnit = 1):
    East  -> +X
    Up    -> +Y
    North -> -Z
"""

from __future__ import annotations

import math
from typing import Optional, Tuple

_WGS84_A = 6_378_137.0
_WGS84_F = 1.0 / 298.257223563
_WGS84_E2 = 2.0 * _WGS84_F - _WGS84_F * _WGS84_F

_GEOREFERENCE_PRIM_PATH = "/CesiumGeoreference"

_instance: Optional["GeoCoordinateService"] = None


def get_geo_coordinate_service() -> Optional["GeoCoordinateService"]:
    return _instance


def _set_geo_coordinate_service(svc: Optional["GeoCoordinateService"]):
    global _instance
    _instance = svc


class GeoCoordinateService:
    """Lightweight WGS84 <-> USD coordinate converter."""

    def __init__(self):
        self._origin_lat_rad: float = 0.0
        self._origin_lon_rad: float = 0.0
        self._origin_height: float = 0.0
        self._origin_lat_deg: float = 0.0
        self._origin_lon_deg: float = 0.0
        self._scale: float = 1.0
        self._ready: bool = False
        self._subs = []
        self._m_per_deg_lat: float = 0.0
        self._m_per_deg_lon: float = 0.0
        self._tileset_offset: Tuple[float, float, float] = (0.0, 0.0, 0.0)

    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def origin(self) -> Tuple[float, float, float]:
        return (self._origin_lat_deg, self._origin_lon_deg, self._origin_height)

    def start(self):
        _set_geo_coordinate_service(self)
        self._observe_events()

    def stop(self):
        self._subs.clear()
        _set_geo_coordinate_service(None)

    def load_from_stage(self):
        """Read the CesiumGeoreferencePrim and tileset offset, precompute conversion constants."""
        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return False

            self._scale = 1.0 / (stage.GetMetadata("metersPerUnit") or 1.0)

            prim = stage.GetPrimAtPath(_GEOREFERENCE_PRIM_PATH)
            if not prim or not prim.IsValid():
                print("[geo] CesiumGeoreferencePrim not found — coordinate conversion unavailable")
                return False

            lat = prim.GetAttribute("cesium:georeferenceOrigin:latitude").Get()
            lon = prim.GetAttribute("cesium:georeferenceOrigin:longitude").Get()
            height = prim.GetAttribute("cesium:georeferenceOrigin:height").Get()

            if lat is None or lon is None:
                print("[geo] georeference origin attributes missing")
                return False

            self._origin_lat_deg = float(lat)
            self._origin_lon_deg = float(lon)
            self._origin_height = float(height or 0.0)
            self._origin_lat_rad = math.radians(self._origin_lat_deg)
            self._origin_lon_rad = math.radians(self._origin_lon_deg)

            sin_lat = math.sin(self._origin_lat_rad)
            cos_lat = math.cos(self._origin_lat_rad)
            N = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * sin_lat * sin_lat)
            self._m_per_deg_lat = math.radians(1.0) * (
                _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * sin_lat * sin_lat) ** 1.5)
            )
            self._m_per_deg_lon = math.radians(1.0) * N * cos_lat

            self._tileset_offset = self._read_tileset_offset(stage)
            self._ready = True
            self._apply_composed_city_xz()
            print(
                f"[geo] ready — origin ({self._origin_lat_deg:.6f}, {self._origin_lon_deg:.6f}, "
                f"h={self._origin_height:.1f}m), scale={self._scale}, "
                f"world XZ offset=({self._tileset_offset[0]:.1f}, {self._tileset_offset[1]:.1f}, {self._tileset_offset[2]:.1f})"
            )
            return True
        except Exception as e:
            print(f"[geo] failed to read georeference: {e}")
            return False

    def _read_tileset_offset(self, stage) -> Tuple[float, float, float]:
        try:
            from pxr import UsdGeom
            for path in ("/Cesium_World_Terrain",):
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    xformable = UsdGeom.Xformable(prim)
                    for op in xformable.GetOrderedXformOps():
                        if op.GetOpName() == "xformOp:translate":
                            val = op.Get()
                            if val is not None:
                                return (float(val[0]), float(val[1]), float(val[2]))
        except Exception:
            pass
        return (0.0, 0.0, 0.0)

    def _apply_composed_city_xz(self) -> None:
        """Add CBO city XZ when Cesium ENU does not already land on the tiles.

        Does not write ``/Cesium_World_Terrain`` — imagery stays where authored.
        ``latlon_to_city_aligned_usd`` then sees a ~0 delta and does not double-apply.
        """
        try:
            from .cbo_composed_world import cesium_to_city_xz_offset_m

            extra = cesium_to_city_xz_offset_m(self)
            if not extra:
                return
            dx, dz = float(extra[0]), float(extra[1])
            if (dx * dx + dz * dz) ** 0.5 < 1.0:
                return
            ox, oy, oz = self._tileset_offset
            self._tileset_offset = (ox + dx, oy, oz + dz)
            print(
                f"[geo] CBO city XZ applied ({dx:.1f}, {dz:.1f}) — "
                "WGS84 now maps onto composed city tiles"
            )
        except Exception as e:
            print(f"[geo] CBO city XZ skipped: {e}")

    def latlon_to_usd(
        self, lat: float, lon: float, height: float = 0.0
    ) -> Optional[Tuple[float, float, float]]:
        if not self._ready:
            return None
        d_lat = lat - self._origin_lat_deg
        d_lon = lon - self._origin_lon_deg
        d_h = height - self._origin_height
        east_m = d_lon * self._m_per_deg_lon
        north_m = d_lat * self._m_per_deg_lat
        up_m = d_h
        ox, oy, oz = self._tileset_offset
        x = east_m * self._scale + ox
        y = up_m * self._scale + oy
        z = -north_m * self._scale + oz
        return (x, y, z)

    def usd_to_latlon(
        self, x: float, y: float, z: float
    ) -> Optional[Tuple[float, float, float]]:
        if not self._ready:
            return None
        ox, oy, oz = self._tileset_offset
        east_m = (x - ox) / self._scale
        up_m = (y - oy) / self._scale
        north_m = -(z - oz) / self._scale
        lat = self._origin_lat_deg + north_m / self._m_per_deg_lat
        lon = self._origin_lon_deg + east_m / self._m_per_deg_lon
        height = self._origin_height + up_m
        return (lat, lon, height)

    def _observe_events(self):
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.stage_core/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            _observe("younite.geo.latlonToUsd", self._on_latlon_to_usd)
            _observe("younite.geo.usdToLatlon", self._on_usd_to_latlon)
            # Web client uses short event names (livestream messaging).
            _observe("latlonToUsd", self._on_latlon_to_usd)
            _observe("usdToLatlon", self._on_usd_to_latlon)
            _observe("primWorldPosition", self._on_prim_world_position)
            _observe("poiSpawnPosition", self._on_poi_spawn_position)
            _observe("sceneGroundSnap", self._on_scene_ground_snap)
            _observe("younite.geo.crsToUsd", self._on_crs_to_usd)
            _observe("crsToUsd", self._on_crs_to_usd)
        except Exception as e:
            print(f"[geo] event registration failed: {e}")

    @staticmethod
    def _snap_scene_xyz(x: float, y: float, z: float) -> Tuple[float, float, float]:
        """Navmesh ground snap for geo / bird-eye ad-hoc pin coords — not indoor POI prims."""
        from .geo_teleport_transform import snap_geo_scene_position_to_ground

        return snap_geo_scene_position_to_ground(float(x), float(y), float(z), quiet=True)

    @staticmethod
    def resolve_pin_teleport_xyz(
        x: float, y: float, z: float, *, snap_to_ground: bool
    ) -> Tuple[float, float, float]:
        """World coords for ``pinTeleport`` — snap only when the web client opts in."""
        if not snap_to_ground:
            return float(x), float(y), float(z)
        return GeoCoordinateService._snap_scene_xyz(x, y, z)

    @staticmethod
    def _dispatch_geo_results(event_names: tuple, response: dict) -> None:
        from younite.messaging_core_extension.message_utils import dispatch_to_events2

        for name in event_names:
            dispatch_to_events2(name, response)

    def _resolve_prim_path(self, stage, payload: dict) -> str:
        prim_path = str(payload.get("primPath") or payload.get("prim_path") or "").strip()
        if prim_path:
            return prim_path
        leaf = str(payload.get("xformId") or payload.get("xform_id") or "").strip()
        if not leaf:
            return ""
        direct = f"/World/{leaf}"
        prim = stage.GetPrimAtPath(direct)
        if prim and prim.IsValid():
            return direct
        from pxr import Usd, UsdGeom

        world = stage.GetPrimAtPath("/World")
        if not (world and world.IsValid()):
            return ""
        for p in Usd.PrimRange(world):
            if not p.IsValid() or p.GetName() != leaf:
                continue
            if p.IsA(UsdGeom.Xform):
                return str(p.GetPath())
        return ""

    def _on_prim_world_position(self, event):
        request_id = ""
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            import omni.usd
            from pxr import Usd, UsdGeom

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            request_id = str(payload.get("requestId") or "")
            print(
                f"[geo][primWorldPosition] start requestId={request_id!r} "
                f"primPath={payload.get('primPath')!r} xformId={payload.get('xformId')!r}"
            )
            stage = omni.usd.get_context().get_stage()
            response: dict = {"requestId": request_id}
            if not stage:
                response.update({"success": False, "error": "no stage"})
                self._dispatch_geo_results(("primWorldPositionResult",), response)
                return
            prim_path = self._resolve_prim_path(stage, payload)
            if not prim_path:
                response.update({"success": False, "error": "prim not specified"})
                self._dispatch_geo_results(("primWorldPositionResult",), response)
                return
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                response.update(
                    {"success": False, "error": "prim not found", "primPath": prim_path}
                )
                self._dispatch_geo_results(("primWorldPositionResult",), response)
                return
            xformable = UsdGeom.Xformable(prim)
            if not xformable:
                response.update(
                    {"success": False, "error": "not xformable", "primPath": prim_path}
                )
                self._dispatch_geo_results(("primWorldPositionResult",), response)
                return
            mat = xformable.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            t = mat.ExtractTranslation()
            response.update(
                {
                    "success": True,
                    "primPath": prim_path,
                    "x": float(t[0]),
                    "y": float(t[1]),
                    "z": float(t[2]),
                }
            )
            self._dispatch_geo_results(("primWorldPositionResult",), response)
            print(
                f"[geo][primWorldPosition] done requestId={request_id!r} success={response.get('success')} "
                f"primPath={response.get('primPath')!r}"
            )
        except Exception as e:
            print(f"[geo][primWorldPosition] error requestId={request_id!r}: {e}")
            self._dispatch_geo_results(
                ("primWorldPositionResult",),
                {"requestId": request_id, "success": False, "error": str(e)},
            )

    def _on_poi_spawn_position(self, event):
        """Walkable spawn pose for a POI prim — same as ``poiTeleport`` (not coin Xform height)."""
        request_id = ""
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            import omni.usd

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            request_id = str(payload.get("requestId") or "")
            stage = omni.usd.get_context().get_stage()
            response: dict = {"requestId": request_id}
            if not stage:
                response.update({"success": False, "error": "no stage"})
                self._dispatch_geo_results(("poiSpawnPositionResult",), response)
                return
            prim_path = self._resolve_prim_path(stage, payload)
            if not prim_path:
                response.update({"success": False, "error": "prim not specified"})
                self._dispatch_geo_results(("poiSpawnPositionResult",), response)
                return
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                response.update(
                    {"success": False, "error": "prim not found", "primPath": prim_path}
                )
                self._dispatch_geo_results(("poiSpawnPositionResult",), response)
                return
            from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

            tp = get_teleport_service()
            if not tp:
                response.update({"success": False, "error": "TeleportService not available"})
                self._dispatch_geo_results(("poiSpawnPositionResult",), response)
                return
            spawn_translate, _, _ = tp._read_spawn_point_transform(prim)
            # Match poiTeleport — authored POI height, not geo ground snap (see poi_routes.py).
            response.update(
                {
                    "success": True,
                    "primPath": prim_path,
                    "x": float(spawn_translate[0]),
                    "y": float(spawn_translate[1]),
                    "z": float(spawn_translate[2]),
                }
            )
            self._dispatch_geo_results(("poiSpawnPositionResult",), response)
        except Exception as e:
            print(f"[geo][poiSpawnPosition] error requestId={request_id!r}: {e}")
            self._dispatch_geo_results(
                ("poiSpawnPositionResult",),
                {"requestId": request_id, "success": False, "error": str(e)},
            )

    def _on_scene_ground_snap(self, event):
        """Explicit RPC: snap arbitrary scene XYZ to walkable navmesh (geo tooling — not CU bookmarks)."""
        request_id = ""
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            request_id = str(payload.get("requestId") or "")
            print(f"[geo][sceneGroundSnap] start requestId={request_id!r}")
            try:
                x = float(payload.get("x"))
                y = float(payload.get("y"))
                z = float(payload.get("z"))
            except (TypeError, ValueError):
                self._dispatch_geo_results(
                    (
                        "sceneGroundSnapResult",
                    ),
                    {"requestId": request_id, "success": False, "error": "invalid coordinates"},
                )
                return
            sx, sy, sz = self._snap_scene_xyz(x, y, z)
            self._dispatch_geo_results(
                ("sceneGroundSnapResult",),
                {
                    "requestId": request_id,
                    "success": True,
                    "x": sx,
                    "y": sy,
                    "z": sz,
                },
            )
            print(f"[geo][sceneGroundSnap] done requestId={request_id!r} success=True")
        except Exception as e:
            print(f"[geo][sceneGroundSnap] error requestId={request_id!r}: {e}")
            self._dispatch_geo_results(
                ("sceneGroundSnapResult",),
                {"requestId": request_id, "success": False, "error": str(e)},
            )

    def _on_latlon_to_usd(self, event):
        try:
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload, dispatch_to_events2,
            )
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            lat = float(payload.get("lat") or payload.get("latitude") or 0.0)
            lon = float(payload.get("lon") or payload.get("longitude") or 0.0)
            height = float(payload.get("height") or payload.get("altitude") or 0.0)
            request_id = str(payload.get("requestId") or "")
            result = self.latlon_to_usd(lat, lon, height)
            response = {"requestId": request_id, "lat": lat, "lon": lon, "height": height}
            if result:
                response.update({"usd": {"x": result[0], "y": result[1], "z": result[2]}, "success": True})
            else:
                response.update({"success": False, "error": "georeference not ready"})
            self._dispatch_geo_results(
                ("younite.geo.latlonToUsdResult", "latlonToUsdResult"), response
            )
        except Exception as e:
            print(f"[geo] latlonToUsd error: {e}")

    def _on_usd_to_latlon(self, event):
        request_id = ""
        try:
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload, dispatch_to_events2,
            )
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            x = float(payload.get("x") or 0.0)
            y = float(payload.get("y") or 0.0)
            z = float(payload.get("z") or 0.0)
            request_id = str(payload.get("requestId") or "")
            print(f"[geo][usdToLatlon] start requestId={request_id!r} ready={self._ready}")
            result = self.usd_to_latlon(x, y, z)
            response = {"requestId": request_id, "usd": {"x": x, "y": y, "z": z}}
            if result:
                response.update({"lat": result[0], "lon": result[1], "height": result[2], "success": True})
            else:
                response.update({"success": False, "error": "georeference not ready"})
            self._dispatch_geo_results(
                ("younite.geo.usdToLatlonResult", "usdToLatlonResult"), response
            )
            print(
                f"[geo][usdToLatlon] done requestId={request_id!r} success={response.get('success')}"
            )
        except Exception as e:
            print(f"[geo][usdToLatlon] error requestId={request_id!r}: {e}")
            self._dispatch_geo_results(
                ("younite.geo.usdToLatlonResult", "usdToLatlonResult"),
                {"requestId": request_id, "success": False, "error": str(e)},
            )

    def _on_crs_to_usd(self, event):
        """Convert ``geo`` block (any supported CRS) → tile-local + WGS84 + USD world."""
        request_id = ""
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            from .crs_coordinate_service import convert_geo_payload_to_results, read_stage_meters_per_unit

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            request_id = str(payload.get("requestId") or "")
            geo = payload.get("geo")
            if not isinstance(geo, dict):
                for key in ("crs", "coordinates", "x", "y"):
                    if key in payload:
                        geo = payload
                        break
            if not isinstance(geo, dict):
                self._dispatch_geo_results(
                    ("younite.geo.crsToUsdResult", "crsToUsdResult"),
                    {"requestId": request_id, "success": False, "error": "geo block required"},
                )
                return
            mpu = read_stage_meters_per_unit()
            result = convert_geo_payload_to_results(
                geo, include_runtime_usd=True, meters_per_unit=mpu
            )
            result["requestId"] = request_id
            self._dispatch_geo_results(
                ("younite.geo.crsToUsdResult", "crsToUsdResult"), result
            )
        except Exception as e:
            print(f"[geo][crsToUsd] error requestId={request_id!r}: {e}")
            self._dispatch_geo_results(
                ("younite.geo.crsToUsdResult", "crsToUsdResult"),
                {"requestId": request_id, "success": False, "error": str(e)},
            )
