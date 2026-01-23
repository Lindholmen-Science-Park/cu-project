import asyncio
from typing import Optional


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
        self._recalculation_interval = 2.0  # seconds
        
    def start_route_calculation(self, startpoint_path: str, endpoint_path: str, 
                               path_prim: Optional[str] = None, 
                               curve_width: Optional[float] = None) -> bool:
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
            
            # Stop any existing recalculation task
            self.stop_route_calculation()
            
            # Start async task to wait for navmesh and calculate path
            asyncio.ensure_future(self._wait_and_calculate_initial_path())
            
            # Start periodic recalculation (will begin after initial path is calculated)
            self._is_active = True
            self._recalculation_task = asyncio.ensure_future(self._periodic_recalculation())
            
            print(f"[NAVMESH_ROUTE] ⏳ Starting route calculation from {startpoint_path} to {endpoint_path}...")
            return True
            
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ❌ Error starting route calculation: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    async def _wait_and_calculate_initial_path(self) -> None:
        """Wait for navmesh to be ready, then calculate initial path."""
        try:
            # Wait for navmesh to be ready (if still baking, wait a bit)
            import omni.kit.app as kit_app
            try:
                from ...scripts.navmesh_shortest_path import _get_nav
                nav = _get_nav()
                if nav:
                    inav = nav.acquire_interface()
                    if inav and hasattr(inav, "is_navmesh_baking"):
                        max_wait = 300  # ~5 seconds at 60fps
                        for frame in range(max_wait):
                            if not inav.is_navmesh_baking():
                                break
                            await kit_app.get_app().next_update_async()
                            if frame % 60 == 0 and frame > 0:
                                print(f"[NAVMESH_ROUTE] ⏳ Waiting for navmesh bake to complete... ({frame/60:.1f}s)")
            except Exception:
                pass
            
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
    
    async def _periodic_recalculation(self) -> None:
        """Periodically recalculate the route every N seconds."""
        try:
            while self._is_active:
                await asyncio.sleep(self._recalculation_interval)
                
                if not self._is_active:
                    break
                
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
                    
                    if not success:
                        # Only log if it's not a "baking in progress" error (to avoid spam)
                        if error and "baking" not in error.lower():
                            print(f"[NAVMESH_ROUTE] ⚠️ Recalculation failed: {error}")
                    # else: silently succeed (no spam in logs)
        except asyncio.CancelledError:
            # Expected when task is cancelled
            pass
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ERROR: Error in periodic recalculation: {e}")
    
    def is_active(self) -> bool:
        """Check if route calculation is currently active."""
        return self._is_active
