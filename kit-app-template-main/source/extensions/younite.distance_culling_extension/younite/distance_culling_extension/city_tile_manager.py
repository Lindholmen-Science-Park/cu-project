"""
City Tile Manager for Large-Scale Scenes
Manages loading/unloading of city tiles based on camera distance
"""

import omni.ext
import omni.usd
import carb
from pxr import Usd, UsdGeom, Gf
import asyncio
from typing import Dict, Optional, Set, Tuple, List
import math

class TileSpatialIndex:
    """Grid-based spatial index for fast tile proximity queries"""
    
    def __init__(self, cell_size: float = 100000.0):  # 1km cells (100,000 USD units)
        self.cell_size = cell_size
        self.grid = {}
        self.tile_count = 0
        
    def add_tile(self, tile_path: str, position: Gf.Vec3d, radius: float = 100000.0):
        """Add tile to spatial grid"""
        grid_x = int(position[0] / self.cell_size)
        grid_z = int(position[2] / self.cell_size)
        
        key = (grid_x, grid_z)
        if key not in self.grid:
            self.grid[key] = []
        
        self.grid[key].append({
            'path': tile_path,
            'position': position,
            'radius': radius
        })
        self.tile_count += 1
        
    def remove_tile(self, tile_path: str):
        """Remove tile from spatial grid"""
        for key, tiles in self.grid.items():
            for i, tile in enumerate(tiles):
                if tile['path'] == tile_path:
                    tiles.pop(i)
                    self.tile_count -= 1
                    if not tiles:  # Remove empty grid cells
                        del self.grid[key]
                    return True
        return False
        
    def query_nearby_tiles(self, position: Gf.Vec3d, radius: float) -> List[Tuple[str, float]]:
        """Get tiles within radius of position"""
        nearby = []
        search_radius_cells = int(radius / self.cell_size) + 1
        
        center_x = int(position[0] / self.cell_size)
        center_z = int(position[2] / self.cell_size)
        
        # Search in a square grid around the position
        for dx in range(-search_radius_cells, search_radius_cells + 1):
            for dz in range(-search_radius_cells, search_radius_cells + 1):
                key = (center_x + dx, center_z + dz)
                if key in self.grid:
                    for tile in self.grid[key]:
                        distance = (position - tile['position']).GetLength()
                        if distance <= radius + tile['radius']:
                            nearby.append((tile['path'], distance))
        
        return nearby
        
    def get_stats(self) -> Dict:
        """Get spatial index statistics"""
        return {
            'total_tiles': self.tile_count,
            'grid_cells': len(self.grid),
            'cell_size': self.cell_size,
            'avg_tiles_per_cell': self.tile_count / max(1, len(self.grid))
        }

