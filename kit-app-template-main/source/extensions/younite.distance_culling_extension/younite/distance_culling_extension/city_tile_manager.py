"""
City Tile Manager for Large-Scale Scenes
Manages loading/unloading of city tiles based on camera distance
"""

import omni.ext
import omni.usd
import carb
from pxr import Usd, UsdGeom, Gf
import asyncio
from typing import Dict, Optional, Set, Tuple
import math

class CityTileManager:
    """Manages city tile loading/unloading based on camera distance"""
    
    def __init__(self):
        self.stage = None
        self.tile_size = 200.0  # 200m x 200m tiles
        self.load_distance = 100000.0  # Load tiles within 1km of camera (1000m = 100,000 USD units)
        self.unload_distance = 150000.0  # Unload tiles beyond 1.5km of camera (1500m = 150,000 USD units)
        self.loaded_tiles = {}  # Track loaded tiles: {tile_path: {prim, position, is_loaded}}
        self.tile_positions = {}  # Store tile world positions
        self.update_task = None
        self.is_running = False
        self.update_interval = 1.0  # Check every second (less frequent than object culling)
        self.tile_loaded_callback = None  # Callback for when tiles are loaded/unloaded
        
        # Performance settings
        self.max_loaded_tiles = 9  # Maximum 3x3 grid of loaded tiles
        self.preload_distance = 300.0  # Start preloading at this distance
        
    def initialize(self) -> bool:
        """Initialize the city tile manager"""
        try:
            self.stage = omni.usd.get_context().get_stage()
            if not self.stage:
                return False
            
            # Register city tiles
            self._register_city_tiles()
            
            if not self.loaded_tiles:
                carb.log_warn("No city tiles found for management")
                return False
            
            print(f"City Tile Manager initialized with {len(self.loaded_tiles)} tiles")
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
            
            # Extract tile position from transform - use pivot position which is the real world position
            xform = UsdGeom.Xformable(prim)
            if xform:
                # Get the pivot position which is the actual world position for these tiles
                try:
                    # Check if there's a pivot translate operation
                    pivot_attr = prim.GetAttribute("xformOp:translate:pivot")
                    if pivot_attr and pivot_attr.IsValid():
                        pivot_value = pivot_attr.Get()
                        if pivot_value:
                            position = Gf.Vec3d(pivot_value)
                            print(f"Using pivot translate for {tile_name}: {position}")
                        else:
                            # Fallback to world transform
                            world_transform = xform.ComputeLocalToWorldTransform(0)
                            position = world_transform.ExtractTranslation()
                            print(f"Using world transform fallback for {tile_name}: {position}")
                    else:
                        # Fallback to world transform
                        world_transform = xform.ComputeLocalToWorldTransform(0)
                        position = world_transform.ExtractTranslation()
                        print(f"Using world transform fallback for {tile_name}: {position}")
                except Exception as e:
                    # Fallback to world transform
                    world_transform = xform.ComputeLocalToWorldTransform(0)
                    position = world_transform.ExtractTranslation()
                    print(f"Using world transform fallback for {tile_name}: {position} (error: {e})")
                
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
                
                print(f"Registered city tile: {tile_name} at position {position}, initially loaded: {is_loaded}")
                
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
        carb.log_info("City Tile Manager stopped")
    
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
        """Update tile loading based on camera distance"""
        try:
            if not self.loaded_tiles:
                print("City Tile Manager: No tiles to update")
                return
            
            # Get camera position
            camera_pos = self._get_camera_position()
            if not camera_pos:
                print("City Tile Manager: No camera position available")
                return
            
            # Debug: print camera position occasionally
            if hasattr(self, '_camera_debug_count'):
                self._camera_debug_count += 1
            else:
                self._camera_debug_count = 1
            
            if self._camera_debug_count % 30 == 1:  # Print every 30th update (reduced frequency)
                print(f"City Tile Manager: Camera position: {camera_pos}")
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
                    print(f"Tiles within 1km: {', '.join(tiles_within_1km)}")
                else:
                    print("No tiles within 1km of camera")
            
            # Only print camera position occasionally
            if hasattr(self, '_update_count'):
                self._update_count += 1
            else:
                self._update_count = 1
            
            if self._update_count % 30 == 1:  # Print every 30th update (reduced frequency)
                print(f"City Tile Manager: Updating {len(self.loaded_tiles)} tiles, camera at {camera_pos}")
            
            # Update loading for each tile
            for tile_path, tile_data in self.loaded_tiles.items():
                await self._update_single_tile_loading(tile_path, tile_data, camera_pos)
                
        except Exception as e:
            carb.log_error(f"Error updating tile loading: {e}")
    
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
                    print(f"Using Player position: {player_pos}")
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
                            print(f"Using Camera position: {camera_pos}")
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
            
            # Calculate distance from camera to tile center
            distance = (camera_pos - tile_position).GetLength()
            
            # Debug: Show detailed position info for first update only
            if self._camera_debug_count == 1:
                print(f"DEBUG POSITION: Camera: {camera_pos}, Tile: {tile_position}")
                print(f"DEBUG DISTANCE: dx={camera_pos[0] - tile_position[0]:.1f}, dy={camera_pos[1] - tile_position[1]:.1f}, dz={camera_pos[2] - tile_position[2]:.1f}, total={distance:.1f}m")
            
            # Determine if tile should be loaded
            should_be_loaded = distance <= self.load_distance
            
            # Force unload if beyond unload distance (regardless of current state)
            if distance > self.unload_distance:
                should_be_loaded = False
            
            # Debug: print distance info (only when state changes)
            if should_be_loaded != tile_data['is_loaded']:
                print(f"City Tile Manager: {tile_name} distance: {distance:.1f}m, load_distance: {self.load_distance}m, should_load: {should_be_loaded}, currently_loaded: {tile_data['is_loaded']}")
            
            # Debug: print distance info for all tiles occasionally (reduced frequency)
            if hasattr(self, '_debug_count'):
                self._debug_count += 1
            else:
                self._debug_count = 1
            
            if self._debug_count % 50 == 1:  # Print every 50th update (reduced from 20)
                print(f"City Tile Manager: {tile_name} distance: {distance:.1f}m, load_distance: {self.load_distance}m, should_load: {should_be_loaded}, currently_loaded: {tile_data['is_loaded']}")
            
            # Always print when should_load changes to True
            if should_be_loaded and not tile_data['is_loaded']:
                print(f"City Tile Manager: SHOULD LOAD {tile_name} - distance: {distance:.1f}m <= load_distance: {self.load_distance}m")
            
            # Update loading state if different
            if should_be_loaded != tile_data["is_loaded"]:
                if should_be_loaded:
                    print(f"City Tile Manager: Loading {tile_name} (distance: {distance:.1f}m)")
                    await self._load_tile(tile_path, tile_data)
                else:
                    print(f"City Tile Manager: Unloading {tile_name} (distance: {distance:.1f}m)")
                    await self._unload_tile(tile_path, tile_data)
                
                tile_data["is_loaded"] = should_be_loaded
                
                # Notify callback if set
                if self.tile_loaded_callback:
                    self.tile_loaded_callback(tile_path, should_be_loaded)
                
        except Exception as e:
            carb.log_error(f"Error updating tile loading for {tile_path}: {e}")
    
    async def _load_tile(self, tile_path: str, tile_data: Dict):
        """Load a city tile"""
        try:
            prim = tile_data["prim"]
            tile_name = tile_data["tile_name"]
            
            # Check if we're at the maximum loaded tiles limit
            loaded_count = sum(1 for data in self.loaded_tiles.values() if data["is_loaded"])
            if loaded_count >= self.max_loaded_tiles:
                # Unload the farthest tile first
                await self._unload_farthest_tile()
            
            # Load the tile payload
            if prim.HasPayload():
                prim.Load()
                print(f"LOADED city tile payload: {tile_name}")
            else:
                # If no payload, just make it visible
                visibility_attr = prim.GetAttribute("visibility")
                if visibility_attr:
                    visibility_attr.Set(UsdGeom.Tokens.inherited)
                print(f"Made city tile visible (no payload): {tile_name}")
            
            # Load all building references within this tile
            self._load_building_references(prim)
                
        except Exception as e:
            carb.log_error(f"Error loading tile {tile_path}: {e}")
    
    async def _unload_tile(self, tile_path: str, tile_data: Dict):
        """Unload a city tile"""
        try:
            prim = tile_data["prim"]
            tile_name = tile_data["tile_name"]
            
            # Unload all building references within this tile first
            self._unload_building_references(prim)
            
            # Unload the tile payload
            if prim.HasPayload():
                prim.Unload()
                print(f"UNLOADED city tile payload: {tile_name}")
            else:
                # If no payload, just hide it
                visibility_attr = prim.GetAttribute("visibility")
                if visibility_attr:
                    visibility_attr.Set(UsdGeom.Tokens.invisible)
                print(f"Made city tile invisible (no payload): {tile_name}")
                
        except Exception as e:
            carb.log_error(f"Error unloading tile {tile_path}: {e}")
    
    async def _unload_farthest_tile(self):
        """Unload the farthest loaded tile to make room for a new one"""
        try:
            camera_pos = self._get_camera_position()
            if not camera_pos:
                return
            
            farthest_tile = None
            farthest_distance = 0
            
            # Find the farthest loaded tile
            for tile_path, tile_data in self.loaded_tiles.items():
                if tile_data["is_loaded"]:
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
        """Load all building references within a city tile"""
        try:
            # Traverse all children of the tile
            for child_prim in tile_prim.GetChildren():
                child_name = child_prim.GetName()
                
                # Check if this is a building reference
                if ("CU_DT_8km2_modules_buildings" in child_name or 
                    "modules_buildings" in child_name):
                    
                    # Load the reference if it has one
                    references = child_prim.GetReferences()
                    if references:
                        # Check if references exist using a different method
                        ref_items = []
                        for ref in references.GetAddedOrExplicitItems():
                            ref_items.append(ref)
                        if ref_items:
                            child_prim.Load()
                            print(f"LOADED building reference: {child_name}")
                        else:
                            print(f"Building {child_name} has no references to load")
                    else:
                        print(f"Building {child_name} has no references to load")
                        
        except Exception as e:
            print(f"Error loading building references: {e}")
    
    def _unload_building_references(self, tile_prim):
        """Unload all building references within a city tile"""
        try:
            # Traverse all children of the tile
            for child_prim in tile_prim.GetChildren():
                child_name = child_prim.GetName()
                
                # Check if this is a building reference
                if ("CU_DT_8km2_modules_buildings" in child_name or 
                    "modules_buildings" in child_name):
                    
                    # Unload the reference if it has one
                    references = child_prim.GetReferences()
                    if references:
                        # Check if references exist using a different method
                        ref_items = []
                        for ref in references.GetAddedOrExplicitItems():
                            ref_items.append(ref)
                        if ref_items:
                            child_prim.Unload()
                            print(f"UNLOADED building reference: {child_name}")
                        
        except Exception as e:
            print(f"Error unloading building references: {e}")
