"""
Optimized Distance Culling Manager
Uses UsdGeom.BBoxCache and spatial indexing for high-performance culling
"""

import omni.ext
import omni.usd
import carb
from pxr import Usd, UsdGeom, UsdLux, Gf, Sdf
import asyncio
import os
import math
from typing import Dict, Optional, Set, List, Tuple
# Removed unused import: CityTileManager

class SpatialIndex:
    """Grid-based spatial index for fast proximity queries"""
    
    def __init__(self, cell_size: float = 1000.0):  # 10m cells (1000 USD units)
        self.cell_size = cell_size
        self.grid = {}
        self.object_count = 0
        
    def add_object(self, prim_path: str, center: Gf.Vec3d, radius: float):
        """Add object to spatial grid"""
        grid_x = int(center[0] / self.cell_size)
        grid_z = int(center[2] / self.cell_size)
        
        key = (grid_x, grid_z)
        if key not in self.grid:
            self.grid[key] = []
        
        self.grid[key].append({
            'path': prim_path,
            'center': center,
            'radius': radius
        })
        self.object_count += 1
        
    def remove_object(self, prim_path: str):
        """Remove object from spatial grid"""
        for key, objects in self.grid.items():
            for i, obj in enumerate(objects):
                if obj['path'] == prim_path:
                    objects.pop(i)
                    self.object_count -= 1
                    if not objects:  # Remove empty grid cells
                        del self.grid[key]
                    return True
        return False
        
    def query_nearby(self, position: Gf.Vec3d, radius: float) -> List[Tuple[str, float]]:
        """Get objects within radius of position"""
        nearby = []
        search_radius_cells = int(radius / self.cell_size) + 1
        
        center_x = int(position[0] / self.cell_size)
        center_z = int(position[2] / self.cell_size)
        
        # Search in a square grid around the position
        for dx in range(-search_radius_cells, search_radius_cells + 1):
            for dz in range(-search_radius_cells, search_radius_cells + 1):
                key = (center_x + dx, center_z + dz)
                if key in self.grid:
                    for obj in self.grid[key]:
                        distance = (position - obj['center']).GetLength()
                        if distance <= radius + obj['radius']:
                            nearby.append((obj['path'], distance))
        
        return nearby
        
    def get_stats(self) -> Dict:
        """Get spatial index statistics"""
        return {
            'total_objects': self.object_count,
            'grid_cells': len(self.grid),
            'cell_size': self.cell_size,
            'avg_objects_per_cell': self.object_count / max(1, len(self.grid))
        }

