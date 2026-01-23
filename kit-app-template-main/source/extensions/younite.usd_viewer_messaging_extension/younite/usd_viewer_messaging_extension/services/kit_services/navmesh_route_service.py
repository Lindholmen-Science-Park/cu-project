import asyncio
from typing import Optional, Tuple
import omni.kit.app as kit_app
import omni.usd


class NavMeshRouteService:
    """Service for calculating and visualizing NavMesh routes between two points.
    
    Handles periodic recalculation of routes and manages the visualization state.
    """
    
    def __init__(self):
        self._is_active = False
        self._startpoint_path = None
        self._endpoint_path = None
        self._path_prim = "/World/ShortestPathCurve"
        self._curve_width = 10.0
        self._recalculation_task = None
        self._recalculation_interval = 5.0  # seconds (increased from 2.0 to reduce performance impact)
        self._last_start_pos = None
        self._last_end_pos = None
        self._enable_periodic_recalc = True  # Can be disabled for static endpoints
        
    def start_route_calculation(self, startpoint_path: str, endpoint_path: str, 
                               path_prim: Optional[str] = None, 
                               curve_width: Optional[float] = None,
                               enable_periodic_recalc: bool = True) -> bool:
        """Start calculating and visualizing a route between two points.
        
        Args:
            startpoint_path: USD path to the start point (e.g., "/World/PlayerCharacter")
            endpoint_path: USD path to the end point (e.g., "/World/EndPoint_Cube")
            path_prim: Optional USD path for the path curve (default: "/World/ShortestPathCurve")
            curve_width: Optional width of the curve (default: 10.0)
        
        Returns:
            True if started successfully, False otherwise
        """
        try:
            # Import lazily (standard import, no spec loader) to avoid any import-time
            # side effects during scene switching.
            from ...scripts.navmesh_shortest_path import calculate_path

            self._startpoint_path = startpoint_path
            self._endpoint_path = endpoint_path
            if path_prim:
                self._path_prim = path_prim
            if curve_width is not None:
                self._curve_width = curve_width
            self._enable_periodic_recalc = enable_periodic_recalc
            self._last_start_pos = None
            self._last_end_pos = None
            
            # Stop any existing recalculation task
            self.stop_route_calculation()
            
            # Start async task to wait for navmesh and calculate path
            asyncio.ensure_future(self._wait_and_calculate_initial_path())
            
            # Start periodic recalculation only if enabled (will begin after initial path is calculated)
            self._is_active = True
            if self._enable_periodic_recalc:
                self._recalculation_task = asyncio.ensure_future(self._periodic_recalculation())
            
            print(f"[NAVMESH_ROUTE] ⏳ Starting route calculation from {startpoint_path} to {endpoint_path}...")
            return True
            
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ❌ Error starting route calculation: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    async def _wait_for_navmesh_ready(self, max_wait_frames: int = 300) -> bool:
        """Wait for navmesh to finish baking if it's currently in progress.
        
        Returns:
            True if navmesh is ready, False if timeout
        """
        try:
            from ...scripts.navmesh_shortest_path import _get_nav
            nav = _get_nav()
            if not nav:
                return False
            
            inav = nav.acquire_interface()
            if not inav or not hasattr(inav, "is_navmesh_baking"):
                return True  # Assume ready if we can't check
            
            if not inav.is_navmesh_baking():
                return True  # Already ready
            
            # Wait for baking to complete
            for frame in range(max_wait_frames):
                await kit_app.get_app().next_update_async()
                if not inav.is_navmesh_baking():
                    return True
                if frame % 60 == 0 and frame > 0:
                    print(f"[NAVMESH_ROUTE] ⏳ Waiting for navmesh bake to complete... ({frame/60:.1f}s)")
            
            return False  # Timeout
        except Exception:
            return True  # Assume ready on error
    
    def _cache_positions(self) -> None:
        """Cache current start/end positions for change detection."""
        try:
            from ...scripts.navmesh_shortest_path import get_world_translation
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if stage and self._startpoint_path and self._endpoint_path:
                self._last_start_pos = get_world_translation(stage, self._startpoint_path)
                self._last_end_pos = get_world_translation(stage, self._endpoint_path)
        except Exception:
            pass  # Non-critical, can skip caching
    
    async def _wait_and_calculate_initial_path(self) -> None:
        """Wait for navmesh to be ready, then calculate initial path."""
        try:
            # Wait for navmesh to be ready
            if not await self._wait_for_navmesh_ready():
                print("[NAVMESH_ROUTE] ⚠️ Timeout waiting for navmesh, attempting calculation anyway...")
            
            from ...scripts.navmesh_shortest_path import calculate_path
            success, count, error = calculate_path(
                self._startpoint_path,
                self._endpoint_path,
                self._path_prim,
                self._curve_width,
                verbose=False
            )
            
            if not success:
                print(f"[NAVMESH_ROUTE] ❌ Initial path calculation failed: {error}")
                if error and "baking" in error.lower():
                    print("[NAVMESH_ROUTE] 💡 Tip: Navmesh is still baking. Path calculation will retry automatically.")
                return
            
            print(f"[NAVMESH_ROUTE] ✅ Route calculation started from {self._startpoint_path} to {self._endpoint_path}")
            print(f"[NAVMESH_ROUTE]   Path calculated: {count} waypoints")
            
            # Cache positions for change detection
            self._cache_positions()
            
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ❌ Error in initial path calculation: {e}")
            import traceback
            traceback.print_exc()
    
    def stop_route_calculation(self) -> None:
        """Stop the periodic route recalculation."""
        try:
            self._is_active = False
            if self._recalculation_task and not self._recalculation_task.done():
                self._recalculation_task.cancel()
            self._recalculation_task = None
            print("[NAVMESH_ROUTE] Stopped route calculation")
        except Exception as e:
            print(f"[NAVMESH_ROUTE] WARNING: Error stopping route calculation: {e}")
    
    def _should_recalculate(self, threshold: float = 10.0) -> Tuple[bool, Optional[Tuple], Optional[Tuple]]:
        """Check if positions have changed enough to warrant recalculation.
        
        Args:
            threshold: Minimum distance change in cm to trigger recalculation
            
        Returns:
            Tuple of (should_recalc: bool, new_start_pos, new_end_pos)
        """
        try:
            from ...scripts.navmesh_shortest_path import get_world_translation
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if not stage or not self._startpoint_path or not self._endpoint_path:
                return (True, None, None)  # Recalculate if we can't check
            
            current_start = get_world_translation(stage, self._startpoint_path)
            current_end = get_world_translation(stage, self._endpoint_path)
            
            # First recalculation
            if self._last_start_pos is None or self._last_end_pos is None:
                return (True, current_start, current_end)
            
            # Calculate distance deltas
            def _distance(pos1, pos2):
                return ((pos1[0] - pos2[0])**2 + (pos1[1] - pos2[1])**2 + (pos1[2] - pos2[2])**2) ** 0.5
            
            start_delta = _distance(current_start, self._last_start_pos)
            end_delta = _distance(current_end, self._last_end_pos)
            
            if start_delta > threshold or end_delta > threshold:
                return (True, current_start, current_end)
            
            return (False, current_start, current_end)
        except Exception:
            # If we can't get positions, recalculate anyway (safer)
            return (True, None, None)
    
    async def _periodic_recalculation(self) -> None:
        """Periodically recalculate the route every N seconds, but only if positions changed."""
        try:
            while self._is_active and self._enable_periodic_recalc:
                await asyncio.sleep(self._recalculation_interval)
                
                if not self._is_active or not self._enable_periodic_recalc:
                    break
                
                # Check if positions have changed significantly
                should_recalc, new_start, new_end = self._should_recalculate()
                if not should_recalc:
                    continue  # Skip this recalculation
                
                # Update cached positions
                if new_start is not None:
                    self._last_start_pos = new_start
                if new_end is not None:
                    self._last_end_pos = new_end
                
                # Recalculate the path
                from ...scripts.navmesh_shortest_path import calculate_path
                if self._startpoint_path and self._endpoint_path:
                    success, count, error = calculate_path(
                        self._startpoint_path,
                        self._endpoint_path,
                        self._path_prim,
                        self._curve_width,
                        verbose=False
                    )
                    
                    if not success and error and "baking" not in error.lower():
                        print(f"[NAVMESH_ROUTE] ⚠️ Recalculation failed: {error}")
        except asyncio.CancelledError:
            pass  # Expected when task is cancelled
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ERROR: Error in periodic recalculation: {e}")
    
    def is_active(self) -> bool:
        """Check if route calculation is currently active."""
        return self._is_active
