"""
Distance Culling Extension
Culls distant objects based on camera distance for performance optimization
"""

import omni.ext
import omni.usd
import carb
from pxr import Usd, UsdGeom, UsdLux, Gf
import asyncio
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
            
            print(f"Distance Culling Manager initialized with {len(self.cullable_objects)} cullable objects")
            
            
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
        """Register objects that can be culled based on distance - dynamic detection"""
        try:
            # Get scene-level culling settings
            scene_cull_enabled = self._get_scene_cull_enabled()
            
            if not scene_cull_enabled:
                return
            
            # Traverse all prims in the stage and register cullable objects
            for prim in self.stage.Traverse():
                obj_path = str(prim.GetPath())
                
                # Skip city tiles - they're managed by City Tile Manager
                if "City_tile_" in obj_path:
                    continue
                
                # Debug: print all objects being considered (reduced frequency)
                if "CU_DT_8km2_modules_buildings" in obj_path or "modules_buildings" in obj_path:
                    if hasattr(self, '_building_debug_count'):
                        self._building_debug_count += 1
                    else:
                        self._building_debug_count = 1
                    if self._building_debug_count % 10 == 1:  # Print every 10th building
                        print(f"Considering building for registration: {obj_path}")
                
                if self._should_register_for_culling(prim):
                    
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
                    
                    # Debug: print what we're registering (reduced frequency)
                    if "CU_DT_8km2_modules_buildings" in obj_path or "modules_buildings" in obj_path:
                        if hasattr(self, '_registered_building_count'):
                            self._registered_building_count += 1
                        else:
                            self._registered_building_count = 1
                        if self._registered_building_count % 5 == 1:  # Print every 5th building
                            print(f"REGISTERED BUILDING: {obj_path}")
                    else:
                        print(f"REGISTERED OBJECT: {obj_path}")
                    
            
            
        except Exception as e:
            carb.log_error(f"Error registering cullable objects: {e}")
    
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
    
    def extract_building_world_position(self, building_prim_path: str, payload_path: str) -> dict:
        """Extract building world position and dimensions from payload file"""
        try:
            # Open the payload file as a separate stage
            payload_stage = Usd.Stage.Open(payload_path)
            if not payload_stage:
                return None
            
            # Get the default prim (the building mesh)
            default_prim = payload_stage.GetDefaultPrim()
            if not default_prim:
                return None
            
            # Get the extent attribute which contains the bounding box in world coordinates
            extent_attr = default_prim.GetAttribute('extent')
            if not extent_attr or not extent_attr.HasValue():
                return None
            
            extent = extent_attr.Get()
            
            # Calculate building center position
            center_x = (extent[0][0] + extent[1][0]) / 2.0
            center_y = (extent[0][1] + extent[1][1]) / 2.0
            center_z = (extent[0][2] + extent[1][2]) / 2.0
            
            # Calculate building dimensions
            width = abs(extent[1][0] - extent[0][0])
            height = abs(extent[1][1] - extent[0][1])
            depth = abs(extent[1][2] - extent[0][2])
            
            building_data = {
                'center': (center_x, center_y, center_z),
                'center_meters': (center_x/100, center_y/100, center_z/100),
                'dimensions': (width, height, depth),
                'dimensions_meters': (width/100, height/100, depth/100),
                'extent_min': (extent[0][0], extent[0][1], extent[0][2]),
                'extent_max': (extent[1][0], extent[1][1], extent[1][2]),
                'payload_path': payload_path,
                'prim_path': building_prim_path
            }
            
            return building_data
            
        except Exception as e:
            print(f"Error extracting building world position for {building_prim_path}: {e}")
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
            
            # Never cull objects with these name patterns (ground objects)
            never_cull_patterns = [
                "ground", "terrain", "floor", "base", "player", "camera", 
                "light", "lighting", "ui", "hud", "sky", "skybox", "environment"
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
            
            # Debug: print why buildings are rejected (reduced frequency)
            if "CU_DT_8km2_modules_buildings" in obj_path or "modules_buildings" in obj_path:
                if hasattr(self, '_building_check_count'):
                    self._building_check_count += 1
                else:
                    self._building_check_count = 1
                if self._building_check_count % 20 == 1:  # Print every 20th building
                    print(f"Building {obj_path} passed initial checks")
            
            for path_pattern in never_cull_paths:
                if obj_path.startswith(path_pattern):
                    return False
            
            # Skip very deep hierarchy (likely detailed sub-objects)
            # But allow city tile buildings (they're at depth 4-5)
            path_depth = len(obj_path.split('/'))
            if path_depth > 6:  # Increased from 4 to 6 to allow city tile buildings
                return False
            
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
            
            # Special handling for city tile buildings
            # These are the individual building modules within city tiles
            if "CU_DT_8km2_modules_buildings" in obj_name or "modules_buildings" in obj_name:
                if hasattr(self, '_building_accepted_count'):
                    self._building_accepted_count += 1
                else:
                    self._building_accepted_count = 1
                if self._building_accepted_count % 10 == 1:  # Print every 10th building
                    print(f"Building {obj_path} ACCEPTED for culling")
                return True
            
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
            if "CU_DT_8km2_modules_buildings" in obj_path or "modules_buildings" in obj_path:
                if hasattr(self, '_building_rejected_count'):
                    self._building_rejected_count += 1
                else:
                    self._building_rejected_count = 1
                if self._building_rejected_count % 20 == 1:  # Print every 20th building
                    print(f"Building {obj_path} REJECTED - default case")
            return False
            
        except Exception as e:
            carb.log_warn(f"Error in auto-cullable object check for {obj_path}: {e}")
            return False
    
    def register_building_for_culling(self, building_prim_path: str, payload_path: str):
        """Register a building for distance-based culling using its world position from payload"""
        try:
            if not self.building_culling_enabled:
                print(f"Building culling disabled, skipping: {building_prim_path}")
                return
            
            print(f"Attempting to register building for culling: {building_prim_path}")
            
            # Extract building world position from payload
            building_data = self.extract_building_world_position(building_prim_path, payload_path)
            if not building_data:
                print(f"Could not extract world position for building: {building_prim_path}")
                return
            
            # Store building data
            self.buildings[building_prim_path] = building_data
            
            # Also register it as a regular cullable object for visibility management
            self.cullable_objects[building_prim_path] = {
                'cull_distance': self.building_cull_distance,
                'enabled': True,
                'last_visibility': None,
                'building_data': building_data
            }
            
            print(f"✅ SUCCESSFULLY REGISTERED building for culling: {building_prim_path}")
            print(f"  World position: {building_data['center_meters']} meters")
            print(f"  Dimensions: {building_data['dimensions_meters']} meters")
            print(f"  Cull distance: {self.building_cull_distance/100:.1f} meters")
            print(f"  Total buildings registered: {len(self.buildings)}")
            print(f"  Total cullable objects: {len(self.cullable_objects)}")
            
        except Exception as e:
            print(f"❌ ERROR registering building for culling {building_prim_path}: {e}")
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
                print(f"🔄 CULLING UPDATE: {len(self.cullable_objects)} objects ({building_count} buildings), camera at {camera_pos}")
            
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
                        if "CU_DT_8km2_modules_buildings" in obj_path or "modules_buildings" in obj_path:
                            if hasattr(self, '_building_show_count'):
                                self._building_show_count += 1
                            else:
                                self._building_show_count = 1
                            if self._building_show_count % 10 == 1:  # Print every 10th building
                                print(f"SHOWING BUILDING: {obj_path} (distance: {distance/100:.1f}m)")
                    else:
                        visibility_attr.Set(UsdGeom.Tokens.invisible)
                        if "CU_DT_8km2_modules_buildings" in obj_path or "modules_buildings" in obj_path:
                            if hasattr(self, '_building_hide_count'):
                                self._building_hide_count += 1
                            else:
                                self._building_hide_count = 1
                            if self._building_hide_count % 10 == 1:  # Print every 10th building
                                print(f"HIDING BUILDING: {obj_path} (distance: {distance/100:.1f}m)")
                    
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
                    print("City Tile Manager started successfully")
                    
                    # Register buildings for all initially loaded tiles
                    self._register_buildings_for_loaded_tiles()
                else:
                    print("City Tile Manager failed to initialize")
                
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
            print("\n=== MANUAL TILE ANALYSIS TRIGGERED ===")
            if hasattr(self, '_city_tile_manager') and self._city_tile_manager:
                loaded_tiles = self._city_tile_manager.loaded_tiles
                print(f"Found {len(loaded_tiles)} registered tiles")
                
                for tile_path, tile_data in loaded_tiles.items():
                    if tile_data.get('is_loaded', False):
                        print(f"Analyzing loaded tile: {tile_path}")
                        self._analyze_tile_building_data(tile_path)
                    else:
                        print(f"Skipping unloaded tile: {tile_path}")
            else:
                print("City tile manager not available")
        except Exception as e:
            carb.log_error(f"Error in manual tile analysis: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def set_building_cull_distance(self, distance_meters: float):
        """Set the building culling distance in meters"""
        self.building_cull_distance = distance_meters
        if self._culling_manager:
            self._culling_manager.building_cull_distance = distance_meters * 100  # Convert to USD units (cm)
            print(f"Building cull distance set to {distance_meters} meters ({distance_meters * 100} USD units)")
    
    def set_building_culling_enabled(self, enabled: bool):
        """Enable or disable building culling"""
        self.building_culling_enabled = enabled
        if self._culling_manager:
            self._culling_manager.building_culling_enabled = enabled
            print(f"Building culling {'enabled' if enabled else 'disabled'}")
    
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
        print("=== MANUAL BUILDING REGISTRATION TRIGGERED ===")
        if self._city_tile_manager:
            loaded_tiles = self._city_tile_manager.loaded_tiles
            print(f"Found {len(loaded_tiles)} registered tiles")
            
            for tile_path, tile_data in loaded_tiles.items():
                if tile_data.get('is_loaded', False):
                    print(f"Registering buildings in loaded tile: {tile_path}")
                    self._analyze_tile_building_data(tile_path)
                else:
                    print(f"Skipping unloaded tile: {tile_path}")
        else:
            print("City tile manager not available")
    
    def test_building_culling(self):
        """Test method to verify building culling is working"""
        print("=== TESTING BUILDING CULLING ===")
        
        # Show current stats
        stats = self.get_building_culling_stats()
        print(f"Current stats: {stats}")
        
        # Register all buildings
        self.register_all_buildings_for_culling()
        
        # Show updated stats
        stats = self.get_building_culling_stats()
        print(f"Updated stats: {stats}")
        
        # Test culling distance
        print(f"Testing with cull distance: {self.building_cull_distance}m")
        
        return stats
    
    def force_building_registration(self):
        """Force registration of all buildings in loaded tiles - useful for testing"""
        print("=== FORCE BUILDING REGISTRATION ===")
        self._register_buildings_for_loaded_tiles()
        
        # Show final stats
        stats = self.get_building_culling_stats()
        print(f"Final building culling stats: {stats}")
        return stats
    
    def _register_buildings_for_loaded_tiles(self):
        """Register buildings for all currently loaded tiles"""
        print("=== REGISTERING BUILDINGS FOR LOADED TILES ===")
        if self._city_tile_manager:
            loaded_tiles = self._city_tile_manager.loaded_tiles
            print(f"Found {len(loaded_tiles)} registered tiles")
            
            buildings_registered = 0
            for tile_path, tile_data in loaded_tiles.items():
                if tile_data.get('is_loaded', False):
                    print(f"Registering buildings in loaded tile: {tile_path}")
                    self._analyze_tile_building_data(tile_path)
                    buildings_registered += 1
                else:
                    print(f"Skipping unloaded tile: {tile_path}")
            
            print(f"Processed {buildings_registered} loaded tiles for building registration")
        else:
            print("City tile manager not available")
    
    def _on_tile_loaded(self, tile_path: str, is_loaded: bool):
        """Callback when a city tile is loaded/unloaded"""
        if is_loaded:
            print(f"Tile loaded: {tile_path} - re-registering objects for culling")
            # Re-register objects for culling when tile is loaded
            old_count = len(self._culling_manager.cullable_objects)
            self._culling_manager._register_cullable_objects()
            new_count = len(self._culling_manager.cullable_objects)
            print(f"Object registration: {old_count} -> {new_count} objects")
            
            # Analyze building data in the loaded tile
            self._analyze_tile_building_data(tile_path)
        else:
            print(f"Tile unloaded: {tile_path}")
    
    def _analyze_tile_building_data(self, tile_path: str):
        """Analyze building transform data in a loaded city tile"""
        try:
            print(f"\n=== BUILDING DATA ANALYSIS FOR {tile_path} ===")
            
            # Get the tile prim
            tile_prim = self._culling_manager.stage.GetPrimAtPath(tile_path)
            if not tile_prim or not tile_prim.IsValid():
                print(f"Tile prim not found: {tile_path}")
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
                
                print(f"Tile world position (cm): X={tile_world_pos[0]:.1f}, Y={tile_world_pos[1]:.1f}, Z={tile_world_pos[2]:.1f}")
                print(f"Tile world position (m): X={tile_world_pos[0]/100:.2f}, Y={tile_world_pos[1]/100:.2f}, Z={tile_world_pos[2]/100:.2f}")
            
            # Get all children (buildings) in the tile
            children = list(tile_prim.GetChildren())
            building_count = 0
            terrain_count = 0
            other_count = 0
            
            for child in children:
                name = child.GetName()
                # Check if this is a building by looking for payload files (more inclusive than just naming patterns)
                has_payload = False
                payload_attr = child.GetAttribute('payload')
                if payload_attr and payload_attr.HasValue():
                    has_payload = True
                else:
                    # Try alternative payload attribute names
                    alt_payload_attr = child.GetAttribute('prepend payload')
                    if alt_payload_attr and alt_payload_attr.HasValue():
                        has_payload = True
                
                # Count buildings with payloads OR specific naming patterns
                if has_payload or 'CU_DT_8km2_modules_buildings' in name or 'modules_buildings' in name:
                    building_count += 1
                elif 'Terrain' in name:
                    terrain_count += 1
                else:
                    other_count += 1
            
            print(f"Total objects in tile: {len(children)}")
            print(f"Buildings: {building_count}")
            print(f"Terrain: {terrain_count}")
            print(f"Other objects: {other_count}")
            
            # Analyze ALL buildings in detail
            print(f"\n=== DETAILED BUILDING ANALYSIS (All {building_count} buildings) ===")
            buildings_analyzed = 0
            
            for child in children:
                    
                name = child.GetName()
                # Check if this is a building by looking for payload files (more inclusive than just naming patterns)
                has_payload = False
                payload_attr = child.GetAttribute('payload')
                if payload_attr and payload_attr.HasValue():
                    has_payload = True
                else:
                    # Try alternative payload attribute names
                    alt_payload_attr = child.GetAttribute('prepend payload')
                    if alt_payload_attr and alt_payload_attr.HasValue():
                        has_payload = True
                
                # Include buildings with payloads OR specific naming patterns
                if has_payload or 'CU_DT_8km2_modules_buildings' in name or 'modules_buildings' in name:
                    buildings_analyzed += 1
                    print(f"\n--- Building {buildings_analyzed}: {name} ---")
                    
                    # Get building's local transform
                    building_xform = UsdGeom.Xformable(child)
                    if building_xform:
                        # Get the transform matrix
                        transform_attr = child.GetAttribute('xformOp:transform')
                        if transform_attr and transform_attr.HasValue():
                            matrix = transform_attr.Get()
                            print(f"Local transform matrix: {matrix}")
                            
                            # Extract translation (local position within tile)
                            local_translation = matrix.ExtractTranslation()
                            print(f"Local position (cm): X={local_translation[0]:.1f}, Y={local_translation[1]:.1f}, Z={local_translation[2]:.1f}")
                            print(f"Local position (m): X={local_translation[0]/100:.2f}, Y={local_translation[1]/100:.2f}, Z={local_translation[2]/100:.2f}")
                            
                            # Calculate world position (tile position + local position)
                            world_position = tile_world_pos + local_translation
                            print(f"World position (cm): X={world_position[0]:.1f}, Y={world_position[1]:.1f}, Z={world_position[2]:.1f}")
                            print(f"World position (m): X={world_position[0]/100:.2f}, Y={world_position[1]/100:.2f}, Z={world_position[2]/100:.2f}")
                            
                            # Extract scale (using Gf.Matrix4d methods)
                            try:
                                # Get scale from the matrix diagonal elements
                                scale_x = abs(matrix[0][0])
                                scale_y = abs(matrix[1][1]) 
                                scale_z = abs(matrix[2][2])
                                print(f"Scale: X={scale_x:.3f}, Y={scale_y:.3f}, Z={scale_z:.3f}")
                            except:
                                print("Scale: Unable to extract")
                            
                            # Extract rotation (simplified)
                            try:
                                # For identity matrix, no rotation
                                if matrix == Gf.Matrix4d(1.0):
                                    print("Rotation: None (identity matrix)")
                                else:
                                    print("Rotation: Present (non-identity matrix)")
                            except:
                                print("Rotation: Unable to determine")
                        else:
                            print("No transform matrix found - building at origin")
                            print(f"World position = tile position: X={tile_world_pos[0]/100:.2f}, Y={tile_world_pos[1]/100:.2f}, Z={tile_world_pos[2]/100:.2f}")
                    
                    # Check visibility
                    visibility_attr = child.GetAttribute('visibility')
                    if visibility_attr and visibility_attr.HasValue():
                        print(f"Visibility: {visibility_attr.Get()}")
                    else:
                        print("Visibility: inherited")
                    
                    # Check for payloads using direct attribute access
                    payload_attr = child.GetAttribute('payload')
                    if payload_attr and payload_attr.HasValue():
                        payload_value = payload_attr.Get()
                        print(f"Payload found: {payload_value}")
                        
                        # Analyze the payload if it's a .usdc file
                        if str(payload_value).endswith('.usdc'):
                            print(f"  Analyzing payload: {payload_value}")
                            self._analyze_building_payload(payload_value)
                            
                            # Register building for culling
                            building_prim_path = f"/main_scene/{tile_name}/{child.GetName()}"
                            self._culling_manager.register_building_for_culling(building_prim_path, str(payload_value))
                    else:
                        # Try alternative payload attribute names
                        alt_payload_attr = child.GetAttribute('prepend payload')
                        if alt_payload_attr and alt_payload_attr.HasValue():
                            payload_value = alt_payload_attr.Get()
                            print(f"Prepend payload found: {payload_value}")
                            
                            # Analyze the payload if it's a .usdc file
                            if str(payload_value).endswith('.usdc'):
                                print(f"  Analyzing payload: {payload_value}")
                                self._analyze_building_payload(payload_value)
                                
                                # Register building for culling
                                building_prim_path = f"/main_scene/{tile_name}/{child.GetName()}"
                                self._culling_manager.register_building_for_culling(building_prim_path, str(payload_value))
                        else:
                            # Try to get payload from the original USD file
                            try:
                                # Get the stage and try to find the original building file
                                stage = child.GetStage()
                                if stage:
                                    # Try to get the asset path from the stage
                                    stage_path = stage.GetRootLayer().identifier
                                    print(f"Stage path: {stage_path}")
                                    
                                    # Try to find the building's payload file based on the building name
                                    building_name = child.GetName()
                                    print(f"Building name: {building_name}")
                                    
                                    # Try to construct the payload path
                                    # The building name in USD has a different pattern than the actual file names
                                    # USD name: _0086_CU_DT_8km2_modules_buildings_A4492a2350
                                    # File name: 00086_CU-DT-8km2_modules_buildings_A4492a2349_payload.usdc
                                    
                                    # Convert USD building name to file name pattern
                                    # Remove leading underscore and replace underscores with hyphens
                                    file_building_name = building_name.lstrip('_').replace('_', '-')
                                    payload_filename = f"{file_building_name}_payload.usdc"
                                    print(f"Trying payload filename: {payload_filename}")
                                    
                                    # Try to construct the full path to the payload file
                                    # The payload files are in the Assets folder of the city tile
                                    tile_name = tile_path.split('/')[-1].replace('.usda', '')  # Extract tile name
                                    full_payload_path = f"source/data/environment/city/{tile_name}/Assets/{payload_filename}"
                                    print(f"Full payload path: {full_payload_path}")
                                    
                                    # Check if the exact file exists, if not try to find a similar one
                                    import os
                                    if os.path.exists(full_payload_path):
                                        # Try to analyze this payload file
                                        self._analyze_building_payload(full_payload_path)
                                        
                                        # Register building for culling
                                        building_prim_path = f"/main_scene/{tile_name}/{child.GetName()}"
                                        self._culling_manager.register_building_for_culling(building_prim_path, full_payload_path)
                                    else:
                                        print(f"  File not found: {full_payload_path}")
                                        # Try to find a similar file in the Assets folder
                                        assets_folder = f"source/data/environment/city/{tile_name}/Assets"
                                        if os.path.exists(assets_folder):
                                            print(f"  Searching in: {assets_folder}")
                                            try:
                                                files = os.listdir(assets_folder)
                                                payload_files = [f for f in files if f.endswith('_payload.usdc')]
                                                print(f"  Found {len(payload_files)} payload files:")
                                                for pf in payload_files[:3]:  # Show first 3
                                                    print(f"    - {pf}")
                                                
                                                # Try to find a file that matches the building name pattern
                                                # Extract the core building ID (e.g., "0086_CU-DT-8km2_modules_buildings_A4492a" from "_0086_CU_DT_8km2_modules_buildings_A4492a2350")
                                                building_base = building_name.replace('_', '').replace('CU_DT', 'CU-DT')
                                                
                                                # Try exact match first
                                                matching_files = [f for f in payload_files if building_base in f]
                                                
                                                # If no exact match, try partial match (ignore last few digits)
                                                if not matching_files:
                                                    # Extract the core part before the last few digits
                                                    # e.g., "0086CU-DT-8km2modulesbuildingsA4492a" from "0086CU-DT-8km2modulesbuildingsA4492a2350"
                                                    core_part = building_base[:-4]  # Remove last 4 characters (like "2350")
                                                    matching_files = [f for f in payload_files if core_part in f]
                                                
                                                # If still no match, try a more flexible approach
                                                if not matching_files:
                                                    # Extract just the building number and type (e.g., "0086" and "A4492a")
                                                    import re
                                                    # Look for pattern like "0086" and "A4492a" in the building name
                                                    number_match = re.search(r'(\d{4,5})', building_name)
                                                    letter_match = re.search(r'(A\d{4}a)', building_name)
                                                    
                                                    if number_match and letter_match:
                                                        number = number_match.group(1)
                                                        letter_code = letter_match.group(1)
                                                        print(f"  Trying flexible match: number={number}, letter_code={letter_code}")
                                                        
                                                        # Look for files containing both the number and letter code
                                                        matching_files = [f for f in payload_files if number in f and letter_code in f]
                                                
                                                if matching_files:
                                                    print(f"  Found matching file: {matching_files[0]}")
                                                    matching_path = f"{assets_folder}/{matching_files[0]}"
                                                    self._analyze_building_payload(matching_path)
                                                    
                                                    # NEW: Register building for culling using world position
                                                    building_prim_path = f"/main_scene/{tile_name}/{child.GetName()}"
                                                    self._culling_manager.register_building_for_culling(building_prim_path, matching_path)
                                                else:
                                                    print(f"  No matching file found for building: {building_name}")
                                                    print(f"  Searched for: {building_base}")
                                                    print(f"  Available files: {payload_files[:3]}...")
                                            except Exception as e:
                                                print(f"  Error searching Assets folder: {e}")
                                        else:
                                            print(f"  Assets folder not found: {assets_folder}")
                            except Exception as e:
                                print(f"Error trying to get payload from stage: {e}")
                            
                            print("No payloads found")
                    
                    # Also check references for completeness
                    references = child.GetReferences()
                    if references:
                        ref_items = []
                        try:
                            for ref in references.GetAddedOrExplicitItems():
                                ref_items.append(ref)
                        except:
                            try:
                                for ref in references.GetAddedItems():
                                    ref_items.append(ref)
                            except:
                                pass
                        
                        if ref_items:
                            print(f"References: {len(ref_items)} found")
                            for i, ref in enumerate(ref_items):
                                print(f"  Ref {i+1}: {ref.assetPath}")
                        else:
                            print("No references found")
                    else:
                        print("No references found")
            
            print(f"\n=== ANALYSIS COMPLETE FOR {tile_path} ===")
            print(f"Buildings analyzed: {buildings_analyzed}")
            print(f"Buildings registered for culling: {len([obj for obj in self._culling_manager.cullable_objects.values() if 'building_data' in obj])}")
            print()
            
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