class OptimizedDistanceCullingManager:
    """Optimized distance culling manager using BBoxCache and spatial indexing"""
    
    def __init__(self):
        self.stage = None
        self.cullable_objects = {}
        self.update_task = None
        self.is_running = False
        
        # BBoxCache for efficient bounding box calculations
        self.bbox_cache = None
        
        # Spatial index for fast proximity queries - OPTIMIZED
        self.spatial_index = SpatialIndex(cell_size=500.0)  # 5m cells (reduced from 10m for better distribution)
        
        # Culling configuration
        self.default_cull_distance = 40000.0  # 400m default
        self.building_cull_distance = 50000.0  # 500m for buildings
        self.building_culling_enabled = True
        
        # Update frequency
        self.update_interval = 0.2
        
        # Performance tracking
        self.last_update_time = 0
        self.update_count = 0
        
        # Camera position caching - CRITICAL OPTIMIZATION
        self.cached_camera_pos = None
        self.camera_cache_valid_time = 0.1  # Cache for 100ms
        self.last_camera_update = 0
        self.camera_cache_hits = 0
        self.camera_cache_misses = 0
        
        # Performance optimization for tile reloads
        self.pending_tile_discovery = {}  # tile_path -> objects_to_discover
        self.discovery_batch_size = 10  # Will adapt based on performance
        self.discovery_in_progress = False
        self.batch_performance_history = []  # Track batch processing times
        self.optimal_batch_size = 10  # Will be calculated dynamically
        self.frame_count = 0
        self.tile_reload_stats = {
            'total_reloads': 0,
            'avg_discovery_time': 0.0,
            'max_objects_discovered': 0
        }
        
        # Batch visibility updates - CRITICAL OPTIMIZATION
        self.pending_visibility_updates = {}  # obj_path -> (should_be_visible, visibility_attr)
        self.max_visibility_updates_per_frame = 15  # Limit visibility updates per frame
        self.visibility_batch_processed = 0
        
        # Frame budget limiting - CRITICAL OPTIMIZATION
        self.max_discovery_time_per_frame = 0.020  # 20ms max per frame (increased from 16ms)
        self.discovery_start_time = 0
        self.frame_budget_exceeded_count = 0
        self.adaptive_batch_size = 10  # Start with 10, will adapt based on performance
        
        # Staggered tile activation - CRITICAL OPTIMIZATION
        self.tile_activation_queue = []  # List of tiles in various activation stages
        self.activation_stages = {
            'PAYLOAD_LOADING': 0,      # Load payload (invisible)
            'HYDRA_POPULATION': 1,     # Wait for Hydra to populate (1-2 frames)
            'PROXY_VISIBLE': 2,        # Show proxy purpose (light LOD)
            'RENDER_VISIBLE': 3,       # Switch to render purpose (full LOD)
            'COMPLETE': 4              # Activation complete
        }
        self.activation_tick_rate = 0.1  # 10Hz - not every frame
        self.last_activation_tick = 0
        
        # Pre-calculated distance caching - CRITICAL OPTIMIZATION
        self.distance_cache = {}  # obj_path -> (distance, last_camera_pos, cache_time)
        self.distance_cache_valid_time = 0.2  # 200ms cache for distances
        self.distance_cache_hits = 0
        self.distance_cache_misses = 0
        
    def initialize(self) -> bool:
        """Initialize the optimized culling manager with robust error handling"""
        max_retries = 3
        retry_delay = 0.2
        
        for attempt in range(max_retries):
            try:
                carb.log_info(f"Initializing optimized culling manager (attempt {attempt + 1}/{max_retries})")
                
                # Get stage with retry logic
                self.stage = omni.usd.get_context().get_stage()
                if not self.stage:
                    if attempt < max_retries - 1:
                        carb.log_warn(f"No USD stage available, retrying in {retry_delay}s...")
                        import time
                        time.sleep(retry_delay)
                        continue
                    else:
                        carb.log_error("No USD stage available after all retries")
                        return False
                
                # Initialize BBoxCache with error handling
                try:
                    self.bbox_cache = UsdGeom.BBoxCache(
                        Usd.TimeCode.Default(),
                        [UsdGeom.Tokens.default_, UsdGeom.Tokens.render],
                        useExtentsHint=True
                    )
                    carb.log_info("BBoxCache initialized successfully")
                except Exception as e:
                    carb.log_error(f"Failed to initialize BBoxCache: {e}")
                    if attempt < max_retries - 1:
                        import time
                        time.sleep(retry_delay)
                        continue
                    else:
                        return False
                
                # Ensure terrain objects are never culled
                try:
                    self._ensure_terrain_never_culled()
                    carb.log_info("Terrain protection configured")
                except Exception as e:
                    carb.log_error(f"Failed to ensure terrain never culled: {e}")
                    # This is not critical, continue
                
                # Register cullable objects with error handling
                try:
                    self._register_cullable_objects_optimized()
                    carb.log_info(f"Registered {len(self.cullable_objects)} cullable objects")
                except Exception as e:
                    carb.log_error(f"Failed to register cullable objects: {e}")
                    if attempt < max_retries - 1:
                        import time
                        time.sleep(retry_delay)
                        continue
                    else:
                        return False
                
                if not self.cullable_objects:
                    carb.log_warn("No cullable objects found during initialization")
                    if attempt < max_retries - 1:
                        import time
                        time.sleep(retry_delay)
                        continue
                    else:
                        return False
                
                carb.log_info(f"✅ Optimized Distance Culling Manager initialized successfully with {len(self.cullable_objects)} objects")
                return True
                
            except Exception as e:
                carb.log_error(f"Error initializing optimized culling manager (attempt {attempt + 1}): {e}")
                if attempt < max_retries - 1:
                    import time
                    time.sleep(retry_delay)
                    continue
                else:
                    carb.log_error("Failed to initialize optimized culling manager after all retries")
                    return False
        
        return False
    
    def _register_cullable_objects_optimized(self):
        """Optimized object registration using BBoxCache"""
        try:
            # Clear existing data
            self.cullable_objects.clear()
            self.spatial_index = SpatialIndex(cell_size=1000.0)
            
            # Get scene-level culling settings
            scene_cull_enabled = self._get_scene_cull_enabled()
            if not scene_cull_enabled:
                return
            
            # Discover culling objects
            culling_objects = self._discover_culling_objects()
            
            # Register each object with BBoxCache
            for obj_path, prim in culling_objects.items():
                self._register_single_object_optimized(prim, obj_path)
                
        except Exception as e:
            carb.log_error(f"Error registering cullable objects: {e}")
    
    def _register_single_object_optimized(self, prim, obj_path: str):
        """Register a single object using BBoxCache"""
        try:
            # Check for explicit cull:disabled attribute first (takes precedence)
            if self._has_cull_disabled_anywhere(prim):
                carb.log_info(f"Skipping object with cull:disabled: {obj_path}")
                return
            
            # Check if this is a terrain object - terrain should never be culled
            prim_name = prim.GetName()
            terrain_patterns = ['terrain', 'Terrain', 'TERRAIN']
            is_terrain = any(pattern in prim_name or pattern in obj_path for pattern in terrain_patterns)
            
            if is_terrain:
                carb.log_info(f"Skipping terrain object: {obj_path}")
                return
            
            # Get world bounding box efficiently
            bbox = self.bbox_cache.ComputeWorldBound(prim)
            if not bbox:
                return
            
            # Check if bounding box is valid
            bbox_range = bbox.ComputeAlignedRange()
            if not bbox_range or bbox_range.IsEmpty():
                return
            
            # Calculate center and radius
            center = bbox_range.GetMidpoint()
            radius = 0.5 * bbox_range.GetSize().GetLength()
            
            # Get cull distance for this object
            cull_distance = self._get_cull_distance_for_object(obj_path)
            
            # Check if object has visibility attribute
            visibility_attr = prim.GetAttribute("visibility")
            if not visibility_attr:
                visibility_attr = prim.CreateAttribute("visibility", UsdGeom.Tokens.inherited)
            
            # Store object data
            self.cullable_objects[obj_path] = {
                "prim": prim,
                "center": center,
                "radius": radius,
                "cull_distance": cull_distance,
                "is_visible": True,
                "visibility_attr": visibility_attr,
                "bbox": bbox_range
            }
            
            # Add to spatial index
            self.spatial_index.add_object(obj_path, center, radius)
            
        except Exception as e:
            carb.log_error(f"Error registering object {obj_path}: {e}")
    
    def _discover_culling_objects(self):
        """Discover cullable objects (reuse existing logic)"""
        culling_objects = {}
        
        try:
            def discover_recursive(prim, depth=0):
                if depth > 5:
                    return
                
                if self._is_potential_culling_object(prim):
                    culling_objects[str(prim.GetPath())] = prim
                
                for child in prim.GetChildren():
                    discover_recursive(child, depth + 1)
            
            root_prim = self.stage.GetPseudoRoot()
            discover_recursive(root_prim)
            
        except Exception as e:
            carb.log_error(f"Error discovering culling objects: {e}")
        
        return culling_objects
    
    def _is_potential_culling_object(self, prim):
        """Check if a prim could be a culling object - using custom attributes for better control"""
        try:
            # Skip certain types
            skip_types = ["Camera", "Light", "Material", "Shader", "Scope"]
            if prim.GetTypeName() in skip_types:
                return False
            
            # Only consider xformable primitives
            if not prim.IsA(UsdGeom.Xformable):
                return False
            
            # Check for custom object_type attribute first
            object_type_attr = prim.GetAttribute("app:object_type")
            if object_type_attr and object_type_attr.HasValue():
                object_type = object_type_attr.Get()
                if object_type == "city_tile_container":
                    return False  # Never cull city tile containers
                elif object_type == "terrain":
                    return False  # Never cull terrain objects
            
            # Get prim name and path
            name = str(prim.GetName()).lower()
            path = str(prim.GetPath()).lower()
            
            # Include ALL objects within city tiles (except tile containers themselves)
            if "city_tile_" in path:
                # Skip the tile container itself (the root of each tile)
                if name in ["root", "city_tile_01", "city_tile_02", "city_tile_03", "city_tile_04", "city_tile_05", "city_tile_06", "city_tile_07", "city_tile_08", "city_tile_09", "city_tile_10", "city_tile_11", "city_tile_12", "city_tile_13", "city_tile_14", "city_tile_15", "city_tile_16"]:
                    return False
                # Include everything else within city tiles
                return True
            
            # For objects outside city tiles, be more selective about what to cull
            # Only cull objects that are explicitly meant to be culled (like InteractionBox)
            # Skip critical rendering objects like SkyEnvironment, Player, etc.
            
            # Skip critical objects that should never be culled
            critical_objects = ["skyenvironment", "player", "physicsScene"]
            if name in critical_objects:
                return False
            
            # Check for culling attributes to determine if object should be culled
            # app:cull:disabled = 0 means culling is ENABLED (object should be culled)
            # app:cull:disabled = 1 means culling is DISABLED (object should NOT be culled)
            cull_disabled_attr = prim.GetAttribute("app:cull:disabled")
            cull_enabled_attr = prim.GetAttribute("app:cull:enabled")
            cull_distance_attr = prim.GetAttribute("app:cull:distance")
            
            # If app:cull:disabled is explicitly set
            if cull_disabled_attr and cull_disabled_attr.HasValue():
                # If disabled = 0, culling is enabled (return True)
                # If disabled = 1, culling is disabled (return False)
                return not cull_disabled_attr.Get()
            
            # Check other culling attributes
            if (cull_enabled_attr and cull_enabled_attr.HasValue() and cull_enabled_attr.Get()) or \
               (cull_distance_attr and cull_distance_attr.HasValue()):
                return True
            
            # For now, don't cull objects outside city tiles unless explicitly configured
            return False
            
        except Exception as e:
            return False
    
    def start_culling_updates(self):
        """Start the optimized culling update loop"""
        if self.is_running:
            return
            
        self.is_running = True
        self.update_task = asyncio.ensure_future(self._update_culling_loop_optimized())
        carb.log_info("Optimized culling updates started")
    
    def stop_culling_updates(self):
        """Stop the culling update loop"""
        if not self.is_running:
            return
            
        self.is_running = False
        if self.update_task:
            self.update_task.cancel()
        carb.log_info("Optimized culling updates stopped")
    
    async def _update_culling_loop_optimized(self):
        """Optimized culling update loop with batched processing and staggered activation"""
        try:
            while self.is_running:
                # Process deferred tile discoveries first
                await self.process_deferred_discovery()
                
                # Process staggered tile activation (10Hz rate)
                self.process_staggered_activation()
                
                # Process batched visibility updates
                await self._process_batched_visibility_updates()
                
                # Adjust update frequency based on discovery activity
                # Slower updates during heavy discovery to reduce CPU load
                if self.discovery_in_progress or self.pending_tile_discovery:
                    update_interval = self.update_interval * 2.0  # Slower during discovery
                else:
                    update_interval = self.update_interval
                
                # Then update object visibility
                await self._update_object_visibility_optimized()
                await asyncio.sleep(update_interval)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            carb.log_error(f"Error in optimized culling update loop: {e}")
    
    async def _update_object_visibility_optimized(self):
        """Optimized visibility update using BBoxCache and spatial indexing"""
        try:
            if not self.cullable_objects:
                return
            
            # Get camera position
            camera_pos = self._get_camera_position()
            if not camera_pos:
                return
            
            # Adaptive BBoxCache clearing - CRITICAL OPTIMIZATION
            # Only clear cache when absolutely necessary
            should_clear_cache = False
            
            # Check if we have significant changes
            if len(self.pending_visibility_updates) > 100:  # Increased threshold
                should_clear_cache = True
            elif self.update_count % 50 == 0:  # Reduced frequency (every 50 frames instead of 10)
                should_clear_cache = True
            elif len(self.pending_tile_discovery) > 0:  # Only clear during tile discovery
                should_clear_cache = True
            
            if should_clear_cache:
                self.bbox_cache.Clear()
                carb.log_info(f"BBoxCache cleared: updates={len(self.pending_visibility_updates)}, frame={self.update_count}")
            
            # Use spatial index for proximity queries
            max_cull_distance = max(obj_data["cull_distance"] for obj_data in self.cullable_objects.values())
            nearby_objects = self.spatial_index.query_nearby(camera_pos, max_cull_distance)
            
            # Create a set of nearby object paths for fast lookup
            nearby_paths = {path for path, _ in nearby_objects}
            
            # Update visibility for nearby objects only
            for obj_path, obj_data in self.cullable_objects.items():
                # Skip objects without required data
                if "center" not in obj_data or "radius" not in obj_data or "cull_distance" not in obj_data:
                    continue
                    
                if obj_path in nearby_paths:
                    await self._update_object_visibility_single_optimized(obj_path, obj_data, camera_pos)
                else:
                    # Object is far away, ensure it's hidden
                    if obj_data.get("is_visible", False):
                        visibility_attr = obj_data.get("visibility_attr")
                        if visibility_attr:
                            visibility_attr.Set(UsdGeom.Tokens.invisible)
                            obj_data["is_visible"] = False
            
            # Performance tracking
            self.update_count += 1
            if self.update_count % 100 == 0:
                stats = self.spatial_index.get_stats()
                carb.log_info(f"Culling update #{self.update_count}: {len(nearby_objects)} objects checked, {stats['grid_cells']} grid cells")
                
        except Exception as e:
            carb.log_error(f"Error updating object visibility: {e}")
    
    async def _update_object_visibility_single_optimized(self, obj_path: str, obj_data: Dict, camera_pos: Gf.Vec3d):
        """Optimized single object visibility update with batching"""
        try:
            # Skip objects with cull:disabled attribute
            obj_prim = obj_data["prim"]
            if obj_prim and obj_prim.IsValid():
                cull_disabled_attr = obj_prim.GetAttribute("app:cull:disabled")
                if cull_disabled_attr and cull_disabled_attr.HasValue() and cull_disabled_attr.Get():
                    return
            
            # Use pre-calculated center and radius (with safety checks)
            if "center" not in obj_data or "radius" not in obj_data or "cull_distance" not in obj_data:
                carb.log_warn(f"Object {obj_path} missing required data, skipping visibility update")
                return
                
            center = obj_data["center"]
            radius = obj_data["radius"]
            cull_distance = obj_data["cull_distance"]
            
            # Check distance cache first - CRITICAL OPTIMIZATION
            cached_distance = self._get_cached_distance(obj_path, camera_pos)
            if cached_distance is not None:
                distance = cached_distance
                self.distance_cache_hits += 1
            else:
                # Calculate distance and cache it
                distance = (camera_pos - center).GetLength()
                self._cache_distance(obj_path, camera_pos, distance)
                self.distance_cache_misses += 1
            
            # Determine visibility (account for object radius)
            should_be_visible = distance <= (cull_distance + radius)
            
            # Update visibility if changed
            current_visibility = obj_data["is_visible"]
            if should_be_visible != current_visibility:
                visibility_attr = obj_data["visibility_attr"]
                if visibility_attr:
                    # Add to batch instead of immediate update
                    self.pending_visibility_updates[obj_path] = (should_be_visible, visibility_attr)
                    obj_data["is_visible"] = should_be_visible
                    
        except Exception as e:
            carb.log_error(f"Error updating object visibility for {obj_path}: {e}")
    
    def _get_cached_distance(self, obj_path: str, camera_pos: Gf.Vec3d) -> Optional[float]:
        """Get cached distance if valid - CRITICAL OPTIMIZATION"""
        try:
            import time
            current_time = time.time()
            
            if obj_path in self.distance_cache:
                cached_distance, cached_camera_pos, cache_time = self.distance_cache[obj_path]
                
                # Check if cache is still valid
                if (current_time - cache_time < self.distance_cache_valid_time and
                    (camera_pos - cached_camera_pos).GetLength() < 1.0):  # Camera moved less than 1m
                    return cached_distance
                    
            return None
        except Exception as e:
            carb.log_warn(f"Error getting cached distance for {obj_path}: {e}")
            return None
    
    def _cache_distance(self, obj_path: str, camera_pos: Gf.Vec3d, distance: float):
        """Cache calculated distance - CRITICAL OPTIMIZATION"""
        try:
            import time
            current_time = time.time()
            self.distance_cache[obj_path] = (distance, camera_pos, current_time)
        except Exception as e:
            carb.log_warn(f"Error caching distance for {obj_path}: {e}")
    
    async def _process_batched_visibility_updates(self):
        """Process batched visibility updates to reduce USD attribute writes"""
        try:
            if not self.pending_visibility_updates:
                return
            
            # Process limited number of updates per frame
            updates_to_process = min(
                self.max_visibility_updates_per_frame,
                len(self.pending_visibility_updates)
            )
            
            processed_count = 0
            for obj_path, (should_be_visible, visibility_attr) in list(self.pending_visibility_updates.items()):
                if processed_count >= updates_to_process:
                    break
                
                try:
                    if should_be_visible:
                        visibility_attr.Set(UsdGeom.Tokens.inherited)
                    else:
                        visibility_attr.Set(UsdGeom.Tokens.invisible)
                    
                    # Remove from pending
                    del self.pending_visibility_updates[obj_path]
                    processed_count += 1
                    
                except Exception as e:
                    carb.log_warn(f"Error processing visibility update for {obj_path}: {e}")
                    # Remove failed update from pending
                    if obj_path in self.pending_visibility_updates:
                        del self.pending_visibility_updates[obj_path]
            
            self.visibility_batch_processed += processed_count
            
        except Exception as e:
            carb.log_error(f"Error processing batched visibility updates: {e}")
    
    def _get_camera_position(self) -> Optional[Gf.Vec3d]:
        """Get the current camera position with caching for performance"""
        import time
        current_time = time.time()
        
        # Check if cached position is still valid
        if (self.cached_camera_pos is not None and 
            current_time - self.last_camera_update < self.camera_cache_valid_time):
            self.camera_cache_hits += 1
            return self.cached_camera_pos
        
        # Cache miss - need to calculate new position
        self.camera_cache_misses += 1
        try:
            # Try to get the active camera from the viewport
            import omni.kit.viewport.utility
            viewport = omni.kit.viewport.utility.get_active_viewport()
            if viewport:
                camera_path = viewport.camera_path
                if camera_path:
                    camera_prim = self.stage.GetPrimAtPath(camera_path)
                    if camera_prim and camera_prim.IsValid():
                        xform = UsdGeom.Xformable(camera_prim)
                        if xform:
                            world_transform = xform.ComputeLocalToWorldTransform(0)
                            camera_pos = world_transform.ExtractTranslation()
                            # Cache the result
                            self.cached_camera_pos = camera_pos
                            self.last_camera_update = current_time
                            return camera_pos
            
            # Fallback: try common camera paths
            camera_paths = [
                "/main_scene/Player/first_person_camera",
                "/main_scene/Player/bird_eye_camera", 
                "/Player/first_person_camera",
                "/Player/bird_eye_camera"
            ]
            
            for path in camera_paths:
                camera_prim = self.stage.GetPrimAtPath(path)
                if camera_prim and camera_prim.IsValid():
                    xform = UsdGeom.Xformable(camera_prim)
                    if xform:
                        world_transform = xform.ComputeLocalToWorldTransform(0)
                        camera_pos = world_transform.ExtractTranslation()
                        # Cache the result
                        self.cached_camera_pos = camera_pos
                        self.last_camera_update = current_time
                        return camera_pos
                        
            return None
            
        except Exception as e:
            carb.log_error(f"Error getting camera position: {e}")
            return None
    
    def _get_cull_distance_for_object(self, prim_path: str) -> float:
        """Get cull distance for a specific object (reuse existing logic)"""
        try:
            prim = self.stage.GetPrimAtPath(prim_path)
            if not prim:
                return self._get_scene_cull_distance()
            
            cull_distance_attr = prim.GetAttribute("app:cull:distance")
            if cull_distance_attr and cull_distance_attr.HasValue():
                return float(cull_distance_attr.Get())
            
            return self._get_scene_cull_distance()
            
        except Exception as e:
            return self._get_scene_cull_distance()
    
    def _get_scene_cull_distance(self) -> float:
        """Get scene-level default cull distance (reuse existing logic)"""
        try:
            for prim in self.stage.Traverse():
                obj_path = str(prim.GetPath())
                path_depth = len(obj_path.split('/'))
                if path_depth <= 2:
                    cull_distance_attr = prim.GetAttribute("app:cull:distance")
                    if cull_distance_attr and cull_distance_attr.HasValue():
                        return float(cull_distance_attr.Get())
            
            return self.default_cull_distance
            
        except Exception as e:
            return self.default_cull_distance
    
    def _get_scene_cull_enabled(self) -> bool:
        """Get scene-level culling enabled setting (reuse existing logic)"""
        try:
            for prim in self.stage.Traverse():
                obj_path = str(prim.GetPath())
                path_depth = len(obj_path.split('/'))
                if path_depth <= 2:
                    cull_enabled_attr = prim.GetAttribute("app:cull:enabled")
                    if cull_enabled_attr and cull_enabled_attr.HasValue():
                        return bool(cull_enabled_attr.Get())
            
            return True
            
        except Exception as e:
            return True
    
    def get_performance_stats(self) -> Dict:
        """Get performance statistics with optimization metrics"""
        camera_cache_hit_ratio = 0.0
        if self.camera_cache_hits + self.camera_cache_misses > 0:
            camera_cache_hit_ratio = self.camera_cache_hits / (self.camera_cache_hits + self.camera_cache_misses)
        
        return {
            "total_objects": len(self.cullable_objects),
            "spatial_index_stats": self.spatial_index.get_stats(),
            "update_count": self.update_count,
            "bbox_cache_initialized": self.bbox_cache is not None,
            "tile_reload_stats": self.tile_reload_stats,
            "discovery_in_progress": self.discovery_in_progress,
            "pending_discoveries": len(self.pending_tile_discovery),
            "pending_visibility_updates": len(self.pending_visibility_updates),
            "visibility_batch_processed": self.visibility_batch_processed,
            "camera_cache_hits": self.camera_cache_hits,
            "camera_cache_misses": self.camera_cache_misses,
            "camera_cache_hit_ratio": camera_cache_hit_ratio,
            "frame_budget_exceeded_count": self.frame_budget_exceeded_count,
            "discovery_batch_size": self.discovery_batch_size,
            "max_visibility_updates_per_frame": self.max_visibility_updates_per_frame,
            "staggered_activation_queue": len(self.tile_activation_queue),
            "activation_tick_rate": self.activation_tick_rate,
            "activation_stages": self.activation_stages,
            "distance_cache_hits": self.distance_cache_hits,
            "distance_cache_misses": self.distance_cache_misses,
            "distance_cache_hit_ratio": self.distance_cache_hits / max(1, self.distance_cache_hits + self.distance_cache_misses),
            "adaptive_batch_size": self.optimal_batch_size,
            "batch_performance_history": len(self.batch_performance_history),
            "spatial_cell_size": self.spatial_index.cell_size
        }
    
    def is_building_in_city_tile(self, prim) -> bool:
        """Check if a prim is a building within a city tile using USD references"""
        try:
            obj_path = str(prim.GetPath())
            
            # Check if this prim is inside a city tile (case-insensitive)
            if "city_tile_" not in obj_path.lower():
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
        """Get the payload path using USD's native API methods - simplified version"""
        try:
            # For the optimized manager, we'll use a simplified approach
            # that doesn't require complex file parsing
            references = building_prim.GetReferences()
            if references:
                # Return a placeholder path - the actual implementation would
                # need the complex file parsing logic from the original
                return "placeholder_payload_path"
            return None
        except Exception as e:
            carb.log_warn(f"Error getting payload path: {e}")
            return None

    def register_building_for_culling(self, building_prim):
        """Register a building for distance-based culling - simplified version"""
        try:
            if not self.building_culling_enabled:
                carb.log_info(f"Building culling disabled, skipping: {building_prim.GetPath()}")
                return
            
            building_prim_path = str(building_prim.GetPath())
            building_name = building_prim.GetName()
            
            # Check for custom object_type attribute first
            object_type_attr = building_prim.GetAttribute("app:object_type")
            if object_type_attr and object_type_attr.HasValue():
                object_type = object_type_attr.Get()
                if object_type == "terrain":
                    return  # Terrain objects should NEVER be registered for culling
                elif object_type == "building":
                    pass  # Building objects can be registered
            
            # Fallback safety check: Never register terrain objects for culling
            terrain_patterns = ['terrain', 'Terrain', 'TERRAIN']
            for pattern in terrain_patterns:
                if pattern in building_name or pattern in building_prim_path:
                    return  # Terrain objects should NEVER be registered for culling
            
            # For the optimized manager, we'll use the BBoxCache approach
            # instead of complex payload path resolution
            self._register_single_object_optimized(building_prim, building_prim_path)
            
        except Exception as e:
            carb.log_warn(f"Error registering building for culling: {e}")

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

    def _ensure_terrain_never_culled(self):
        """Ensure all terrain objects have cull:disabled attribute to prevent culling"""
        try:
            if not self.stage:
                return
                
            # Search for all terrain objects in the stage
            for prim in self.stage.Traverse():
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
                            from pxr import Sdf
                            cull_disabled_attr = prim.CreateAttribute("app:cull:disabled", Sdf.ValueTypeNames.Bool)
                        
                        if not cull_disabled_attr.HasValue() or not cull_disabled_attr.Get():
                            cull_disabled_attr.Set(True)
                            carb.log_info(f"Set cull:disabled=True for terrain: {prim_path}")
            
        except Exception as e:
            carb.log_warn(f"Error ensuring terrain never culled: {e}")

    def force_update_all_objects(self):
        """Force update of all objects (useful for testing)"""
        if not self.cullable_objects:
            return
        
        camera_pos = self._get_camera_position()
        if not camera_pos:
            return
        
        # Update BBoxCache
        self.bbox_cache.Clear()
        
        # Update all objects
        for obj_path, obj_data in self.cullable_objects.items():
            # Recalculate bounding box
            prim = obj_data["prim"]
            if prim and prim.IsValid():
                bbox = self.bbox_cache.ComputeWorldBound(prim)
                if bbox:
                    bbox_range = bbox.ComputeAlignedRange()
                    if bbox_range and not bbox_range.IsEmpty():
                        center = bbox_range.GetMidpoint()
                        radius = 0.5 * bbox_range.GetSize().GetLength()
                        
                        # Update stored data
                        obj_data["center"] = center
                        obj_data["radius"] = radius
                        obj_data["bbox"] = bbox_range
                        
                        # Update spatial index
                        self.spatial_index.remove_object(obj_path)
                        self.spatial_index.add_object(obj_path, center, radius)
        
        carb.log_info("Forced update of all objects completed")
    
    def schedule_tile_discovery(self, tile_path: str):
        """Schedule deferred discovery of objects in a newly loaded tile"""
        print(f"🔄 OPTIMIZED CULLING: schedule_tile_discovery called for {tile_path}")
        
        if not self.stage:
            print(f"❌ OPTIMIZED CULLING: No stage available for discovery")
            return
            
        try:
            # Find the tile prim
            tile_prim = self.stage.GetPrimAtPath(tile_path)
            if not tile_prim or not tile_prim.IsValid():
                print(f"❌ OPTIMIZED CULLING: Tile prim not found or invalid: {tile_path}")
                return
                
            print(f"✅ OPTIMIZED CULLING: Found tile prim: {tile_path}")
                
            # Collect all potential objects in the tile
            objects_to_discover = []
            for prim in Usd.PrimRange(tile_prim):
                if self._is_potential_culling_object(prim):
                    objects_to_discover.append(prim)
            
            print(f"🔍 OPTIMIZED CULLING: Found {len(objects_to_discover)} potential culling objects in {tile_path}")
            
            if objects_to_discover:
                self.pending_tile_discovery[tile_path] = objects_to_discover
                self.tile_reload_stats['total_reloads'] += 1
                self.tile_reload_stats['max_objects_discovered'] = max(
                    self.tile_reload_stats['max_objects_discovered'], 
                    len(objects_to_discover)
                )
                print(f"✅ OPTIMIZED CULLING: Scheduled discovery of {len(objects_to_discover)} objects in tile {tile_path}")
                carb.log_info(f"Scheduled discovery of {len(objects_to_discover)} objects in tile {tile_path}")
            else:
                print(f"⚠️  OPTIMIZED CULLING: No culling objects found in tile {tile_path}")
                
        except Exception as e:
            print(f"❌ OPTIMIZED CULLING: Error scheduling tile discovery for {tile_path}: {e}")
            carb.log_error(f"Error scheduling tile discovery for {tile_path}: {e}")
    
    async def process_deferred_discovery(self):
        """Process pending tile discoveries with frame budget limiting"""
        if not self.pending_tile_discovery or self.discovery_in_progress:
            return
            
        self.discovery_in_progress = True
        self.frame_count += 1
        import time
        self.discovery_start_time = time.time()
        
        try:
            # Process one tile per frame to spread the load
            tiles_to_process = list(self.pending_tile_discovery.keys())
            if not tiles_to_process:
                return
                
            tile_path = tiles_to_process[0]
            objects_to_discover = self.pending_tile_discovery[tile_path]
            
            print(f"🔄 OPTIMIZED CULLING: Processing discovery batch for {tile_path} ({len(objects_to_discover)} objects remaining)")
            
            # Adaptive batch sizing - CRITICAL OPTIMIZATION
            self._update_adaptive_batch_size()
            batch_size = min(self.optimal_batch_size, len(objects_to_discover))
            batch = objects_to_discover[:batch_size]
            remaining = objects_to_discover[batch_size:]
            
            print(f"📦 OPTIMIZED CULLING: Processing batch of {len(batch)} objects from {tile_path}")
            
            # Process the batch with frame budget limiting
            registered_count = 0
            for i, prim in enumerate(batch):
                # Check frame budget
                elapsed_time = time.time() - self.discovery_start_time
                if elapsed_time > self.max_discovery_time_per_frame:
                    # Move remaining objects back to pending
                    remaining = objects_to_discover[i:]
                    self.pending_tile_discovery[tile_path] = remaining
                    self.frame_budget_exceeded_count += 1
                    print(f"⏰ OPTIMIZED CULLING: Frame budget exceeded, {len(remaining)} objects deferred")
                    break
                
                try:
                    obj_path = str(prim.GetPath())
                    if obj_path not in self.cullable_objects:
                        self._register_single_object_optimized(prim, obj_path)
                        registered_count += 1
                except Exception as e:
                    print(f"❌ OPTIMIZED CULLING: Error processing object {prim.GetPath()}: {e}")
                    carb.log_warn(f"Error processing object {prim.GetPath()}: {e}")
            
            # Record batch performance for adaptive sizing
            batch_processing_time = time.time() - self.discovery_start_time
            self._record_batch_performance(batch_processing_time)
            
            print(f"✅ OPTIMIZED CULLING: Registered {registered_count} new objects from {tile_path}")
            
            # Update the remaining objects list
            if remaining:
                self.pending_tile_discovery[tile_path] = remaining
                print(f"⏳ OPTIMIZED CULLING: {len(remaining)} objects remaining for {tile_path}")
            else:
                # Tile discovery complete
                del self.pending_tile_discovery[tile_path]
                print(f"🎉 OPTIMIZED CULLING: Completed discovery for tile {tile_path}")
                carb.log_info(f"Completed discovery for tile {tile_path}")
                
        except Exception as e:
            print(f"❌ OPTIMIZED CULLING: Error in deferred discovery: {e}")
            carb.log_error(f"Error in deferred discovery: {e}")
        finally:
            self.discovery_in_progress = False
    
    def clear_pending_discoveries(self):
        """Clear all pending tile discoveries (useful for cleanup)"""
        self.pending_tile_discovery.clear()
        self.discovery_in_progress = False
        carb.log_info("Cleared all pending tile discoveries")
    
    def _update_adaptive_batch_size(self):
        """Update batch size based on performance history - CRITICAL OPTIMIZATION"""
        try:
            # Track performance over last 10 batches
            if len(self.batch_performance_history) >= 10:
                # Calculate average processing time
                avg_time = sum(self.batch_performance_history[-10:]) / 10
                
                # Adjust batch size based on performance
                if avg_time < self.max_discovery_time_per_frame * 0.5:  # Using less than 50% of budget
                    # Can increase batch size
                    self.optimal_batch_size = min(20, self.optimal_batch_size + 2)
                elif avg_time > self.max_discovery_time_per_frame * 0.8:  # Using more than 80% of budget
                    # Should decrease batch size
                    self.optimal_batch_size = max(5, self.optimal_batch_size - 1)
                
                # Clamp to reasonable bounds
                self.optimal_batch_size = max(5, min(25, self.optimal_batch_size))
                
                if self.optimal_batch_size != self.discovery_batch_size:
                    self.discovery_batch_size = self.optimal_batch_size
                    carb.log_info(f"Adaptive batch size updated: {self.optimal_batch_size} (avg_time: {avg_time:.3f}s)")
                    
        except Exception as e:
            carb.log_warn(f"Error updating adaptive batch size: {e}")
    
    def _record_batch_performance(self, processing_time: float):
        """Record batch processing time for adaptive sizing"""
        try:
            self.batch_performance_history.append(processing_time)
            # Keep only last 20 entries
            if len(self.batch_performance_history) > 20:
                self.batch_performance_history.pop(0)
        except Exception as e:
            carb.log_warn(f"Error recording batch performance: {e}")
    
    def enqueue_tile_activation(self, tile_path: str):
        """Enqueue a tile for staggered activation"""
        try:
            # Check if tile is already in activation queue
            for tile in self.tile_activation_queue:
                if tile['tile_path'] == tile_path:
                    return  # Already queued
            
            # Add to activation queue
            self.tile_activation_queue.append({
                'tile_path': tile_path,
                'stage': self.activation_stages['PAYLOAD_LOADING'],
                'frame_count': 0,
                'start_time': 0
            })
            
            carb.log_info(f"Enqueued tile for staggered activation: {tile_path}")
            
        except Exception as e:
            carb.log_error(f"Error enqueuing tile activation for {tile_path}: {e}")
    
    def process_staggered_activation(self):
        """Process staggered tile activation (10Hz, not every frame)"""
        import time
        current_time = time.time()
        
        # Only process at 10Hz rate
        if current_time - self.last_activation_tick < self.activation_tick_rate:
            return
        
        self.last_activation_tick = current_time
        
        try:
            if not self.tile_activation_queue:
                return
            
            # Process up to 2 tiles per tick to avoid overload
            tiles_to_process = min(2, len(self.tile_activation_queue))
            
            for i in range(tiles_to_process):
                if i >= len(self.tile_activation_queue):
                    break
                    
                tile = self.tile_activation_queue[i]
                self._process_tile_activation_stage(tile)
                
        except Exception as e:
            carb.log_error(f"Error in staggered activation processing: {e}")
    
    def _process_tile_activation_stage(self, tile):
        """Process a single tile through its activation stages"""
        try:
            tile_path = tile['tile_path']
            stage = tile['stage']
            frame_count = tile['frame_count']
            
            # Get the tile prim
            tile_prim = self.stage.GetPrimAtPath(tile_path)
            if not tile_prim or not tile_prim.IsValid():
                # Remove invalid tile from queue
                self.tile_activation_queue.remove(tile)
                return
            
            if stage == self.activation_stages['PAYLOAD_LOADING']:
                # Stage 0: Load payload (invisible)
                if tile_prim.HasPayload():
                    tile_prim.Load()
                    carb.log_info(f"Staggered activation: Loaded payload for {tile_path}")
                
                tile['stage'] = self.activation_stages['HYDRA_POPULATION']
                tile['frame_count'] = 0
                
            elif stage == self.activation_stages['HYDRA_POPULATION']:
                # Stage 1: Wait for Hydra to populate (1-2 frames)
                tile['frame_count'] += 1
                if tile['frame_count'] >= 2:  # Wait 2 frames
                    tile['stage'] = self.activation_stages['PROXY_VISIBLE']
                    tile['frame_count'] = 0
                    
            elif stage == self.activation_stages['PROXY_VISIBLE']:
                # Stage 2: Show proxy purpose (light LOD)
                self._set_tile_proxy_visible(tile_prim)
                carb.log_info(f"Staggered activation: Set proxy visible for {tile_path}")
                
                tile['stage'] = self.activation_stages['RENDER_VISIBLE']
                tile['frame_count'] = 0
                
            elif stage == self.activation_stages['RENDER_VISIBLE']:
                # Stage 3: Switch to render purpose (full LOD)
                tile['frame_count'] += 1
                if tile['frame_count'] >= 3:  # Wait 3 frames before full LOD
                    self._set_tile_render_visible(tile_prim)
                    carb.log_info(f"Staggered activation: Set render visible for {tile_path}")
                    
                    tile['stage'] = self.activation_stages['COMPLETE']
                    
            elif stage == self.activation_stages['COMPLETE']:
                # Stage 4: Activation complete - remove from queue
                self.tile_activation_queue.remove(tile)
                carb.log_info(f"Staggered activation: Completed for {tile_path}")
                
        except Exception as e:
            carb.log_error(f"Error processing tile activation stage for {tile['tile_path']}: {e}")
            # Remove failed tile from queue
            if tile in self.tile_activation_queue:
                self.tile_activation_queue.remove(tile)
    
    def _set_tile_proxy_visible(self, tile_prim):
        """Set tile to proxy purpose and make visible (light LOD)"""
        try:
            # Set purpose to proxy for light LOD
            purpose_attr = tile_prim.GetAttribute("purpose")
            if not purpose_attr:
                purpose_attr = tile_prim.CreateAttribute("purpose", Sdf.ValueTypeNames.Token)
            purpose_attr.Set("proxy")
            
            # Make visible
            imageable = UsdGeom.Imageable(tile_prim)
            if imageable:
                imageable.MakeVisible()
                
        except Exception as e:
            carb.log_error(f"Error setting tile proxy visible: {e}")
    
    def _set_tile_render_visible(self, tile_prim):
        """Set tile to render purpose (full LOD)"""
        try:
            # Set purpose to render for full LOD
            purpose_attr = tile_prim.GetAttribute("purpose")
            if not purpose_attr:
                purpose_attr = tile_prim.CreateAttribute("purpose", Sdf.ValueTypeNames.Token)
            purpose_attr.Set("render")
            
            # Ensure visible
            imageable = UsdGeom.Imageable(tile_prim)
            if imageable:
                imageable.MakeVisible()
                
        except Exception as e:
            carb.log_error(f"Error setting tile render visible: {e}")
