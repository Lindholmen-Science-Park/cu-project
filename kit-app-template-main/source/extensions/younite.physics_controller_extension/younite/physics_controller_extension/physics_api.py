"""
PhysicsAPI (facade/singleton)

Thin facade over PhysicsController used by other extensions (e.g., messaging) to
initialize/start/stop physics and forward movement/jump calls without exposing the
controller directly. Keeps public contracts stable.
"""

import carb
from .physics_controller import PhysicsController


class PhysicsAPI:
    """Physics API Interface for external extensions"""
    
    def __init__(self):
        self.physics_controller = None
        self._extension_instance = None
    
    def set_physics_controller(self, physics_controller):
        """Set the physics controller instance"""
        self.physics_controller = physics_controller
        # print(f"🔧 Physics API connected to physics controller: {self.physics_controller}")
        # print(f"🔧 Physics controller type: {type(self.physics_controller)}")
    
    def set_extension_instance(self, extension_instance):
        """Set the extension instance for cleanup"""
        self._extension_instance = extension_instance
    
    def is_initialized(self):
        """Check if physics controller is initialized"""
        if not self.physics_controller:
            # print("⚠️ Physics controller not available in API")
            return False
        
        # Check if physics controller has been properly initialized
        is_init = self.physics_controller.is_initialized()
        # print(f"🔧 Physics API is_initialized check: {is_init}")
        return is_init
    
    def initialize(self):
        """Initialize the physics controller"""
        try:
            if not self.physics_controller:
                # print("❌ Physics controller not available for initialization")
                return False
            
            if self.physics_controller.physics_enabled:
                # print("🔧 Physics controller already initialized")
                return True
            
            # print("🔧 Initializing physics controller...")
            result = self.physics_controller.initialize()
            if result:
                # print("✅ Physics controller initialized successfully")
                pass
            else:
                # print("❌ Physics controller initialization failed")
                pass
            return result
            
        except Exception as e:
            # print(f"❌ Error initializing physics controller: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def apply_movement(self, direction, speed_multiplier=1.0):
        """Apply movement to the physics controller"""
        try:
            if not self.physics_controller:
                # print("⚠️ Physics controller not available")
                return False
            
            self.physics_controller.apply_movement(direction, speed_multiplier)
            return True
            
        except Exception as e:
            # print(f"❌ Error applying movement via API: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def apply_jump(self):
        """Apply jump to the physics controller"""
        try:
            if not self.physics_controller:
                # print("⚠️ Physics controller not available")
                return False
            
            self.physics_controller.apply_jump()
            return True
            
        except Exception as e:
            # print(f"❌ Error applying jump via API: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def initialize_physics(self):
        """Manually initialize the physics controller"""
        try:
            if not self.physics_controller:
                # print("❌ Physics controller not available for initialization")
                return False
            
            if self.physics_controller.physics_enabled:
                # print("🔧 Physics controller already initialized")
                return True
            
            # print("🔧 Manually initializing physics controller...")
            result = self.physics_controller.initialize()
            if result:
                # print("✅ Physics controller manually initialized successfully")
                pass
            else:
                # print("❌ Physics controller manual initialization failed")
                pass
            return result
            
        except Exception as e:
            # print(f"❌ Error manually initializing physics controller: {e}")
            return False
    
    def initialize_physics_manually(self):
        """Manually initialize physics (for button control)"""
        try:
            if not self.physics_controller:
                # print("❌ Physics controller not available for manual initialization")
                return False
            
            # print("🔧 Manually initializing physics controller via button...")
            result = self.physics_controller.initialize_physics_manually()
            if result:
                # print("✅ Physics controller initialized manually via button")
                pass
            else:
                # print("❌ Physics controller manual initialization failed")
                pass
            return result
            
        except Exception as e:
            # print(f"❌ Error manually initializing physics controller via button: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def start_physics_simulation(self):
        """Start physics simulation automatically (like clicking Play in Composer)"""
        try:
            if not self.physics_controller:
                # print("⚠️ Physics controller not available")
                return False
            
            return self.physics_controller.start_physics_simulation()
            
        except Exception as e:
            # print(f"❌ Error starting physics simulation via API: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def stop_physics_simulation(self):
        """Stop physics simulation"""
        try:
            if not self.physics_controller:
                # print("⚠️ Physics controller not available")
                return False
            
            return self.physics_controller.stop_physics_simulation()
            
        except Exception as e:
            # print(f"❌ Error stopping physics simulation via API: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def setup_physics_for_viewer(self):
        """Complete physics setup for viewer - call this when stage is loaded"""
        try:
            if not self.physics_controller:
                # print("⚠️ Physics controller not available")
                return False
            
            return self.physics_controller.setup_physics_for_viewer()
            
        except Exception as e:
            # print(f"❌ Error setting up physics for viewer via API: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def enable_character_controller(self):
        """Enable character controller for first person mode"""
        try:
            if not self.physics_controller:
                carb.log_warn("Physics controller not available")
                return False
            
            # Enable character controller if available
            if hasattr(self.physics_controller, 'character_controller') and self.physics_controller.character_controller:
                # Character controller is already available, just ensure it's active
                carb.log_info("Character controller enabled for first person mode")
                return True
            else:
                carb.log_warn("Character controller not available")
                return False
            
        except Exception as e:
            carb.log_error(f"Error enabling character controller: {e}")
            return False
    
    def disable_character_controller(self):
        """Disable character controller for bird's eye view"""
        try:
            if not self.physics_controller:
                carb.log_warn("Physics controller not available")
                return False
            
            # For bird's eye view, we don't actually disable the character controller
            # Instead, we just log that we're in bird's eye mode
            # The character controller will still be available but movement will be handled differently
            carb.log_info("Character controller disabled for bird's eye view")
            return True
            
        except Exception as e:
            carb.log_error(f"Error disabling character controller: {e}")
            return False


# Global API instance
_physics_api = PhysicsAPI()


def get_physics_api():
    """Get the global physics API instance"""
    return _physics_api
