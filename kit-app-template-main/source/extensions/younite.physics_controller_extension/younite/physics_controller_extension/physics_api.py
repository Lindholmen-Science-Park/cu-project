"""
Physics API Interface
Provides a clean API for other extensions to interact with the physics controller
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
        carb.log_info(f"Physics API connected to physics controller: {self.physics_controller}")
        carb.log_info(f"Physics controller type: {type(self.physics_controller)}")
    
    def set_extension_instance(self, extension_instance):
        """Set the extension instance for cleanup"""
        self._extension_instance = extension_instance
    
    def is_initialized(self):
        """Check if physics controller is initialized"""
        if not self.physics_controller:
            carb.log_warn("Physics controller not available in API")
            return False
        return self.physics_controller.physics_enabled
    
    def apply_movement(self, direction, speed_multiplier=1.0):
        """Apply movement to the physics controller"""
        try:
            if not self.physics_controller:
                carb.log_warn("Physics controller not available")
                return False
            
            self.physics_controller.apply_movement(direction, speed_multiplier)
            return True
            
        except Exception as e:
            carb.log_error(f"Error applying movement via API: {e}")
            return False
    
    def apply_jump(self):
        """Apply jump to the physics controller"""
        try:
            if not self.physics_controller:
                carb.log_warn("Physics controller not available")
                return False
            
            self.physics_controller.apply_jump()
            return True
            
        except Exception as e:
            carb.log_error(f"Error applying jump via API: {e}")
            return False
    
    def update_physics(self, delta_time=1.0/60.0):
        """Update physics simulation"""
        try:
            if not self.physics_controller:
                carb.log_warn("Physics controller not available")
                return False
            
            self.physics_controller.update_physics(delta_time)
            return True
            
        except Exception as e:
            carb.log_error(f"Error updating physics via API: {e}")
            return False
    
    def is_grounded(self):
        """Check if player is grounded"""
        try:
            if not self.physics_controller:
                return False
            
            return self.physics_controller.is_grounded
            
        except Exception as e:
            carb.log_error(f"Error checking grounded state via API: {e}")
            return False
    
    def get_player_position(self):
        """Get current player position"""
        try:
            if not self.physics_controller:
                return None
            
            return self.physics_controller._get_player_position()
            
        except Exception as e:
            carb.log_error(f"Error getting player position via API: {e}")
            return None
    
    def set_player_position(self, position):
        """Set player position"""
        try:
            if not self.physics_controller:
                return False
            
            self.physics_controller._set_player_position(position)
            return True
            
        except Exception as e:
            carb.log_error(f"Error setting player position via API: {e}")
            return False
    
    def initialize_physics(self):
        """Manually initialize the physics controller"""
        try:
            if not self.physics_controller:
                carb.log_error("Physics controller not available for initialization")
                return False
            
            if self.physics_controller.physics_enabled:
                carb.log_info("Physics controller already initialized")
                return True
            
            carb.log_info("Manually initializing physics controller...")
            result = self.physics_controller.initialize()
            if result:
                carb.log_info("Physics controller manually initialized successfully")
            else:
                carb.log_error("Physics controller manual initialization failed")
            return result
            
        except Exception as e:
            carb.log_error(f"Error manually initializing physics controller: {e}")
            return False


# Global API instance
_physics_api = PhysicsAPI()


def get_physics_api():
    """Get the global physics API instance"""
    return _physics_api
