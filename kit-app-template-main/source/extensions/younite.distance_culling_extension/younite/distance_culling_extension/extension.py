"""
Distance Culling Extension
Culls distant objects based on camera distance for performance optimization
"""

import omni.ext
import omni.usd
import carb
from pxr import Usd, UsdGeom, UsdLux, Gf, Sdf
import asyncio
import os
from typing import Dict, Optional, Set
from .optimized_culling_manager import OptimizedDistanceCullingManager
from .optimized_tile_manager import OptimizedTileManager

class DistanceCullingExtension(omni.ext.IExt):
    """Extension for culling distant objects based on camera distance"""
    
    def __init__(self):
        super().__init__()
    
    def on_startup(self, ext_id):
        """Initialize the extension"""
        
        self._ext_id = ext_id
        
        # Use ONLY the optimized culling manager - no fallback
        self._culling_manager = OptimizedDistanceCullingManager()
        carb.log_info("Using optimized distance culling manager with BBoxCache and spatial indexing")
        
        # Use optimized tile manager for better performance
        self._city_tile_manager = OptimizedTileManager()
        self._city_tile_manager.set_tile_loaded_callback(self._on_tile_loaded)
        carb.log_info("Using optimized tile manager with predictive loading and memory management")
        self._initialized = False
        
        import carb.eventdispatcher
        ed = carb.eventdispatcher.get_eventdispatcher()
        self._stage_event_sub = ed.observe_event(
            observer_name="younite.distance_culling_extension/stage_events",
            event_name="omni.usd@stage_event",
            on_event=self._on_stage_event,
            order=0,
        )
        
        # Initialize if stage is already available
        if omni.usd.get_context().get_stage():
            self._initialize_culling_system()
    
    def on_shutdown(self):
        """Clean up the extension"""
        if hasattr(self, '_stage_event_sub'):
            self._stage_event_sub = None

        if hasattr(self, '_culling_manager') and self._culling_manager:
            self._culling_manager.stop_culling_updates()
            self._culling_manager = None
        
        if hasattr(self, '_city_tile_manager') and self._city_tile_manager:
            self._city_tile_manager.stop_tile_management()
            self._city_tile_manager = None
        
        self._initialized = False

    def _on_stage_event(self, event):
        """Handle stage events"""
        if event.type == int(omni.usd.StageEventType.OPENED):
            self._initialize_culling_system()
        elif event.type == int(omni.usd.StageEventType.CLOSED):
            self._shutdown_culling_system()
    
    def _initialize_culling_system(self):
        """Initialize the culling system when stage is available"""
        if self._initialized:
            return
        
        try:
            # Initialize the optimized culling manager
            if not self._culling_manager.initialize():
                carb.log_error("Failed to initialize optimized culling manager")
                return
            
            # Start culling updates
            self._culling_manager.start_culling_updates()
            
            # Initialize city tile manager
            if not self._city_tile_manager.initialize():
                carb.log_error("Failed to initialize city tile manager")
                return
            
            self._city_tile_manager.start_tile_management()
            
            self._initialized = True
            carb.log_info("Distance culling system initialized successfully")
                    
        except Exception as e:
            carb.log_error(f"Failed to initialize culling system: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def _shutdown_culling_system(self):
        """Shutdown the culling system when stage is closed"""
        if not self._initialized:
            return
        
        try:
            if self._culling_manager:
                self._culling_manager.stop_culling_updates()
                # Clear any pending tile discoveries
                self._culling_manager.clear_pending_discoveries()
            
            if self._city_tile_manager:
                self._city_tile_manager.stop_tile_management()
            
            self._initialized = False
            carb.log_info("Distance culling system shutdown")
            
        except Exception as e:
            carb.log_error(f"Error shutting down culling system: {e}")
    
    def _on_tile_loaded(self, tile_path: str, is_loaded: bool):
        """Callback when a city tile is loaded or unloaded"""
        print(f"📞 EXTENSION: Received tile callback: {tile_path} -> loaded={is_loaded}")
        
        if self._culling_manager and self._initialized:
            try:
                if is_loaded:
                    # Schedule deferred discovery for the newly loaded tile
                    # This prevents performance spikes by spreading object discovery over multiple frames
                    print(f"🔄 EXTENSION: Scheduling deferred discovery for {tile_path}")
                    self._culling_manager.schedule_tile_discovery(tile_path)
                    carb.log_info(f"Tile loaded: {tile_path} - scheduled deferred discovery")
                else:
                    # For now, we don't need to explicitly deregister objects
                    # The optimized manager handles this automatically
                    print(f"🔄 EXTENSION: Tile unloaded, objects will be auto-managed: {tile_path}")
                    carb.log_info(f"Tile unloaded: {tile_path} - objects will be auto-managed")
            except Exception as e:
                print(f"❌ EXTENSION: Error handling tile {tile_path} (loaded={is_loaded}): {e}")
                carb.log_error(f"Failed to handle tile {tile_path} (loaded={is_loaded}): {e}")
        else:
            print(f"⚠️  EXTENSION: Cannot handle tile callback - culling_manager={self._culling_manager is not None}, initialized={self._initialized}")
    
    # Performance monitoring methods
    def get_performance_stats(self):
        """Get performance statistics from the culling system"""
        if self._culling_manager:
            return self._culling_manager.get_performance_stats()
        return {}
    
    def run_performance_test(self):
        """Run a performance test of the culling system"""
        if self._culling_manager:
            return self._culling_manager.run_performance_test()
        return {}
    
    def force_update_all_objects(self):
        """Force update all objects (for testing)"""
        if self._culling_manager:
            return self._culling_manager.force_update_all_objects()
        return False
    
    def is_initialized(self):
        """Check if the culling system is initialized and running"""
        return self._initialized and self._culling_manager is not None
    
    def get_system_status(self):
        """Get comprehensive system status"""
        status = {
            "initialized": self._initialized,
            "culling_manager_active": self._culling_manager is not None,
            "city_tile_manager_active": self._city_tile_manager is not None,
            "stage_available": omni.usd.get_context().get_stage() is not None
        }
        
        if self._culling_manager:
            culling_stats = self._culling_manager.get_performance_stats()
            status.update(culling_stats)
        
        if self._city_tile_manager:
            tile_stats = self._city_tile_manager.get_performance_stats()
            # Prefix tile stats to avoid conflicts
            for key, value in tile_stats.items():
                status[f"tile_{key}"] = value
        
        return status
    
    def get_optimized_tile_stats(self):
        """Get detailed optimized tile management statistics"""
        if self._city_tile_manager and hasattr(self._city_tile_manager, 'get_performance_stats'):
            return self._city_tile_manager.get_performance_stats()
        return {}
    
    def force_optimized_tile_update(self):
        """Force update of optimized tile system (for debugging)"""
        if self._city_tile_manager and hasattr(self._city_tile_manager, 'force_update_all_tiles'):
            return self._city_tile_manager.force_update_all_tiles()
        return False