"""
Optimized City Tile Manager
Advanced tile loading/unloading with predictive loading, priority systems, and memory management
"""

import omni.ext
import omni.usd
import carb
from pxr import Usd, UsdGeom, Gf
import asyncio
import math
import time
from typing import Dict, Optional, Set, Tuple, List, NamedTuple
from enum import Enum
import heapq

class TilePriority(Enum):
    """Tile loading priority levels"""
    CRITICAL = 1    # Player is inside or very close
    HIGH = 2        # Within immediate loading distance
    MEDIUM = 3      # Within preload distance
    LOW = 4         # Background loading
    UNLOAD = 5      # Should be unloaded

class TileState(Enum):
    """Tile loading states"""
    UNLOADED = "unloaded"
    LOADING = "loading"
    LOADED = "loaded"
    UNLOADING = "unloading"
    ERROR = "error"

class CameraMovement:
    """Track camera movement patterns for predictive loading"""
    def __init__(self):
        self.positions = []  # Recent camera positions
        self.velocities = []  # Recent velocities
        self.max_history = 10
        self.prediction_distance = 200000.0  # 2km prediction
        
    def add_position(self, position: Gf.Vec3d, timestamp: float):
        """Add new camera position and calculate velocity"""
        self.positions.append((position, timestamp))
        if len(self.positions) > self.max_history:
            self.positions.pop(0)
            
        # Calculate velocity if we have at least 2 positions
        if len(self.positions) >= 2:
            prev_pos, prev_time = self.positions[-2]
            curr_pos, curr_time = self.positions[-1]
            
            if curr_time > prev_time:
                velocity = (curr_pos - prev_pos) / (curr_time - prev_time)
                self.velocities.append(velocity)
                if len(self.velocities) > self.max_history:
                    self.velocities.pop(0)
    
    def predict_future_position(self, time_ahead: float = 5.0) -> Optional[Gf.Vec3d]:
        """Predict camera position in the future"""
        if not self.positions or not self.velocities:
            return None
            
        current_pos, current_time = self.positions[-1]
        
        # Use average velocity for prediction
        if self.velocities:
            avg_velocity = sum(self.velocities, Gf.Vec3d(0, 0, 0)) / len(self.velocities)
            predicted_pos = current_pos + avg_velocity * time_ahead
            return predicted_pos
            
        return current_pos

class MemoryManager:
    """Intelligent memory management for tile loading"""
    def __init__(self):
        self.memory_pressure_threshold = 0.8  # 80% memory usage
        self.aggressive_unload_threshold = 0.9  # 90% memory usage
        self.memory_check_interval = 10.0  # Check every 10 seconds
        self.last_memory_check = 0
        
    def get_memory_usage(self) -> float:
        """Get current memory usage (0.0 to 1.0)"""
        try:
            import psutil
            return psutil.virtual_memory().percent / 100.0
        except ImportError:
            # Fallback: estimate based on loaded tiles
            return 0.5  # Assume moderate usage
    
    def should_aggressive_unload(self) -> bool:
        """Check if we should aggressively unload tiles"""
        current_time = time.time()
        if current_time - self.last_memory_check < self.memory_check_interval:
            return False
            
        self.last_memory_check = current_time
        memory_usage = self.get_memory_usage()
        
        if memory_usage > self.aggressive_unload_threshold:
            carb.log_warn(f"High memory usage: {memory_usage:.1%}, enabling aggressive unloading")
            return True
        return False

class TileInfo(NamedTuple):
    """Information about a tile for priority queue"""
    priority: int
    distance: float
    tile_path: str
    timestamp: float

