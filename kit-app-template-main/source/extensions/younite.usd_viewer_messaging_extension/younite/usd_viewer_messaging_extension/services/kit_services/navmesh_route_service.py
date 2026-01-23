import carb
import asyncio
from typing import Optional
import sys
import os
import importlib.util

# Lazy import - will be loaded when first needed
_calculate_path = None
_calculate_path_loaded = False


def _load_calculate_path():
    """Lazy load the calculate_path function from navmesh_shortest_path module."""
    global _calculate_path, _calculate_path_loaded
    
    if _calculate_path_loaded:
        return _calculate_path
    
    _calculate_path_loaded = True
    print("[NAVMESH_ROUTE] ===== Starting calculate_path import attempt =====")
    
    try:
        # Calculate path relative to this file's location
        # Current file: .../usd_viewer_messaging_extension/services/kit_services/navmesh_route_service.py
        # Target script: .../usd_viewer_messaging_extension/scripts/navmesh_shortest_path.py
        current_file = os.path.abspath(__file__)
        print(f"[NAVMESH_ROUTE] Current file: {current_file}")
        
        # Navigate up from services/kit_services -> services -> usd_viewer_messaging_extension
        # Then go into scripts folder
        extension_dir = os.path.dirname(os.path.dirname(os.path.dirname(current_file)))
        script_path = os.path.join(extension_dir, "scripts", "navmesh_shortest_path.py")
        script_path = os.path.abspath(script_path)
        
        print(f"[NAVMESH_ROUTE] Extension directory: {extension_dir}")
        print(f"[NAVMESH_ROUTE] Looking for script at: {script_path}")
        print(f"[NAVMESH_ROUTE] Script exists: {os.path.exists(script_path)}")
        
        if os.path.exists(script_path):
            # Use importlib to load the module
            print(f"[NAVMESH_ROUTE] Attempting to load module from: {script_path}")
            spec = importlib.util.spec_from_file_location("navmesh_shortest_path", script_path)
            if spec and spec.loader:
                print(f"[NAVMESH_ROUTE] Spec created successfully, loading module...")
                navmesh_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(navmesh_module)
                print(f"[NAVMESH_ROUTE] Module loaded, checking for calculate_path...")
                if hasattr(navmesh_module, 'calculate_path'):
                    _calculate_path = navmesh_module.calculate_path
                    print(f"[NAVMESH_ROUTE] ✅ Successfully loaded calculate_path from {script_path}")
                    return _calculate_path
                else:
                    print(f"[NAVMESH_ROUTE] ERROR: Module loaded but calculate_path function not found")
                    print(f"[NAVMESH_ROUTE] Available attributes: {dir(navmesh_module)}")
            else:
                print(f"[NAVMESH_ROUTE] ERROR: Failed to create spec from {script_path}")
        else:
            print(f"[NAVMESH_ROUTE] WARNING: Script file not found at {script_path}")
            
            # Try adding scripts directory to sys.path and importing
            scripts_dir = os.path.join(extension_dir, "scripts")
            if os.path.exists(scripts_dir) and scripts_dir not in sys.path:
                sys.path.insert(0, scripts_dir)
                print(f"[NAVMESH_ROUTE] Added {scripts_dir} to sys.path")
            
            # Try importing from sys.path
            try:
                from navmesh_shortest_path import calculate_path
                _calculate_path = calculate_path
                print(f"[NAVMESH_ROUTE] ✅ Successfully imported navmesh_shortest_path from sys.path")
                return _calculate_path
            except ImportError as import_err:
                print(f"[NAVMESH_ROUTE] ERROR: Failed to import from sys.path: {import_err}")
                
                # Try searching for the file in the extension directory
                print("[NAVMESH_ROUTE] Searching for navmesh_shortest_path.py in extension directory...")
                alternative_paths = []
                
                # Search in extension directory
                if os.path.exists(extension_dir):
                    for root, dirs, files in os.walk(extension_dir):
                        if "navmesh_shortest_path.py" in files:
                            alt_path = os.path.join(root, "navmesh_shortest_path.py")
                            alternative_paths.append(alt_path)
                            print(f"[NAVMESH_ROUTE] Found candidate: {alt_path}")
                
                print(f"[NAVMESH_ROUTE] Trying {len(alternative_paths)} alternative paths...")
                for alt_path in alternative_paths:
                    alt_path = os.path.abspath(alt_path)
                    if os.path.exists(alt_path):
                        print(f"[NAVMESH_ROUTE] Trying alternative path: {alt_path}")
                        spec = importlib.util.spec_from_file_location("navmesh_shortest_path", alt_path)
                        if spec and spec.loader:
                            navmesh_module = importlib.util.module_from_spec(spec)
                            spec.loader.exec_module(navmesh_module)
                            if hasattr(navmesh_module, 'calculate_path'):
                                _calculate_path = navmesh_module.calculate_path
                                print(f"[NAVMESH_ROUTE] ✅ Successfully loaded from alternative path: {alt_path}")
                                return _calculate_path
    except Exception as e:
        print(f"[NAVMESH_ROUTE] ❌ Failed to load navmesh_shortest_path: {e}")
        import traceback
        traceback.print_exc()
    
    print("[NAVMESH_ROUTE] ⚠️ calculate_path function is NOT available - route calculation will fail!")
    return None


def get_calculate_path():
    """Get the calculate_path function, loading it if necessary."""
    if _calculate_path is None and not _calculate_path_loaded:
        return _load_calculate_path()
    return _calculate_path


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
            # Try to load calculate_path if not already loaded
            calculate_path = get_calculate_path()
            if calculate_path is None:
                print("[NAVMESH_ROUTE] ERROR: calculate_path function not available")
                return False
            
            self._startpoint_path = startpoint_path
            self._endpoint_path = endpoint_path
            if path_prim:
                self._path_prim = path_prim
            if curve_width is not None:
                self._curve_width = curve_width
            
            # Stop any existing recalculation task
            self.stop_route_calculation()
            
            # Calculate initial path
            success, count, error = calculate_path(
                self._startpoint_path,
                self._endpoint_path,
                self._path_prim,
                self._curve_width,
                verbose=False
            )
            
            if not success:
                print(f"[NAVMESH_ROUTE] WARNING: Initial path calculation failed: {error}")
                return False
            
            # Start periodic recalculation
            self._is_active = True
            self._recalculation_task = asyncio.ensure_future(self._periodic_recalculation())
            
            print(f"[NAVMESH_ROUTE] ✅ Started route calculation from {startpoint_path} to {endpoint_path}")
            return True
            
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ❌ Error starting route calculation: {e}")
            import traceback
            traceback.print_exc()
            return False
    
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
                calculate_path = get_calculate_path()
                if calculate_path and self._startpoint_path and self._endpoint_path:
                    success, count, error = calculate_path(
                        self._startpoint_path,
                        self._endpoint_path,
                        self._path_prim,
                        self._curve_width,
                        verbose=False
                    )
                    
                    if not success:
                        print(f"[NAVMESH_ROUTE] WARNING: Recalculation failed: {error}")
                    # else: silently succeed (no spam in logs)
        except asyncio.CancelledError:
            # Expected when task is cancelled
            pass
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ERROR: Error in periodic recalculation: {e}")
    
    def is_active(self) -> bool:
        """Check if route calculation is currently active."""
        return self._is_active