class CityTileManager:
    """Manages city tile loading/unloading based on camera distance"""
    
    def __init__(self):
        self.stage = None
        self.tile_size = 200.0  # 200m x 200m tiles
        self.load_distance = 60000.0  # Load tiles within 600m of camera (600m = 60,000 USD units)
        self.unload_distance = 100000.0  # Unload tiles beyond 1km of camera (1000m = 100,000 USD units)
        self.loaded_tiles = {}  # Track loaded tiles: {tile_path: {prim, position, is_loaded}}
        self.tile_positions = {}  # Store tile world positions
        self.update_task = None
        self.is_running = False
        self.update_interval = 2.0  # Check every 2 seconds (less frequent to reduce lag)
        self.tile_loaded_callback = None  # Callback for when tiles are loaded/unloaded
        
        # Cooldown mechanism to prevent rapid loading/unloading
        self.tile_cooldowns = {}  # Track last load/unload time for each tile
        self.cooldown_duration = 5.0  # 5 seconds cooldown between state changes
        
        # Sticky mechanism to prevent recently loaded tiles from being immediately unloaded
        self.tile_load_times = {}  # Track when each tile was loaded
        self.sticky_duration = 10.0  # Keep tiles loaded for at least 10 seconds
        
        # Performance settings
        self.max_loaded_tiles = 16  # Maximum 4x4 grid of loaded tiles (increased from 9)
        self.preload_distance = 4000.0  # Start preloading at this distance (4km)
        
        # Optimized components
        self.spatial_index = TileSpatialIndex(cell_size=200000.0)  # 2km cells
        self.bbox_cache = None  # Will be initialized in initialize()
        self.camera_position = Gf.Vec3d(0, 0, 0)
        self.last_camera_position = Gf.Vec3d(0, 0, 0)
        self.camera_movement_threshold = 500.0  # Only update if camera moved > 500m (1 USD unit = 1cm)
        
    def initialize(self) -> bool:
        """Initialize the city tile manager"""
        try:
            self.stage = omni.usd.get_context().get_stage()
            if not self.stage:
                return False
            
            # Initialize BBoxCache for efficient bounding box calculations
            self.bbox_cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
            carb.log_info("BBoxCache initialized for city tile manager")
            
            # Register city tiles
            self._register_city_tiles()
            
            if not self.loaded_tiles:
                carb.log_warn("No city tiles found for management")
                return False
            
            # City Tile Manager initialized
            return True
            
        except Exception as e:
            carb.log_error(f"Error initializing City Tile Manager: {e}")
            return False
    
    def set_tile_loaded_callback(self, callback):
        """Set callback for when tiles are loaded/unloaded"""
        self.tile_loaded_callback = callback
    
    def _register_city_tiles(self):
        """Register all city tiles in the scene"""
        try:
            # Look for city tile prims (they have "City_tile_" in their name)
            for prim in self.stage.Traverse():
                prim_name = prim.GetName()
                if "City_tile_" in prim_name:
                    self._register_single_tile(prim)
                    
        except Exception as e:
            carb.log_error(f"Error registering city tiles: {e}")
    
    def _register_single_tile(self, prim):
        """Register a single city tile"""
        try:
            tile_path = str(prim.GetPath())
            tile_name = prim.GetName()
            
            # Use world-space bounding box center for accurate distance calculations
            # This ignores pivot transforms and gives us the actual physical center
            position = self._get_tile_world_center(prim)
            if not position:
                carb.log_error(f"Could not get world center for tile {tile_name}")
                return
            
            # Check if tile is already loaded
            is_loaded = prim.IsLoaded() if prim.HasPayload() else True
            
            # Store tile information
            self.loaded_tiles[tile_path] = {
                "prim": prim,
                "position": position,
                "is_loaded": is_loaded,  # Check actual loaded state
                "tile_name": tile_name
            }
            
            # Calculate tile grid position
            grid_x = int(position[0] / self.tile_size)
            grid_z = int(position[2] / self.tile_size)
            self.tile_positions[tile_path] = (grid_x, grid_z)
            
            # Add to spatial index for fast proximity queries
            self.spatial_index.add_tile(tile_path, position, self.tile_size)
            
            print(f"✅ CITY TILE MANAGER: Registered {tile_name} at world center: ({position[0]:.1f}, {position[1]:.1f}, {position[2]:.1f})")
                
        except Exception as e:
            carb.log_error(f"Error registering tile {prim.GetName()}: {e}")
    
    def start_tile_management(self):
        """Start the tile management update loop"""
        if self.is_running:
            return
            
        self.is_running = True
        self.update_task = asyncio.ensure_future(self._update_tile_loading_loop())
        carb.log_info("City Tile Manager started")
    
    def stop_tile_management(self):
        """Stop the tile management update loop"""
        if not self.is_running:
            return
            
        self.is_running = False
        if self.update_task:
            self.update_task.cancel()
        # Clear cooldowns on shutdown
        self.tile_cooldowns.clear()
        carb.log_info("City Tile Manager stopped")
    
    def get_performance_stats(self) -> Dict:
        """Get performance statistics for the optimized tile manager"""
        stats = {
            "total_tiles": len(self.loaded_tiles),
            "loaded_tiles": sum(1 for data in self.loaded_tiles.values() if data["is_loaded"]),
            "unloaded_tiles": sum(1 for data in self.loaded_tiles.values() if not data["is_loaded"]),
            "spatial_index_stats": self.spatial_index.get_stats(),
            "bbox_cache_available": self.bbox_cache is not None,
            "camera_movement_threshold": self.camera_movement_threshold,
            "load_distance": self.load_distance,
            "unload_distance": self.unload_distance
        }
        return stats
    
    async def _update_tile_loading_loop(self):
        """Main tile loading update loop"""
        try:
            while self.is_running:
                await self._update_tile_loading()
                await asyncio.sleep(self.update_interval)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            carb.log_error(f"Error in city tile loading loop: {e}")
    
    async def _update_tile_loading(self):
        """Update tile loading based on camera distance - optimized with spatial indexing"""
        try:
            if not self.loaded_tiles:
                # City Tile Manager: No tiles to update
                return
            
            # Get camera position
            camera_pos = self._get_camera_position()
            if not camera_pos:
                # City Tile Manager: No camera position available
                return
            
            # Check if camera moved significantly (optimization)
            camera_moved = (camera_pos - self.last_camera_position).GetLength() > self.camera_movement_threshold
            if not camera_moved:
                return  # Skip update if camera hasn't moved much
            
            self.last_camera_position = camera_pos
            self.camera_position = camera_pos
            
            # Debug: print camera position occasionally
            if hasattr(self, '_camera_debug_count'):
                self._camera_debug_count += 1
            else:
                self._camera_debug_count = 1
            
            if self._camera_debug_count % 30 == 1:  # Print every 30th update (reduced frequency)
                # City Tile Manager: Camera position
                # Show which tiles are within 1km
                tiles_within_1km = []
                for tile_path, tile_data in self.loaded_tiles.items():
                    # Calculate distance manually
                    dx = camera_pos[0] - tile_data['position'][0]
                    dy = camera_pos[1] - tile_data['position'][1]
                    dz = camera_pos[2] - tile_data['position'][2]
                    distance = (dx*dx + dy*dy + dz*dz)**0.5
                    if distance <= 1000.0:
                        tiles_within_1km.append(f"{tile_data['tile_name']} ({distance:.1f}m)")
                if tiles_within_1km:
                    # Tiles within 1km of camera
                    pass
                else:
                    # No tiles within 1km of camera
                    pass
            
            # Only print camera position occasionally
            if hasattr(self, '_update_count'):
                self._update_count += 1
            else:
                self._update_count = 1
            
            if self._update_count % 30 == 1:  # Print every 30th update (reduced frequency)
                # City Tile Manager: Updating tiles
                pass
            
            # Use spatial index to find nearby tiles (optimization)
            nearby_tiles = self.spatial_index.query_nearby_tiles(camera_pos, self.unload_distance)
            
            # Update loading for nearby tiles only
            for tile_path, distance in nearby_tiles:
                if tile_path in self.loaded_tiles:
                    tile_data = self.loaded_tiles[tile_path]
                    await self._update_single_tile_loading(tile_path, tile_data, camera_pos)
                
        except Exception as e:
            carb.log_error(f"Error updating tile loading: {e}")
    
    def _get_tile_world_center(self, prim) -> Optional[Gf.Vec3d]:
        """Get the world-space center of a tile using bounding box (ignores pivot transforms)"""
        try:
            if not self.bbox_cache:
                # Fallback to world transform if no bbox cache
                xform = UsdGeom.Xformable(prim)
                if xform:
                    world_transform = xform.ComputeLocalToWorldTransform(0)
                    return world_transform.ExtractTranslation()
                return None
            
            # Use BBoxCache to get world-space bounding box
            world_bound = self.bbox_cache.ComputeWorldBound(prim)
            if world_bound:
                # Get aligned bounding box
                aligned_box = world_bound.ComputeAlignedBox()
                if aligned_box:
                    # Calculate center from min and max
                    min_point = aligned_box.GetMin()
                    max_point = aligned_box.GetMax()
                    center = (min_point + max_point) * 0.5
                    print(f"📍 CITY TILE MANAGER: World center for {prim.GetName()}: ({center[0]:.1f}, {center[1]:.1f}, {center[2]:.1f})")
                    return center
            
            # Fallback to world transform
            xform = UsdGeom.Xformable(prim)
            if xform:
                world_transform = xform.ComputeLocalToWorldTransform(0)
                fallback_pos = world_transform.ExtractTranslation()
                print(f"📍 CITY TILE MANAGER: Using fallback world transform for {prim.GetName()}: ({fallback_pos[0]:.1f}, {fallback_pos[1]:.1f}, {fallback_pos[2]:.1f})")
                return fallback_pos
            
            return None
            
        except Exception as e:
            carb.log_error(f"Error getting world center for {prim.GetName()}: {e}")
            return None
    
    def _get_camera_position(self) -> Optional[Gf.Vec3d]:
        """Get the current player/camera position"""
        try:
            # First try to get the Player position (this is what we see in the property panel)
            player_prim = self.stage.GetPrimAtPath("/World/Player")
            if player_prim and player_prim.IsValid():
                xform = UsdGeom.Xformable(player_prim)
                if xform:
                    world_transform = xform.ComputeLocalToWorldTransform(0)
                    player_pos = world_transform.ExtractTranslation()
                    # Using Player position
                    return player_pos
            
            # Fallback: try to get the active camera from the viewport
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
                            # Using Camera position
                            return camera_pos
            
            # Fallback: try common camera paths
            camera_paths = [
                "/World/Player/first_person_camera",
                "/World/Player/bird_eye_camera"
            ]
            
            for path in camera_paths:
                camera_prim = self.stage.GetPrimAtPath(path)
                if camera_prim and camera_prim.IsValid():
                    xform = UsdGeom.Xformable(camera_prim)
                    if xform:
                        world_transform = xform.ComputeLocalToWorldTransform(0)
                        return world_transform.ExtractTranslation()
                        
            return None
            
        except Exception as e:
            carb.log_error(f"Error getting camera position: {e}")
            return None
    
    async def _update_single_tile_loading(self, tile_path: str, tile_data: Dict, camera_pos: Gf.Vec3d):
        """Update loading for a single tile"""
        try:
            tile_position = tile_data["position"]
            prim = tile_data["prim"]
            tile_name = tile_data["tile_name"]
            
            # Calculate distance from camera to tile using world-space bounding box center
            # This gives us the most accurate distance regardless of pivot transforms
            tile_center = self._get_tile_world_center(prim)
            if tile_center:
                distance = (camera_pos - tile_center).GetLength()
            else:
                # Fallback to stored position if world center calculation fails
                distance = (camera_pos - tile_position).GetLength()
                print(f"⚠️  CITY TILE MANAGER: Using fallback position for {tile_name} distance calculation")
            
            # Debug: Show detailed position info for first update only
            if self._camera_debug_count == 1:
                # DEBUG POSITION: Camera and Tile positions
                # DEBUG DISTANCE: Camera to tile distance calculation
                pass
            
            # Determine if tile should be loaded
            should_be_loaded = distance <= self.load_distance
            
            # Force unload if beyond unload distance
            if distance > self.unload_distance:
                should_be_loaded = False
            
            # Sticky mechanism: prevent recently loaded tiles from being unloaded
            if tile_data['is_loaded'] and not should_be_loaded:
                import time
                current_time = time.time()
                load_time = self.tile_load_times.get(tile_path, 0)
                
                # If tile was loaded recently, keep it loaded
                if current_time - load_time < self.sticky_duration:
                    should_be_loaded = True
                    print(f"🔒 CITY TILE MANAGER: {tile_name} sticky protection active (loaded {current_time - load_time:.1f}s ago)")
            
            # Check cooldown to prevent rapid loading/unloading
            import time
            current_time = time.time()
            last_change_time = self.tile_cooldowns.get(tile_path, 0)
            
            # Only allow state change if cooldown has passed AND state actually needs to change
            if should_be_loaded != tile_data['is_loaded']:
                if current_time - last_change_time < self.cooldown_duration:
                    # Keep current state during cooldown
                    should_be_loaded = tile_data['is_loaded']
                    print(f"⏰ CITY TILE MANAGER: {tile_name} cooldown active, keeping current state (loaded={should_be_loaded})")
                else:
                    # Update cooldown timestamp when we actually change state
                    self.tile_cooldowns[tile_path] = current_time
            
            # Debug: print distance info (only when state changes)
            if should_be_loaded != tile_data['is_loaded']:
                status = "LOAD" if should_be_loaded else "UNLOAD"
                print(f"🔄 CITY TILE MANAGER: {tile_name} state change: {status} (distance: {distance:.1f}m, load_dist: {self.load_distance:.1f}m, unload_dist: {self.unload_distance:.1f}m)")
                print(f"📍 CITY TILE MANAGER: Camera: ({camera_pos[0]:.1f}, {camera_pos[1]:.1f}, {camera_pos[2]:.1f})")
                if tile_center:
                    print(f"📍 CITY TILE MANAGER: Tile center: ({tile_center[0]:.1f}, {tile_center[1]:.1f}, {tile_center[2]:.1f})")
                else:
                    print(f"📍 CITY TILE MANAGER: Tile position (fallback): ({tile_position[0]:.1f}, {tile_position[1]:.1f}, {tile_position[2]:.1f})")
            
            # Debug: print distance info for all tiles occasionally (reduced frequency)
            if hasattr(self, '_debug_count'):
                self._debug_count += 1
            else:
                self._debug_count = 1
            
            if self._debug_count % 50 == 1:  # Print every 50th update (reduced from 20)
                # City Tile Manager: Tile distance and load status
                pass
            
            # Always print when should_load changes to True
            if should_be_loaded and not tile_data['is_loaded']:
                # City Tile Manager: SHOULD LOAD tile
                pass
            
            # Update loading state if different
            if should_be_loaded != tile_data["is_loaded"]:
                if should_be_loaded:
                    # City Tile Manager: Loading tile
                    await self._load_tile(tile_path, tile_data)
                    # Record when tile was loaded for sticky mechanism
                    import time
                    self.tile_load_times[tile_path] = time.time()
                else:
                    # City Tile Manager: Unloading tile
                    await self._unload_tile(tile_path, tile_data)
                
                tile_data["is_loaded"] = should_be_loaded
                
                # Notify callback if set
                if self.tile_loaded_callback:
                    print(f"📞 CITY TILE MANAGER: Calling callback for {tile_name}: loaded={should_be_loaded}")
                    self.tile_loaded_callback(tile_path, should_be_loaded)
                
        except Exception as e:
            carb.log_error(f"Error updating tile loading for {tile_path}: {e}")
    
    async def _load_tile(self, tile_path: str, tile_data: Dict):
        """Load a city tile"""
        try:
            prim = tile_data["prim"]
            tile_name = tile_data["tile_name"]
            
            print(f"🔄 CITY TILE MANAGER: Attempting to LOAD tile: {tile_name} at {tile_path}")
            
            # Check if we're at the maximum loaded tiles limit
            loaded_count = sum(1 for data in self.loaded_tiles.values() if data["is_loaded"])
            if loaded_count >= self.max_loaded_tiles:
                print(f"⚠️  CITY TILE MANAGER: At max tiles limit ({self.max_loaded_tiles}), unloading farthest tile first")
                # Unload the farthest tile first
                await self._unload_farthest_tile()
            
            # Load the tile payload
            if prim.HasPayload():
                print(f"📦 CITY TILE MANAGER: Loading payload for {tile_name}")
                prim.Load()
                print(f"✅ CITY TILE MANAGER: Successfully LOADED payload for {tile_name}")
            else:
                print(f"👁️  CITY TILE MANAGER: No payload found for {tile_name}, making visible")
                # If no payload, just make it visible
                visibility_attr = prim.GetAttribute("visibility")
                if visibility_attr:
                    visibility_attr.Set(UsdGeom.Tokens.inherited)
                print(f"✅ CITY TILE MANAGER: Made {tile_name} visible (no payload)")
            
            # Load all building references within this tile
            print(f"🏢 CITY TILE MANAGER: Loading building references for {tile_name}")
            self._load_building_references(prim)
            print(f"✅ CITY TILE MANAGER: Completed loading {tile_name}")
                
        except Exception as e:
            print(f"❌ CITY TILE MANAGER: Error loading tile {tile_path}: {e}")
            carb.log_error(f"Error loading tile {tile_path}: {e}")
    
    async def _unload_tile(self, tile_path: str, tile_data: Dict):
        """Unload a city tile"""
        try:
            prim = tile_data["prim"]
            tile_name = tile_data["tile_name"]
            
            print(f"🔄 CITY TILE MANAGER: Attempting to UNLOAD tile: {tile_name} at {tile_path}")
            
            # Unload all building references within this tile first
            print(f"🏢 CITY TILE MANAGER: Unloading building references for {tile_name}")
            self._unload_building_references(prim)
            
            # Unload the tile payload
            if prim.HasPayload():
                print(f"📦 CITY TILE MANAGER: Unloading payload for {tile_name}")
                prim.Unload()
                print(f"✅ CITY TILE MANAGER: Successfully UNLOADED payload for {tile_name}")
            else:
                print(f"👁️  CITY TILE MANAGER: No payload found for {tile_name}, making invisible")
                # If no payload, just hide it
                visibility_attr = prim.GetAttribute("visibility")
                if visibility_attr:
                    visibility_attr.Set(UsdGeom.Tokens.invisible)
                print(f"✅ CITY TILE MANAGER: Made {tile_name} invisible (no payload)")
            
            print(f"✅ CITY TILE MANAGER: Completed unloading {tile_name}")
                
        except Exception as e:
            print(f"❌ CITY TILE MANAGER: Error unloading tile {tile_path}: {e}")
            carb.log_error(f"Error unloading tile {tile_path}: {e}")
    
    async def _unload_farthest_tile(self):
        """Unload the farthest loaded tile to make room for a new one"""
        try:
            camera_pos = self._get_camera_position()
            if not camera_pos:
                return
            
            farthest_tile = None
            farthest_distance = 0
            
            # Find the farthest loaded tile using world centers
            for tile_path, tile_data in self.loaded_tiles.items():
                if tile_data["is_loaded"]:
                    # Use world center for accurate distance calculation
                    tile_center = self._get_tile_world_center(tile_data["prim"])
                    if tile_center:
                        distance = (camera_pos - tile_center).GetLength()
                    else:
                        # Fallback to stored position
                        distance = (camera_pos - tile_data["position"]).GetLength()
                    
                    if distance > farthest_distance:
                        farthest_distance = distance
                        farthest_tile = tile_path
            
            # Unload the farthest tile
            if farthest_tile:
                await self._unload_tile(farthest_tile, self.loaded_tiles[farthest_tile])
                self.loaded_tiles[farthest_tile]["is_loaded"] = False
                
        except Exception as e:
            carb.log_error(f"Error unloading farthest tile: {e}")
    
    def get_tile_info(self) -> Dict:
        """Get information about current tile loading state"""
        try:
            camera_pos = self._get_camera_position()
            if not camera_pos:
                return {"error": "No camera position available"}
            
            loaded_tiles = []
            unloaded_tiles = []
            
            for tile_path, tile_data in self.loaded_tiles.items():
                distance = (camera_pos - tile_data["position"]).GetLength()
                tile_info = {
                    "name": tile_data["tile_name"],
                    "path": tile_path,
                    "position": tile_data["position"],
                    "distance": distance,
                    "is_loaded": tile_data["is_loaded"]
                }
                
                if tile_data["is_loaded"]:
                    loaded_tiles.append(tile_info)
                else:
                    unloaded_tiles.append(tile_info)
            
            return {
                "camera_position": camera_pos,
                "loaded_tiles": loaded_tiles,
                "unloaded_tiles": unloaded_tiles,
                "total_tiles": len(self.loaded_tiles),
                "loaded_count": len(loaded_tiles),
                "load_distance": self.load_distance,
                "unload_distance": self.unload_distance
            }
            
        except Exception as e:
            return {"error": f"Error getting tile info: {e}"}
    
    def set_load_distance(self, distance: float):
        """Set the distance at which tiles are loaded"""
        self.load_distance = distance
        carb.log_info(f"City tile load distance set to {distance}m")
    
    def set_unload_distance(self, distance: float):
        """Set the distance at which tiles are unloaded"""
        self.unload_distance = distance
        carb.log_info(f"City tile unload distance set to {distance}m")
    
    def set_max_loaded_tiles(self, max_tiles: int):
        """Set the maximum number of tiles that can be loaded simultaneously"""
        self.max_loaded_tiles = max_tiles
        carb.log_info(f"Maximum loaded tiles set to {max_tiles}")
    
    def _load_building_references(self, tile_prim):
        """Load all building references within a city tile using dynamic detection"""
        try:
            # Traverse all children of the tile
            for child_prim in tile_prim.GetChildren():
                child_name = child_prim.GetName()
                
                # Check if this is a building by looking for references
                # For USD 5.0.7, use a simplified approach
                references = child_prim.GetReferences()
                if references:
                    # Skip terrain objects
                    if 'terrain' not in child_name.lower():
                        # This is a building - load it
                        child_prim.Load()
                        # LOADED building reference
                    else:
                        # Skipping terrain object
                        pass
                else:
                    # Object has no references
                    pass
                        
        except Exception as e:
            # Error loading building references
            pass
    
    def _unload_building_references(self, tile_prim):
        """Unload all building references within a city tile using dynamic detection"""
        try:
            # Traverse all children of the tile
            for child_prim in tile_prim.GetChildren():
                child_name = child_prim.GetName()
                
                # Check if this is a building by looking for references
                # For USD 5.0.7, use a simplified approach
                references = child_prim.GetReferences()
                if references:
                    # Skip terrain objects
                    if 'terrain' not in child_name.lower():
                        # This is a building - unload it
                        child_prim.Unload()
                        # UNLOADED building reference
                    else:
                        # Skipping terrain object
                        pass
                        
        except Exception as e:
            # Error unloading building references
            pass
