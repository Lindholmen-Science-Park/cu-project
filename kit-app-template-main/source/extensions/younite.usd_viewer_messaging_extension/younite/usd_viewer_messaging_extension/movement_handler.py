"""
Movement Handler for USD Viewer Messaging Extension
Handles WASD movement commands from the web viewer
"""

import omni.kit.app
import omni.usd
import omni.kit.commands
from pxr import Usd, UsdGeom, Gf, Sdf
import carb
import math

class MovementHandler:
    """Handles movement commands from the web viewer"""
    
    def __init__(self):
        self.stage = None
        self.player_prim = None
        self.movement_speed = 120.0
        self.current_yaw = 0.0
        
    def initialize(self):
        """Initialize the movement handler"""
        # Get the current stage
        self.stage = omni.usd.get_context().get_stage()
        if not self.stage:
            carb.log_warn("No USD stage available for movement handler")
            return False

        # Find the Player object in the scene
        self.player_prim = self._find_player_object()
        if not self.player_prim:
            carb.log_warn("No Player object found for movement")
            return False

        # Initialize our yaw with the current player rotation
        self._initialize_yaw_from_player()
        
        return True
    
    def _find_player_object(self):
        """Find the Player object in the scene"""
        if not self.stage:
            return None

        # Look for the Player object at the correct path
        player_path = "/main_scene/Player"
        player_prim = self.stage.GetPrimAtPath(player_path)
        if player_prim and player_prim.IsValid():
            return player_prim

        # Alternative: search for any prim with "Player" in the name
        for prim in self.stage.Traverse():
            if "Player" in prim.GetName():
                return prim

        carb.log_warn("No Player object found in scene")
        return None
    
    def _initialize_yaw_from_player(self):
        """Initialize our yaw from the player's current rotation"""
        try:
            if not self.player_prim:
                return
                
            # Get player's current rotation
            player_xform = UsdGeom.Xformable(self.player_prim)
            if player_xform:
                rotate_op = player_xform.GetRotateXYZOp()
                if rotate_op:
                    current_rotation = rotate_op.Get()
                    # Y component is yaw
                    self.current_yaw = current_rotation[1]
                    
        except Exception as e:
            carb.log_error(f"Error initializing yaw from player: {e}")
    
    
    def handle_movement_command(self, movement_data):
        """Handle movement command from web viewer"""
        if not self.player_prim or not self.stage:
            carb.log_warn("Movement handler not properly initialized")
            return
            
        try:
            # Extract movement data
            forward = movement_data.get('forward', False)
            backward = movement_data.get('backward', False)
            left = movement_data.get('left', False)
            right = movement_data.get('right', False)
            up = movement_data.get('up', False)
            down = movement_data.get('down', False)
            rotate_left = movement_data.get('rotateLeft', False)
            rotate_right = movement_data.get('rotateRight', False)
            speed = movement_data.get('speed', 1.0)
            
            # Calculate movement vector relative to camera orientation
            movement = Gf.Vec3d(0, 0, 0)
            
            # Forward/backward movement (relative to player direction)
            if forward:
                forward_direction = self._get_forward_direction_from_yaw(self.current_yaw)
                movement += forward_direction * speed * self.movement_speed
            if backward:
                forward_direction = self._get_forward_direction_from_yaw(self.current_yaw)
                movement -= forward_direction * speed * self.movement_speed
                
            # Left/right strafe (relative to player direction)
            if left:
                right_direction = self._get_right_direction_from_yaw(self.current_yaw)
                movement -= right_direction * speed * self.movement_speed
            if right:
                right_direction = self._get_right_direction_from_yaw(self.current_yaw)
                movement += right_direction * speed * self.movement_speed
                
            # Up/down movement (always in world Y direction)
            if up:
                movement += Gf.Vec3d(0, speed * self.movement_speed, 0)
            if down:
                movement += Gf.Vec3d(0, -speed * self.movement_speed, 0)
            
            # Handle rotation
            rotation_delta = 0.0
            if rotate_left:
                rotation_delta += 2.0  # Rotate left (positive Y rotation)
            if rotate_right:
                rotation_delta -= 2.0  # Rotate right (negative Y rotation)
            
            # Apply movement
            if movement != Gf.Vec3d(0, 0, 0):
                self._apply_movement(movement)
            
            # Apply rotation
            if rotation_delta != 0.0:
                self._apply_rotation_delta(rotation_delta)
                
        except Exception as e:
            carb.log_error(f"Error handling movement command: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def handle_mouse_look_command(self, delta_x, delta_y):
        """Handle mouse look command from web viewer"""
        # Mouse look is disabled for now
        pass
    
    def _apply_movement(self, movement):
        """Apply movement to the player"""
        if not self.player_prim:
            return
            
        try:
            # Get current position and add movement
            xform = UsdGeom.Xformable(self.player_prim)
            if xform:
                # Get existing translate operation or create if it doesn't exist
                translate_op = xform.GetTranslateOp()
                if not translate_op:
                    translate_op = xform.AddTranslateOp()
                
                # Get current position and add movement
                current_position = translate_op.Get()
                new_position = current_position + movement
                
                # Set the new position
                translate_op.Set(new_position)
                
        except Exception as e:
            carb.log_error(f"Error applying movement: {e}")
    
    
    def _apply_rotation_delta(self, rotation_delta):
        """Apply rotation delta to both player and camera"""
        try:
            if not self.player_prim:
                return
            
            # Update our tracked yaw
            self.current_yaw += rotation_delta
            
            # Apply rotation to player using Y-axis rotation (yaw)
            player_xform = UsdGeom.Xformable(self.player_prim)
            if player_xform:
                # Get existing rotation operation or create if it doesn't exist
                rotate_op = player_xform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = player_xform.AddRotateXYZOp()
                
                # Set new rotation (X=0, Y=yaw, Z=0) for simple yaw rotation
                new_rotation = Gf.Vec3d(0, self.current_yaw, 0)  # X=0, Y=yaw, Z=0
                rotate_op.Set(new_rotation)
            
            # Camera is a child of player, so it should inherit the rotation automatically
            # No need to explicitly rotate the camera
            
        except Exception as e:
            carb.log_error(f"Error applying rotation delta: {e}")
    
    
    
    def _get_forward_direction_from_yaw(self, yaw_degrees):
        """Calculate forward direction based on yaw in degrees"""
        try:
            # Convert yaw to radians
            yaw = yaw_degrees * math.pi / 180.0
            
            # Calculate forward direction (ignoring pitch for horizontal movement)
            forward_x = -math.sin(yaw)
            forward_z = -math.cos(yaw)
            
            return Gf.Vec3d(forward_x, 0, forward_z)
        except Exception as e:
            carb.log_error(f"Error calculating forward direction: {e}")
            return Gf.Vec3d(0, 0, -1)  # Default forward
    
    def _get_right_direction_from_yaw(self, yaw_degrees):
        """Calculate right direction based on yaw in degrees"""
        try:
            # Convert yaw to radians
            yaw = yaw_degrees * math.pi / 180.0
            
            # Calculate right direction (perpendicular to forward)
            right_x = math.cos(yaw)
            right_z = -math.sin(yaw)
            
            return Gf.Vec3d(right_x, 0, right_z)
        except Exception as e:
            carb.log_error(f"Error calculating right direction: {e}")
            return Gf.Vec3d(1, 0, 0)  # Default right
    
    def set_movement_speed(self, speed):
        """Set the movement speed"""
        self.movement_speed = speed
        
