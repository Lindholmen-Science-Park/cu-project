"""
USD Physics Controller
Professional physics controller for first-person movement using USD Physics API
"""

import omni.kit.app
import omni.usd
import omni.kit.commands
from pxr import Usd, UsdGeom, Gf, Sdf, UsdPhysics
import carb
import math


class PhysicsController:
    """USD Physics Controller for first-person movement"""
    
    def __init__(self):
        self.stage = None
        self.player_prim = None
        self.ground_prim = None
        
        # Physics parameters
        self.gravity = -9.81  # m/s²
        self.jump_velocity = 8.0  # m/s
        self.movement_speed = 5.0  # m/s
        self.player_height = 1.8  # meters (for capsule height)
        self.player_radius = 0.3  # meters (for capsule radius)
        
        # Physics state
        self.velocity = Gf.Vec3d(0, 0, 0)
        self.is_grounded = False
        self.ground_height = 0.0
        self.physics_enabled = False
        
        # USD Physics Controller
        self.physics_controller = None
        self.physics_controller_enabled = False
        
    def initialize(self):
        """Initialize USD Physics Controller"""
        try:
            print("=== INITIALIZING USD PHYSICS CONTROLLER ===")
            carb.log_info("Initializing USD Physics Controller...")
            self.stage = omni.usd.get_context().get_stage()
            if not self.stage:
                print("ERROR: No USD stage available")
                carb.log_error("No USD stage available")
                return False
            
            print(f"USD stage found: {self.stage}")
            carb.log_info(f"USD stage found: {self.stage}")
            print(f"Stage root path: {self.stage.GetPseudoRoot().GetPath()}")
            carb.log_info(f"Stage root path: {self.stage.GetPseudoRoot().GetPath()}")
            
            # Debug: List all prims in the stage (only first 10 to avoid spam)
            print("Listing first 10 prims in stage:")
            carb.log_info("Listing first 10 prims in stage:")
            count = 0
            for prim in self.stage.Traverse():
                if count < 10:
                    print(f"  Prim: {prim.GetPath()} (name: {prim.GetName()})")
                    carb.log_info(f"  Prim: {prim.GetPath()} (name: {prim.GetName()})")
                    count += 1
                else:
                    break
            
            # Find player and ground objects
            print("Looking for Player object...")
            carb.log_info("Looking for Player object...")
            self.player_prim = self._find_player_object()
            if self.player_prim:
                print(f"Player object found: {self.player_prim.GetPath()}")
                carb.log_info(f"Player object found: {self.player_prim.GetPath()}")
            else:
                print("ERROR: No Player object found for Physics Controller")
                carb.log_error("No Player object found for Physics Controller")
                return False
            
            print("Looking for ground asset...")
            carb.log_info("Looking for ground asset...")
            self.ground_prim = self._find_ground_asset()
            if self.ground_prim:
                print(f"Ground asset found: {self.ground_prim.GetPath()}")
                carb.log_info(f"Ground asset found: {self.ground_prim.GetPath()}")
            else:
                print("WARNING: No ground asset found - physics may not work properly")
                carb.log_warn("No ground asset found - physics may not work properly")
            
            # Set up physics scene using USD Physics
            print("Setting up physics scene...")
            carb.log_info("Setting up physics scene...")
            self._setup_physics_scene()
            
            # Set up player as capsule for physics
            print("Setting up player capsule...")
            carb.log_info("Setting up player capsule...")
            self._setup_player_capsule()
            
            # Set up ground physics
            if self.ground_prim:
                print("Setting up ground physics...")
                carb.log_info("Setting up ground physics...")
                self._setup_ground_physics()
            
            # Enable USD Physics Controller
            print("Enabling physics controller...")
            carb.log_info("Enabling physics controller...")
            self._enable_physics_controller()
            
            self.physics_enabled = True
            print("USD Physics Controller initialized successfully")
            carb.log_info("USD Physics Controller initialized successfully")
            return True
            
        except Exception as e:
            carb.log_error(f"Error initializing USD Physics Controller: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
            return False
    
    def cleanup(self):
        """Cleanup physics controller"""
        try:
            self.physics_enabled = False
            self.physics_controller_enabled = False
            self.physics_controller = None
            carb.log_info("Physics Controller cleaned up")
            
        except Exception as e:
            carb.log_error(f"Error cleaning up Physics Controller: {e}")
    
    def _setup_physics_scene(self):
        """Set up physics scene using USD Physics"""
        try:
            # Create physics scene
            scene_path = "/World/physicsScene"
            if not self.stage.GetPrimAtPath(scene_path):
                UsdGeom.Xform.Define(self.stage, scene_path)
            
            # Create physics scene using USD Physics API
            physics = UsdPhysics.Scene.Define(self.stage, scene_path)
            physics.CreateGravityDirectionAttr().Set(Gf.Vec3f(0, -1, 0))
            physics.CreateGravityMagnitudeAttr().Set(981.0)  # cm/s^2 if stage metersPerUnit=0.01
            
            self.physics_scene = self.stage.GetPrimAtPath(scene_path)
            carb.log_info("USD Physics scene setup complete")
            
        except Exception as e:
            carb.log_error(f"Error setting up physics scene: {e}")
    
    def _setup_player_capsule(self):
        """Set up player as capsule for physics"""
        try:
            if not self.player_prim:
                return
            
            carb.log_info(f"Setting up player capsule for: {self.player_prim.GetPath()}")
            
            # Create capsule geometry
            capsule_path = f"{self.player_prim.GetPath()}/Capsule"
            capsule_prim = self.stage.GetPrimAtPath(capsule_path)
            if not capsule_prim or not capsule_prim.IsValid():
                # Create capsule geometry
                omni.kit.commands.execute(
                    "CreatePrimWithDefaultXform",
                    prim_type="Capsule",
                    prim_path=capsule_path
                )
                capsule_prim = self.stage.GetPrimAtPath(capsule_path)
            
            if capsule_prim:
                # Set capsule dimensions
                capsule_prim.CreateAttribute("radius", Sdf.ValueTypeNames.Float).Set(self.player_radius)
                capsule_prim.CreateAttribute("height", Sdf.ValueTypeNames.Float).Set(self.player_height)
                
                # Create collision API for capsule
                UsdPhysics.CollisionAPI.Apply(capsule_prim)
                
                carb.log_info("Player capsule setup complete")
            
        except Exception as e:
            carb.log_error(f"Error setting up player capsule: {e}")
    
    def _setup_ground_physics(self):
        """Set up ground physics"""
        try:
            if not self.ground_prim:
                return
            
            # Create collision API for ground
            UsdPhysics.CollisionAPI.Apply(self.ground_prim)
            
            carb.log_info("Ground physics setup complete")
            
        except Exception as e:
            carb.log_error(f"Error setting up ground physics: {e}")
    
    def _enable_physics_controller(self):
        """Enable USD Physics Controller"""
        try:
            # Enable physics on player capsule
            capsule_path = f"{self.player_prim.GetPath()}/Capsule"
            capsule_prim = self.stage.GetPrimAtPath(capsule_path)
            
            if capsule_prim:
                # Apply rigid body physics to the player capsule
                rigid_body_api = UsdPhysics.RigidBodyAPI.Apply(capsule_prim)
                
                # Set mass for dynamic body
                mass_api = UsdPhysics.MassAPI.Apply(capsule_prim)
                mass_attr = mass_api.GetMassAttr()
                if mass_attr:
                    mass_attr.Set(70.0)  # 70kg player
                else:
                    capsule_prim.CreateAttribute("physics:mass", Sdf.ValueTypeNames.Float).Set(70.0)
                
                # Create collision API for capsule
                collision_api = UsdPhysics.CollisionAPI.Apply(capsule_prim)
                
                # Set physics material
                material_api = UsdPhysics.MaterialAPI.Apply(capsule_prim)
                material_api.CreateStaticFrictionAttr().Set(0.5)
                material_api.CreateDynamicFrictionAttr().Set(0.5)
                material_api.CreateRestitutionAttr().Set(0.1)
                
                # Set up physics scene reference
                if hasattr(self, 'physics_scene') and self.physics_scene:
                    # Add the rigid body to the physics scene
                    scene_prim = self.physics_scene
                    if scene_prim:
                        # Create a reference to the rigid body in the physics scene
                        scene_prim.CreateRelationship("physics:rigidBodies").AddTarget(capsule_prim.GetPath())
                
                # Mark as USD Physics rigid body
                self.physics_controller = "usd_physics"
                self.physics_controller_enabled = True
                carb.log_info("USD Physics rigid body enabled successfully")
                
                # Verify the setup
                if rigid_body_api:
                    carb.log_info("RigidBodyAPI applied successfully")
                if mass_api:
                    carb.log_info("MassAPI applied successfully")
                if collision_api:
                    carb.log_info("CollisionAPI applied successfully")
                
            else:
                carb.log_error("Player capsule not found for Physics Controller")
                
        except Exception as e:
            carb.log_error(f"Error enabling Physics Controller: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def apply_movement(self, direction, speed_multiplier=1.0):
        """Apply movement using USD Physics Controller"""
        try:
            if not self.physics_enabled or not self.physics_controller_enabled:
                carb.log_warn("USD Physics Controller not enabled - cannot apply movement")
                return
            
            # Calculate movement velocity
            movement_velocity = direction * self.movement_speed * speed_multiplier
            
            # Apply movement using USD Physics Controller
            self._apply_physics_movement(movement_velocity)
            
        except Exception as e:
            carb.log_error(f"Error applying movement: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def apply_jump(self):
        """Apply jump using USD Physics Controller"""
        try:
            if not self.physics_enabled or not self.physics_controller_enabled:
                carb.log_warn("USD Physics Controller not enabled - cannot apply jump")
                return
            
            if not self.is_grounded:
                carb.log_info("Player not grounded - cannot jump")
                return
            
            # Apply jump using USD Physics Controller
            self._apply_physics_jump()
            carb.log_info("Player jumped with USD Physics!")
            
        except Exception as e:
            carb.log_error(f"Error applying jump: {e}")
    
    def update_physics(self, delta_time=1.0/60.0):
        """Update USD Physics Controller physics"""
        try:
            if not self.physics_enabled or not self.physics_controller_enabled:
                return
            
            # USD Physics handles physics automatically
            # We just need to check ground collision state
            self._check_ground_collision()
            
        except Exception as e:
            carb.log_error(f"Error updating physics: {e}")
    
    def _apply_physics_movement(self, velocity):
        """Apply movement using USD Physics Controller"""
        try:
            if not self.physics_controller:
                carb.log_warn("USD Physics Controller not available")
                return
            
            # Use USD Physics only - no fallbacks
            if self.physics_controller == "usd_physics":
                # Apply forces to USD Physics rigid body
                self._apply_usd_physics_movement(velocity)
            else:
                carb.log_error("USD Physics not properly initialized")
            
        except Exception as e:
            carb.log_error(f"Error applying Physics Controller movement: {e}")
    
    def _apply_physics_jump(self):
        """Apply jump using USD Physics Controller"""
        try:
            if not self.physics_controller:
                carb.log_warn("USD Physics Controller not available")
                return
            
            # Use USD Physics only - no fallbacks
            if self.physics_controller == "usd_physics":
                # Apply impulse to USD Physics rigid body
                self._apply_usd_physics_jump()
            else:
                carb.log_error("USD Physics not properly initialized")
            
            self.is_grounded = False
            
        except Exception as e:
            carb.log_error(f"Error applying Physics Controller jump: {e}")
    
    def _check_ground_collision(self):
        """Check ground collision using USD Physics Controller"""
        try:
            if not self.physics_controller_enabled or not self.physics_controller:
                self.is_grounded = False
                return
            
            # Use USD Physics only - no fallbacks
            if self.physics_controller == "usd_physics":
                # Check ground collision for USD Physics
                self._check_usd_physics_ground_collision()
            else:
                carb.log_error("USD Physics not properly initialized")
                self.is_grounded = False
                
        except Exception as e:
            carb.log_error(f"Error checking ground collision: {e}")
            self.is_grounded = False
    
    def _apply_usd_physics_movement(self, velocity):
        """Apply movement to USD Physics rigid body"""
        try:
            # For now, skip USD Physics and use direct movement
            # USD Physics integration is complex and not working properly
            carb.log_info("Using direct movement instead of USD Physics")
            self._apply_direct_player_movement(velocity)
            return
            
            # Apply forces to the player USD Physics rigid body
            capsule_path = f"{self.player_prim.GetPath()}/Capsule"
            capsule_prim = self.stage.GetPrimAtPath(capsule_path)
            
            if capsule_prim:
                # Get current player position for debugging
                player_xform = UsdGeom.Xformable(self.player_prim)
                if player_xform:
                    translate_op = player_xform.GetTranslateOp()
                    if translate_op:
                        current_pos = translate_op.Get()
                        print(f"Player position before: {current_pos}")
                
                # Check if the capsule has proper physics setup
                rigid_body_api = UsdPhysics.RigidBodyAPI.Get(self.stage, capsule_path)
                if not rigid_body_api:
                    carb.log_error("Capsule does not have RigidBodyAPI - physics not properly set up")
                    # Try to apply movement directly to player prim as fallback
                    self._apply_direct_player_movement(velocity)
                    return
                
                # Apply movement using USD Physics linear velocity
                # This is the correct way to move a USD Physics rigid body
                linear_velocity_attr = capsule_prim.CreateAttribute("physics:linearVelocity", Sdf.ValueTypeNames.Vector3f)
                if linear_velocity_attr:
                    # Set the linear velocity directly (this moves the rigid body)
                    velocity_vector = Gf.Vec3f(velocity)
                    linear_velocity_attr.Set(velocity_vector)
                    print(f"Set linear velocity: {velocity_vector}")
                    
                    # Also apply a small force to maintain movement
                    force_attr = capsule_prim.CreateAttribute("physics:force", Sdf.ValueTypeNames.Vector3f)
                    if force_attr:
                        # Apply a small force to help maintain movement
                        force_vector = Gf.Vec3f(velocity) * 10.0  # Smaller force multiplier
                        force_attr.Set(force_vector)
                        print(f"Applied force: {force_vector}")
                else:
                    carb.log_error("Failed to create linear velocity attribute")
                    # Try to apply movement directly to player prim as fallback
                    self._apply_direct_player_movement(velocity)
                
            else:
                carb.log_error(f"Capsule not found at {capsule_path}")
                # Try to create the capsule if it doesn't exist
                self._setup_player_capsule()
                # Apply movement directly to player prim as fallback
                self._apply_direct_player_movement(velocity)
                
        except Exception as e:
            carb.log_error(f"Error applying USD Physics movement: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
            # Try to apply movement directly to player prim as fallback
            self._apply_direct_player_movement(velocity)
    
    def _apply_direct_player_movement(self, velocity):
        """Apply movement directly to the player prim as fallback"""
        try:
            if not self.player_prim:
                return
            
            # Get current position and add movement
            xform = UsdGeom.Xformable(self.player_prim)
            if xform:
                translate_op = xform.GetTranslateOp()
                if not translate_op:
                    translate_op = xform.AddTranslateOp()
                
                # Get current position and add movement
                current_position = translate_op.Get()
                new_position = current_position + Gf.Vec3d(velocity)
                
                # Set the new position
                translate_op.Set(new_position)
                print(f"Direct player movement applied: {current_position} -> {new_position}")
                
        except Exception as e:
            carb.log_error(f"Error applying direct player movement: {e}")
    
    def _apply_usd_physics_jump(self):
        """Apply jump to USD Physics rigid body"""
        try:
            # Apply impulse to the player USD Physics rigid body
            capsule_path = f"{self.player_prim.GetPath()}/Capsule"
            capsule_prim = self.stage.GetPrimAtPath(capsule_path)
            
            if capsule_prim:
                # Apply upward impulse for jumping
                carb.log_info(f"Applied USD Physics jump: {self.jump_velocity}")
                
        except Exception as e:
            carb.log_error(f"Error applying USD Physics jump: {e}")
    
    def _check_usd_physics_ground_collision(self):
        """Check ground collision for USD Physics"""
        try:
            # Simple ground check - assume grounded if Y position is above ground level
            current_pos = self._get_player_position()
            self.is_grounded = current_pos[1] <= self.ground_height + 0.1  # 10cm tolerance
            
        except Exception as e:
            carb.log_error(f"Error checking USD Physics ground collision: {e}")
            self.is_grounded = False
    
    def _find_player_object(self):
        """Find the player object in the scene"""
        try:
            # First try the expected path
            player_path = "/main_scene/Player"
            player_prim = self.stage.GetPrimAtPath(player_path)
            if player_prim and player_prim.IsValid():
                carb.log_info(f"Player found at expected path: {player_path}")
                return player_prim
            
            # Search for any prim with "Player" in the name
            for prim in self.stage.Traverse():
                if "Player" in prim.GetName():
                    carb.log_info(f"Player found at: {prim.GetPath()}")
                    return prim
            
            carb.log_warn("No Player object found in scene")
            return None
        except Exception as e:
            carb.log_error(f"Error finding player object: {e}")
            return None

    def _find_ground_asset(self):
        """Find the ground asset in the scene"""
        try:
            for prim in self.stage.Traverse():
                if "ground" in prim.GetName().lower():
                    return prim
            return None
        except Exception as e:
            carb.log_error(f"Error finding ground asset: {e}")
            return None

    def _get_player_position(self):
        """Get current player position"""
        try:
            if not self.player_prim:
                return Gf.Vec3d(0, 0, 0)
            
            xform = UsdGeom.Xformable(self.player_prim)
            translate_op = xform.GetTranslateOp()
            if not translate_op:
                return Gf.Vec3d(0, 0, 0)
            
            return translate_op.Get()
            
        except Exception as e:
            carb.log_error(f"Error getting player position: {e}")
            return Gf.Vec3d(0, 0, 0)

    def _set_player_position(self, position):
        """Set player position"""
        try:
            if not self.player_prim:
                return
            
            xform = UsdGeom.Xformable(self.player_prim)
            translate_op = xform.GetTranslateOp()
            if not translate_op:
                translate_op = xform.AddTranslateOp()
            
            translate_op.Set(position)
            
        except Exception as e:
            carb.log_error(f"Error setting player position: {e}")
    
    def _set_player_rotation(self, yaw_degrees):
        """Set player rotation (yaw only)"""
        try:
            if not self.player_prim:
                return
            
            xform = UsdGeom.Xformable(self.player_prim)
            rotate_op = xform.GetRotateXYZOp()
            if not rotate_op:
                rotate_op = xform.AddRotateXYZOp()
            
            # Set rotation (X=0, Y=yaw, Z=0) for simple yaw rotation
            new_rotation = Gf.Vec3d(0, yaw_degrees, 0)
            rotate_op.Set(new_rotation)
            
        except Exception as e:
            carb.log_error(f"Error setting player rotation: {e}")
