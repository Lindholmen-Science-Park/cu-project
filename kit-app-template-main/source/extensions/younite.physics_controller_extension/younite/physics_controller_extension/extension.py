"""
Physics Controller Extension
Modular physics controller for first-person movement using USD Physics
"""

import omni.ext
import omni.usd
import omni.kit.app
import carb
import carb.eventdispatcher
from .physics_controller import PhysicsController
from .physics_api import get_physics_api


class PhysicsControllerExtension(omni.ext.IExt):
    """Physics Controller Extension for first-person movement"""
    
    def __init__(self):
        super().__init__()
    
    def on_startup(self, ext_id):
        """Initialize the physics controller extension"""
        try:
            carb.log_info("Physics Controller Extension starting up")
            
            # Initialize physics controller
            self.physics_controller = PhysicsController()
            carb.log_info("Physics controller created")
            
            # Register physics API
            self.physics_api = get_physics_api()
            self.physics_api.set_physics_controller(self.physics_controller)
            self.physics_api.set_extension_instance(self)
            carb.log_info("Physics API registered")
            
            # Get USD context and subscribe to stage events using Events 2.0
            self.usd_context = omni.usd.get_context()
            ed = carb.eventdispatcher.get_eventdispatcher()
            self._stage_observer = ed.observe_event(
                observer_name="younite.physics_controller_extension/stage_events",
                event_name="omni.usd@stage_event",
                on_event=self._on_stage_event,
                order=0,
            )
            carb.log_info("Stage event subscription created")
            
            # If a stage is already open, spawn test cube preview immediately
            try:
                stage = self.usd_context.get_stage()
                if stage is not None:
                    self.physics_controller.stage = stage
                    self.physics_controller.player_prim = self.physics_controller._find_player_prim()
                    self.physics_controller.spawn_test_cube_preview()
            except Exception as _e:
                print(f"⚠️ Could not spawn TestCube preview on startup: {_e}")
            
            # Physics will be initialized manually when user clicks "Start Physics" button
            print("🔧 Physics Controller Extension ready")
            carb.log_info("Physics Controller Extension ready")
            
            carb.log_info("Physics Controller Extension initialized successfully")
            
        except Exception as e:
            carb.log_error(f"Error initializing Physics Controller Extension: {e}")
    
    def on_shutdown(self):
        """Cleanup the physics controller extension"""
        try:
            carb.log_info("Physics Controller Extension shutting down")
            
            if hasattr(self, 'physics_controller'):
                self.physics_controller = None
            
            # Cleanup stage observer
            if hasattr(self, '_stage_observer'):
                self._stage_observer = None
            
            carb.log_info("Physics Controller Extension shutdown complete")
            
        except Exception as e:
            carb.log_error(f"Error shutting down Physics Controller Extension: {e}")
    
    def _on_stage_event(self, event):
        """Handle USD stage events"""
        try:
            print(f"🔧 Stage event received: {event.type}")
            if event.type == int(omni.usd.StageEventType.OPENED):
                print("🔧 Stage opened - physics will be initialized manually when user clicks Start Physics")
                carb.log_info("Stage opened - physics will be initialized manually when user clicks Start Physics")
                # Spawn test cube preview so it's visible before physics starts
                try:
                    if self.physics_controller:
                        self.physics_controller.spawn_test_cube_preview()
                except Exception as _e:
                    print(f"⚠️ Could not spawn TestCube preview on stage open: {_e}")
                        
            elif event.type == int(omni.usd.StageEventType.CLOSED):
                print("🔧 Stage closed - cleaning up physics")
                carb.log_info("Stage closed - cleaning up physics")
                if self.physics_controller:
                    self.physics_controller.cleanup()
                    
        except Exception as e:
            print(f"❌ Error handling stage event: {e}")
            carb.log_error(f"Error handling stage event: {e}")
    
    def get_physics_controller(self):
        """Get the physics controller instance"""
        return self.physics_controller
    
    def get_physics_api(self):
        """Get the physics API instance"""
        return self.physics_api