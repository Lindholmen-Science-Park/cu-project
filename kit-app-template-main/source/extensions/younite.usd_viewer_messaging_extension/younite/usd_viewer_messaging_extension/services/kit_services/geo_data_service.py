"""
Geo Data Service - Dynamically creates POI markers from JSON data.

This service reads geo-referenced POI data from JSON files and creates
visual markers (poles) at the correct locations in the scene.
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional
import carb
import omni.usd
from pxr import UsdGeom, Gf, Usd


class GeoDataService:
    """Service for loading and visualizing geo-referenced POI data."""
    
    def __init__(self):
        self._pois_parent_path = "/World/GeoDataLayer/POIs"
        self._geo_utils_path = None
        self._loaded_pois: Dict[str, str] = {}  # poi_id -> prim_path
        
    def _get_geo_utils(self):
        """Import geo_utils module dynamically."""
        if self._geo_utils_path is None:
            # Find source/data directory by ascending directory tree
            try:
                import sys
                
                def find_source_data_dir():
                    """Find source/data directory by ascending from current file location."""
                    probe = Path(__file__).resolve()
                    for _ in range(10):  # Try up to 10 levels up
                        # Check if we're in a 'source' directory
                        if probe.name == "source" and (probe / "data").exists():
                            return probe / "data"
                        # Also check if 'data' exists at current level
                        data_dir = probe / "data"
                        if data_dir.exists() and (data_dir / "geo_utils.py").exists():
                            return data_dir
                        # Check if we're in kit-app-template-main
                        if probe.name == "kit-app-template-main" and (probe / "source" / "data").exists():
                            return probe / "source" / "data"
                        parent = probe.parent
                        if parent == probe:  # Reached root
                            break
                        probe = parent
                    return None
                
                data_dir = find_source_data_dir()
                if not data_dir:
                    carb.log_error("[GEO_DATA] Could not find source/data directory")
                    return None
                
                # Add data directory to path if not already there
                data_dir_str = str(data_dir)
                if data_dir_str not in sys.path:
                    sys.path.insert(0, data_dir_str)
                
                # Try importing
                import geo_utils
                self._geo_utils_path = "geo_utils"
                print(f"[GEO_DATA] Successfully imported geo_utils from {data_dir}")
                return geo_utils.lat_lon_to_scene_coords
            except ImportError as e:
                carb.log_error(f"[GEO_DATA] Failed to import geo_utils: {e}")
                import traceback
                carb.log_error(traceback.format_exc())
                return None
        
        try:
            import importlib
            geo_utils = importlib.import_module(self._geo_utils_path)
            return geo_utils.lat_lon_to_scene_coords
        except Exception as e:
            carb.log_error(f"[GEO_DATA] Failed to import geo_utils module: {e}")
            return None
    
    def load_geo_data(self, json_path: str) -> Optional[Dict[str, Any]]:
        """
        Load POI data from a JSON file.
        
        Args:
            json_path: Path to JSON file containing POI data
        
        Returns:
            Dictionary with POI data, or None if failed
        """
        try:
            json_file = Path(json_path)
            if not json_file.exists():
                carb.log_error(f"[GEO_DATA] JSON file not found: {json_path}")
                return None
            
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            print(f"[GEO_DATA] ✓ Loaded geo data from {json_path}")
            return data
            
        except Exception as e:
            carb.log_error(f"[GEO_DATA] ❌ Error loading geo data: {e}")
            return None
    
    def create_poi_marker(
        self,
        poi_id: str,
        name: str,
        lat: float,
        lon: float,
        color: List[float] = [1.0, 0.0, 0.0],
        height_offset: float = 0.0
    ) -> Optional[str]:
        """
        Create a vertical pole marker for a POI.
        
        Args:
            poi_id: Unique identifier for the POI
            name: Display name
            lat: Latitude in degrees
            lon: Longitude in degrees
            color: RGB color tuple (0-1 range)
            pole_height: Height of the pole in cm
            pole_radius: Radius of the pole in cm
            height_offset: Height offset in meters (for plane level)
        
        Returns:
            Path to created marker prim, or None if failed
        """
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                carb.log_warn("[GEO_DATA] No stage available")
                return None
            
            # Get conversion function
            lat_lon_to_scene_coords = self._get_geo_utils()
            if not lat_lon_to_scene_coords:
                carb.log_error("[GEO_DATA] Cannot convert lat/lon without geo_utils")
                return None
            
            # Convert lat/lon to scene coordinates (at ground level, height_offset will be added)
            # Note: POIs are created under GeoDataLayer which is already at Y=5000 (plane level)
            # So we use height_offset=0 and let the parent transform handle the plane height
            x, y, z = lat_lon_to_scene_coords(lat, lon, height_offset)
            
            print(f"[GEO_DATA] Converting POI '{name}': lat={lat}, lon={lon} -> scene coords ({x:.2f}, {y:.2f}, {z:.2f})")
            
            # Ensure POIs parent exists
            pois_parent = stage.GetPrimAtPath(self._pois_parent_path)
            if not pois_parent or not pois_parent.IsValid():
                # Create parent hierarchy
                world_prim = stage.GetPrimAtPath("/World")
                if not world_prim or not world_prim.IsValid():
                    carb.log_error("[GEO_DATA] /World prim not found")
                    return None
                
                geo_layer = stage.GetPrimAtPath("/World/GeoDataLayer")
                if not geo_layer or not geo_layer.IsValid():
                    carb.log_warn("[GEO_DATA] /World/GeoDataLayer not found, creating it")
                    UsdGeom.Xform.Define(stage, "/World/GeoDataLayer")
                
                UsdGeom.Xform.Define(stage, self._pois_parent_path)
                print(f"[GEO_DATA] Created POIs parent at {self._pois_parent_path}")
            
            # Create POI Xform
            poi_path = f"{self._pois_parent_path}/{poi_id}"
            
            # Remove existing if present
            existing_prim = stage.GetPrimAtPath(poi_path)
            if existing_prim and existing_prim.IsValid():
                stage.RemovePrim(poi_path)
            
            poi_xform = UsdGeom.Xform.Define(stage, poi_path)
            if not poi_xform:
                carb.log_error(f"[GEO_DATA] Failed to create POI Xform at {poi_path}")
                return None
            
            # Set position (relative to POIs parent, which is under GeoDataLayer)
            xformable = UsdGeom.Xformable(poi_xform)
            xformable.ClearXformOpOrder()
            translate_op = xformable.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
            translate_op.Set(Gf.Vec3d(x, y, z))
            
            # Add custom data with geo coordinates
            prim = stage.GetPrimAtPath(poi_path)
            prim.SetCustomDataByKey("geo:lat", str(lat))
            prim.SetCustomDataByKey("geo:lon", str(lon))
            prim.SetCustomDataByKey("geo:name", name)
            prim.SetCustomDataByKey("geo:id", poi_id)
            
            # Create vertical pole using a tall thin box (more reliable than rotated cylinder)
            # Default dimensions: 100m height, 5m x 5m cross-section
            DEFAULT_POLE_HEIGHT = 10000.0  # 100 meters in cm
            DEFAULT_POLE_SIZE = 500.0      # 5 meters in cm (width/depth)
            
            pole_path = f"{poi_path}/MarkerPole"
            
            # Use a tall box instead of rotated cylinder for better reliability
            pole_box = UsdGeom.Cube.Define(stage, pole_path)
            if pole_box:
                # Set size: width=X, height=Y (vertical), depth=Z
                pole_box.GetSizeAttr().Set(DEFAULT_POLE_SIZE)
                
                # Scale it to be tall and thin (vertical pole)
                pole_xform = UsdGeom.Xformable(pole_box)
                pole_xform.ClearXformOpOrder()
                
                # Scale: make it tall (Y-axis) while keeping X and Z small
                scale_op = pole_xform.AddScaleOp(UsdGeom.XformOp.PrecisionDouble)
                scale_y = DEFAULT_POLE_HEIGHT / DEFAULT_POLE_SIZE  # Scale factor to make it 100m tall
                scale_op.Set(Gf.Vec3d(1.0, scale_y, 1.0))  # Scale Y-axis to make it tall
                
                # Set color using primvars:displayColor
                pole_prim = stage.GetPrimAtPath(pole_path)
                if pole_prim:
                    from pxr import Sdf
                    try:
                        # Create or get the displayColor attribute
                        display_color_attr = pole_prim.CreateAttribute("primvars:displayColor", Sdf.ValueTypeNames.Color3fArray)
                        if display_color_attr:
                            display_color_attr.Set([Gf.Vec3f(color[0], color[1], color[2])])
                    except Exception as e:
                        carb.log_warn(f"[GEO_DATA] Could not set display color: {e}")
                
                # Make visible
                imageable = UsdGeom.Imageable(pole_box)
                if imageable:
                    imageable.MakeVisible()
                
                print(f"[GEO_DATA] Created pole box at {pole_path} with size={DEFAULT_POLE_SIZE}, scale_y={scale_y:.2f}")
            
            # Make POI hidden by default (will be toggled via UI)
            imageable = UsdGeom.Imageable(poi_xform)
            if imageable:
                imageable.MakeInvisible()
            
            # Verify the prim exists and is valid
            final_prim = stage.GetPrimAtPath(poi_path)
            if final_prim and final_prim.IsValid():
                pole_prim = stage.GetPrimAtPath(pole_path)
                if pole_prim and pole_prim.IsValid():
                    print(f"[GEO_DATA] ✓ Created POI marker '{name}' at ({x:.2f}, {y:.2f}, {z:.2f}), pole path: {pole_path}")
                else:
                    carb.log_warn(f"[GEO_DATA] ⚠️ POI created but pole prim not found at {pole_path}")
            else:
                carb.log_error(f"[GEO_DATA] ❌ POI prim not valid at {poi_path}")
            
            self._loaded_pois[poi_id] = poi_path
            return poi_path
            
        except Exception as e:
            carb.log_error(f"[GEO_DATA] ❌ Error creating POI marker: {e}")
            return None
    
    def _create_reference_pole_at_origin(self) -> Optional[str]:
        """
        Create a reference pole directly at scene (0, 0, 0) without lat/lon conversion.
        This is used to verify coordinate system alignment.
        
        Returns:
            Path to created pole prim, or None if failed
        """
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                carb.log_warn("[GEO_DATA] No stage available for reference pole")
                return None
            
            # Ensure POIs parent exists
            pois_parent = stage.GetPrimAtPath(self._pois_parent_path)
            if not pois_parent or not pois_parent.IsValid():
                world_prim = stage.GetPrimAtPath("/World")
                if not world_prim or not world_prim.IsValid():
                    carb.log_error("[GEO_DATA] /World prim not found")
                    return None
                
                geo_layer = stage.GetPrimAtPath("/World/GeoDataLayer")
                if not geo_layer or not geo_layer.IsValid():
                    UsdGeom.Xform.Define(stage, "/World/GeoDataLayer")
                
                UsdGeom.Xform.Define(stage, self._pois_parent_path)
            
            # Create reference pole Xform directly at (0, 0, 0) relative to POIs parent
            pole_path = f"{self._pois_parent_path}/ReferenceOrigin"
            
            # Remove existing if present
            existing_prim = stage.GetPrimAtPath(pole_path)
            if existing_prim and existing_prim.IsValid():
                stage.RemovePrim(pole_path)
            
            pole_xform = UsdGeom.Xform.Define(stage, pole_path)
            if not pole_xform:
                carb.log_error(f"[GEO_DATA] Failed to create reference pole Xform")
                return None
            
            # Position directly at (0, 0, 0) - no conversion
            xformable = UsdGeom.Xformable(pole_xform)
            xformable.ClearXformOpOrder()
            translate_op = xformable.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
            translate_op.Set(Gf.Vec3d(0.0, 0.0, 0.0))  # Direct scene coordinates
            
            # Add custom data
            prim = stage.GetPrimAtPath(pole_path)
            prim.SetCustomDataByKey("geo:name", "Reference Origin (Scene 0,0,0)")
            prim.SetCustomDataByKey("geo:id", "reference_origin")
            prim.SetCustomDataByKey("geo:note", "Direct scene coordinates, no lat/lon conversion")
            
            # Create vertical pole (same dimensions as POI poles)
            DEFAULT_POLE_HEIGHT = 10000.0  # 100 meters in cm
            DEFAULT_POLE_SIZE = 500.0      # 5 meters in cm
            
            marker_path = f"{pole_path}/MarkerPole"
            pole_box = UsdGeom.Cube.Define(stage, marker_path)
            if pole_box:
                pole_box.GetSizeAttr().Set(DEFAULT_POLE_SIZE)
                
                # Scale to be tall (vertical)
                pole_box_xform = UsdGeom.Xformable(pole_box)
                pole_box_xform.ClearXformOpOrder()
                scale_op = pole_box_xform.AddScaleOp(UsdGeom.XformOp.PrecisionDouble)
                scale_y = DEFAULT_POLE_HEIGHT / DEFAULT_POLE_SIZE
                scale_op.Set(Gf.Vec3d(1.0, scale_y, 1.0))
                
                # Set yellow color for reference
                marker_prim = stage.GetPrimAtPath(marker_path)
                if marker_prim:
                    from pxr import Sdf
                    try:
                        display_color_attr = marker_prim.CreateAttribute("primvars:displayColor", Sdf.ValueTypeNames.Color3fArray)
                        if display_color_attr:
                            display_color_attr.Set([Gf.Vec3f(1.0, 1.0, 0.0)])  # Yellow
                    except Exception as e:
                        carb.log_warn(f"[GEO_DATA] Could not set display color: {e}")
                
                # Make visible
                imageable = UsdGeom.Imageable(pole_box)
                if imageable:
                    imageable.MakeVisible()
            
            # Make reference pole hidden by default (will be toggled via UI)
            imageable = UsdGeom.Imageable(pole_xform)
            if imageable:
                imageable.MakeInvisible()
            
            print(f"[GEO_DATA] ✓ Created reference pole at scene (0, 0, 0)")
            return pole_path
            
        except Exception as e:
            carb.log_error(f"[GEO_DATA] ❌ Error creating reference pole: {e}")
            return None
    
    def load_and_create_pois(self, json_path: str, plane_height: float = 50.0) -> bool:
        """
        Load POI data from JSON and create all markers.
        
        Args:
            json_path: Path to JSON file
            plane_height: Height of the data layer plane in meters (for positioning POIs)
        
        Returns:
            True if successful, False otherwise
        """
        data = self.load_geo_data(json_path)
        if not data:
            return False
        
        pois = data.get("pois", [])
        if not pois:
            carb.log_warn("[GEO_DATA] No POIs found in data file")
            return False
        
        # Create a test/reference pole directly at scene (0, 0, 0) - bypasses lat/lon conversion
        # This helps verify if the coordinate system is aligned correctly
        print("[GEO_DATA] Creating test reference pole at scene origin (0, 0, 0)")
        test_pole_path = self._create_reference_pole_at_origin()
        if test_pole_path:
            print("[GEO_DATA] ✓ Created reference pole at scene origin")
        
        success_count = 0
        for poi_data in pois:
            if not poi_data.get("enabled", True):
                continue
            
            poi_id = poi_data.get("id")
            if not poi_id:
                carb.log_warn("[GEO_DATA] POI missing 'id' field, skipping")
                continue
            
            # Note: GeoDataLayer is already at plane_height (Y=5000), so POIs should be at Y=0 relative to it
            # Pass height_offset=0 since the parent transform handles the plane height
            marker_path = self.create_poi_marker(
                poi_id=poi_id,
                name=poi_data.get("name", poi_id),
                lat=poi_data.get("lat"),
                lon=poi_data.get("lon"),
                color=poi_data.get("color", [1.0, 0.0, 0.0]),
                height_offset=0.0  # Position at ground level, parent GeoDataLayer handles plane offset
            )
            
            if marker_path:
                success_count += 1
        
        print(f"[GEO_DATA] ✓ Created {success_count}/{len(pois)} POI markers")
        return success_count > 0
    
    def set_poi_markers_visible(self, visible: bool) -> bool:
        """
        Toggle visibility of all POI markers (including reference pole).
        
        Args:
            visible: True to show markers, False to hide them
        
        Returns:
            True if successful, False otherwise
        """
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                carb.log_warn("[GEO_DATA] No stage available for POI visibility toggle")
                return False
            
            # Toggle visibility of all loaded POIs
            for poi_id, poi_path in self._loaded_pois.items():
                prim = stage.GetPrimAtPath(poi_path)
                if prim and prim.IsValid():
                    imageable = UsdGeom.Imageable(prim)
                    if imageable:
                        if visible:
                            imageable.MakeVisible()
                        else:
                            imageable.MakeInvisible()
            
            # Also toggle reference pole if it exists
            reference_pole_path = f"{self._pois_parent_path}/ReferenceOrigin"
            reference_prim = stage.GetPrimAtPath(reference_pole_path)
            if reference_prim and reference_prim.IsValid():
                imageable = UsdGeom.Imageable(reference_prim)
                if imageable:
                    if visible:
                        imageable.MakeVisible()
                    else:
                        imageable.MakeInvisible()
            
            print(f"[GEO_DATA] ✓ POI markers {'shown' if visible else 'hidden'}")
            return True
            
        except Exception as e:
            carb.log_error(f"[GEO_DATA] ❌ Error toggling POI visibility: {e}")
            return False
    
    def clear_pois(self):
        """Remove all created POI markers."""
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            
            for poi_id, poi_path in self._loaded_pois.items():
                prim = stage.GetPrimAtPath(poi_path)
                if prim and prim.IsValid():
                    stage.RemovePrim(poi_path)
            
            self._loaded_pois.clear()
            print("[GEO_DATA] ✓ Cleared all POI markers")
            
        except Exception as e:
            carb.log_error(f"[GEO_DATA] ❌ Error clearing POIs: {e}")

