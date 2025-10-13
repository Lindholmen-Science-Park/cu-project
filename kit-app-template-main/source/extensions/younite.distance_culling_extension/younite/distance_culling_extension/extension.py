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
            
            # Calculate distance
            distance = (camera_pos - obj_pos).GetLength()
            
            # Get cull distance for this specific object
            cull_distance = obj_data.get("cull_distance", self.default_cull_distance)
            
            # Determine if object should be visible
            should_be_visible = distance <= cull_distance
            
            # Update visibility if different from current state
            if should_be_visible != obj_data["is_visible"]:
                visibility_attr = obj_data["visibility_attr"]
                if visibility_attr:
                    if should_be_visible:
                        visibility_attr.Set(UsdGeom.Tokens.inherited)
                        if "CU_DT_8km2_modules_buildings" in obj_path or "modules_buildings" in obj_path:
                            if hasattr(self, '_building_show_count'):
                                self._building_show_count += 1
                            else:
                                self._building_show_count = 1
                            if self._building_show_count % 10 == 1:  # Print every 10th building
                                print(f"SHOWING BUILDING: {obj_path}")
                    else:
                        visibility_attr.Set(UsdGeom.Tokens.invisible)
                        if "CU_DT_8km2_modules_buildings" in obj_path or "modules_buildings" in obj_path:
                            if hasattr(self, '_building_hide_count'):
                                self._building_hide_count += 1
                            else:
                                self._building_hide_count = 1
                            if self._building_hide_count % 10 == 1:  # Print every 10th building
                                print(f"HIDING BUILDING: {obj_path}")
                    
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
    
    def _on_tile_loaded(self, tile_path: str, is_loaded: bool):
        """Callback when a city tile is loaded/unloaded"""
        if is_loaded:
            print(f"Tile loaded: {tile_path} - re-registering objects for culling")
            # Re-register objects for culling when tile is loaded
            old_count = len(self._culling_manager.cullable_objects)
            self._culling_manager._register_cullable_objects()
            new_count = len(self._culling_manager.cullable_objects)
            print(f"Object registration: {old_count} -> {new_count} objects")
        else:
            print(f"Tile unloaded: {tile_path}")