class OptimizedTileManager:
    """Advanced city tile manager with predictive loading and intelligent memory management"""
    
    def __init__(self):
        self.stage = None
        self.tiles = {}  # tile_path -> tile_data
        self.update_task = None
        self.is_running = False
        
        # Advanced configuration
        self.tile_size = 200.0  # 200m x 200m tiles
        self.critical_distance = 30000.0    # 300m - critical loading
        self.high_priority_distance = 60000.0  # 600m - high priority
        self.medium_priority_distance = 100000.0  # 1km - medium priority
        self.low_priority_distance = 150000.0   # 1.5km - low priority
        self.unload_distance = 100000.0     # 1km - unload (tighter to match previous behavior)
        
        # Performance settings
        self.max_loaded_tiles = 16
        self.preload_distance = 120000.0  # 1.2km preload
        self.update_interval = 1.0  # Base update interval
        self.adaptive_update = True  # Enable adaptive update rates
        
        # Advanced systems
        self.camera_movement = CameraMovement()
        self.memory_manager = MemoryManager()
        self.priority_queue = []  # Heap for priority-based loading
        self.loading_queue = []   # Queue for tiles currently loading
        self.unloading_queue = [] # Queue for tiles currently unloading
        
        # Unload stability controls
        self.tile_cooldowns = {}  # tile_path -> last state change time
        self.cooldown_duration = 5.0  # seconds between load/unload for a tile
        self.tile_load_times = {}  # tile_path -> time loaded
        self.sticky_duration = 10.0  # keep tiles loaded for at least this long
        
        # Performance tracking
        self.performance_stats = {
            'total_updates': 0,
            'predictive_loads': 0,
            'memory_pressure_unloads': 0,
            'priority_loads': 0,
            'avg_load_time': 0.0,
            'cache_hits': 0,
            'cache_misses': 0
        }
        
        # Spatial optimization
        self.spatial_cache = {}  # Cache for distance calculations
        self.cache_valid_time = 2.0  # Cache valid for 2 seconds
        self.last_cache_update = 0
        
        # Callback system
        self.tile_loaded_callback = None
        
    def initialize(self) -> bool:
        """Initialize the optimized tile manager"""
        try:
            self.stage = omni.usd.get_context().get_stage()
            if not self.stage:
                return False
            
            # Initialize BBoxCache
            self.bbox_cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
            
            # Register tiles
            self._register_all_tiles()
            
            if not self.tiles:
                carb.log_warn("No city tiles found for management")
                return False
            
            carb.log_info(f"Optimized Tile Manager initialized with {len(self.tiles)} tiles")
            return True
            
        except Exception as e:
            carb.log_error(f"Error initializing Optimized Tile Manager: {e}")
            return False
    
    def _register_all_tiles(self):
        """Register all city tiles with advanced metadata"""
        try:
            for prim in self.stage.Traverse():
                prim_name = prim.GetName()
                if "City_tile_" in prim_name:
                    self._register_single_tile_optimized(prim)
        except Exception as e:
            carb.log_error(f"Error registering tiles: {e}")
    
    def _register_single_tile_optimized(self, prim):
        """Register a single tile with advanced metadata"""
        try:
            tile_path = str(prim.GetPath())
            tile_name = prim.GetName()
            
            # Get world position using BBoxCache
            position = self._get_tile_world_center(prim)
            if not position:
                carb.log_error(f"Could not get world center for tile {tile_name}")
                return
            
            # Check if tile is already loaded
            is_loaded = prim.IsLoaded() if prim.HasPayload() else True
            
            # Calculate tile importance based on content
            importance = self._calculate_tile_importance(prim)
            
            # Store comprehensive tile data
            self.tiles[tile_path] = {
                "prim": prim,
                "position": position,
                "is_loaded": is_loaded,
                "tile_name": tile_name,
                "importance": importance,
                "last_accessed": time.time(),
                "load_count": 0,
                "state": TileState.LOADED if is_loaded else TileState.UNLOADED,
                "priority": TilePriority.LOW,
                "load_time": 0.0,
                "memory_usage": self._estimate_tile_memory_usage(prim)
            }
            
            carb.log_info(f"Registered tile {tile_name} with importance {importance}")
            
        except Exception as e:
            carb.log_error(f"Error registering tile {prim.GetName()}: {e}")
    
    def _calculate_tile_importance(self, prim) -> float:
        """Calculate tile importance based on content and metadata"""
        try:
            importance = 1.0  # Base importance
            
            # Check for custom importance attribute
            importance_attr = prim.GetAttribute("app:tile:importance")
            if importance_attr and importance_attr.HasValue():
                return float(importance_attr.Get())
            
            # Count child objects to estimate complexity
            child_count = len(list(prim.GetChildren()))
            importance += min(child_count * 0.1, 2.0)  # Cap at 2.0 bonus
            
            # Check for special tile types
            tile_name = prim.GetName().lower()
            if "downtown" in tile_name or "center" in tile_name:
                importance += 1.0
            elif "residential" in tile_name:
                importance += 0.5
            
            return importance
            
        except Exception as e:
            carb.log_error(f"Error calculating tile importance: {e}")
            return 1.0
    
    def _estimate_tile_memory_usage(self, prim) -> float:
        """Estimate memory usage for a tile (in MB)"""
        try:
            # Rough estimation based on child count and complexity
            child_count = len(list(prim.GetChildren()))
            base_memory = 50.0  # 50MB base
            memory_per_child = 5.0  # 5MB per child object
            
            return base_memory + (child_count * memory_per_child)
        except:
            return 100.0  # Default estimate
    
    def start_tile_management(self):
        """Start the optimized tile management system"""
        if self.is_running:
            return
        
        self.is_running = True
        self.update_task = asyncio.ensure_future(self._optimized_update_loop())
        carb.log_info("Optimized Tile Manager started")
    
    def stop_tile_management(self):
        """Stop the tile management system"""
        if not self.is_running:
            return
        
        self.is_running = False
        if self.update_task:
            self.update_task.cancel()
        carb.log_info("Optimized Tile Manager stopped")
    
    async def _optimized_update_loop(self):
        """Main optimized update loop with adaptive timing"""
        try:
            while self.is_running:
                start_time = time.time()
                
                # Perform optimized update
                await self._optimized_tile_update()
                
                # Calculate adaptive update interval
                update_duration = time.time() - start_time
                adaptive_interval = self._calculate_adaptive_interval(update_duration)
                
                self.performance_stats['total_updates'] += 1
                await asyncio.sleep(adaptive_interval)
                
        except asyncio.CancelledError:
            pass
        except Exception as e:
            carb.log_error(f"Error in optimized update loop: {e}")
    
    def _calculate_adaptive_interval(self, update_duration: float) -> float:
        """Calculate adaptive update interval based on system load"""
        if not self.adaptive_update:
            return self.update_interval
        
        # Base interval
        base_interval = self.update_interval
        
        # Adjust based on update duration (longer updates = longer intervals)
        if update_duration > 0.1:  # If update took more than 100ms
            base_interval *= 1.5
        
        # Adjust based on memory pressure
        if self.memory_manager.should_aggressive_unload():
            base_interval *= 0.5  # Update more frequently under memory pressure
        
        # Adjust based on camera movement
        if len(self.camera_movement.velocities) > 0:
            avg_speed = sum(v.GetLength() for v in self.camera_movement.velocities) / len(self.camera_movement.velocities)
            if avg_speed > 1000.0:  # Fast movement
                base_interval *= 0.7  # Update more frequently
        
        return max(0.1, min(5.0, base_interval))  # Clamp between 0.1s and 5s
    
    async def _optimized_tile_update(self):
        """Optimized tile update with predictive loading and priority management"""
        try:
            # Get camera position
            camera_pos = self._get_camera_position()
            if not camera_pos:
                return
            
            current_time = time.time()
            
            # Update camera movement tracking
            self.camera_movement.add_position(camera_pos, current_time)
            
            # Check memory pressure
            if self.memory_manager.should_aggressive_unload():
                await self._handle_memory_pressure()
            
            # Update spatial cache if needed
            if current_time - self.last_cache_update > self.cache_valid_time:
                self._update_spatial_cache(camera_pos)
                self.last_cache_update = current_time
            
            # Process priority queue
            await self._process_priority_queue(camera_pos)
            
            # Process loading/unloading queues
            await self._process_loading_queues()
            
            # Update tile priorities based on distance and importance
            self._update_tile_priorities(camera_pos)
            
            # Update tile visibility based on distance
            self._update_tile_visibility(camera_pos)
            
            # Enforce explicit unloads for tiles beyond unload distance with grace period
            await self._enforce_unload_policy(camera_pos)
            
        except Exception as e:
            carb.log_error(f"Error in optimized tile update: {e}")
    
    async def _enforce_unload_policy(self, camera_pos: Gf.Vec3d):
        """Explicitly unload tiles beyond unload_distance with sticky and cooldown protection"""
        try:
            current_time = time.time()
            for tile_path, tile_data in self.tiles.items():
                if tile_data["state"] != TileState.LOADED:
                    continue
                distance = (camera_pos - tile_data["position"]).GetLength()
                if distance <= self.unload_distance:
                    continue
                # Sticky protection
                load_time = self.tile_load_times.get(tile_path, 0)
                if load_time and (current_time - load_time) < self.sticky_duration:
                    continue
                # Cooldown protection
                last_change = self.tile_cooldowns.get(tile_path, 0)
                if (current_time - last_change) < self.cooldown_duration:
                    continue
                # Proceed to unload
                self.tile_cooldowns[tile_path] = current_time
                await self._unload_tile_optimized(tile_path, tile_data)
        except Exception as e:
            carb.log_error(f"Error enforcing unload policy: {e}")
    
    def _update_spatial_cache(self, camera_pos: Gf.Vec3d):
        """Update spatial cache for fast distance queries"""
        try:
            self.spatial_cache.clear()
            
            for tile_path, tile_data in self.tiles.items():
                distance = (camera_pos - tile_data["position"]).GetLength()
                self.spatial_cache[tile_path] = {
                    "distance": distance,
                    "timestamp": time.time()
                }
            
            self.performance_stats['cache_misses'] += 1
            
        except Exception as e:
            carb.log_error(f"Error updating spatial cache: {e}")
    
    def _update_tile_priorities(self, camera_pos: Gf.Vec3d):
        """Update tile priorities based on distance, importance, and predictive loading"""
        try:
            # Get predicted camera position
            predicted_pos = self.camera_movement.predict_future_position(5.0)
            
            for tile_path, tile_data in self.tiles.items():
                # Get cached distance or calculate
                if tile_path in self.spatial_cache:
                    distance = self.spatial_cache[tile_path]["distance"]
                    self.performance_stats['cache_hits'] += 1
                else:
                    distance = (camera_pos - tile_data["position"]).GetLength()
                
                # Calculate priority based on distance and importance
                priority = self._calculate_tile_priority(distance, tile_data["importance"])
                
                # Apply predictive loading bonus
                if predicted_pos:
                    predicted_distance = (predicted_pos - tile_data["position"]).GetLength()
                    if predicted_distance < distance:  # Camera moving toward tile
                        priority = max(1, priority - 1)  # Boost priority (lower number = higher priority)
                        self.performance_stats['predictive_loads'] += 1
                
                # Update tile data
                # Convert integer priority to TilePriority enum
                if priority == 1:
                    tile_data["priority"] = TilePriority.CRITICAL
                elif priority == 2:
                    tile_data["priority"] = TilePriority.HIGH
                elif priority == 3:
                    tile_data["priority"] = TilePriority.MEDIUM
                elif priority == 4:
                    tile_data["priority"] = TilePriority.LOW
                else:
                    tile_data["priority"] = TilePriority.UNLOAD
                tile_data["last_accessed"] = time.time()
                
                # Add to priority queue if needed
                if tile_data["state"] == TileState.UNLOADED and priority <= 3:
                    heapq.heappush(self.priority_queue, TileInfo(
                        priority=priority,
                        distance=distance,
                        tile_path=tile_path,
                        timestamp=time.time()
                    ))
                
        except Exception as e:
            carb.log_error(f"Error updating tile priorities: {e}")
    
    def _update_tile_visibility(self, camera_pos: Gf.Vec3d):
        """Update tile visibility based on camera distance for optimal performance"""
        try:
            # Define visibility distances
            visible_distance = 80000.0  # 800m - tiles become visible
            invisible_distance = 100000.0  # 1km - tiles become invisible
            
            for tile_path, tile_data in self.tiles.items():
                if tile_data["state"] != TileState.LOADED:
                    continue
                
                # Get cached distance or calculate
                if tile_path in self.spatial_cache:
                    distance = self.spatial_cache[tile_path]["distance"]
                else:
                    distance = (camera_pos - tile_data["position"]).GetLength()
                
                # Check current visibility state
                prim = tile_data["prim"]
                imageable = UsdGeom.Imageable(prim)
                if not imageable:
                    continue
                
                is_visible = imageable.GetVisibilityAttr().Get() != UsdGeom.Tokens.invisible
                
                # Make visible if close enough
                if distance <= visible_distance and not is_visible:
                    imageable.MakeVisible()
                    carb.log_info(f"Tile became visible: {tile_data['tile_name']} (distance: {distance:.0f}m)")
                
                # Make invisible if too far
                elif distance > invisible_distance and is_visible:
                    imageable.MakeInvisible()
                    carb.log_info(f"Tile became invisible: {tile_data['tile_name']} (distance: {distance:.0f}m)")
                
        except Exception as e:
            carb.log_error(f"Error updating tile visibility: {e}")
    
    def _calculate_tile_priority(self, distance: float, importance: float) -> int:
        """Calculate tile priority based on distance and importance"""
        # Base priority from distance
        if distance <= self.critical_distance:
            base_priority = 1  # CRITICAL
        elif distance <= self.high_priority_distance:
            base_priority = 2  # HIGH
        elif distance <= self.medium_priority_distance:
            base_priority = 3  # MEDIUM
        elif distance <= self.low_priority_distance:
            base_priority = 4  # LOW
        else:
            base_priority = 5  # UNLOAD
        
        # Adjust based on importance
        if importance > 2.0:  # High importance tile
            base_priority = max(1, base_priority - 1)
        elif importance < 0.5:  # Low importance tile
            base_priority = min(5, base_priority + 1)
        
        return base_priority
    
    async def _process_priority_queue(self, camera_pos: Gf.Vec3d):
        """Process priority queue for tile loading"""
        try:
            loaded_count = sum(1 for tile in self.tiles.values() if tile["state"] == TileState.LOADED)
            
            while self.priority_queue and loaded_count < self.max_loaded_tiles:
                tile_info = heapq.heappop(self.priority_queue)
                tile_path = tile_info.tile_path
                
                if tile_path in self.tiles:
                    tile_data = self.tiles[tile_path]
                    
                    # Check if tile should still be loaded
                    current_distance = (camera_pos - tile_data["position"]).GetLength()
                    if current_distance <= self.unload_distance:
                        await self._load_tile_optimized(tile_path, tile_data)
                        loaded_count += 1
                        self.performance_stats['priority_loads'] += 1
                
        except Exception as e:
            carb.log_error(f"Error processing priority queue: {e}")
    
    async def _process_loading_queues(self):
        """Process tiles currently loading/unloading"""
        try:
            # Process loading queue
            for tile_path in self.loading_queue[:]:
                if tile_path in self.tiles:
                    tile_data = self.tiles[tile_path]
                    if tile_data["state"] == TileState.LOADED:
                        self.loading_queue.remove(tile_path)
            
            # Process unloading queue
            for tile_path in self.unloading_queue[:]:
                if tile_path in self.tiles:
                    tile_data = self.tiles[tile_path]
                    if tile_data["state"] == TileState.UNLOADED:
                        self.unloading_queue.remove(tile_path)
                
        except Exception as e:
            carb.log_error(f"Error processing loading queues: {e}")
    
    async def _load_tile_optimized(self, tile_path: str, tile_data: Dict):
        """Optimized tile loading with invisible loading for better performance"""
        try:
            start_time = time.time()
            prim = tile_data["prim"]
            tile_name = tile_data["tile_name"]
            
            # Update state
            tile_data["state"] = TileState.LOADING
            self.loading_queue.append(tile_path)
            
            # Make tile invisible BEFORE loading for better performance
            # This prevents rendering overhead during loading
            imageable = UsdGeom.Imageable(prim)
            if imageable:
                imageable.MakeInvisible()
            
            # Load tile payload while invisible
            if prim.HasPayload():
                prim.Load()
            
            # Load building references (also invisible)
            self._load_building_references_optimized(prim)
            
            # Update state and stats
            tile_data["state"] = TileState.LOADED
            tile_data["is_loaded"] = True
            tile_data["load_count"] += 1
            tile_data["load_time"] = time.time() - start_time
            
            # Update performance stats
            self.performance_stats['avg_load_time'] = (
                (self.performance_stats['avg_load_time'] * (tile_data["load_count"] - 1) + tile_data["load_time"]) 
                / tile_data["load_count"]
            )
            
            # Notify callback
            if self.tile_loaded_callback:
                self.tile_loaded_callback(tile_path, True)
            
            carb.log_info(f"Optimized loading completed for {tile_name} in {tile_data['load_time']:.2f}s (loaded invisible)")
            
        except Exception as e:
            tile_data["state"] = TileState.ERROR
            carb.log_error(f"Error loading tile {tile_path}: {e}")
    
    def make_tile_visible(self, tile_path: str):
        """Make a loaded tile visible when camera is close enough"""
        try:
            if tile_path not in self.tiles:
                return False
                
            tile_data = self.tiles[tile_path]
            if tile_data["state"] != TileState.LOADED:
                return False
            
            prim = tile_data["prim"]
            imageable = UsdGeom.Imageable(prim)
            if imageable:
                imageable.MakeVisible()
                carb.log_info(f"Made tile visible: {tile_data['tile_name']}")
                return True
                
        except Exception as e:
            carb.log_error(f"Error making tile visible {tile_path}: {e}")
            return False
    
    def make_tile_invisible(self, tile_path: str):
        """Make a loaded tile invisible when camera moves away"""
        try:
            if tile_path not in self.tiles:
                return False
                
            tile_data = self.tiles[tile_path]
            if tile_data["state"] != TileState.LOADED:
                return False
            
            prim = tile_data["prim"]
            imageable = UsdGeom.Imageable(prim)
            if imageable:
                imageable.MakeInvisible()
                carb.log_info(f"Made tile invisible: {tile_data['tile_name']}")
                return True
                
        except Exception as e:
            carb.log_error(f"Error making tile invisible {tile_path}: {e}")
            return False
    
    async def _handle_memory_pressure(self):
        """Handle memory pressure by aggressively unloading tiles"""
        try:
            # Sort tiles by priority (unload lowest priority first)
            tiles_by_priority = sorted(
                self.tiles.items(),
                key=lambda x: (x[1]["priority"].value if hasattr(x[1]["priority"], 'value') else x[1]["priority"], x[1]["last_accessed"]),
                reverse=True
            )
            
            unloaded_count = 0
            target_unload = len(self.tiles) // 3  # Unload 1/3 of tiles
            
            for tile_path, tile_data in tiles_by_priority:
                if tile_data["state"] == TileState.LOADED and unloaded_count < target_unload:
                    await self._unload_tile_optimized(tile_path, tile_data)
                    unloaded_count += 1
                    self.performance_stats['memory_pressure_unloads'] += 1
            
            carb.log_info(f"Memory pressure: unloaded {unloaded_count} tiles")
            
        except Exception as e:
            carb.log_error(f"Error handling memory pressure: {e}")
    
    def _load_building_references_optimized(self, tile_prim):
        """Optimized building reference loading"""
        try:
            for child_prim in tile_prim.GetChildren():
                if child_prim.HasPayload():
                    child_prim.Load()
        except Exception as e:
            carb.log_error(f"Error loading building references: {e}")
    
    async def _unload_tile_optimized(self, tile_path: str, tile_data: Dict):
        """Optimized tile unloading"""
        try:
            prim = tile_data["prim"]
            tile_name = tile_data["tile_name"]
            
            # Update state
            tile_data["state"] = TileState.UNLOADING
            self.unloading_queue.append(tile_path)
            
            # Unload building references
            for child_prim in prim.GetChildren():
                if child_prim.HasPayload():
                    child_prim.Unload()
            
            # Unload tile payload
            if prim.HasPayload():
                prim.Unload()
            
            # Update state
            tile_data["state"] = TileState.UNLOADED
            tile_data["is_loaded"] = False
            
            # Notify callback
            if self.tile_loaded_callback:
                self.tile_loaded_callback(tile_path, False)
            
            carb.log_info(f"Optimized unloading completed for {tile_name}")
            
        except Exception as e:
            tile_data["state"] = TileState.ERROR
            carb.log_error(f"Error unloading tile {tile_path}: {e}")
    
    def _get_camera_position(self) -> Optional[Gf.Vec3d]:
        """Get current camera position (reuse existing logic)"""
        try:
            # Try Player position first
            player_prim = self.stage.GetPrimAtPath("/World/Player")
            if player_prim and player_prim.IsValid():
                xform = UsdGeom.Xformable(player_prim)
                if xform:
                    world_transform = xform.ComputeLocalToWorldTransform(0)
                    return world_transform.ExtractTranslation()
            
            # Fallback to viewport camera
            import omni.kit.viewport.utility
            viewport = omni.kit.viewport.utility.get_active_viewport()
            if viewport and viewport.camera_path:
                camera_prim = self.stage.GetPrimAtPath(viewport.camera_path)
                if camera_prim and camera_prim.IsValid():
                    xform = UsdGeom.Xformable(camera_prim)
                    if xform:
                        world_transform = xform.ComputeLocalToWorldTransform(0)
                        return world_transform.ExtractTranslation()
            
            return None
            
        except Exception as e:
            carb.log_error(f"Error getting camera position: {e}")
            return None
    
    def _get_tile_world_center(self, prim) -> Optional[Gf.Vec3d]:
        """Get tile world center using BBoxCache"""
        try:
            if not self.bbox_cache:
                return None
            
            world_bound = self.bbox_cache.ComputeWorldBound(prim)
            if world_bound:
                aligned_box = world_bound.ComputeAlignedBox()
                if aligned_box:
                    min_point = aligned_box.GetMin()
                    max_point = aligned_box.GetMax()
                    return (min_point + max_point) * 0.5
            
            return None
            
        except Exception as e:
            carb.log_error(f"Error getting tile world center: {e}")
            return None
    
    def get_performance_stats(self) -> Dict:
        """Get comprehensive performance statistics"""
        stats = {
            "total_tiles": len(self.tiles),
            "loaded_tiles": sum(1 for tile in self.tiles.values() if tile["state"] == TileState.LOADED),
            "loading_tiles": sum(1 for tile in self.tiles.values() if tile["state"] == TileState.LOADING),
            "unloading_tiles": sum(1 for tile in self.tiles.values() if tile["state"] == TileState.UNLOADING),
            "error_tiles": sum(1 for tile in self.tiles.values() if tile["state"] == TileState.ERROR),
            "performance_stats": self.performance_stats,
            "memory_usage": self.memory_manager.get_memory_usage(),
            "cache_hit_ratio": self.performance_stats['cache_hits'] / max(1, self.performance_stats['cache_hits'] + self.performance_stats['cache_misses']),
            "avg_load_time": self.performance_stats['avg_load_time']
        }
        return stats
    
    def set_tile_loaded_callback(self, callback):
        """Set callback for tile loading events"""
        self.tile_loaded_callback = callback
    
    def force_update_all_tiles(self):
        """Force update of all tiles (for debugging)"""
        try:
            camera_pos = self._get_camera_position()
            if camera_pos:
                self._update_spatial_cache(camera_pos)
                self._update_tile_priorities(camera_pos)
                carb.log_info("Forced update of all tiles completed")
        except Exception as e:
            carb.log_error(f"Error in force update: {e}")
