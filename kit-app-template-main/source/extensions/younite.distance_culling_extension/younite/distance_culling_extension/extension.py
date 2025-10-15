"""
Distance Culling Extension
Culls distant objects based on camera distance for performance optimization
"""

import omni.ext
import omni.usd
import carb
from pxr import Usd, UsdGeom, UsdLux, Gf, Sdf
import asyncio
import os
from typing import Dict, Optional, Set
from .city_tile_manager import CityTileManager

class DistanceCullingManager:
    """Manages object culling based on camera distance"""
    
    def __init__(self):
        self.stage = None
        self.cullable_objects = {}  # Dictionary to store cullable objects and their configurations
        self.update_task = None
        self.is_running = False

        # Default cull distance (in world units) - can be overridden by scene attributes
        self.default_cull_distance = 40000.0  # 400m default (400m = 40,000 USD units)

        # Update frequency (seconds)
        self.update_interval = 0.2  # Less frequent than LOD updates
        
        # NEW: Building culling data
        self.building_cull_distance = 50000.0  # Default building cull distance in USD units (500m)
        self.buildings = {}  # Dictionary to store building data: {building_path: {center, dimensions, prim, etc.}}
        self.building_culling_enabled = True

    def _get_cull_distance_for_object(self, prim_path: str) -> float:
        """Get cull distance for a specific object, checking for object and scene overrides"""
        try:
            # Get the prim
            prim = self.stage.GetPrimAtPath(prim_path)
            if not prim:
                return self._get_scene_cull_distance()

            # Check for object-specific app:cull:distance attribute
            cull_distance_attr = prim.GetAttribute("app:cull:distance")
            if cull_distance_attr and cull_distance_attr.HasValue():
                return float(cull_distance_attr.Get())

            # Return scene-level distance if no object-specific configuration found
            return self._get_scene_cull_distance()

        except Exception as e:
            return self._get_scene_cull_distance()
        
    def initialize(self) -> bool:
        """Initialize the distance culling manager"""
        try:
            # Clear existing objects before re-initializing
            if self.cullable_objects:
                self.cullable_objects.clear()
            
            # Get the current stage
            self.stage = omni.usd.get_context().get_stage()
            if not self.stage:
                return False
            
            # Check if stage has any content
            stage_prim_count = 0
            for prim in self.stage.Traverse():
                stage_prim_count += 1
                if stage_prim_count > 20:
                    break
            
            if stage_prim_count < 5:
                return False
            
            # Test camera access
            test_camera = self._get_active_camera()
            if not test_camera:
                return False
            
            # Register cullable objects
            self._register_cullable_objects()
            
            if not self.cullable_objects:
                return False
            
            # Distance Culling Manager initialized
            
            
            return True
            
        except Exception as e:
            return False
    
    def _get_active_camera(self) -> Optional[Usd.Prim]:
        """Get the currently active camera in the scene"""
        try:
            # Try to get the active camera from the viewport
            import omni.kit.viewport.utility
            viewport = omni.kit.viewport.utility.get_active_viewport()
            if viewport:
                camera_path = viewport.camera_path
                if camera_path:
                    camera_prim = self.stage.GetPrimAtPath(camera_path)
                    if camera_prim and camera_prim.IsValid():
                        return camera_prim
            
            # Fallback: try common camera paths in order of preference
            camera_paths = [
                "/main_scene/Player/first_person_camera",
                "/main_scene/Player/bird_eye_camera", 
                "/Player/first_person_camera",
                "/Player/bird_eye_camera"
            ]
            
            for path in camera_paths:
                camera_prim = self.stage.GetPrimAtPath(path)
                if camera_prim and camera_prim.IsValid():
                    return camera_prim
            
            # Last resort: search for any camera
            for prim in self.stage.Traverse():
                if prim.IsA(UsdGeom.Camera):
                    return prim
                    
            return None
            
        except Exception as e:
            carb.log_error(f"Error getting active camera: {e}")
            return None
    
    def _register_cullable_objects(self):
        """Register objects that can be culled based on distance - using colleague's recursive approach"""
        try:
            # Get scene-level culling settings
            scene_cull_enabled = self._get_scene_cull_enabled()
            
            if not scene_cull_enabled:
                return
            
            # Use recursive discovery approach from colleague's method
            culling_objects = self._discover_culling_objects()
            
            # Discovered potential culling objects
            
            # Register each discovered object
            for obj_path, prim in culling_objects.items():
                # Check if this is a building in a city tile (special handling)
                if self.is_building_in_city_tile(prim):
                    # Register as a building with world position data
                    self.register_building_for_culling(prim)
                else:
                    # Register as a regular cullable object
                    # Get cull distance for this specific object
                    cull_distance = self._get_cull_distance_for_object(obj_path)
                    
                    # Check if object has visibility attribute
                    visibility_attr = prim.GetAttribute("visibility")
                    if not visibility_attr:
                        # Create visibility attribute if it doesn't exist
                        visibility_attr = prim.CreateAttribute("visibility", UsdGeom.Tokens.inherited)
                    
                    self.cullable_objects[obj_path] = {
                        "prim": prim,
                        "cull_distance": cull_distance,
                        "is_visible": True,  # Track current visibility state
                        "visibility_attr": visibility_attr
                    }
                    
                    # Registered object
                    
        except Exception as e:
            carb.log_error(f"Error registering cullable objects: {e}")
    
    def _discover_culling_objects(self):
        """Dynamically discover all potential culling objects in the USD stage - following colleague's approach"""
        culling_objects = {}
        
        try:
            def discover_recursive(prim, depth=0):
                if depth > 5:  # Limit recursion depth to avoid infinite loops
                    return
                
                # Check if this prim matches our culling criteria
                if self._is_potential_culling_object(prim):
                    culling_objects[str(prim.GetPath())] = prim
                
                # Search children recursively
                for child in prim.GetChildren():
                    discover_recursive(child, depth + 1)
            
            # Start from root
            root_prim = self.stage.GetPseudoRoot()
            # Starting culling discovery
            discover_recursive(root_prim)
            
        except Exception as e:
            print(f"❌ Error discovering culling objects: {e}")
        
        return culling_objects
    
    def _is_potential_culling_object(self, prim):
        """Check if a prim could be a culling object - following colleague's approach"""
        try:
            # Skip certain types that don't need culling
            skip_types = ["Camera", "Light", "Material", "Shader", "Scope"]
            if prim.GetTypeName() in skip_types:
                return False
            
            # Only consider xformable primitives (objects that can be transformed)
            if not prim.IsA(UsdGeom.Xformable):
                return False
            
            # Get prim name and path for analysis
            name = str(prim.GetName()).lower()
            path = str(prim.GetPath()).lower()
            
            # PRIORITY 1: Look for main terrain objects
            if "city_tile_" in path and "terrain_generation" in path:
                return True
            
            # PRIORITY 2: Look for building objects
            if "city_tile_" in path and "modules_buildings" in path:
                # Only include main building objects, not individual sections
                if not any(section in name for section in ["section0", "section1", "section2", "section3"]):
                    return True
            
            # PRIORITY 3: Look for other city tiles
            if "city_tile_" in path:
                return True
            
            # PRIORITY 4: Look for terrain-related names
            terrain_keywords = ["terrain_generation", "ground_plane", "landscape"]
            if any(keyword in name or keyword in path for keyword in terrain_keywords):
                return True
            
            return False
            
        except Exception as e:
            return False
    
    def _get_scene_cull_enabled(self) -> bool:
        """Get scene-level culling enabled setting"""
        try:
            # Dynamically search for scene-level culling setting
            # Look for app:cull:enabled on any root-level prim
            for prim in self.stage.Traverse():
                obj_path = str(prim.GetPath())
                # Only check root-level prims (depth 1 or 2)
                path_depth = len(obj_path.split('/'))
                if path_depth <= 2:  # Root level prims
                    cull_enabled_attr = prim.GetAttribute("app:cull:enabled")
                    if cull_enabled_attr and cull_enabled_attr.HasValue():
                        return bool(cull_enabled_attr.Get())
            
            # Default to enabled if no explicit setting
            return True
            
        except Exception as e:
            carb.log_warn(f"Error reading scene cull enabled setting: {e}")
            return True
    
    def _get_scene_cull_distance(self) -> float:
        """Get scene-level default cull distance"""
        try:
            # Dynamically search for scene-level cull distance setting
            # Look for app:cull:distance on any root-level prim
            for prim in self.stage.Traverse():
                obj_path = str(prim.GetPath())
                # Only check root-level prims (depth 1 or 2)
                path_depth = len(obj_path.split('/'))
                if path_depth <= 2:  # Root level prims
                    cull_distance_attr = prim.GetAttribute("app:cull:distance")
                    if cull_distance_attr and cull_distance_attr.HasValue():
                        return float(cull_distance_attr.Get())
            
            # Return default distance if no scene setting
            return self.default_cull_distance
            
        except Exception as e:
            return self.default_cull_distance
    
    def is_building_in_city_tile(self, prim) -> bool:
        """Check if a prim is a building within a city tile using USD references"""
        try:
            obj_path = str(prim.GetPath())
            
            # Check if this prim is inside a city tile
            if "City_tile_" not in obj_path:
                return False
            
            # Check for custom object_type attribute first - this is the most reliable method
            object_type_attr = prim.GetAttribute("app:object_type")
            if object_type_attr and object_type_attr.HasValue():
                object_type = object_type_attr.Get()
                if object_type == "terrain":
                    return False  # Terrain objects are NOT buildings
                elif object_type == "building":
                    return True
            
            # Fallback: Check prim name and path for terrain patterns
            prim_name = prim.GetName()
            prim_name_lower = prim_name.lower()
            
            # Skip terrain objects - check both case-sensitive and case-insensitive
            terrain_patterns = ['terrain', 'Terrain', 'TERRAIN']
            for pattern in terrain_patterns:
                if pattern in prim_name:
                    return False  # Terrain objects are NOT buildings
            
            # Also check for terrain in the path
            if 'terrain' in obj_path.lower():
                return False  # Terrain objects are NOT buildings
            
            # Check if this prim has references (indicating it's a building)
            references = prim.GetReferences()
            if not references:
                return False
            
            # For USD 5.0.7, if references exist and it's not terrain, assume it's a building
            return True
            
        except Exception as e:
            carb.log_warn(f"Error checking if prim is building in city tile: {e}")
            return False
    
    def get_building_payload_path(self, building_prim) -> Optional[str]:
        """Get the payload path using USD's native API methods - following colleague's approach"""
        try:
            # Use USD's native methods to find endpoint USDC files
            usdc_files = self._find_endpoint_usdc_files(building_prim)
            
            if usdc_files:
                # Return the first USDC file found
                usdc_file = usdc_files[0]
                return usdc_file
            else:
                return None
                
        except Exception as e:
            print(f"Error getting payload path: {e}")
            return None
    
    def _find_endpoint_usdc_files(self, prim):
        """Find the actual USDC files that are referenced/payloaded - simplified for USD 5.0.7"""
        usdc_files = []
        
        try:
            # For USD 5.0.7, we need to use a different approach
            # Since the References API is problematic, we'll use file parsing
            
            # Get the stage and find the reference in the USD file
            stage = prim.GetStage()
            stage_path = str(stage.GetRootLayer().realPath)
            
            # Read the USD file to find the reference for this prim
            prim_name = prim.GetName()
            referenced_file_path = self._find_reference_in_usd_file(stage_path, prim_name)
            
            if referenced_file_path:
                # Found referenced file
                
                # Check if it's a USDC file directly
                if referenced_file_path.endswith('.usdc'):
                    usdc_files.append(referenced_file_path)
                elif referenced_file_path.endswith('.usda'):
                    # USDA files might reference USDC files
                    usdc_files.extend(self._find_usdc_in_usda(referenced_file_path))
            
        except Exception as e:
            print(f"Error finding USDC files for {prim.GetPath()}: {e}")
        
        return usdc_files

    def _find_reference_in_usd_file(self, stage_path, prim_name):
        """Find the reference path for a prim by parsing the USD file"""
        try:
            # The issue is that we're in streaming mode, but the buildings are defined in city tile files
            # We need to find the actual city tile file that contains this prim
            
            # First, try to find the city tile file that contains this prim
            city_tile_path = self._find_city_tile_file_for_prim(prim_name)
            if not city_tile_path:
                # Could not find city tile file for prim
                return None
            
            # Found city tile file
            
            # Read the city tile file to find the reference line for this prim
            with open(city_tile_path, 'r') as f:
                content = f.read()
            
            lines = content.split('\n')
            
            for i, line in enumerate(lines):
                # Look for the prim definition
                if f'def "{prim_name}"' in line or f'"{prim_name}"' in line:
                    # Look for the reference line in the next few lines
                    for j in range(i, min(i + 10, len(lines))):
                        ref_line = lines[j]
                        if 'prepend references = @' in ref_line:
                            # Extract the reference path
                            # Format: prepend references = @Assets/filename.usda@
                            start = ref_line.find('@') + 1
                            end = ref_line.rfind('@')
                            if start > 0 and end > start:
                                ref_path = ref_line[start:end]
                                
                                # Construct the full path
                                city_tile_dir = os.path.dirname(city_tile_path)
                                full_ref_path = os.path.join(city_tile_dir, ref_path)
                                
                                # Normalize path separators
                                full_ref_path = full_ref_path.replace('/', os.sep)
                                
                                return full_ref_path
            
            return None
            
        except Exception as e:
            print(f"Error finding reference in USD file: {e}")
            return None

    def _find_city_tile_file_for_prim(self, prim_name):
        """Find the city tile file that contains a specific prim"""
        try:
            # Search for city tile files in the data directory
            data_dir = os.path.join(os.getcwd(), "source", "data", "environment", "city")
            
            if not os.path.exists(data_dir):
                print(f"Data directory not found: {data_dir}")
                return None
            
            # Look for city tile directories
            for item in os.listdir(data_dir):
                if item.startswith("City_tile_"):
                    city_tile_dir = os.path.join(data_dir, item)
                    if os.path.isdir(city_tile_dir):
                        # Look for the city tile USD file
                        city_tile_file = os.path.join(city_tile_dir, f"{item}.usda")
                        if os.path.exists(city_tile_file):
                            # Check if this file contains the prim
                            try:
                                with open(city_tile_file, 'r') as f:
                                    content = f.read()
                                    if f'def "{prim_name}"' in content or f'"{prim_name}"' in content:
                                        return city_tile_file
                            except Exception as e:
                                print(f"Error reading city tile file {city_tile_file}: {e}")
                                continue
            
            return None
            
        except Exception as e:
            print(f"Error finding city tile file for prim {prim_name}: {e}")
            return None

    def _find_usdc_in_usda(self, usda_path):
        """Find USDC files referenced within a USDA file - simplified for USD 5.0.7"""
        usdc_files = []
        try:
            # Searching for USDC files in USDA
            
            # For USD 5.0.7, use file parsing instead of USD API
            with open(usda_path, 'r') as f:
                content = f.read()
            
            lines = content.split('\n')
            
            for line in lines:
                # Look for payload references
                if 'payload = @' in line:
                    # Extract the payload path
                    # Format: payload = @filename.usdc@
                    start = line.find('@') + 1
                    end = line.rfind('@')
                    if start > 0 and end > start:
                        payload_path = line[start:end]
                        
                        # Check if it's a USDC file
                        if payload_path.endswith('.usdc'):
                            # Construct the full path
                            usda_dir = os.path.dirname(usda_path)
                            full_payload_path = os.path.join(usda_dir, payload_path)
                            
                            # Normalize path separators
                            full_payload_path = full_payload_path.replace('/', os.sep)
                            
                            # Found USDC payload in USDA
                            usdc_files.append(full_payload_path)
                
        except Exception as e:
            print(f"Error reading USDA file {usda_path}: {e}")
        
        return usdc_files
    
    def extract_building_world_position(self, building_prim_path: str, payload_path: str) -> Optional[dict]:
        """Extract building world position and dimensions from payload file"""
        try:
            # Get the building prim from the main stage to get its world position
            building_prim = self.stage.GetPrimAtPath(building_prim_path)
            if not building_prim or not building_prim.IsValid():
                print(f"Building prim not found: {building_prim_path}")
                return None
            
            # Get the building's world transform in the main stage
            building_xform = UsdGeom.Xformable(building_prim)
            if not building_xform:
                print(f"Building has no transform: {building_prim_path}")
                return None
            
            # Get the building's world transform matrix in the main stage
            building_world_transform = building_xform.ComputeLocalToWorldTransform(0)
            building_world_pos = building_world_transform.ExtractTranslation()
            
            # Building world position in main stage
            
            # Open the payload file as a separate stage
            payload_stage = Usd.Stage.Open(payload_path)
            if not payload_stage:
                return None
            
            # Get the default prim (the building mesh)
            default_prim = payload_stage.GetDefaultPrim()
            if not default_prim:
                return None
            
            # Get the extent attribute which contains the bounding box in local coordinates
            extent_attr = default_prim.GetAttribute('extent')
            if not extent_attr or not extent_attr.HasValue():
                return None
            
            extent = extent_attr.Get()
            
            # Calculate building center position in local coordinates
            local_center_x = (extent[0][0] + extent[1][0]) / 2.0
            local_center_y = (extent[0][1] + extent[1][1]) / 2.0
            local_center_z = (extent[0][2] + extent[1][2]) / 2.0
            
            # Calculate building dimensions
            width = abs(extent[1][0] - extent[0][0])
            height = abs(extent[1][1] - extent[0][1])
            depth = abs(extent[1][2] - extent[0][2])
            
            # CRITICAL FIX: Apply the building's transform matrix to the local center
            # The building's transform matrix includes scale, rotation, and translation
            # We need to transform the local center by this matrix to get the correct world position
            
            # Create a point from the local center
            local_center_point = Gf.Vec3d(local_center_x, local_center_y, local_center_z)
            
            # Transform the local center by the building's world transform matrix
            # This accounts for scale, rotation, and translation
            transformed_center = building_world_transform.Transform(local_center_point)
            
            # The final world position is the transformed center
            world_center_x = transformed_center[0]
            world_center_y = transformed_center[1]
            world_center_z = transformed_center[2]
            
            # Also transform the dimensions by the scale factor
            # Extract scale from the transform matrix
            scale_x = abs(building_world_transform[0][0])
            scale_y = abs(building_world_transform[1][1])
            scale_z = abs(building_world_transform[2][2])
            
            # Apply scale to dimensions
            scaled_width = width * scale_x
            scaled_height = height * scale_y
            scaled_depth = depth * scale_z
            
            building_data = {
                'center': (world_center_x, world_center_y, world_center_z),
                'center_meters': (world_center_x/100, world_center_y/100, world_center_z/100),
                'dimensions': (scaled_width, scaled_height, scaled_depth),
                'dimensions_meters': (scaled_width/100, scaled_height/100, scaled_depth/100),
                'extent_min': (extent[0][0], extent[0][1], extent[0][2]),
                'extent_max': (extent[1][0], extent[1][1], extent[1][2]),
                'payload_path': payload_path,
                'prim_path': building_prim_path,
                'local_center': (local_center_x, local_center_y, local_center_z),
                'building_world_pos': (building_world_pos[0], building_world_pos[1], building_world_pos[2]),
                'scale_factors': (scale_x, scale_y, scale_z),
                'transformed_center': (transformed_center[0], transformed_center[1], transformed_center[2])
            }
            
            # Building world position calculated
            
            return building_data
            
        except Exception as e:
            print(f"Error extracting building world position for {building_prim_path}: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
            return None
    
    
    def _should_register_for_culling(self, prim) -> bool:
        """Determine if a prim should be registered for culling"""
        try:
            if not prim or not prim.IsValid():
                return False
            
            obj_path = str(prim.GetPath())
            
            # Skip if already registered
            if obj_path in self.cullable_objects:
                return False
            
            # Skip root objects and very short paths
            if obj_path in ["/", "/World", "/main_scene"] or len(obj_path.split('/')) < 3:
                return False
            
            # Check for explicit cull:disabled attribute first (takes precedence)
            # Check both the current prim and its parent prims
            if self._has_cull_disabled_anywhere(prim):
                return False  # Don't cull if disabled anywhere in hierarchy
            
            # Check for explicit cull:enabled attribute
            try:
                cull_enabled_attr = prim.GetAttribute("app:cull:enabled")
                if cull_enabled_attr and cull_enabled_attr.HasValue():
                    return bool(cull_enabled_attr.Get())
            except:
                pass
            
            # Apply automatic rules for object types
            return self._is_auto_cullable_object(prim)
            
        except Exception as e:
            carb.log_warn(f"Error checking if object should be culled: {e}")
            return False
    
    def _has_cull_disabled_anywhere(self, prim) -> bool:
        """Check if cull:disabled is set on this prim or any of its parents"""
        try:
            current_prim = prim
            while current_prim and current_prim.IsValid():
                cull_disabled_attr = current_prim.GetAttribute("app:cull:disabled")
                if cull_disabled_attr and cull_disabled_attr.HasValue():
                    is_disabled = bool(cull_disabled_attr.Get())
                    if is_disabled:
                        return True
                
                # Move to parent
                current_prim = current_prim.GetParent()
                if not current_prim or str(current_prim.GetPath()) == "/":
                    break
            return False
        except Exception as e:
            carb.log_warn(f"Error checking cull:disabled hierarchy for {prim.GetPath()}: {e}")
            return False

    def _is_auto_cullable_object(self, prim) -> bool:
        """Determine if an object should be automatically culled based on its type and name"""
        try:
            obj_path = str(prim.GetPath())
            obj_name = prim.GetName().lower()
            
            # PRIMARY CHECK: Check for custom object_type attribute first
            object_type_attr = prim.GetAttribute("app:object_type")
            if object_type_attr and object_type_attr.HasValue():
                object_type = object_type_attr.Get()
                if object_type == "terrain":
                    return False  # Never cull terrain objects
                elif object_type == "building":
                    return True   # Always cull building objects
                # If object_type is something else, continue with other checks
            
            # Never cull objects with these name patterns (ground objects)
            never_cull_patterns = [
                "ground", "terrain", "floor", "base", "player", "camera", 
                "light", "lighting", "ui", "hud", "sky", "skybox", "environment",
                "terrain_generation"  # Add this to prevent terrain culling
            ]
            
            for pattern in never_cull_patterns:
                if pattern in obj_name:
                    return False
            
            # Never cull objects with these path patterns
            never_cull_paths = [
                "/Player", "/camera", "/light", "/lighting", "/ui", "/hud", 
                "/sky", "/environment", "/ground", "/terrain"
            ]
            
            # Never cull city tile containers (they're managed by city tile manager)
            if "City_tile_" in obj_path:
                return False
            
            for path_pattern in never_cull_paths:
                if obj_path.startswith(path_pattern):
                    return False
            
            # Skip very deep hierarchy (likely detailed sub-objects)
            # But allow city tile buildings (they're at depth 4-5)
            path_depth = len(obj_path.split('/'))
            if path_depth > 6:  # Increased from 4 to 6 to allow city tile buildings
                return False
            
            # NEW: Dynamic building detection for city tiles
            # Check if this is a building within a city tile using USD references
            if self.is_building_in_city_tile(prim):
                print(f"✅ DYNAMIC BUILDING DETECTED: {obj_path}")
                return True
            
            # Check for common USD object types that should be culled
            # Use try-catch for each type check to avoid TfType errors
            try:
                if prim.IsA(UsdGeom.Mesh):
                    return True
            except:
                pass
                
            try:
                if prim.IsA(UsdGeom.Xform):
                    return True
            except:
                pass
                
            try:
                if prim.IsA(UsdGeom.PointInstancer):
                    return True
            except:
                pass
                
            try:
                if prim.IsA(UsdGeom.Camera):
                    return False
            except:
                pass
                
            try:
                if prim.IsA(UsdLux.Light):
                    return False
            except:
                pass
            
            # If we can't determine the type, use name-based heuristics
            # Look for objects that are likely buildings or large props
            building_keywords = [
                "building", "house", "tower", "restaurant", "stadium", 
                "skandinavium", "gothia", "structure", "facility"
            ]
            
            for keyword in building_keywords:
                if keyword in obj_name:
                    return True
            
            # Default to not culling if we can't determine the type
            return False
            
        except Exception as e:
            carb.log_warn(f"Error in auto-cullable object check for {obj_path}: {e}")
            return False
    
    def register_building_for_culling(self, building_prim):
        """Register a building for distance-based culling using dynamic payload resolution"""
        try:
            if not self.building_culling_enabled:
                print(f"Building culling disabled, skipping: {building_prim.GetPath()}")
                return
            
            building_prim_path = str(building_prim.GetPath())
            building_name = building_prim.GetName()
            
            # PRIMARY CHECK: Check for custom object_type attribute first
            object_type_attr = building_prim.GetAttribute("app:object_type")
            if object_type_attr and object_type_attr.HasValue():
                object_type = object_type_attr.Get()
                if object_type == "terrain":
                    return  # Terrain objects should NEVER be registered for culling
                elif object_type == "building":
                    pass  # Building objects can be registered
            
            # FALLBACK SAFETY CHECK: Never register terrain objects for culling
            terrain_patterns = ['terrain', 'Terrain', 'TERRAIN']
            for pattern in terrain_patterns:
                if pattern in building_name or pattern in building_prim_path:
                    return  # Terrain objects should NEVER be registered for culling
            
            # Get payload path using dynamic USD reference resolution
            payload_path = self.get_building_payload_path(building_prim)
            if not payload_path:
                return
            
            # Extract building world position from payload
            building_data = self.extract_building_world_position(building_prim_path, payload_path)
            if not building_data:
                return
            
            # Store building data
            self.buildings[building_prim_path] = building_data
            
            # Also register it as a regular cullable object for visibility management
            self.cullable_objects[building_prim_path] = {
                'cull_distance': self.building_cull_distance,
                'enabled': True,
                'last_visibility': None,
                'building_data': building_data,
                'prim': building_prim
            }
            
            # Building registered successfully
            
        except Exception as e:
            print(f"❌ ERROR registering building for culling {building_prim.GetPath()}: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
    
    def unregister_building_for_culling(self, building_prim_path: str):
        """Unregister a building from culling"""
        try:
            if building_prim_path in self.buildings:
                del self.buildings[building_prim_path]
            if building_prim_path in self.cullable_objects:
                del self.cullable_objects[building_prim_path]
            print(f"Unregistered building from culling: {building_prim_path}")
        except Exception as e:
            print(f"Error unregistering building from culling {building_prim_path}: {e}")
    
    def start_culling_updates(self):
        """Start the culling update loop"""
        if self.is_running:
            return
            
        self.is_running = True
        self.update_task = asyncio.ensure_future(self._update_culling_loop())
    
    def stop_culling_updates(self):
        """Stop the culling update loop"""
        if not self.is_running:
            return
            
        self.is_running = False
        if self.update_task:
            self.update_task.cancel()
    
    async def _update_culling_loop(self):
        """Main culling update loop"""
        try:
            while self.is_running:
                await self._update_object_visibility()
                await asyncio.sleep(self.update_interval)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            carb.log_error(f"Error in distance culling update loop: {e}")
    
    async def _update_object_visibility(self):
        """Update object visibility based on camera distance"""
        try:
            if not self.cullable_objects:
                return
            
            # Get camera position
            camera_pos = self._get_camera_position()
            if not camera_pos:
                return
            
            # Debug: Show culling stats periodically
            if hasattr(self, '_culling_debug_count'):
                self._culling_debug_count += 1
            else:
                self._culling_debug_count = 1
            
            if self._culling_debug_count % 50 == 1:  # Every 50 updates
                building_count = len([obj for obj in self.cullable_objects.values() if 'building_data' in obj])
                # CULLING UPDATE: objects and buildings count
            
            # Update visibility for each registered object
            for obj_path, obj_data in self.cullable_objects.items():
                await self._update_object_visibility_single(obj_path, obj_data, camera_pos)
                
        except Exception as e:
            carb.log_error(f"Error updating object visibility: {e}")
    
    def _get_camera_position(self) -> Optional[Gf.Vec3d]:
        """Get the current camera position"""
        try:
            # Get the currently active camera
            camera_prim = self._get_active_camera()
            if not camera_prim:
                return None
            
            # Get camera transform
            xform = UsdGeom.Xformable(camera_prim)
            if not xform:
                return None
            
            # Get the world transform
            world_transform = xform.ComputeLocalToWorldTransform(0)
            return world_transform.ExtractTranslation()
            
        except Exception as e:
            carb.log_error(f"Error getting camera position: {e}")
            return None
    
    async def _update_object_visibility_single(self, obj_path: str, obj_data: Dict, camera_pos: Gf.Vec3d):
        """Update visibility for a specific object"""
        try:
            # PRIMARY CHECK: Skip objects with app:cull:disabled attribute
            obj_prim = self.stage.GetPrimAtPath(obj_path) if "building_data" in obj_data else obj_data.get("prim")
            if obj_prim and obj_prim.IsValid():
                cull_disabled_attr = obj_prim.GetAttribute("app:cull:disabled")
                if cull_disabled_attr and cull_disabled_attr.HasValue():
                    cull_disabled_value = cull_disabled_attr.Get()
                    if cull_disabled_value:
                        # This object is explicitly marked to never be culled
                        return
            
            # Check if this is a building with world position data
            if "building_data" in obj_data:
                # Handle building with world position from payload
                building_data = obj_data["building_data"]
                building_center = building_data["center"]  # In USD units (cm)
                obj_pos = Gf.Vec3d(building_center[0], building_center[1], building_center[2])
                
                # Get the prim for visibility control
                obj_prim = self.stage.GetPrimAtPath(obj_path)
                if not obj_prim or not obj_prim.IsValid():
                    carb.log_warn(f"Building {obj_path} is not valid")
                    return
                
                visibility_attr = obj_prim.GetAttribute("visibility")
                
            else:
                # Handle regular objects with prim data
                obj_prim = obj_data["prim"]
                if not obj_prim or not obj_prim.IsValid():
                    carb.log_warn(f"Object {obj_path} is not valid")
                    return
                
                # Get object position - handle pivot transforms correctly
                obj_xform = UsdGeom.Xformable(obj_prim)
                if not obj_xform:
                    carb.log_warn(f"Object {obj_path} has no transform")
                    return
                
                # Try to get the pivot point if it exists
                pivot_attr = obj_prim.GetAttribute("xformOp:translate:pivot")
                if pivot_attr and pivot_attr.HasValue():
                    # Use the pivot point as the center for distance calculation
                    obj_pos = Gf.Vec3d(pivot_attr.Get())
                else:
                    # Fallback to transform origin
                    obj_transform = obj_xform.ComputeLocalToWorldTransform(0)
                    obj_pos = obj_transform.ExtractTranslation()
                
                visibility_attr = obj_data["visibility_attr"]
            
            # Calculate distance
            distance = (camera_pos - obj_pos).GetLength()
            
            # Get cull distance for this specific object
            cull_distance = obj_data.get("cull_distance", self.default_cull_distance)
            
            # Determine if object should be visible
            should_be_visible = distance <= cull_distance
            
            # Update visibility if different from current state
            current_visibility = obj_data.get("is_visible", True)
            if should_be_visible != current_visibility:
                if visibility_attr:
                    if should_be_visible:
                        visibility_attr.Set(UsdGeom.Tokens.inherited)
                    else:
                        visibility_attr.Set(UsdGeom.Tokens.invisible)
                    
                    obj_data["is_visible"] = should_be_visible
                
        except Exception as e:
            carb.log_error(f"Error updating object visibility for {obj_path}: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    


class DistanceCullingExtension(omni.ext.IExt):
    """Extension for culling distant objects based on camera distance"""
    
    def __init__(self):
        super().__init__()
    
    def on_startup(self, ext_id):
        """Initialize the extension"""
        
        self._ext_id = ext_id
        self._culling_manager = DistanceCullingManager()
        self._city_tile_manager = CityTileManager()
        self._city_tile_manager.set_tile_loaded_callback(self._on_tile_loaded)
        self._initialized = False
        
        # Building culling configuration
        self.building_cull_distance = 500.0  # Default building cull distance in meters
        self.building_culling_enabled = True
        
        # Configure the culling manager with building settings
        self._culling_manager.building_cull_distance = self.building_cull_distance * 100  # Convert to USD units (cm)
        self._culling_manager.building_culling_enabled = self.building_culling_enabled
        
        

        # Listen for stage changes to re-initialize when stage loads
        self._usd_context = omni.usd.get_context()
        try:
            self._stage_event_sub = self._usd_context.get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event, name="DistanceCullingStageEvent"
            )
        except Exception as e:
            self._stage_event_sub = None

        # Delay initialization to allow stage to load
        import asyncio
        asyncio.ensure_future(self._delayed_initialize())
        
        # Also start a periodic check as fallback
        asyncio.ensure_future(self._periodic_stage_check())

    def _on_stage_event(self, event):
        """Handle stage events to re-initialize when stage loads"""
        if event.type == int(omni.usd.StageEventType.OPENED):
            import asyncio
            asyncio.ensure_future(self._delayed_initialize())

    async def _delayed_initialize(self):
        """Delayed initialization to allow stage to load"""
        # Wait for the stage to be ready
        max_attempts = 30  # Increased attempts for sublayer loading
        for attempt in range(max_attempts):
            # Check if stage exists and has content
            stage = omni.usd.get_context().get_stage()
            if stage:
                # Count prims to see if sublayers are loaded
                prim_count = 0
                for prim in stage.Traverse():
                    prim_count += 1
                    if prim_count > 50:  # If we have many prims, sublayers are likely loaded
                        break
                
                # Check if we have objects with cull attributes (indicates sublayers are loaded)
                objects_with_cull_attrs = 0
                for prim in stage.Traverse():
                    if (prim.GetAttribute("app:cull:disabled") and prim.GetAttribute("app:cull:disabled").HasValue()) or \
                       (prim.GetAttribute("app:cull:enabled") and prim.GetAttribute("app:cull:enabled").HasValue()) or \
                       (prim.GetAttribute("app:cull:distance") and prim.GetAttribute("app:cull:distance").HasValue()):
                        objects_with_cull_attrs += 1
                        if objects_with_cull_attrs >= 1:  # Found at least one object with cull attributes
                            break
            
            if self._culling_manager.initialize():
                # Start culling updates
                self._culling_manager.start_culling_updates()
                
                # Initialize and start city tile management
                if self._city_tile_manager.initialize():
                    self._city_tile_manager.start_tile_management()
                    # City Tile Manager started successfully
                    
                    # Register buildings for all initially loaded tiles
                    self._register_buildings_for_loaded_tiles()
                else:
                    # City Tile Manager failed to initialize
                    pass
                
                self._initialized = True
                return
            else:
                await asyncio.sleep(1.0)  # Reduced wait time for faster retry
    
    async def _periodic_stage_check(self):
        """Periodic check for stage availability as fallback"""
        import asyncio
        await asyncio.sleep(5.0)  # Wait 5 seconds before starting checks
        
        for attempt in range(10):  # Check for 10 attempts
            if self._initialized:
                return
            try:
                stage = omni.usd.get_context().get_stage()
                if stage:
                    # Check if we have content
                    prim_count = 0
                    for prim in stage.Traverse():
                        prim_count += 1
                        if prim_count > 5:  # If we have more than 5 prims, stage is likely loaded
                            await self._delayed_initialize()
                            return
                    
            except Exception as e:
                pass
            
            await asyncio.sleep(2.0)  # Wait 2 seconds between checks
        
    
    def on_shutdown(self):
        """Cleanup when extension is shut down"""
        if hasattr(self, '_stage_event_sub'):
            self._stage_event_sub = None
        if hasattr(self, '_culling_manager'):
            self._culling_manager.stop_culling_updates()
        if hasattr(self, '_city_tile_manager'):
            self._city_tile_manager.stop_tile_management()
    
    def get_culling_manager(self):
        """Get the distance culling manager"""
        return self._culling_manager
    
    def get_city_tile_manager(self):
        """Get the city tile manager"""
        return self._city_tile_manager
    
    def analyze_all_loaded_tiles(self):
        """Manually trigger analysis of all currently loaded city tiles"""
        try:
            # Manual tile analysis triggered
            if hasattr(self, '_city_tile_manager') and self._city_tile_manager:
                loaded_tiles = self._city_tile_manager.loaded_tiles
                # Found registered tiles
                
                for tile_path, tile_data in loaded_tiles.items():
                    if tile_data.get('is_loaded', False):
                        # Analyzing loaded tile
                        self._analyze_tile_building_data(tile_path)
                    else:
                        # Skipping unloaded tile
                        pass
            else:
                # City tile manager not available
                pass
        except Exception as e:
            carb.log_error(f"Error in manual tile analysis: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def set_building_cull_distance(self, distance_meters: float):
        """Set the building culling distance in meters"""
        self.building_cull_distance = distance_meters
        if self._culling_manager:
            self._culling_manager.building_cull_distance = distance_meters * 100  # Convert to USD units (cm)
            # Building cull distance set
    
    def set_building_culling_enabled(self, enabled: bool):
        """Enable or disable building culling"""
        self.building_culling_enabled = enabled
        if self._culling_manager:
            self._culling_manager.building_culling_enabled = enabled
            # Building culling enabled/disabled
    
    def get_building_culling_stats(self):
        """Get statistics about building culling"""
        if not self._culling_manager:
            return {"error": "Culling manager not available"}
        
        return {
            "building_cull_distance_meters": self.building_cull_distance,
            "building_cull_distance_usd_units": self._culling_manager.building_cull_distance,
            "building_culling_enabled": self.building_culling_enabled,
            "registered_buildings": len(self._culling_manager.buildings),
            "total_cullable_objects": len(self._culling_manager.cullable_objects)
        }
    
    def register_all_buildings_for_culling(self):
        """Manually register all buildings in loaded tiles for culling"""
        # Manual building registration triggered
        if self._city_tile_manager:
            loaded_tiles = self._city_tile_manager.loaded_tiles
            # Found registered tiles
            
            for tile_path, tile_data in loaded_tiles.items():
                if tile_data.get('is_loaded', False):
                    # Registering buildings in loaded tile
                    self._analyze_tile_building_data(tile_path)
                else:
                    # Skipping unloaded tile
                    pass
        else:
            # City tile manager not available
            pass
    
    def test_building_culling(self):
        """Test method to verify building culling is working"""
        # Testing building culling
        
        # Show current stats
        stats = self.get_building_culling_stats()
        # Current stats
        
        # Register all buildings
        self.register_all_buildings_for_culling()
        
        # Show updated stats
        stats = self.get_building_culling_stats()
        # Updated stats
        
        # Test culling distance
        # Testing with cull distance
        
        return stats
    
    def force_building_registration(self):
        """Force registration of all buildings in loaded tiles - useful for testing"""
        # Force building registration
        self._register_buildings_for_loaded_tiles()
        
        # Show final stats
        stats = self.get_building_culling_stats()
        # Final building culling stats
        return stats
    
    def _register_buildings_for_loaded_tiles(self):
        """Register buildings for all currently loaded tiles"""
        # Registering buildings for loaded tiles
        if self._city_tile_manager:
            loaded_tiles = self._city_tile_manager.loaded_tiles
            # Found registered tiles
            
            buildings_registered = 0
            for tile_path, tile_data in loaded_tiles.items():
                if tile_data.get('is_loaded', False):
                    # Registering buildings in loaded tile
                    self._analyze_tile_building_data(tile_path)
                    buildings_registered += 1
                else:
                    # Skipping unloaded tile
                    pass
            
            # Processed loaded tiles for building registration
            
            # Ensure terrain objects are never culled by adding cull:disabled attribute
            self._ensure_terrain_never_culled()
        else:
            # City tile manager not available
            pass
        
        # Also register standalone objects (not in city tiles) for culling
        self._register_standalone_objects_for_culling()
    
    def _register_standalone_objects_for_culling(self):
        """Register standalone objects (not in city tiles) for culling"""
        try:
            # Traverse the main scene to find objects that are not in city tiles
            for prim in self._culling_manager.stage.Traverse():
                prim_path = str(prim.GetPath())
                
                # Skip objects that are inside city tiles
                if "City_tile_" in prim_path:
                    continue
                
                # Skip the main scene root and other non-object prims
                if prim_path == "/main_scene" or prim_path == "/":
                    continue
                
                # Check if this object should be culled
                if self._is_standalone_object_cullable(prim):
                    self._register_standalone_object_for_culling(prim)
            
        except Exception as e:
            print(f"Error registering standalone objects for culling: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
    
    def _is_standalone_object_cullable(self, prim) -> bool:
        """Check if a standalone object should be culled"""
        try:
            prim_path = str(prim.GetPath())
            prim_name = prim.GetName()
            
            # Check for explicit cull:disabled attribute first (on this prim or any parent)
            current_prim = prim
            while current_prim and current_prim.IsValid():
                cull_disabled_attr = current_prim.GetAttribute("app:cull:disabled")
                if cull_disabled_attr and cull_disabled_attr.HasValue() and cull_disabled_attr.Get():
                    return False
                
                # Move to parent
                current_prim = current_prim.GetParent()
                if not current_prim or str(current_prim.GetPath()) == "/":
                    break
            
            # Check for explicit object_type attribute
            object_type_attr = prim.GetAttribute("app:object_type")
            if object_type_attr and object_type_attr.HasValue():
                object_type = object_type_attr.Get()
                if object_type == "terrain":
                    return False
                elif object_type == "building":
                    return True
            
            # Check if it's a geometry object (Mesh, Xform, etc.)
            if prim.IsA(UsdGeom.Mesh) or prim.IsA(UsdGeom.Xform):
                # Skip objects with these name patterns that should never be culled
                never_cull_patterns = [
                    "ground", "terrain", "floor", "base", "player", "camera", 
                    "light", "lighting", "ui", "hud", "sky", "skybox", "environment"
                ]
                
                prim_name_lower = prim_name.lower()
                for pattern in never_cull_patterns:
                    if pattern in prim_name_lower:
                        return False
                
                # If it's a geometry object and doesn't match never-cull patterns, it can be culled
                return True
            
            # Skip non-geometry objects
            return False
            
        except Exception as e:
            return False
    
    def _register_standalone_object_for_culling(self, prim):
        """Register a standalone object for culling"""
        try:
            prim_path = str(prim.GetPath())
            
            # Get object position
            obj_xform = UsdGeom.Xformable(prim)
            if not obj_xform:
                print(f"  Skipping {prim_path} - no transform")
                return
            
            # Get the world transform
            obj_transform = obj_xform.ComputeLocalToWorldTransform(0)
            obj_pos = obj_transform.ExtractTranslation()
            
            # Get visibility attribute
            visibility_attr = prim.GetAttribute("visibility")
            if not visibility_attr:
                visibility_attr = prim.CreateAttribute("visibility", Sdf.ValueTypeNames.Token)
                visibility_attr.Set(UsdGeom.Tokens.inherited)
            
            # Register the object for culling
            self._culling_manager.cullable_objects[prim_path] = {
                'cull_distance': self._culling_manager.default_cull_distance,
                'enabled': True,
                'last_visibility': None,
                'prim': prim,
                'visibility_attr': visibility_attr,
                'is_visible': True
            }
            
            # Object registered successfully
            
        except Exception as e:
            print(f"Error registering standalone object for culling {prim.GetPath()}: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
    
    def _ensure_terrain_never_culled(self):
        """Ensure all terrain objects have cull:disabled attribute to prevent culling"""
        try:
            # Search for all terrain objects in the stage
            for prim in self._culling_manager.stage.Traverse():
                prim_name = prim.GetName()
                prim_path = str(prim.GetPath())
                
                # Check if this is a terrain object
                terrain_patterns = ['terrain', 'Terrain', 'TERRAIN']
                is_terrain = any(pattern in prim_name or pattern in prim_path for pattern in terrain_patterns)
                
                if is_terrain:
                    # Only try to add attributes to the main terrain prim, not child prims
                    if not prim_path.endswith('/Section0') and not prim_path.endswith('/Section1'):
                        # Add cull:disabled attribute to ensure it's never culled
                        cull_disabled_attr = prim.GetAttribute("app:cull:disabled")
                        if not cull_disabled_attr:
                            cull_disabled_attr = prim.CreateAttribute("app:cull:disabled", Sdf.ValueTypeNames.Bool)
                        
                        if not cull_disabled_attr.HasValue() or not cull_disabled_attr.Get():
                            cull_disabled_attr.Set(True)
            
        except Exception as e:
            pass
    
    def _on_tile_loaded(self, tile_path: str, is_loaded: bool):
        """Callback when a city tile is loaded/unloaded"""
        if is_loaded:
            # Tile loaded - re-registering objects for culling
            # Re-register objects for culling when tile is loaded
            old_count = len(self._culling_manager.cullable_objects)
            self._culling_manager._register_cullable_objects()
            new_count = len(self._culling_manager.cullable_objects)
            # Object registration count updated
            
            # Analyze building data in the loaded tile
            self._analyze_tile_building_data(tile_path)
        else:
            # Tile unloaded
            pass
    
    def _analyze_tile_building_data(self, tile_path: str):
        """Analyze building transform data in a loaded city tile"""
        try:
            # Get the tile prim
            tile_prim = self._culling_manager.stage.GetPrimAtPath(tile_path)
            if not tile_prim or not tile_prim.IsValid():
                return
            
            # Get tile's world position
            tile_xform = UsdGeom.Xformable(tile_prim)
            if tile_xform:
                # Try to get pivot position first
                pivot_attr = tile_prim.GetAttribute("xformOp:translate:pivot")
                if pivot_attr and pivot_attr.HasValue():
                    tile_world_pos = Gf.Vec3d(pivot_attr.Get())
                else:
                    # Fallback to world transform
                    world_transform = tile_xform.ComputeLocalToWorldTransform(0)
                    tile_world_pos = world_transform.ExtractTranslation()
            
            # Get all children (buildings) in the tile
            children = list(tile_prim.GetChildren())
            building_count = 0
            terrain_count = 0
            other_count = 0
            
            for child in children:
                name = child.GetName()
                child_path = str(child.GetPath())
                
                # Use dynamic building detection instead of hardcoded patterns
                if self._culling_manager.is_building_in_city_tile(child):
                    building_count += 1
                elif 'Terrain' in name:
                    terrain_count += 1
                else:
                    other_count += 1
            
            # Analyze ALL buildings in detail using dynamic detection
            buildings_analyzed = 0
            
            for child in children:
                name = child.GetName()
                
                # Use dynamic building detection instead of hardcoded patterns
                if self._culling_manager.is_building_in_city_tile(child):
                    buildings_analyzed += 1
                    
                    # Use dynamic payload resolution instead of complex string manipulation
                    payload_path = self._culling_manager.get_building_payload_path(child)
                    if payload_path:
                        # Analyze the payload if it's a .usdc file
                        if str(payload_path).endswith('.usdc'):
                            # Register building for culling using the new dynamic method
                            self._culling_manager.register_building_for_culling(child)
            
            # Analysis complete
            
        except Exception as e:
            carb.log_error(f"Error analyzing building data for {tile_path}: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def _analyze_building_payload(self, payload_path: str):
        """Analyze the content of a building payload file (.usdc)"""
        try:
            print(f"\n    === PAYLOAD ANALYSIS: {payload_path} ===")
            
            # Open the payload file as a separate stage
            payload_stage = Usd.Stage.Open(payload_path)
            if not payload_stage:
                print(f"    Failed to open payload: {payload_path}")
                return
            
            print(f"    Payload stage units: {payload_stage.GetMetadata('metersPerUnit')}")
            print(f"    Payload up axis: {payload_stage.GetMetadata('upAxis')}")
            
            # Get the default prim
            default_prim = payload_stage.GetDefaultPrim()
            if default_prim:
                print(f"    Default prim: {default_prim}")
                
                # Use the default prim directly as the root prim
                root_prim = default_prim
                if root_prim:
                    print(f"    Root prim type: {root_prim.GetTypeName()}")
                    
                    # Check for transform attributes on the root prim
                    xform = UsdGeom.Xformable(root_prim)
                    if xform:
                        # Get all transform operations
                        ops = xform.GetOrderedXformOps()
                        print(f"    Transform operations: {len(ops)}")
                        
                        for i, op in enumerate(ops):
                            op_name = op.GetOpName()
                            op_type = op.GetOpType()
                            if op.HasValue():
                                value = op.Get()
                                print(f"      Op {i+1}: {op_name} ({op_type}) = {value}")
                            else:
                                print(f"      Op {i+1}: {op_name} ({op_type}) = No value")
                        
                        # Get world transform
                        world_transform = xform.ComputeLocalToWorldTransform(0)
                        world_pos = world_transform.ExtractTranslation()
                        print(f"    World position in payload: X={world_pos[0]:.1f}, Y={world_pos[1]:.1f}, Z={world_pos[2]:.1f}")
                        print(f"    World position in payload (m): X={world_pos[0]/100:.2f}, Y={world_pos[1]/100:.2f}, Z={world_pos[2]/100:.2f}")
                    
                    # Check for any custom attributes that might contain location data
                    print(f"    Custom attributes:")
                    custom_attrs_found = False
                    for attr in root_prim.GetAttributes():
                        attr_name = attr.GetName()
                        # Look for attributes that might contain location/position data
                        if any(keyword in attr_name.lower() for keyword in ['pos', 'loc', 'center', 'origin', 'offset', 'translate']):
                            if attr.HasValue():
                                value = attr.Get()
                                print(f"      {attr_name}: {value}")
                                custom_attrs_found = True
                    
                    if not custom_attrs_found:
                        print(f"      No location-related custom attributes found")
                    
                    # Check children for additional location data
                    children = list(root_prim.GetChildren())
                    print(f"    Children in payload: {len(children)}")
                    
                    # Analyze first few children for location data
                    for i, child in enumerate(children[:3]):  # Only first 3 children
                        child_name = child.GetName()
                        child_type = child.GetTypeName()
                        print(f"      Child {i+1}: {child_name} ({child_type})")
                        
                        # Check child transform
                        child_xform = UsdGeom.Xformable(child)
                        if child_xform:
                            child_transform = child_xform.ComputeLocalToWorldTransform(0)
                            child_pos = child_transform.ExtractTranslation()
                            if child_pos != Gf.Vec3d(0, 0, 0):  # Only show non-zero positions
                                print(f"        Position: X={child_pos[0]:.1f}, Y={child_pos[1]:.1f}, Z={child_pos[2]:.1f}")
                                print(f"        Position (m): X={child_pos[0]/100:.2f}, Y={child_pos[1]/100:.2f}, Z={child_pos[2]/100:.2f}")
            
            # NEW: Extract real world location from building extent
            print(f"\n    === REAL WORLD LOCATION ANALYSIS ===")
            try:
                # Get the extent attribute which contains the bounding box in world coordinates
                extent_attr = root_prim.GetAttribute('extent')
                if extent_attr and extent_attr.HasValue():
                    extent = extent_attr.Get()
                    print(f"    Building extent (world coordinates):")
                    print(f"      Min corner: ({extent[0][0]:.2f}, {extent[0][1]:.2f}, {extent[0][2]:.2f}) cm")
                    print(f"      Max corner: ({extent[1][0]:.2f}, {extent[1][1]:.2f}, {extent[1][2]:.2f}) cm")
                    
                    # Calculate building center position
                    center_x = (extent[0][0] + extent[1][0]) / 2.0
                    center_y = (extent[0][1] + extent[1][1]) / 2.0
                    center_z = (extent[0][2] + extent[1][2]) / 2.0
                    
                    print(f"    Building center (world coordinates):")
                    print(f"      Center: ({center_x:.2f}, {center_y:.2f}, {center_z:.2f}) cm")
                    print(f"      Center: ({center_x/100:.2f}, {center_y/100:.2f}, {center_z/100:.2f}) meters")
                    
                    # Calculate building dimensions
                    width = abs(extent[1][0] - extent[0][0])
                    height = abs(extent[1][1] - extent[0][1])
                    depth = abs(extent[1][2] - extent[0][2])
                    
                    print(f"    Building dimensions:")
                    print(f"      Width: {width:.2f} cm ({width/100:.2f} m)")
                    print(f"      Height: {height:.2f} cm ({height/100:.2f} m)")
                    print(f"      Depth: {depth:.2f} cm ({depth/100:.2f} m)")
                    
                    # Calculate distance from camera (if camera position is available)
                    try:
                        # Get camera position from the main stage
                        main_stage = self._culling_manager.stage
                        if main_stage:
                            camera_prim = main_stage.GetPrimAtPath('/main_scene/Camera')
                            if camera_prim:
                                camera_xform = UsdGeom.Xformable(camera_prim)
                                if camera_xform:
                                    # Get camera world position
                                    camera_matrix = camera_xform.ComputeLocalToWorldTransform(0)
                                    camera_pos = camera_matrix.ExtractTranslation()
                                    
                                    # Calculate distance from camera to building center
                                    dx = center_x - camera_pos[0]
                                    dy = center_y - camera_pos[1]
                                    dz = center_z - camera_pos[2]
                                    distance = (dx*dx + dy*dy + dz*dz)**0.5
                                    
                                    print(f"    Distance from camera:")
                                    print(f"      Camera position: ({camera_pos[0]:.2f}, {camera_pos[1]:.2f}, {camera_pos[2]:.2f}) cm")
                                    print(f"      Distance to building: {distance:.2f} cm ({distance/100:.2f} m)")
                    except Exception as e:
                        print(f"    Could not calculate camera distance: {e}")
                        
                else:
                    print(f"    No extent attribute found - building has no world position data")
                    
            except Exception as e:
                print(f"    Error extracting world location: {e}")
            
            print(f"    === END PAYLOAD ANALYSIS ===\n")
            
        except Exception as e:
            carb.log_error(f"Error analyzing payload {payload_path}: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
