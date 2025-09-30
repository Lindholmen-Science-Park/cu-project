"""
LOD Management Extension
Automatically switches LOD levels based on camera distance to objects
"""

import omni.ext
import omni.usd
import carb
from pxr import Usd, UsdGeom, Gf
import asyncio
from typing import Dict, Optional

class LODManager:
    """Manages LOD switching for objects based on camera distance"""
    
    def __init__(self):
        self.stage = None
        self.lod_objects = {}  # Dictionary to store LOD objects and their configurations
        self.update_task = None
        self.is_running = False

        # Default LOD distance thresholds (in world units) - can be overridden by scene attributes
        self.default_lod_distances = {
            "LOD0": 10000.0,   # High detail - closest
            "LOD1": 25000.0,   # Medium detail
            "LOD2": 50000.0    # Low detail - farthest
        }

        # Update frequency (seconds)
        self.update_interval = 0.1

    def _get_lod_distances_for_object(self, prim_path: str) -> Dict[str, float]:
        """Get LOD distances for a specific object, checking for scene overrides first"""
        try:
            # Get the prim
            prim = self.stage.GetPrimAtPath(prim_path)
            if not prim:
                return self.default_lod_distances.copy()

            # Check for app:lod:distances attribute
            lod_distances_attr = prim.GetAttribute("app:lod:distances")
            if lod_distances_attr and lod_distances_attr.HasValue():
                distances_array = lod_distances_attr.Get()
                if len(distances_array) >= 3:
                    return {
                        "LOD0": float(distances_array[0]),
                        "LOD1": float(distances_array[1]), 
                        "LOD2": float(distances_array[2])
                    }

            # Return default distances if no custom configuration found
            return self.default_lod_distances.copy()

        except Exception as e:
            carb.log_warn(f"LOD Manager: Error reading LOD config for {prim_path}: {e}")
            return self.default_lod_distances.copy()
        
    def initialize(self) -> bool:
        """Initialize the LOD manager"""
        try:
            # Get the current stage with better error handling
            context = omni.usd.get_context()
            if not context:
                carb.log_warn("LOD Manager: No USD context available")
                return False
                
            self.stage = context.get_stage()
            if not self.stage:
                carb.log_warn("LOD Manager: No USD stage available")
                return False
            
            # Test camera access
            test_camera = self._get_active_camera()
            if not test_camera:
                carb.log_warn("LOD Manager: No camera found")
                return False
            
            # Register LOD objects
            self._register_lod_objects()
            
            if not self.lod_objects:
                carb.log_info("LOD Manager: No LOD objects found - running in monitoring mode")
                # Don't return False - allow the manager to start even without LOD objects
                # This maintains compatibility with scenes that don't have LOD-enabled objects
            else:
                carb.log_info(f"LOD Manager: Initialized with {len(self.lod_objects)} objects")
            
            return True
            
        except Exception as e:
            carb.log_error(f"LOD Manager: Error during initialization: {e}")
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
    
    def _register_lod_objects(self):
        """Register objects that have LOD variants"""
        try:
            # Look for Restaurant objects in city blocks
            city_block_paths = [
                "/main_scene/city_block_01",
                "/main_scene/city_block_02", 
                "/main_scene/city_block_03",
                "/main_scene/city_block_04",
                "/main_scene/city_block_05"
            ]
            
            for city_block_path in city_block_paths:
                # Check if city block exists
                city_block_prim = self.stage.GetPrimAtPath(city_block_path)
                if not city_block_prim or not city_block_prim.IsValid():
                    continue
                
                # Look for Restaurant in this city block
                restaurant_path = f"{city_block_path}/Restaurant"
                restaurant_prim = self.stage.GetPrimAtPath(restaurant_path)
                
                if restaurant_prim and restaurant_prim.IsValid() and restaurant_prim.HasVariantSets():
                    variant_sets = restaurant_prim.GetVariantSets()
                    if "LOD" in variant_sets.GetNames():
                        lod_variant_set = variant_sets.GetVariantSet("LOD")
                        current_variant = lod_variant_set.GetVariantSelection()
                        
                        # Get LOD distances for this specific object
                        lod_distances = self._get_lod_distances_for_object(restaurant_path)
                        
                        self.lod_objects[restaurant_path] = {
                            "prim": restaurant_prim,
                            "current_lod": current_variant or "LOD0",
                            "variant_set": lod_variant_set,
                            "lod_distances": lod_distances
                        }
                        carb.log_info(f"LOD Manager: Registered {restaurant_path}")
            
        except Exception as e:
            carb.log_error(f"Error registering LOD objects: {e}")
    
    def start_lod_updates(self):
        """Start the LOD update loop"""
        if self.is_running:
            return
            
        self.is_running = True
        self.update_task = asyncio.ensure_future(self._update_lod_loop())
        carb.log_info("LOD update loop started")
    
    def stop_lod_updates(self):
        """Stop the LOD update loop"""
        if not self.is_running:
            return
            
        self.is_running = False
        if self.update_task:
            self.update_task.cancel()
        carb.log_info("LOD update loop stopped")
    
    async def _update_lod_loop(self):
        """Main LOD update loop"""
        try:
            while self.is_running:
                await self._update_lod_levels()
                await asyncio.sleep(self.update_interval)
        except asyncio.CancelledError:
            carb.log_info("LOD update loop cancelled")
        except Exception as e:
            carb.log_error(f"Error in LOD update loop: {e}")
    
    async def _update_lod_levels(self):
        """Update LOD levels based on camera distance"""
        try:
            if not self.lod_objects:
                return
            
            # Get camera position
            camera_pos = self._get_camera_position()
            if not camera_pos:
                return
            
            # Update LOD for each registered object
            for obj_path, obj_data in self.lod_objects.items():
                await self._update_object_lod(obj_path, obj_data, camera_pos)
                
        except Exception as e:
            carb.log_error(f"Error updating LOD levels: {e}")
    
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
    
    async def _update_object_lod(self, obj_path: str, obj_data: Dict, camera_pos: Gf.Vec3d):
        """Update LOD level for a specific object"""
        try:
            obj_prim = obj_data["prim"]
            if not obj_prim or not obj_prim.IsValid():
                carb.log_warn(f"Object {obj_path} is not valid")
                return
            
            # Get object position
            obj_xform = UsdGeom.Xformable(obj_prim)
            if not obj_xform:
                carb.log_warn(f"Object {obj_path} has no transform")
                return
            
            obj_transform = obj_xform.ComputeLocalToWorldTransform(0)
            obj_pos = obj_transform.ExtractTranslation()
            
            # Calculate distance
            distance = (camera_pos - obj_pos).GetLength()
            
            # Get LOD distances for this specific object
            lod_distances = obj_data.get("lod_distances", self.default_lod_distances)
            
            # Determine appropriate LOD level
            new_lod = self._determine_lod_level(distance, lod_distances)
            
            # Switch LOD if different from current
            if new_lod != obj_data["current_lod"]:
                carb.log_info(f"LOD switch: {obj_path} from {obj_data['current_lod']} to {new_lod} (distance: {distance:.1f})")
                await self._switch_lod(obj_data, new_lod)
                obj_data["current_lod"] = new_lod
                
        except Exception as e:
            carb.log_error(f"Error updating object LOD for {obj_path}: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def _determine_lod_level(self, distance: float, lod_distances: Dict[str, float]) -> str:
        """Determine which LOD level to use based on distance and object-specific thresholds"""
        if distance <= lod_distances["LOD0"]:
            return "LOD0"  # High detail
        elif distance <= lod_distances["LOD1"]:
            return "LOD1"  # Medium detail
        else:
            return "LOD2"  # Low detail
    
    async def _switch_lod(self, obj_data: Dict, new_lod: str):
        """Switch the LOD variant for an object"""
        try:
            variant_set = obj_data["variant_set"]
            if variant_set:
                # Set the variant selection
                variant_set.SetVariantSelection(new_lod)
                
        except Exception as e:
            carb.log_error(f"Error switching LOD to {new_lod}: {e}")
    
    def set_lod_distances(self, lod0_dist: float, lod1_dist: float, lod2_dist: float):
        """Set custom LOD distance thresholds"""
        self.default_lod_distances = {
            "LOD0": lod0_dist,
            "LOD1": lod1_dist,
            "LOD2": lod2_dist
        }
        carb.log_info(f"LOD distances updated: LOD0={lod0_dist}, LOD1={lod1_dist}, LOD2={lod2_dist}")
    
    def get_current_lod_info(self) -> Dict:
        """Get information about current LOD states"""
        info = {}
        for obj_path, obj_data in self.lod_objects.items():
            info[obj_path] = {
                "current_lod": obj_data["current_lod"],
                "available_lods": ["LOD0", "LOD1", "LOD2"]
            }
        return info


class LODManagementExtension(omni.ext.IExt):
    """Extension for managing LOD levels based on camera distance"""
    
    def on_startup(self, ext_id):
        """Initialize the extension"""
        self._ext_id = ext_id
        self._lod_manager = LODManager()

        # Delay initialization to allow stage to load
        import asyncio
        asyncio.ensure_future(self._delayed_initialize())

    async def _delayed_initialize(self):
        """Delayed initialization to allow stage to load"""
        # Wait for the stage to be ready with more attempts and better logging
        max_attempts = 20  # Increased from 10 to 20
        for attempt in range(max_attempts):
            carb.log_info(f"LOD Manager: Initialization attempt {attempt + 1}/{max_attempts}")
            if self._lod_manager.initialize():
                # Start LOD updates
                self._lod_manager.start_lod_updates()
                carb.log_info("LOD Management Extension started successfully")
                return
            else:
                # Wait longer between attempts for stage to load
                await asyncio.sleep(3.0)  # Increased from 2.0 to 3.0 seconds
        
        carb.log_error("LOD Management Extension failed to initialize after all retry attempts")
    
    def on_shutdown(self):
        """Cleanup when extension is shut down"""
        if hasattr(self, '_lod_manager'):
            self._lod_manager.stop_lod_updates()
            carb.log_info("LOD Management Extension shut down")
    
    def get_lod_manager(self) -> LODManager:
        """Get the LOD manager instance"""
        return self._lod_manager
