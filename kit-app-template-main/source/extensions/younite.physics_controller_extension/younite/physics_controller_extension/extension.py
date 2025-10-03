"""
Physics Controller Extension
Modular physics controller for first-person movement using USD Physics
"""

import omni.ext
import omni.usd
import carb
from .physics_controller import PhysicsController
from .physics_api import get_physics_api

print("=== PHYSICS CONTROLLER EXTENSION MODULE LOADED ===")


class PhysicsControllerExtension(omni.ext.IExt):
    """Physics Controller Extension for first-person movement"""
    
    def __init__(self):
        print("=== PHYSICS CONTROLLER EXTENSION __init__ CALLED ===")
        super().__init__()
    
    def _debug_log(self, message):
        """Write debug message to file"""
        try:
            with open("C:/Dev/kit-project/physics_debug.txt", "a") as f:
                f.write(f"{message}\n")
                f.flush()
        except:
            pass
    
    def on_startup(self, ext_id):
        """Initialize the physics controller extension"""
        try:
            print("=== PHYSICS CONTROLLER EXTENSION STARTING UP ===")
            print(f"Extension ID: {ext_id}")
            
            # Write to a debug file as well as console
            try:
                with open("C:/Dev/kit-project/physics_debug.txt", "w") as f:
                    f.write("=== PHYSICS CONTROLLER EXTENSION STARTING UP ===\n")
                    f.write(f"Extension ID: {ext_id}\n")
                    f.flush()
            except:
                pass
            
            carb.log_info("=== PHYSICS CONTROLLER EXTENSION STARTING UP ===")
            carb.log_info(f"Extension ID: {ext_id}")
        except Exception as e:
            print(f"ERROR in on_startup: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
            carb.log_error(f"ERROR in on_startup: {e}")
            carb.log_error(f"Traceback: {traceback.format_exc()}")
            return
        
        try:
            # Initialize physics controller
            print("Creating physics controller...")
            self._debug_log("Creating physics controller...")
            carb.log_info("Creating physics controller...")
            self.physics_controller = PhysicsController()
            print(f"Physics controller created: {self.physics_controller}")
            self._debug_log(f"Physics controller created: {self.physics_controller}")
            carb.log_info(f"Physics controller created: {self.physics_controller}")
            
            # Register physics API
            print("Getting physics API...")
            self._debug_log("Getting physics API...")
            carb.log_info("Getting physics API...")
            self.physics_api = get_physics_api()
            print(f"Physics API obtained: {self.physics_api}")
            self._debug_log(f"Physics API obtained: {self.physics_api}")
            carb.log_info(f"Physics API obtained: {self.physics_api}")
            
            print("Setting physics controller in API...")
            self._debug_log("Setting physics controller in API...")
            carb.log_info("Setting physics controller in API...")
            self.physics_api.set_physics_controller(self.physics_controller)
            print(f"Physics controller set in API: {self.physics_api.physics_controller}")
            self._debug_log(f"Physics controller set in API: {self.physics_api.physics_controller}")
            carb.log_info(f"Physics controller set in API: {self.physics_api.physics_controller}")
            
            self.physics_api.set_extension_instance(self)
            print("Extension instance set in API")
            self._debug_log("Extension instance set in API")
            carb.log_info("Extension instance set in API")
            
            # Get USD context
            print("Getting USD context...")
            self._debug_log("Getting USD context...")
            carb.log_info("Getting USD context...")
            self.usd_context = omni.usd.get_context()
            print("Subscribing to stage events...")
            self._debug_log("Subscribing to stage events...")
            carb.log_info("Subscribing to stage events...")
            self.usd_context.get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event, name="physics_controller_stage_events"
            )
            
            # Try to initialize physics controller immediately if stage is already available
            print("Checking for USD stage...")
            self._debug_log("Checking for USD stage...")
            carb.log_info("Checking for USD stage...")
            current_stage = self.usd_context.get_stage()
            if current_stage:
                print("USD stage already available, initializing physics controller immediately")
                self._debug_log("USD stage already available, initializing physics controller immediately")
                carb.log_info("USD stage already available, initializing physics controller immediately")
                try:
                    init_result = self.physics_controller.initialize()
                    if init_result:
                        print("Physics controller initialized successfully")
                        self._debug_log("Physics controller initialized successfully")
                        carb.log_info("Physics controller initialized successfully")
                    else:
                        print("Physics controller initialization failed")
                        self._debug_log("Physics controller initialization failed")
                        carb.log_error("Physics controller initialization failed")
                except Exception as init_error:
                    print(f"Error during physics controller initialization: {init_error}")
                    self._debug_log(f"Error during physics controller initialization: {init_error}")
                    carb.log_error(f"Error during physics controller initialization: {init_error}")
                    import traceback
                    carb.log_error(f"Traceback: {traceback.format_exc()}")
            else:
                print("No USD stage available yet, will initialize when stage opens")
                self._debug_log("No USD stage available yet, will initialize when stage opens")
                carb.log_info("No USD stage available yet, will initialize when stage opens")
                
                # Also try to initialize after a short delay in case the stage loads shortly after
                import omni.kit.app
                app = omni.kit.app.get_app()
                if hasattr(app, 'get_update_event_stream'):
                    update_stream = app.get_update_event_stream()
                    update_stream.create_subscription_to_pop(
                        self._delayed_initialization, name="physics_delayed_init"
                    )
            
            # Force immediate initialization attempt with retries
            self._force_immediate_initialization()
            
            print("Physics Controller Extension initialized successfully")
            self._debug_log("Physics Controller Extension initialized successfully")
            carb.log_info("Physics Controller Extension initialized successfully")
            
        except Exception as e:
            print(f"Error initializing Physics Controller Extension: {e}")
            self._debug_log(f"Error initializing Physics Controller Extension: {e}")
            carb.log_error(f"Error initializing Physics Controller Extension: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
            self._debug_log(f"Traceback: {traceback.format_exc()}")
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def on_shutdown(self):
        """Cleanup the physics controller extension"""
        try:
            carb.log_info("Physics Controller Extension shutting down")
            
            if hasattr(self, 'physics_controller'):
                # Cleanup physics controller
                self.physics_controller = None
            
            carb.log_info("Physics Controller Extension shutdown complete")
            
        except Exception as e:
            carb.log_error(f"Error shutting down Physics Controller Extension: {e}")
    
    def _force_immediate_initialization(self):
        """Force immediate initialization with multiple retry attempts"""
        try:
            print("=== FORCING IMMEDIATE PHYSICS INITIALIZATION ===")
            self._debug_log("=== FORCING IMMEDIATE PHYSICS INITIALIZATION ===")
            carb.log_info("=== FORCING IMMEDIATE PHYSICS INITIALIZATION ===")
            
            # Try multiple times with small delays
            for attempt in range(5):
                print(f"Initialization attempt {attempt + 1}/5")
                self._debug_log(f"Initialization attempt {attempt + 1}/5")
                carb.log_info(f"Initialization attempt {attempt + 1}/5")
                
                current_stage = self.usd_context.get_stage()
                if current_stage and self.physics_controller:
                    print(f"Attempt {attempt + 1}: Stage found, initializing physics controller")
                    self._debug_log(f"Attempt {attempt + 1}: Stage found, initializing physics controller")
                    carb.log_info(f"Attempt {attempt + 1}: Stage found, initializing physics controller")
                    
                    result = self.physics_controller.initialize()
                    if result:
                        print("Physics controller initialized successfully via forced initialization")
                        self._debug_log("Physics controller initialized successfully via forced initialization")
                        carb.log_info("Physics controller initialized successfully via forced initialization")
                        return True
                    else:
                        print(f"Attempt {attempt + 1}: Physics controller initialization failed")
                        self._debug_log(f"Attempt {attempt + 1}: Physics controller initialization failed")
                        carb.log_warn(f"Attempt {attempt + 1}: Physics controller initialization failed")
                else:
                    print(f"Attempt {attempt + 1}: No stage or physics controller available")
                    self._debug_log(f"Attempt {attempt + 1}: No stage or physics controller available")
                    carb.log_warn(f"Attempt {attempt + 1}: No stage or physics controller available")
                
                # Small delay before next attempt
                import time
                time.sleep(0.1)
            
            print("All forced initialization attempts failed")
            self._debug_log("All forced initialization attempts failed")
            carb.log_warn("All forced initialization attempts failed")
            return False
            
        except Exception as e:
            print(f"Error in forced initialization: {e}")
            self._debug_log(f"Error in forced initialization: {e}")
            carb.log_error(f"Error in forced initialization: {e}")
            return False

    def _delayed_initialization(self, event):
        """Delayed initialization attempt"""
        try:
            current_stage = self.usd_context.get_stage()
            if current_stage and self.physics_controller:
                print("Delayed initialization: Stage found, initializing physics controller")
                self._debug_log("Delayed initialization: Stage found, initializing physics controller")
                result = self.physics_controller.initialize()
                if result:
                    print("Physics controller initialized successfully via delayed initialization")
                    self._debug_log("Physics controller initialized successfully via delayed initialization")
                    # Unsubscribe from update events since we're done
                    import omni.kit.app
                    app = omni.kit.app.get_app()
                    if hasattr(app, 'get_update_event_stream'):
                        update_stream = app.get_update_event_stream()
                        update_stream.remove_subscription("physics_delayed_init")
                else:
                    print("Physics controller delayed initialization failed")
                    self._debug_log("Physics controller delayed initialization failed")
        except Exception as e:
            print(f"Error in delayed initialization: {e}")
            self._debug_log(f"Error in delayed initialization: {e}")
            carb.log_error(f"Error in delayed initialization: {e}")

    def _on_stage_event(self, event):
        """Handle USD stage events"""
        try:
            print(f"Stage event received: {event.type}")
            self._debug_log(f"Stage event received: {event.type}")
            
            if event.type == int(omni.usd.StageEventType.OPENED):
                print("Stage opened - initializing physics controller")
                self._debug_log("Stage opened - initializing physics controller")
                # Stage opened - initialize physics
                if self.physics_controller:
                    print("Initializing physics controller...")
                    self._debug_log("Initializing physics controller...")
                    result = self.physics_controller.initialize()
                    if result:
                        print("Physics controller initialized successfully")
                        self._debug_log("Physics controller initialized successfully")
                    else:
                        print("Physics controller initialization failed")
                        self._debug_log("Physics controller initialization failed")
                else:
                    print("No physics controller available")
                    self._debug_log("No physics controller available")
            elif event.type == int(omni.usd.StageEventType.CLOSED):
                print("Stage closed - cleaning up physics")
                self._debug_log("Stage closed - cleaning up physics")
                # Stage closed - cleanup physics
                if self.physics_controller:
                    self.physics_controller.cleanup()
                    
        except Exception as e:
            print(f"Error handling stage event: {e}")
            self._debug_log(f"Error handling stage event: {e}")
            carb.log_error(f"Error handling stage event: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
            self._debug_log(f"Traceback: {traceback.format_exc()}")
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def get_physics_controller(self):
        """Get the physics controller instance"""
        return self.physics_controller
    
    def get_physics_api(self):
        """Get the physics API instance"""
        return self.physics_api
