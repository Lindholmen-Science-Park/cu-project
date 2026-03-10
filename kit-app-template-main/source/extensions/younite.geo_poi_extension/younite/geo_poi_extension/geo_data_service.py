"""
Geo Data Service - Dynamically creates POI markers from JSON data.

Ported from the old monolithic implementation.

Logging note: use `print()` (carb logs may be invisible in this environment).
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional

import omni.usd
from pxr import UsdGeom, Gf

from younite.payload_orchestrator_core_extension import show_hide, batch_show_hide, Priority


class GeoDataService:
    """Service for loading and visualizing geo-referenced POI data."""

    CESIUM_GEOREFERENCE_PATH = "/CesiumGeoreference"

    def __init__(self):
        self._pois_parent_path = "/World/POIs"
        self._geo_utils_path = None
        self._loaded_pois: Dict[str, str] = {}  # poi_id -> prim_path
        self._ecef_to_usd_matrix = None

    # ------------------------------------------------------------------
    # Coordinate conversion
    # ------------------------------------------------------------------

    def _read_cesium_transform(self):
        """Read the ECEF-to-USD transform from the CesiumGeoreferencePrim."""
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return None
            prim = stage.GetPrimAtPath(self.CESIUM_GEOREFERENCE_PATH)
            if not prim or not prim.IsValid():
                return None
            attr = prim.GetAttribute("cesium:ecefToUsdTransform")
            if not attr or not attr.IsValid():
                return None
            mtx = attr.Get()
            if mtx is None:
                return None
            print(f"[GEO_DATA] Using Cesium georeference at {self.CESIUM_GEOREFERENCE_PATH}")
            return mtx
        except Exception as e:
            print(f"[GEO_DATA] Could not read Cesium georeference: {e}")
            return None

    def _get_converter(self):
        """Return a callable ``(lat, lon, height) -> (x, y, z)`` that uses the
        Cesium georeference when available, falling back to the legacy
        flat-earth approximation.
        """
        if self._ecef_to_usd_matrix is None:
            self._ecef_to_usd_matrix = self._read_cesium_transform()

        geo_utils = self._get_geo_utils_module()

        if self._ecef_to_usd_matrix is not None and geo_utils is not None:
            mtx = self._ecef_to_usd_matrix
            convert = geo_utils.lat_lon_to_scene_coords_cesium
            return lambda lat, lon, h: convert(lat, lon, h, mtx)

        if geo_utils is not None:
            print("[GEO_DATA] Cesium georeference not found — using legacy flat-earth conversion")
            return geo_utils.lat_lon_to_scene_coords

        return None

    def _get_geo_utils_module(self):
        """Import the ``geo_utils`` module dynamically."""
        if self._geo_utils_path is None:
            try:
                import sys

                def find_source_data_dir():
                    probe = Path(__file__).resolve()
                    for _ in range(10):
                        if probe.name == "source" and (probe / "data").exists():
                            return probe / "data"
                        data_dir = probe / "data"
                        if data_dir.exists() and (data_dir / "geo_utils.py").exists():
                            return data_dir
                        if probe.name == "kit-app-template-main" and (probe / "source" / "data").exists():
                            return probe / "source" / "data"
                        parent = probe.parent
                        if parent == probe:
                            break
                        probe = parent
                    return None

                data_dir = find_source_data_dir()
                if not data_dir:
                    print("[GEO_DATA] Could not find source/data directory")
                    return None

                data_dir_str = str(data_dir)
                if data_dir_str not in sys.path:
                    sys.path.insert(0, data_dir_str)

                import geo_utils  # type: ignore

                self._geo_utils_path = "geo_utils"
                return geo_utils
            except ImportError as e:
                print(f"[GEO_DATA] Failed to import geo_utils: {e}")
                return None

        try:
            import importlib
            return importlib.import_module(self._geo_utils_path)
        except Exception as e:
            print(f"[GEO_DATA] Failed to import geo_utils module: {e}")
            return None

    def load_geo_data(self, json_path: str) -> Optional[Dict[str, Any]]:
        """Load POI data from a JSON file."""
        try:
            json_file = Path(json_path)
            if not json_file.exists():
                print(f"[GEO_DATA] JSON file not found: {json_path}")
                return None

            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            print(f"[GEO_DATA] ✓ Loaded geo data from {json_path}")
            return data
        except Exception as e:
            print(f"[GEO_DATA] ❌ Error loading geo data: {e}")
            return None

    def create_poi_marker(
        self,
        poi_id: str,
        name: str,
        lat: float,
        lon: float,
        color: List[float] = [1.0, 0.0, 0.0],
        height_offset: float = 0.0,
    ) -> Optional[str]:
        """Create a vertical pole marker for a POI."""
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                print("[GEO_DATA] No stage available")
                return None

            convert = self._get_converter()
            if not convert:
                print("[GEO_DATA] Cannot convert lat/lon — no conversion backend available")
                return None

            x, y, z = convert(lat, lon, height_offset)
            print(f"[GEO_DATA] Converting POI '{name}': lat={lat}, lon={lon} -> scene coords ({x:.2f}, {y:.2f}, {z:.2f})")

            pois_parent = stage.GetPrimAtPath(self._pois_parent_path)
            if not pois_parent or not pois_parent.IsValid():
                world_prim = stage.GetPrimAtPath("/World")
                if not world_prim or not world_prim.IsValid():
                    print("[GEO_DATA] /World prim not found")
                    return None

                UsdGeom.Xform.Define(stage, self._pois_parent_path)
                print(f"[GEO_DATA] Created POIs parent at {self._pois_parent_path}")

            poi_path = f"{self._pois_parent_path}/{poi_id}"

            existing_prim = stage.GetPrimAtPath(poi_path)
            if existing_prim and existing_prim.IsValid():
                stage.RemovePrim(poi_path)

            poi_xform = UsdGeom.Xform.Define(stage, poi_path)
            if not poi_xform:
                print(f"[GEO_DATA] Failed to create POI Xform at {poi_path}")
                return None

            xformable = UsdGeom.Xformable(poi_xform)
            xformable.ClearXformOpOrder()
            translate_op = xformable.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
            translate_op.Set(Gf.Vec3d(x, y, z))

            prim = stage.GetPrimAtPath(poi_path)
            prim.SetCustomDataByKey("geo:lat", str(lat))
            prim.SetCustomDataByKey("geo:lon", str(lon))
            prim.SetCustomDataByKey("geo:name", name)
            prim.SetCustomDataByKey("geo:id", poi_id)

            DEFAULT_POLE_HEIGHT = 50000.0  # 500 metres in cm
            DEFAULT_POLE_SIZE = 500.0  # 5 metres in cm

            pole_path = f"{poi_path}/MarkerPole"
            pole_box = UsdGeom.Cube.Define(stage, pole_path)
            if pole_box:
                pole_box.GetSizeAttr().Set(DEFAULT_POLE_SIZE)
                pole_xform = UsdGeom.Xformable(pole_box)
                pole_xform.ClearXformOpOrder()
                scale_op = pole_xform.AddScaleOp(UsdGeom.XformOp.PrecisionDouble)
                scale_y = DEFAULT_POLE_HEIGHT / DEFAULT_POLE_SIZE
                scale_op.Set(Gf.Vec3d(1.0, scale_y, 1.0))

                pole_prim = stage.GetPrimAtPath(pole_path)
                if pole_prim:
                    from pxr import Sdf

                    try:
                        display_color_attr = pole_prim.CreateAttribute("primvars:displayColor", Sdf.ValueTypeNames.Color3fArray)
                        if display_color_attr:
                            display_color_attr.Set([Gf.Vec3f(float(color[0]), float(color[1]), float(color[2]))])
                    except Exception as e:
                        print(f"[GEO_DATA] Could not set display color: {e}")

                show_hide(pole_path, True, source="geo_poi")

                print(f"[GEO_DATA] Created pole box at {pole_path} with size={DEFAULT_POLE_SIZE}, scale_y={scale_y:.2f}")

            show_hide(poi_path, False, source="geo_poi")

            final_prim = stage.GetPrimAtPath(poi_path)
            if final_prim and final_prim.IsValid():
                pole_prim = stage.GetPrimAtPath(pole_path)
                if pole_prim and pole_prim.IsValid():
                    print(f"[GEO_DATA] ✓ Created POI marker '{name}' at ({x:.2f}, {y:.2f}, {z:.2f}), pole path: {pole_path}")
                else:
                    print(f"[GEO_DATA] ⚠️ POI created but pole prim not found at {pole_path}")
            else:
                print(f"[GEO_DATA] ❌ POI prim not valid at {poi_path}")

            self._loaded_pois[poi_id] = poi_path
            return poi_path
        except Exception as e:
            print(f"[GEO_DATA] ❌ Error creating POI marker: {e}")
            return None

    def load_and_create_pois(self, json_path: str, plane_height: float = 50.0) -> bool:
        """Load POI data from JSON and create all markers."""
        _ = plane_height
        data = self.load_geo_data(json_path)
        if not data:
            return False

        pois = data.get("pois", [])
        if not pois:
            print("[GEO_DATA] No POIs found in data file")
            return False

        success_count = 0
        for poi_data in pois:
            if not poi_data.get("enabled", True):
                continue

            poi_id = poi_data.get("id")
            if not poi_id:
                print("[GEO_DATA] POI missing 'id' field, skipping")
                continue

            marker_path = self.create_poi_marker(
                poi_id=poi_id,
                name=poi_data.get("name", poi_id),
                lat=poi_data.get("lat"),
                lon=poi_data.get("lon"),
                color=poi_data.get("color", [1.0, 0.0, 0.0]),
                height_offset=0.0,
            )

            if marker_path:
                success_count += 1

        print(f"[GEO_DATA] ✓ Created {success_count}/{len(pois)} POI markers")
        return success_count > 0

    def set_poi_markers_visible(self, visible: bool) -> bool:
        """Toggle visibility of all POI markers."""
        try:
            items = [(path, visible) for path in self._loaded_pois.values()]
            batch_show_hide(items, source="geo_poi", group="poi_visibility")
            print(f"[GEO_DATA] ✓ POI markers {'shown' if visible else 'hidden'}")
            return True
        except Exception as e:
            print(f"[GEO_DATA] ❌ Error toggling POI visibility: {e}")
            return False

    def clear_pois(self):
        """Remove all created POI markers."""
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            for _poi_id, poi_path in self._loaded_pois.items():
                prim = stage.GetPrimAtPath(poi_path)
                if prim and prim.IsValid():
                    stage.RemovePrim(poi_path)

            self._loaded_pois.clear()
            self._ecef_to_usd_matrix = None
            print("[GEO_DATA] ✓ Cleared all POI markers")
        except Exception as e:
            print(f"[GEO_DATA] ❌ Error clearing POIs: {e}")

