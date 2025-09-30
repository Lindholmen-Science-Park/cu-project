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
        
        # Interaction detection - scene-aware system
        self.interaction_boxes = []  # List of all interaction boxes in current scene
        self.current_scene_prim = None  # Current scene container
        self.is_player_inside = False
        self.last_inside_state = False
        self.box_size = 400.0  # 4 meters in centimeters
        self.box_half_size = self.box_size / 2.0  # 200.0 units
        
    def initialize(self):
        """Initialize the movement handler"""
        # Get the current stage
        self.stage = omni.usd.get_context().get_stage()
        if not self.stage:
            carb.log_warn("No USD stage available for movement handler - will retry when stage loads")
            # Don't return False - we'll retry when stage loads
            return True

        # Find the Player object in the scene
        self.player_prim = self._find_player_object()
        if not self.player_prim:
            carb.log_warn("No Player object found for movement - will retry when stage loads")
            # Don't return False - we'll retry when stage loads
            return True

        # Initialize scene-aware interaction system
        self._initialize_scene_interactions()

        # Initialize our yaw with the current player rotation
        self._initialize_yaw_from_player()
        
        return True
    
    def retry_initialization(self):
        """Retry initialization when stage becomes available"""
        if not self.stage:
            self.stage = omni.usd.get_context().get_stage()
            if not self.stage:
                return False
        
        if not self.player_prim:
            self.player_prim = self._find_player_object()
            if not self.player_prim:
                return False
        
        if not self.interaction_boxes:
            self._initialize_scene_interactions()
        
        carb.log_info("Movement handler retry initialization successful")
        return True
    
    def is_initialized(self):
        """Check if the movement handler is properly initialized"""
        return (self.stage is not None and 
                self.player_prim is not None and 
                len(self.interaction_boxes) > 0)
    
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
    
    def _initialize_scene_interactions(self):
        """Initialize scene-aware interaction system"""
        print("Initializing scene interactions...")
        try:
            # Detect current scene
            print("Detecting current scene...")
            self._detect_current_scene()
            
            # Find all interaction boxes in current scene
            print("Finding interaction boxes...")
            self._find_all_interaction_boxes()
            
            print(f"Scene-aware interaction system initialized. Found {len(self.interaction_boxes)} interaction boxes")
            carb.log_info(f"Scene-aware interaction system initialized. Found {len(self.interaction_boxes)} interaction boxes")
            
            # Debug: List all found interaction boxes
            for i, box in enumerate(self.interaction_boxes):
                print(f"  Box {i+1}: {box.GetPath()}")
                carb.log_info(f"  Box {i+1}: {box.GetPath()}")
            
        except Exception as e:
            print(f"Error initializing scene interactions: {e}")
            carb.log_error(f"Error initializing scene interactions: {e}")
    
    def _detect_current_scene(self):
        """Detect the current active scene from the USD stage"""
        if not self.stage:
            return
            
        # Look for scene indicators in the stage
        # Priority: mastah.usda currentScene attribute, then scene containers, then default to World
        
        # Check for mastah.usda currentScene attribute
        mastah_prim = self.stage.GetPrimAtPath("/mastah")
        if mastah_prim and mastah_prim.IsValid():
            current_scene_attr = mastah_prim.GetAttribute("currentScene")
            if current_scene_attr and current_scene_attr.HasValue():
                scene_name = current_scene_attr.Get()
                scene_prim = self.stage.GetPrimAtPath(f"/{scene_name}")
                if scene_prim and scene_prim.IsValid():
                    self.current_scene_prim = scene_prim
                    carb.log_info(f"Current scene detected from mastah.usda: {scene_name}")
                    return
        
        # Look for common scene containers
        scene_containers = ["/World", "/main_scene", "/Scene", "/CurrentScene"]
        for container_path in scene_containers:
            container_prim = self.stage.GetPrimAtPath(container_path)
            if container_prim and container_prim.IsValid():
                self.current_scene_prim = container_prim
                carb.log_info(f"Current scene detected: {container_path}")
                return
        
        # Fallback to stage root
        self.current_scene_prim = self.stage.GetPseudoRoot()
        carb.log_info("Using stage root as current scene")
    
    def _find_all_interaction_boxes(self):
        """Find all interaction boxes in the current scene"""
        self.interaction_boxes = []
        
        if not self.current_scene_prim:
            carb.log_warn("No current scene detected")
            return
        
        # Search for all prims with "InteractionBox" in the name within the current scene
        for prim in self.current_scene_prim.GetAllChildren():
            if "InteractionBox" in prim.GetName():
                self.interaction_boxes.append(prim)
                carb.log_info(f"Found interaction box: {prim.GetPath()}")
        
        # Also search recursively for nested interaction boxes using stage traversal
        for prim in self.stage.Traverse():
            if "InteractionBox" in prim.GetName() and prim not in self.interaction_boxes:
                # Check if this prim is within our current scene
                if self._is_prim_in_scene(prim):
                    self.interaction_boxes.append(prim)
                    carb.log_info(f"Found nested interaction box: {prim.GetPath()}")
        
        if not self.interaction_boxes:
            carb.log_warn("No interaction boxes found in current scene")
        else:
            carb.log_info(f"Found {len(self.interaction_boxes)} interaction boxes in current scene")
    
    def _is_prim_in_scene(self, prim):
        """Check if a prim is within the current scene"""
        if not self.current_scene_prim:
            return False
        
        # Check if the prim's path starts with the current scene path
        scene_path = str(self.current_scene_prim.GetPath())
        prim_path = str(prim.GetPath())
        
        return prim_path.startswith(scene_path)
    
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
    
    def _check_interaction(self):
        """Check if player is inside any interaction box"""
        # Retry initialization if needed
        if not self.player_prim or not self.stage:
            if not self.retry_initialization():
                carb.log_warn("Failed to initialize in interaction check")
                return
            
        if not self.interaction_boxes:
            return
            
        try:
            # Get player position
            player_xform = UsdGeom.Xformable(self.player_prim)
            player_transform = player_xform.ComputeLocalToWorldTransform(0)
            player_position = player_transform.ExtractTranslation()
            
            
            # Check against all interaction boxes
            currently_inside = False
            closest_box = None
            closest_distance = float('inf')
            
            for box_prim in self.interaction_boxes:
                try:
                    # Get interaction box position
                    box_xform = UsdGeom.Xformable(box_prim)
                    box_transform = box_xform.ComputeLocalToWorldTransform(0)
                    box_position = box_transform.ExtractTranslation()
                    
                    # Calculate distance between player and box center
                    distance = self._calculate_distance(player_position, box_position)
                    
                    
                    # Check if player is inside this box
                    if distance <= self.box_half_size:
                        currently_inside = True
                        if distance < closest_distance:
                            closest_distance = distance
                            closest_box = box_prim
                            
                except Exception as e:
                    carb.log_warn(f"Error checking interaction with box {box_prim.GetPath()}: {e}")
                    continue
            
            # Update state if changed
            if currently_inside != self.is_player_inside:
                self.is_player_inside = currently_inside
                self.last_inside_state = currently_inside
                
                if self.is_player_inside:
                    box_name = closest_box.GetName() if closest_box else "interaction box"
                    self._send_interaction_message("entered_box", box_name)
                    carb.log_info(f"Player entered {box_name}")
                else:
                    self._send_interaction_message("exited_box")
                    carb.log_info("Player exited interaction box")
                    
        except Exception as e:
            carb.log_error(f"Error checking interaction: {e}")
    
    def _calculate_distance(self, pos1: Gf.Vec3d, pos2: Gf.Vec3d) -> float:
        """Calculate 3D distance between two points"""
        dx = pos1[0] - pos2[0]
        dy = pos1[1] - pos2[1]
        dz = pos1[2] - pos2[2]
        return math.sqrt(dx*dx + dy*dy + dz*dz)
    
    def _send_interaction_message(self, action, box_name=None):
        """Send interaction message to web UI"""
        try:
            message = {
                "event_type": "player_interaction",
                "action": action,
                "payload": {
                    "show_test_button": action == "entered_box",
                    "message": f"Player {action.replace('_', ' ')} {box_name or 'interaction area'}",
                    "box_name": box_name
                }
            }
            
            # Send the message using the message bus dispatch system
            message_bus = omni.kit.app.get_app().get_message_bus_event_stream()
            event_type = carb.events.type_from_string("playerInteractionEvent")
            message_bus.dispatch(event_type, payload=message)
            carb.log_info(f"Sent interaction message: {action} - {box_name}")
            
        except Exception as e:
            carb.log_error(f"Error sending interaction message: {e}")
    
    def _refresh_scene_interactions(self):
        """Refresh scene interactions when scene might have changed"""
        try:
            # Re-detect current scene
            self._detect_current_scene()
            
            # Re-find all interaction boxes
            old_count = len(self.interaction_boxes)
            self._find_all_interaction_boxes()
            new_count = len(self.interaction_boxes)
            
            if new_count != old_count:
                carb.log_info(f"Scene interactions refreshed: {old_count} -> {new_count} interaction boxes")
                
        except Exception as e:
            carb.log_error(f"Error refreshing scene interactions: {e}")
    
    def refresh_interactions(self):
        """Public method to manually refresh interactions (for debugging)"""
        carb.log_info("Manually refreshing scene interactions...")
        self._refresh_scene_interactions()
    
    
    def handle_movement_command(self, movement_data):
        """Handle movement command from web viewer"""
        # Retry initialization if needed
        if not self.player_prim or not self.stage:
            if self.retry_initialization():
                carb.log_info("Movement handler initialized on retry")
            else:
                carb.log_warn("Movement handler not properly initialized - skipping movement")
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
            
            # Check for interactions after any movement
            self._check_interaction()
            
            # Periodically refresh scene interactions (every 50 movements to reduce polling)
            if not hasattr(self, '_movement_count'):
                self._movement_count = 0
            self._movement_count += 1
            if self._movement_count % 50 == 0:
                self._refresh_scene_interactions()
                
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
        
