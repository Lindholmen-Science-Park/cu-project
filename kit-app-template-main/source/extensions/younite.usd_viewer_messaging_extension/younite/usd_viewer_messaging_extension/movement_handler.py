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
        self.camera_prim = None
        self.movement_speed = 60.0  # Balanced movement speed - fast but not too fast
        self.mouse_sensitivity = 0.002
        self.current_position = Gf.Vec3d(0, 0, 0)
        self.current_rotation = Gf.Vec3d(0, 0, 0)
        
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

        # Get initial player position
        self._update_player_state()
        
        carb.log_info("Movement handler initialized with Player object")
        return True
    
    def _find_player_object(self):
        """Find the Player object in the scene"""
        if not self.stage:
            return None

        # Look for the Player object at the correct path
        player_path = "/World/Player"
        player_prim = self.stage.GetPrimAtPath(player_path)
        if player_prim and player_prim.IsValid():
            return player_prim

        # Alternative: search for any prim with "Player" in the name
        for prim in self.stage.Traverse():
            if "Player" in prim.GetName():
                return prim

        carb.log_warn("No Player object found in scene")
        return None
    
    def _update_player_state(self):
        """Update the current player position and rotation"""
        if not self.player_prim:
            return
            
        # Get player transform
        xform = UsdGeom.Xformable(self.player_prim)
        if xform:
            transform = xform.GetLocalTransformation()
            self.current_position = transform.ExtractTranslation()
            # Extract rotation (simplified)
            self.current_rotation = Gf.Vec3d(0, 0, 0)  # TODO: Extract proper rotation
    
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
            speed = movement_data.get('speed', 1.0)
            
            # Calculate movement vector relative to camera orientation
            movement = Gf.Vec3d(0, 0, 0)
            
            # Get camera rotation to make movement relative to camera direction
            camera_rotation = self._get_camera_rotation()
            
            # Forward/backward movement (relative to camera direction)
            if forward:
                forward_direction = self._get_forward_direction(camera_rotation)
                movement += forward_direction * speed * self.movement_speed
            if backward:
                forward_direction = self._get_forward_direction(camera_rotation)
                movement -= forward_direction * speed * self.movement_speed
                
            # Left/right strafe (relative to camera direction)
            if left:
                right_direction = self._get_right_direction(camera_rotation)
                movement -= right_direction * speed * self.movement_speed
            if right:
                right_direction = self._get_right_direction(camera_rotation)
                movement += right_direction * speed * self.movement_speed
                
            # Up/down movement (always in world Y direction)
            if up:
                movement += Gf.Vec3d(0, speed * self.movement_speed, 0)
            if down:
                movement += Gf.Vec3d(0, -speed * self.movement_speed, 0)
            
            # Apply movement
            if movement != Gf.Vec3d(0, 0, 0):
                self._apply_movement(movement)
                
        except Exception as e:
            carb.log_error(f"Error handling movement command: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def handle_mouse_look_command(self, delta_x, delta_y):
        """Handle mouse look command from web viewer"""
        if not self.camera_prim:
            return
            
        try:
            # Apply mouse look rotation
            rotation_speed = self.mouse_sensitivity * 100  # Scale for better control
            
            # Update rotation
            self.current_rotation[1] -= delta_x * rotation_speed  # Yaw
            self.current_rotation[0] -= delta_y * rotation_speed  # Pitch
            
            # Clamp pitch to prevent over-rotation
            self.current_rotation[0] = max(-90, min(90, self.current_rotation[0]))
            
            # Apply rotation
            self._apply_rotation()
            
        except Exception as e:
            carb.log_error(f"Error handling mouse look command: {e}")
    
    def _apply_movement(self, movement):
        """Apply movement to the player"""
        if not self.player_prim:
            return
            
        try:
            # Update position
            self.current_position += movement
            
            # Apply transform using existing operations
            xform = UsdGeom.Xformable(self.player_prim)
            if xform:
                # Get existing translate operation or create if it doesn't exist
                translate_op = xform.GetTranslateOp()
                if not translate_op:
                    translate_op = xform.AddTranslateOp()
                
                # Set the new position
                translate_op.Set(self.current_position)
                
                # Update camera position to follow the player
                self._update_camera_position()
                
        except Exception as e:
            carb.log_error(f"Error applying movement: {e}")
    
    def _update_camera_position(self):
        """Update camera position to follow the player"""
        try:
            if not self.player_prim or not self.stage:
                return
                
            # Find the first person camera
            camera_path = "/World/Player/first_person_camera"
            camera_prim = self.stage.GetPrimAtPath(camera_path)
            
            if camera_prim and camera_prim.IsValid():
                # Get camera transform
                camera_xform = UsdGeom.Xformable(camera_prim)
                if camera_xform:
                    # Set camera position to match player position
                    camera_translate_op = camera_xform.GetTranslateOp()
                    if not camera_translate_op:
                        camera_translate_op = camera_xform.AddTranslateOp()
                    
                    # Camera should be at player position (camera is child of player)
                    camera_translate_op.Set(Gf.Vec3d(0, 0, 0))  # Relative to player
            else:
                carb.log_warn(f"Camera not found at {camera_path}")
                
        except Exception as e:
            carb.log_error(f"Error updating camera position: {e}")
    
    def _get_camera_rotation(self):
        """Get the camera's current rotation"""
        try:
            if not self.player_prim or not self.stage:
                return Gf.Vec3d(0, 0, 0)
            
            # Get the first person camera
            camera_path = "/World/Player/first_person_camera"
            camera_prim = self.stage.GetPrimAtPath(camera_path)
            
            if camera_prim and camera_prim.IsValid():
                camera_xform = UsdGeom.Xformable(camera_prim)
                if camera_xform:
                    # Get the camera's transform
                    transform = camera_xform.GetLocalTransformation()
                    # Extract rotation from transform matrix
                    rotation = transform.ExtractRotation()
                    # Convert to Euler angles
                    euler_angles = rotation.Decompose(Gf.Vec3d(1, 0, 0), Gf.Vec3d(0, 1, 0), Gf.Vec3d(0, 0, 1))
                    return Gf.Vec3d(euler_angles[1], euler_angles[2], euler_angles[0])  # Yaw, Pitch, Roll
            
            # Fallback to player rotation
            player_xform = UsdGeom.Xformable(self.player_prim)
            if player_xform:
                transform = player_xform.GetLocalTransformation()
                rotation = transform.ExtractRotation()
                euler_angles = rotation.Decompose(Gf.Vec3d(1, 0, 0), Gf.Vec3d(0, 1, 0), Gf.Vec3d(0, 0, 1))
                return Gf.Vec3d(euler_angles[1], euler_angles[2], euler_angles[0])
            
            return Gf.Vec3d(0, 0, 0)
        except Exception as e:
            carb.log_error(f"Error getting camera rotation: {e}")
            return Gf.Vec3d(0, 0, 0)
    
    def _get_forward_direction(self, rotation):
        """Calculate forward direction based on camera rotation"""
        try:
            # Convert rotation to radians
            yaw = rotation[0] * math.pi / 180.0  # Y rotation (yaw)
            pitch = rotation[1] * math.pi / 180.0  # X rotation (pitch)
            
            # Calculate forward direction (ignoring pitch for horizontal movement)
            forward_x = -math.sin(yaw)
            forward_z = -math.cos(yaw)
            
            return Gf.Vec3d(forward_x, 0, forward_z)
        except Exception as e:
            carb.log_error(f"Error calculating forward direction: {e}")
            return Gf.Vec3d(0, 0, -1)  # Default forward
    
    def _get_right_direction(self, rotation):
        """Calculate right direction based on camera rotation"""
        try:
            # Convert rotation to radians
            yaw = rotation[0] * math.pi / 180.0  # Y rotation (yaw)
            
            # Calculate right direction (perpendicular to forward)
            right_x = math.cos(yaw)
            right_z = -math.sin(yaw)
            
            return Gf.Vec3d(right_x, 0, right_z)
        except Exception as e:
            carb.log_error(f"Error calculating right direction: {e}")
            return Gf.Vec3d(1, 0, 0)  # Default right
    
    def _apply_rotation(self):
        """Apply rotation to the player"""
        if not self.player_prim:
            return
            
        try:
            # Apply rotation using existing operations
            xform = UsdGeom.Xformable(self.player_prim)
            if xform:
                # Get existing rotation operation or create if it doesn't exist
                rotate_op = xform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = xform.AddRotateXYZOp()
                
                # Set the new rotation
                rotate_op.Set(self.current_rotation)
                
                carb.log_info(f"Player rotated to: {self.current_rotation}")
                
        except Exception as e:
            carb.log_error(f"Error applying rotation: {e}")
    
    def set_movement_speed(self, speed):
        """Set the movement speed"""
        self.movement_speed = speed
        
    def set_mouse_sensitivity(self, sensitivity):
        """Set the mouse sensitivity"""
        self.mouse_sensitivity = sensitivity
