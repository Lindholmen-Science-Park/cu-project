"""
USD Physics Controller (orchestrator)

Central coordinator that owns stage, timeline, PhysX, and the player prim.
Delegates movement to MovementManager and timeline/stepping to TimelineManager.
Public API remains stable and is accessed via PhysicsAPI.
"""

import omni.kit.app
import omni.usd
import omni.timeline
import omni.physx
from pxr import Usd, UsdGeom, Gf, Sdf, UsdPhysics
import time
from .movement_direct import apply_move as direct_move
from .movement_physx import apply_move as physx_move, apply_jump as physx_jump
from .movement_manager import MovementManager
from .timeline_manager import TimelineManager
from .collision_manager import CollisionManager

# Try to import character controller
try:
    from .character_controller import CharacterController
    CHARACTER_CONTROLLER_AVAILABLE = True
except ImportError as e:
    CHARACTER_CONTROLLER_AVAILABLE = False
    print(f"! Character controller not available - using fallback approach: {e}")

class PhysicsController:
    """Minimal USD Physics Controller using timeline-driven approach"""
    
    def __init__(self):
        self.stage = None
        self.player_prim = None
        self.body_prim = None
        
        # Physics parameters
        self.gravity = -9.81  # m/s²
        self.jump_velocity = 15.0  # m/s
        self.movement_speed = 20.0  # m/s
        
        # Physics state
        self.physics_enabled = False
        self._physics_requested = False
        
        # Timeline interface
        self.timeline = None
        
        # PhysX interface
        self.physx_interface = None
        
        # Timeline-PhysX bridge subscriptions
        self._timeline_events = None
        self._sub_timeline = None
        self._sub_physx = None
        
        # Character controller (if available)
        self.character_controller = None
        if CHARACTER_CONTROLLER_AVAILABLE:
            try:
                self.character_controller = CharacterController()
            except Exception as e:
                print(f"⚠️ Failed to create character controller: {e}")
                self.character_controller = None
        # Movement manager delegates routing; preserves existing behavior
        self._movement_manager = MovementManager(self)
        # Timeline manager encapsulates timeline/physx stepping; behavior preserved
        self._timeline_manager = TimelineManager(self)
        # Collision manager encapsulates collision discovery/configuration
        self._collision_manager = CollisionManager(self)
        
    def initialize(self):
        """Initialize using minimal Kit approach"""
        try:
            # Check if already initialized to prevent multiple initializations
            if self.physics_enabled:
                print("🔧 Physics already initialized - skipping")
                return True
                
            print("=== INITIALIZING USD PHYSICS (MINIMAL KIT APPROACH) ===")
            
            # Get USD stage
            usd_context = omni.usd.get_context()
            self.stage = usd_context.get_stage()
            
            if not self.stage:
                print("❌ No USD stage available")
                return False
            
            print(f"✅ USD stage found: {self.stage}")
            
            # Get timeline interface
            self.timeline = omni.timeline.get_timeline_interface()
            if not self.timeline:
                print("❌ Timeline interface not available")
                return False
            
            print("✅ Timeline interface found")
            
            # Get timeline events for proper PhysX integration
            self._timeline_events = self.timeline.get_timeline_event_stream()
            if not self._timeline_events:
                print("❌ Timeline events not available")
                return False
            
            print("✅ Timeline events found")
            
            # Get PhysX interface
            self.physx_interface = omni.physx.get_physx_interface()
            if not self.physx_interface:
                print("❌ PhysX interface not available")
                return False
            
            print("✅ PhysX interface found")
            # Bind timeline manager interfaces once timeline/events/physx are available
            try:
                self._timeline_manager.bind_interfaces(self.timeline, self._timeline_events, self.physx_interface)
            except Exception:
                pass
            
            # Find player prim
            self.player_prim = self._find_player_prim()
            if not self.player_prim:
                print("❌ Player prim not found")
                return False
            
            print(f"✅ Player prim found: {self.player_prim.GetPath()}")
            
            # Setup USD Physics
            if self._setup_usd_physics():
                print("✅ USD Physics setup completed")
                
                # Verify terrain collision configuration during initialization
                self._collision_manager.verify_terrain_collision()
                
                return True
            else:
                print("❌ Failed to setup USD Physics")
                return False
                
        except Exception as e:
            print(f"❌ Error initializing USD Physics: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _find_player_prim(self):
        """Find the player prim in the stage"""
        stage = self.stage
        if stage is None:
            return None
        possible_paths = [
            "/World/Player",
            "/main_scene/Player", 
            "/Player",
            "/World/main_scene/Player"
        ]
        
        for path in possible_paths:
            prim = stage.GetPrimAtPath(path)
            if prim and prim.IsValid():
                print(f"✅ Found player at: {path}")
                return prim
        
        print("❌ Player prim not found in stage")
        return None
    
    def _find_player_collision_prim(self):
        """Find the player collision capsule prim for physics"""
        if not self.player_prim:
            return None
        stage = self.stage
        if stage is None:
            return None
            
        # Try to find the collision capsule
        collision_paths = [
            f"{self.player_prim.GetPath()}/model/collision_capsule",
            f"{self.player_prim.GetPath()}/model/player_model/collision_capsule",
            f"{self.player_prim.GetPath()}/collision_capsule"
        ]
        
        for path in collision_paths:
            prim = stage.GetPrimAtPath(path)
            if prim and prim.IsValid():
                print(f"✅ Found player collision capsule at: {path}")
                return prim
        
        print("❌ Player collision capsule not found")
        return None
    
    def _setup_usd_physics(self):
        """Setup USD Physics using standard Kit approach"""
        try:
            
            # Ensure we have the collision prim (for shape), but use Player as the rigid body
            collision_prim = self._find_player_collision_prim()
            if not collision_prim:
                print("❌ No collision geometry found for player - physics won't work!")
                return False
            
            # The rigid body should be the Player Xform
            self.body_prim = self.player_prim
            
            # Apply CollisionAPI on the collision prim
            coll_api = UsdPhysics.CollisionAPI.Apply(collision_prim)
            if coll_api:
                print("✅ CollisionAPI applied on collision prim")
            
            # Apply RigidBodyAPI on Player
            rigid_body_api = UsdPhysics.RigidBodyAPI.Apply(self.body_prim)
            if not rigid_body_api:
                print("❌ Failed to apply RigidBodyAPI to Player")
                return False
            print("✅ RigidBodyAPI applied to Player")
            
            # Enable and configure
            rigid_body_api.CreateRigidBodyEnabledAttr().Set(True)
            rigid_body_api.CreateKinematicEnabledAttr().Set(False)  # Dynamic body for gravity response
            rigid_body_api.CreateStartsAsleepAttr().Set(False)
            print("✅ Rigid body enabled, kinematic=False, startsAsleep=False")
            
            # Mass/Material on Player
            mass_api = UsdPhysics.MassAPI.Apply(self.body_prim)
            if mass_api:
                mass_api.CreateMassAttr().Set(70.0)
                print("✅ MassAPI applied (70kg)")
            
            material_api = UsdPhysics.MaterialAPI.Apply(self.body_prim)
            if material_api:
                material_api.CreateStaticFrictionAttr().Set(0.5)
                material_api.CreateDynamicFrictionAttr().Set(0.5)
                material_api.CreateRestitutionAttr().Set(0.1)
                print("✅ MaterialAPI applied (friction: 0.5, restitution: 0.1)")
            
            # Hybrid approach - dynamic body with rotation constraints for FPS movement
            print("✅ Hybrid approach - dynamic body with rotation constraints")
            
            # Add rotation constraints to prevent rolling
            try:
                rigid_body_api.CreateAngularVelocityAttr().Set((0, 0, 0))  # Lock rotation
                print("✅ Angular velocity locked to prevent rolling")
            except Exception as e:
                print(f"⚠️ Could not set angular velocity: {e}")
            
            # Try to add angular damping (if available)
            try:
                # Note: CreateAngularDampingAttr might not exist in all USD Physics versions
                if hasattr(rigid_body_api, 'CreateAngularDampingAttr'):
                    rigid_body_api.CreateAngularDampingAttr().Set(1.0)  # High damping
                    print("✅ Angular damping set to prevent rolling")
                else:
                    print("⚠️ Angular damping not available in this USD Physics version")
            except Exception as e:
                print(f"⚠️ Could not set angular damping: {e}")
            
            # Debug: Check what collision shape is actually being used
            if self.body_prim:
                collision_prim = self.stage.GetPrimAtPath(f"{self.body_prim.GetPath()}/model/collision_capsule")
                if collision_prim:
                    print(f"🔧 Collision prim type: {collision_prim.GetTypeName()}")
                    if collision_prim.IsA(UsdGeom.Cube):
                        print("✅ Using Cube collision shape")
                        # Check if the cube has the right dimensions
                        if hasattr(collision_prim, 'GetSizeAttr'):
                            size_attr = collision_prim.GetSizeAttr()
                            if size_attr:
                                size = size_attr.Get()
                                print(f"🔧 Cube size: {size}")
                        if hasattr(collision_prim, 'GetHeightAttr'):
                            height_attr = collision_prim.GetHeightAttr()
                            if height_attr:
                                height = height_attr.Get()
                                print(f"🔧 Cube height: {height}")
                    elif collision_prim.IsA(UsdGeom.Capsule):
                        print("⚠️ Still using Capsule collision shape - box change not applied")
                    else:
                        print(f"🔧 Unknown collision shape: {collision_prim.GetTypeName()}")
                else:
                    print("❌ Collision prim not found")
            
            return True
            
        except Exception as e:
            print(f"❌ Error setting up USD Physics: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def apply_movement(self, direction, speed_multiplier=1.0):
        """Apply movement: delegate to movement manager (behavior preserved)."""
        self._movement_manager.apply_movement(direction, speed_multiplier)
    
    def initialize_physics_manually(self):
        """Manually initialize physics (for button control)"""
        try:
            print("🔧 Manually initializing physics...")
            if self.initialize():
                print("✅ Physics initialized manually")
                
                # Try to initialize character controller if available
                if self.character_controller:
                    print("🔧 Initializing character controller...")
                    try:
                        if self.character_controller.initialize():
                            print("✅ Character controller initialized successfully")
                        else:
                            print("⚠️ Character controller initialization failed - using fallback approach")
                            self.character_controller = None
                    except Exception as e:
                        print(f"⚠️ Character controller initialization error: {e} - using fallback approach")
                        self.character_controller = None
                
                return True
            else:
                print("❌ Failed to initialize physics manually")
                return False
        except Exception as e:
            print(f"❌ Error initializing physics manually: {e}")
            return False
    
    def _apply_direct_movement(self, direction, speed_multiplier):
        """Apply movement using direct position manipulation (pre-physics only)."""
        try:
            if not self.player_prim:
                print("❌ Player prim not found for direct movement")
                return
            
            direct_move(self.player_prim, direction, self.movement_speed, 1.0/60.0, speed_multiplier)
            print("✅ Direct position movement applied")
            
        except Exception as e:
            print(f"❌ Error applying direct movement: {e}")
    
    def _apply_direct_jump(self):
        """Apply jump using direct position manipulation (when physics is stopped)"""
        try:
            if not self.player_prim:
                print("❌ Player prim not found for direct jump")
                return
            
            # Get current position
            import omni.usd
            from pxr import UsdGeom
            xform = UsdGeom.Xformable(self.player_prim)
            translate_op = xform.GetTranslateOp()
            if translate_op:
                current_pos = translate_op.Get()
                # Apply jump by moving up (jump_velocity is a float, not a tuple)
                jump_height = 50.0  # Fixed jump height for direct movement
                new_pos = (current_pos[0], current_pos[1] + jump_height, current_pos[2])
                translate_op.Set(new_pos)
                print("✅ Direct jump applied (position moved up)")
            else:
                print("❌ No translate operation found for direct jump")
            
        except Exception as e:
            print(f"❌ Error applying direct jump: {e}")
    
    def _reset_character_position(self):
        """Reset character to safe position when physics is stopped"""
        try:
            if not self.player_prim:
                print("❌ Player prim not found for position reset")
                return
            
            # Get the original position from the USD file
            from pxr import UsdGeom
            xform = UsdGeom.Xformable(self.player_prim)
            translate_op = xform.GetTranslateOp()
            
            if translate_op:
                # Reset to a safe ground level position
                # You can adjust these coordinates as needed
                safe_position = (409026.5102730202, 1000.0, 217958.96407847072)  # Above ground level
                translate_op.Set(safe_position)
                print("✅ Character position reset to safe location")
            else:
                print("❌ No translate operation found for position reset")
                
        except Exception as e:
            print(f"❌ Error resetting character position: {e}")
    
    def _apply_usd_physics_movement(self, direction, speed_multiplier):
        """Apply movement using Character Controller approach"""
        try:
            stage = self.stage
            if stage is None:
                print("❌ No USD stage for physics movement")
                return
            # Use Player prim for movement
            target_prim = self.player_prim
            if not target_prim:
                print("❌ No Player prim for physics movement")
                return
            
            rigid_body_api = UsdPhysics.RigidBodyAPI.Get(stage, target_prim.GetPath())
            if not rigid_body_api:
                print("❌ RigidBodyAPI not found on Player")
                return
            
            # Check if this is a kinematic body (character controller)
            is_kinematic = rigid_body_api.GetKinematicEnabledAttr().Get()
            
            if is_kinematic:
                # Character Controller: Use direct position control for smooth FPS movement
                print("🔧 Character controller - using direct position movement")
                self._apply_direct_movement(direction, speed_multiplier)
            else:
                # Dynamic body: Use physics velocity control with rotation constraints
                print("🔧 Dynamic body - using physics velocity control with rotation constraints")
                timeline = self.timeline
                if timeline is None:
                    print("❌ Timeline interface not available")
                    return
                if not timeline.is_playing():
                    print("⚠️ Timeline not playing - starting timeline (movement)")
                    timeline.play()
                    time.sleep(0.05)
                
                # Apply movement with rotation constraints
                self._apply_physics_movement_with_constraints(target_prim, direction, speed_multiplier)
                print("✅ USD Physics velocity set with rotation constraints")
            
        except Exception as e:
            print(f"❌ Error applying USD Physics movement: {e}")
    
    def _apply_physics_movement_with_constraints(self, target_prim, direction, speed_multiplier):
        """Apply physics movement with rotation constraints to prevent rolling"""
        try:
            stage = self.stage
            if stage is None:
                print("❌ No USD stage for physics movement with constraints")
                return
            # Apply movement using physics velocity
            physx_move(stage, target_prim, direction, self.movement_speed, speed_multiplier)
            
            # Constantly lock rotation to prevent rolling
            rigid_body_api = UsdPhysics.RigidBodyAPI.Get(stage, target_prim.GetPath())
            if rigid_body_api:
                try:
                    # Lock angular velocity to prevent rolling
                    rigid_body_api.CreateAngularVelocityAttr().Set((0, 0, 0))
                except Exception as e:
                    print(f"⚠️ Could not lock angular velocity: {e}")
            
        except Exception as e:
            print(f"❌ Error applying physics movement with constraints: {e}")
    
    def apply_jump(self):
        """Apply jump: delegate to movement manager (behavior preserved)."""
        self._movement_manager.apply_jump()
    
    def start_physics_simulation(self):
        """Start physics simulation using character controller > timeline-driven approach"""
        try:
            print("🔧 Starting physics simulation (character controller > timeline-driven approach)")
            self._physics_requested = True
            self.physics_enabled = True  # Set physics as enabled when starting simulation
            
            # Try character controller first if available
            if self.character_controller:
                print("🔧 Attempting character controller physics simulation...")
                if self.character_controller.start_physics_simulation():
                    print("✅ Character controller physics simulation started successfully")
                    return True
                else:
                    print("⚠️ Character controller physics simulation failed - using fallback approach")
            
            # Fallback to timeline-driven approach
            
            # Setup timeline-PhysX bridge
            if self._setup_timeline_physx_bridge():
                # Delegate timeline configuration & play to TimelineManager
                return self._timeline_manager.configure_and_play(self.stage)
            else:
                print("❌ Failed to setup timeline-PhysX bridge")
                return False
                
        except Exception as e:
            print(f"❌ Error starting physics simulation: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _setup_timeline_physx_bridge(self):
        """Setup timeline-PhysX bridge for proper integration (delegated)."""
        return self._timeline_manager.setup_bridge()
    
    # --- helpers to be robust across enum/payload variants ---
    def _is(self, event, name: str) -> bool:
        import omni.timeline as tl
        et = getattr(tl.TimelineEventType, name, None)
        if et is None:
            return False
        val = getattr(et, "value", et)  # handle int-valued enums
        return event.type == val

    def _dt_from(self, event) -> float:
        # newer builds: event.payload.get("dt"); older: event.data (float)
        try:
            payload = getattr(event, "payload", None) or {}
            return float(payload.get("dt", 0.0))
        except Exception:
            try:
                return float(getattr(event, "data", 0.0))
            except Exception:
                return 0.0
    
    def _on_timeline_event(self, event):
        """Delegate to TimelineManager for timeline event handling."""
        return self._timeline_manager._on_timeline_event(event)
    
    def _on_physx_step(self, dt):
        """Delegate to TimelineManager for PhysX step handling."""
        return self._timeline_manager._on_physx_step(dt)
    
    # Collision and physics-scene verification moved to CollisionManager

    def _verify_terrain_collision(self):
        """Dynamic collision discovery for complex USD structures"""
        try:
            print("🔧 Dynamic collision discovery for complex USD structures...")
            
            # Find physics scene dynamically
            physics_scene_prim = self._find_physics_scene()
            if not physics_scene_prim:
                print("❌ No physics scene found")
                return
            
            print(f"✅ Physics scene found at: {physics_scene_prim.GetPath()}")
            
            # Discover all collision objects dynamically
            collision_objects = self._discover_collision_objects()
            print(f"🔧 Found {len(collision_objects)} potential collision objects")
            
            # Configure collision objects for physics
            configured_count = 0
            for obj_path, obj_prim in collision_objects.items():
                if self._configure_collision_object(obj_prim, physics_scene_prim):
                    configured_count += 1
                else:
                    print(f"⚠️ Failed to configure collision object: {obj_path}")
            
            print(f"✅ Successfully configured {configured_count}/{len(collision_objects)} collision objects")
            
        except Exception as e:
            print(f"❌ Error in dynamic collision discovery: {e}")
    
    def _find_physics_scene(self):
        """Dynamically find physics scene in the USD stage"""
        try:
            stage = self.stage
            if stage is None:
                return None
            # Search for physics scene recursively
            def find_physics_scene_recursive(prim, depth=0):
                if depth > 10:  # Limit recursion depth
                    return None
                
                # Check if this prim is a physics scene
                if prim.GetTypeName() == "PhysicsScene":
                    return prim
                
                # Search children
                for child in prim.GetChildren():
                    result = find_physics_scene_recursive(child, depth + 1)
                    if result:
                        return result
                
                return None
            
            # Start from root
            root_prim = stage.GetPseudoRoot()
            return find_physics_scene_recursive(root_prim)
            
        except Exception as e:
            print(f"❌ Error finding physics scene: {e}")
            return None
    

    def _on_update(self, event):
        """Delegate to TimelineManager for app update handling."""
        return self._timeline_manager._on_update(event)

    def stop_physics_simulation(self):
        """Stop physics simulation"""
        try:
            print("🔧 Stopping physics simulation")
            
            self._physics_requested = False
            self.physics_enabled = False
            
            # Stop timeline via manager
            self._timeline_manager.stop_all()
            
            # (subscriptions cleaned by manager)
            
            # Reset character to safe position and disable physics
            self._reset_character_position()
            
            # Force disable all physics interfaces
            if self.physx_interface:
                try:
                    # Try to stop PhysX simulation
                    if hasattr(self.physx_interface, 'stop_simulation'):
                        self.physx_interface.stop_simulation()
                        print("🔧 PhysX simulation stopped")
                except Exception as e:
                    print(f"⚠️ Could not stop PhysX simulation: {e}")
            
            # Clear all physics state
            self._physics_requested = False
            self.physics_enabled = False
            
            # Force reset all physics interfaces
            self.physx_interface = None
            self.timeline = None
            self.stage = None
            self.player_prim = None
            
            print("✅ Physics simulation stopped successfully")
            return True
        except Exception as e:
            print(f"❌ Error stopping physics simulation: {e}")
            return False
    
    def is_initialized(self):
        """Check if physics controller is initialized"""
        # Only return True if physics is explicitly enabled and PhysX is running
        phys = self.physx_interface
        return self.physics_enabled and phys is not None and phys.is_running()
    
    def setup_physics_for_viewer(self):
        """Set up physics for viewer (automatic)"""
        print("Setting up physics for viewer")
        
        if not self.initialize():
            print("❌ Failed to initialize physics")
            return False
        
        if not self.start_physics_simulation():
            print("❌ Failed to start physics simulation")
            return False
        
        print("✅ Physics for viewer setup complete")
        return True
    
    def setup_physics_for_composer(self):
        """Set up physics for composer (manual play button)"""
        print("Setting up physics for composer")
        return self.initialize()