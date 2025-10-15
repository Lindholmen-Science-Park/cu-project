"""
Physics handler (web bridge)

Receives start/stop requests from the messaging layer and uses PhysicsAPI
to initialize and toggle physics. Keeps web ↔ Kit wiring thin and stable.
"""

import carb
from younite.physics_controller_extension.physics_api import get_physics_api

SETTINGS_KEY_REQUESTED = "/younite/physics/requested"

def handle_physics_request(action):
    """Handle physics request from web viewer"""
    try:
        # Get physics API
        physics_api = get_physics_api()
        if not physics_api:
            carb.log_error("Physics API not available")
            return False
        
        if action == 'start':
            print("🔧 Starting physics simulation (manual user request)")
            carb.log_info("Starting physics simulation (manual user request)")
            
            # Mark physics as requested immediately to disable direct fallback
            try:
                carb.settings.get_settings().set_bool(SETTINGS_KEY_REQUESTED, True)
            except Exception:
                pass
            
            # Initialize physics if not already initialized
            if not physics_api.is_initialized():
                print("🔧 Physics not initialized - initializing manually")
                carb.log_info("Physics not initialized - initializing manually")
                
                if not physics_api.initialize_physics_manually():
                    print("❌ Failed to initialize physics manually")
                    carb.log_error("Failed to initialize physics manually")
                    return False
                else:
                    print("✅ Physics initialized successfully")
                    carb.log_info("Physics initialized successfully")
            
            # Start physics simulation
            if physics_api.start_physics_simulation():
                print("✅ Physics simulation started successfully")
                carb.log_info("Physics simulation started successfully")
                return True
            else:
                print("❌ Failed to start physics simulation")
                carb.log_error("Failed to start physics simulation")
                return False
        
        elif action == 'stop':
            print("🔧 Stopping physics simulation (manual user request)")
            carb.log_info("Stopping physics simulation (manual user request)")
            
            # Clear requested flag so direct movement works again
            try:
                carb.settings.get_settings().set_bool(SETTINGS_KEY_REQUESTED, False)
            except Exception:
                pass
            
            if physics_api.stop_physics_simulation():
                print("✅ Physics simulation stopped successfully")
                carb.log_info("Physics simulation stopped successfully")
                return True
            else:
                print("❌ Failed to stop physics simulation")
                carb.log_error("Failed to stop physics simulation")
                return False
        
        else:
            carb.log_error(f"Unknown physics action: {action}")
            return False
    
    except Exception as e:
        carb.log_error(f"Error handling physics request: {e}")
        import traceback
        traceback.print_exc()
        return False