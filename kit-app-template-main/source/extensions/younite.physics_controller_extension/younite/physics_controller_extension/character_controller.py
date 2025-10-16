"""
CharacterController (optional CCT)

Wraps `omni.physx.cct` character controller when available to provide FPS-style
kinematic control. Used by PhysicsController when CCT is present; otherwise the
system falls back to direct/PhysX drivers.
"""

import omni.kit.app
import omni.timeline
import carb


class CharacterController:
    """Character controller using USD Composer's built-in character controller system."""
    
    def __init__(self):
        self.character_controller_interface = None
        self.physx_interface = None
        self.timeline = None
        self.character_controller = None
        self.is_initialized = False
        
        # Character controller settings
        self.character_path = "/main_scene/Player"
        self.capsule_height = 1.8
        self.capsule_radius = 0.4
        self.step_height = 0.3
        self.slope_limit = 45.0
        self.skin_width = 0.01
        
        # Movement settings
        self.move_speed = 5.0
        self.jump_force = 8.0
        self.gravity_scale = 1.0
        
        # State
        self.is_grounded = False
        self.velocity = [0.0, 0.0, 0.0]
        
    def initialize(self):
        """Initialize the character controller system."""
        try:
            print("🔧 Initializing character controller system...")
            
            # Lazy import of PhysX modules to avoid startup import errors
            try:
                from omni.physx import get_physx_interface
                from omni.physx.cct import get_character_controller_interface
            except ImportError as e:
                print(f"⚠️ PhysX character controller modules not available: {e}")
                return False
            
            # Get interfaces
            self.character_controller_interface = get_character_controller_interface()
            self.physx_interface = get_physx_interface()
            self.timeline = omni.timeline.get_timeline_interface()
            
            if not self.character_controller_interface:
                print("❌ Character controller interface not available")
                return False
                
            if not self.physx_interface:
                print("❌ PhysX interface not available")
                return False
                
            if not self.timeline:
                print("❌ Timeline interface not available")
                return False
            
            print("✅ Character controller interfaces found")
            
            # Create character controller
            self._create_character_controller()
            
            self.is_initialized = True
            print("✅ Character controller initialized successfully")
            return True
            
        except Exception as e:
            print(f"❌ Error initializing character controller: {e}")
            return False
    
    def _create_character_controller(self):
        """Create the character controller for the player."""
        try:
            print("🔧 Creating character controller...")
            
            # Check if character controller interface has the methods we need
            if hasattr(self.character_controller_interface, 'create_character_controller'):
                # Create character controller with capsule shape
                self.character_controller = self.character_controller_interface.create_character_controller(
                    path=self.character_path,
                    height=self.capsule_height,
                    radius=self.capsule_radius,
                    step_height=self.step_height,
                    slope_limit=self.slope_limit,
                    skin_width=self.skin_width
                )
                print("✅ Character controller created successfully")
            else:
                print("⚠️ Character controller interface doesn't support create_character_controller")
                # Try alternative approach
                self._create_character_controller_alternative()
                
        except Exception as e:
            print(f"⚠️ Error creating character controller: {e}")
            # Try alternative approach
            self._create_character_controller_alternative()
    
    def _create_character_controller_alternative(self):
        """Alternative approach to create character controller."""
        try:
            print("🔧 Trying alternative character controller creation...")
            
            # Try to get existing character controller
            if hasattr(self.character_controller_interface, 'get_character_controller'):
                self.character_controller = self.character_controller_interface.get_character_controller(self.character_path)
                if self.character_controller:
                    print("✅ Found existing character controller")
                else:
                    print("⚠️ No existing character controller found")
            
            # Try to create via PhysX interface
            if not self.character_controller and hasattr(self.physx_interface, 'create_character_controller'):
                self.character_controller = self.physx_interface.create_character_controller(
                    self.character_path,
                    height=self.capsule_height,
                    radius=self.capsule_radius
                )
                print("✅ Character controller created via PhysX interface")
                
        except Exception as e:
            print(f"⚠️ Alternative character controller creation failed: {e}")
    
    def start_physics_simulation(self):
        """Start physics simulation with character controller."""
        try:
            print("🔧 Starting physics simulation with character controller...")
            
            if not self.is_initialized:
                print("❌ Character controller not initialized")
                return False
            
            # Start PhysX simulation
            if hasattr(self.physx_interface, 'start_simulation'):
                self.physx_interface.start_simulation()
                print("✅ PhysX simulation started")
            
            # Start timeline
            if hasattr(self.timeline, 'play'):
                self.timeline.play()
                print("✅ Timeline started")
            
            print("✅ Physics simulation with character controller started successfully")
            return True
            
        except Exception as e:
            print(f"❌ Error starting physics simulation: {e}")
            return False
    
    def stop_physics_simulation(self):
        """Stop physics simulation."""
        try:
            print("🔧 Stopping physics simulation...")
            
            # Stop PhysX simulation
            if hasattr(self.physx_interface, 'stop_simulation'):
                self.physx_interface.stop_simulation()
                print("✅ PhysX simulation stopped")
            
            # Stop timeline
            if hasattr(self.timeline, 'stop'):
                self.timeline.stop()
                print("✅ Timeline stopped")
            
            print("✅ Physics simulation stopped successfully")
            return True
            
        except Exception as e:
            print(f"❌ Error stopping physics simulation: {e}")
            return False
    
    def apply_movement(self, movement_vector):
        """Apply movement to the character controller."""
        try:
            if not self.character_controller:
                print("⚠️ Character controller not available")
                return False
            
            # Scale movement by speed
            scaled_movement = [
                movement_vector[0] * self.move_speed,
                movement_vector[1] * self.move_speed,
                movement_vector[2] * self.move_speed
            ]
            
            # Apply movement to character controller
            if hasattr(self.character_controller, 'move'):
                self.character_controller.move(scaled_movement)
                print(f"🔧 Character controller moved: {scaled_movement}")
                return True
            elif hasattr(self.character_controller_interface, 'move_character'):
                self.character_controller_interface.move_character(self.character_path, scaled_movement)
                print(f"🔧 Character moved via interface: {scaled_movement}")
                return True
            else:
                print("⚠️ No movement method available on character controller")
                return False
                
        except Exception as e:
            print(f"❌ Error applying movement: {e}")
            return False
    
    def apply_jump(self):
        """Apply jump to the character controller."""
        try:
            if not self.character_controller:
                print("⚠️ Character controller not available")
                return False
            
            # Apply jump to character controller
            if hasattr(self.character_controller, 'jump'):
                self.character_controller.jump(self.jump_force)
                print(f"🔧 Character controller jumped with force: {self.jump_force}")
                return True
            elif hasattr(self.character_controller_interface, 'jump_character'):
                self.character_controller_interface.jump_character(self.character_path, self.jump_force)
                print(f"🔧 Character jumped via interface with force: {self.jump_force}")
                return True
            else:
                print("⚠️ No jump method available on character controller")
                return False
                
        except Exception as e:
            print(f"❌ Error applying jump: {e}")
            return False
    
    def is_physics_initialized(self):
        """Check if physics is initialized and running."""
        try:
            if not self.is_initialized:
                return False
            
            # Check if PhysX is running
            if hasattr(self.physx_interface, 'is_running'):
                return self.physx_interface.is_running()
            
            # Check if timeline is playing
            if hasattr(self.timeline, 'is_playing'):
                return self.timeline.is_playing()
            
            return False
            
        except Exception as e:
            print(f"❌ Error checking physics initialization: {e}")
            return False
    
    def get_character_position(self):
        """Get the current position of the character."""
        try:
            if not self.character_controller:
                return [0.0, 0.0, 0.0]
            
            # Get position from character controller
            if hasattr(self.character_controller, 'get_position'):
                return self.character_controller.get_position()
            elif hasattr(self.character_controller_interface, 'get_character_position'):
                return self.character_controller_interface.get_character_position(self.character_path)
            else:
                print("⚠️ No position method available on character controller")
                return [0.0, 0.0, 0.0]
                
        except Exception as e:
            print(f"❌ Error getting character position: {e}")
            return [0.0, 0.0, 0.0]
    
    def is_character_grounded(self):
        """Check if the character is grounded."""
        try:
            if not self.character_controller:
                return False
            
            # Check if character is grounded
            if hasattr(self.character_controller, 'is_grounded'):
                return self.character_controller.is_grounded()
            elif hasattr(self.character_controller_interface, 'is_character_grounded'):
                return self.character_controller_interface.is_character_grounded(self.character_path)
            else:
                print("⚠️ No grounded check method available on character controller")
                return False
                
        except Exception as e:
            print(f"❌ Error checking if character is grounded: {e}")
            return False
