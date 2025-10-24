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
# Physics controller is now in separate extension
# from .physx_controller import PhysXController

# Import physics API from separate extension
try:
    from younite.physics_controller_extension import get_physics_api
    PHYSICS_API_AVAILABLE = True
except ImportError:
    PHYSICS_API_AVAILABLE = False
    carb.log_warn("Physics API not available - physics features disabled")

class MovementHandler:
    """Handles movement commands from the web viewer"""
    
    def __init__(self):
        self.stage = None
        self.player_prim = None
        self.movement_speed = 120.0
        self.current_yaw = 0.0
        
        # Physics API for jumping
        self.physics_api = None
        self._physics_api_connected = False
        
        # Interaction detection - scene-aware system
        self.interaction_boxes = []  # List of all interaction boxes in current scene
        self.current_scene_prim = None  # Current scene container
        self.is_player_inside = False
        self.last_inside_state = False
        self.box_size = 400.0  # 4 meters in centimeters
        self.box_half_size = self.box_size / 2.0  # 200.0 units
        
        # Movement throttling to prevent continuous movement issues
        self.last_movement_time = 0.0
        self.movement_throttle_interval = 0.016  # ~60 FPS
        
    def _connect_to_physics_api(self):
        """Connect to physics API for jumping"""
        if self._physics_api_connected:
            return True
        
        if not PHYSICS_API_AVAILABLE:
            return False
        
        try:
            self.physics_api = get_physics_api()
            # print(f"🔧 Physics API obtained: {self.physics_api}")
            carb.log_info(f"Physics API obtained: {self.physics_api}")
            
            if hasattr(self.physics_api, 'physics_controller') and self.physics_api.physics_controller:
                # print(f"🔧 Physics controller found: {self.physics_api.physics_controller}")
                carb.log_info(f"Physics controller found: {self.physics_api.physics_controller}")
                
                if hasattr(self.physics_api, 'is_initialized'):
                    is_init = self.physics_api.is_initialized()
                    # print(f"🔧 Physics API initialized: {is_init}")
                    carb.log_info(f"Physics API initialized: {is_init}")
                    
                    # Debug: Check what's in the physics controller
                    if hasattr(self.physics_api, 'physics_controller') and self.physics_api.physics_controller:
                        pc = self.physics_api.physics_controller
                        # print(f"🔧 Physics controller stage: {hasattr(pc, 'stage') and pc.stage}")
                        # print(f"🔧 Physics controller player_prim: {hasattr(pc, 'player_prim') and pc.player_prim}")
                        # print(f"🔧 Physics controller physics_enabled: {hasattr(pc, 'physics_enabled') and pc.physics_enabled}")
                        carb.log_info(f"Physics controller stage: {hasattr(pc, 'stage') and pc.stage}")
                        carb.log_info(f"Physics controller player_prim: {hasattr(pc, 'player_prim') and pc.player_prim}")
                        carb.log_info(f"Physics controller physics_enabled: {hasattr(pc, 'physics_enabled') and pc.physics_enabled}")
                
                self._physics_api_connected = True
                return True
            else:
                # print("❌ No physics controller found in API")
                carb.log_error("No physics controller found in API")
        except Exception as e:
            # print(f"❌ Error connecting to physics API: {e}")
            carb.log_error(f"Error connecting to physics API: {e}")
        return False
    
    def initialize(self):
        """Initialize the movement handler"""
        # Get the current stage
        self.stage = omni.usd.get_context().get_stage()
        if not self.stage:
            carb.log_info("No USD stage available for movement handler - will retry when stage loads")
            # Don't return False - we'll retry when stage loads
            return True

        # Find the Player object in the scene
        self.player_prim = self._find_player_object()
        if not self.player_prim:
            carb.log_info("No Player object found for movement - will retry when stage loads")
            # Don't return False - we'll retry when stage loads
            return True

        # Try to connect to physics API
        self._connect_to_physics_api()

        # Initialize scene-aware interaction system
        self._initialize_scene_interactions()

        # Initialize our yaw with the current player rotation
        self._initialize_yaw_from_player()
        
        # Control player capsule visibility for viewer/streamer
        self._control_player_visibility()
        
        carb.log_info("Movement handler initialized successfully")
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
        try:
            # Detect current scene
            self._detect_current_scene()
            
            # Find all interaction boxes in current scene
            self._find_all_interaction_boxes()
            
            carb.log_info(f"Scene-aware interaction system initialized. Found {len(self.interaction_boxes)} interaction boxes")
            
        except Exception as e:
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
        """Find all interaction boxes in the current scene with metadata"""
        self.interaction_boxes = []
        
        if not self.current_scene_prim:
            carb.log_warn("No current scene detected")
            return
        
        # Search for all prims with "InteractionBox" in the name within the current scene
        for prim in self.current_scene_prim.GetAllChildren():
            if "InteractionBox" in prim.GetName():
                metadata = self._extract_interaction_metadata(prim)
                self.interaction_boxes.append({
                    'prim': prim,
                    'metadata': metadata
                })
                carb.log_info(f"Found interaction box: {prim.GetPath()} (type: {metadata.get('type', 'unknown')})")
        
        # Also search recursively for nested interaction boxes using stage traversal
        for prim in self.stage.Traverse():
            if "InteractionBox" in prim.GetName():
                # Check if this prim is within our current scene and not already added
                if self._is_prim_in_scene(prim) and not any(box['prim'] == prim for box in self.interaction_boxes):
                    metadata = self._extract_interaction_metadata(prim)
                    self.interaction_boxes.append({
                        'prim': prim,
                        'metadata': metadata
                    })
                    carb.log_info(f"Found nested interaction box: {prim.GetPath()} (type: {metadata.get('type', 'unknown')})")
        
        if not self.interaction_boxes:
            # Silently handle no interaction boxes - this is normal
            pass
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
    
    def _extract_interaction_metadata(self, prim):
        """Extract interaction metadata from a prim"""
        metadata = {
            'type': 'basic',  # Default type
            'display_name': prim.GetName(),
            'message': f"You entered {prim.GetName()}",
            'ui_type': 'default',
            'requires_confirmation': False
        }
        
        try:
            # Get interaction type
            type_attr = prim.GetAttribute("interaction:type")
            if type_attr and type_attr.HasValue():
                metadata['type'] = type_attr.Get()
                carb.log_info(f"Found interaction type: {metadata['type']} for {prim.GetPath()}")
            
            # Get display name
            name_attr = prim.GetAttribute("interaction:display_name")
            if name_attr and name_attr.HasValue():
                metadata['display_name'] = name_attr.Get()
            
            # Get custom message
            message_attr = prim.GetAttribute("interaction:message")
            if message_attr and message_attr.HasValue():
                metadata['message'] = message_attr.Get()
            
            # Get UI type
            ui_type_attr = prim.GetAttribute("interaction:ui_type")
            if ui_type_attr and ui_type_attr.HasValue():
                metadata['ui_type'] = ui_type_attr.Get()
            
            # Get confirmation requirement
            confirm_attr = prim.GetAttribute("interaction:requires_confirmation")
            if confirm_attr and confirm_attr.HasValue():
                metadata['requires_confirmation'] = confirm_attr.Get()
            
            # Get teleport-specific metadata
            if metadata['type'] == 'teleport':
                self._extract_teleport_metadata(prim, metadata)
                carb.log_info(f"Extracted teleport metadata: {metadata}")
                
        except Exception as e:
            carb.log_warn(f"Error extracting metadata from {prim.GetPath()}: {e}")
        
        return metadata

    def _extract_teleport_metadata(self, prim, metadata):
        """Extract teleport-specific metadata"""
        try:
            carb.log_info(f"Extracting teleport metadata from {prim.GetPath()}")
            
            # Target location name
            target_location_attr = prim.GetAttribute("interaction:target_location")
            if target_location_attr and target_location_attr.HasValue():
                metadata['target_location'] = target_location_attr.Get()
                carb.log_info(f"Found target location: {metadata['target_location']}")
            else:
                carb.log_warn("No target_location attribute found")
            
            # Target position
            target_position_attr = prim.GetAttribute("interaction:target_position")
            if target_position_attr and target_position_attr.HasValue():
                metadata['target_position'] = target_position_attr.Get()
                carb.log_info(f"Found target position: {metadata['target_position']}")
            else:
                carb.log_warn("No target_position attribute found")
            
            # Target rotation
            target_rotation_attr = prim.GetAttribute("interaction:target_rotation")
            if target_rotation_attr and target_rotation_attr.HasValue():
                metadata['target_rotation'] = target_rotation_attr.Get()
                carb.log_info(f"Found target rotation: {metadata['target_rotation']}")
            else:
                carb.log_warn("No target_rotation attribute found")
            
            # Set teleport-specific UI
            metadata['ui_type'] = 'teleport'
            metadata['buttons'] = [
                {"text": "Move to Arena", "action": "teleport", "style": "primary"},
                {"text": "Cancel", "action": "cancel", "style": "secondary"}
            ]
            
            carb.log_info(f"Teleport metadata extracted successfully: {metadata}")
            
        except Exception as e:
            carb.log_warn(f"Error extracting teleport metadata: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")

    def _check_interaction(self):
        """Enhanced interaction checking with type-specific handling"""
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
            
            for box_data in self.interaction_boxes:
                box_prim = box_data['prim']
                try:
                    # Get interaction box position
                    box_xform = UsdGeom.Xformable(box_prim)
                    box_transform = box_xform.ComputeLocalToWorldTransform(0)
                    box_position = box_transform.ExtractTranslation()
                    
                    # Get the actual cube prim and its position
                    cube_prim = box_prim.GetChild("Box")
                    if cube_prim and cube_prim.IsValid():
                        cube_xform = UsdGeom.Xformable(cube_prim)
                        cube_transform = cube_xform.ComputeLocalToWorldTransform(0)
                        cube_position = cube_transform.ExtractTranslation()
                    else:
                        cube_position = box_position
                    
                    # Calculate distance between player and cube center
                    distance = self._calculate_distance(player_position, cube_position)
                    
                    # Get the actual cube size from the USD file
                    cube_size = 400.0  # Default size
                    if cube_prim and cube_prim.IsValid():
                        size_attr = cube_prim.GetAttribute("size")
                        if size_attr and size_attr.HasValue():
                            cube_size = size_attr.Get()
                    
                    cube_half_size = cube_size / 2.0
                    
                    # Check if player is inside this box - use a more generous detection
                    # Add some tolerance to make it easier to trigger
                    detection_radius = cube_half_size + 100  # Add 1 meter tolerance
                    if distance <= detection_radius:
                        currently_inside = True
                        if distance < closest_distance:
                            closest_distance = distance
                            closest_box = box_data
                            carb.log_info(f"Player entered interaction box: {box_prim.GetName()}")
                            
                except Exception as e:
                    carb.log_warn(f"Error checking interaction with box {box_prim.GetPath()}: {e}")
                    continue
            
            # Update state if changed
            if currently_inside != self.is_player_inside:
                self.is_player_inside = currently_inside
                self.last_inside_state = currently_inside
                
                if self.is_player_inside and closest_box:
                    self._handle_interaction_by_type(closest_box)
                else:
                    self._send_interaction_message("exited_box")
                    
        except Exception as e:
            carb.log_error(f"Error checking interaction: {e}")

    def _handle_interaction_by_type(self, box_data):
        """Handle interaction based on box type"""
        metadata = box_data['metadata']
        box_type = metadata.get('type', 'basic')
        
        try:
            if box_type == 'teleport':
                self._handle_teleport_interaction(box_data)
                # Also send basic interaction as fallback
                box_name = metadata.get('display_name', 'interaction area')
                self._send_interaction_message("entered_box", box_name)
            else:
                # Default basic interaction - fallback to original behavior
                box_name = metadata.get('display_name', 'interaction area')
                self._send_interaction_message("entered_box", box_name)
        except Exception as e:
            carb.log_error(f"Error handling interaction by type: {e}")
            # Fallback to basic interaction
            box_name = metadata.get('display_name', 'interaction area')
            self._send_interaction_message("entered_box", box_name)

    def _handle_teleport_interaction(self, box_data):
        """Handle teleport interaction"""
        metadata = box_data['metadata']
        
        # Check if we have the required teleport data
        if 'target_position' not in metadata:
            metadata['target_position'] = (0, 100, 0)
        
        if 'target_rotation' not in metadata:
            metadata['target_rotation'] = (0, 0, 0)
        
        message = {
            "event_type": "player_interaction",
            "action": "entered_teleport",
            "payload": {
                "ui_type": "teleport",
                "display_name": metadata.get('display_name', 'Teleporter'),
                "message": metadata.get('message', 'Teleport available'),
                "target_location": metadata.get('target_location', 'unknown'),
                "target_position": metadata.get('target_position', (0, 0, 0)),
                "target_rotation": metadata.get('target_rotation', (0, 0, 0)),
                "buttons": metadata.get('buttons', []),
                "requires_confirmation": metadata.get('requires_confirmation', True)
            }
        }
        
        self._send_custom_interaction_message(message)

    def _send_custom_interaction_message(self, message):
        """Send custom interaction message to web UI"""
        try:
            # Send the message using the message bus dispatch system
            message_bus = omni.kit.app.get_app().get_message_bus_event_stream()
            event_type = carb.events.type_from_string("playerInteractionEvent")
            message_bus.dispatch(event_type, payload=message)
            message_bus.pump()  # Ensure the message is processed
            
        except Exception as e:
            carb.log_error(f"Error sending custom interaction message: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")

    def handle_teleport_confirmation(self, teleport_data):
        """Handle teleport confirmation from web UI"""
        try:
            target_position = teleport_data.get('target_position', (0, 0, 0))
            target_rotation = teleport_data.get('target_rotation', (0, 0, 0))
            
            if target_position and target_rotation:
                # Teleport player to target location
                self._teleport_player_to_location(target_position, target_rotation)
                
        except Exception as e:
            carb.log_error(f"Error handling teleport confirmation: {e}")

    def _teleport_player_to_location(self, position, rotation):
        """Teleport player to a specific location"""
        try:
            if not self.player_prim:
                carb.log_error("No player prim found for teleportation")
                return
            
            # Set position
            xform = UsdGeom.Xformable(self.player_prim)
            translate_op = xform.GetTranslateOp()
            if not translate_op:
                translate_op = xform.AddTranslateOp()
            
            translate_op.Set(Gf.Vec3d(position))
            
            # Set rotation
            rotate_op = xform.GetRotateXYZOp()
            if not rotate_op:
                rotate_op = xform.AddRotateXYZOp()
            
            rotate_op.Set(Gf.Vec3d(rotation))
            
            # Update our tracked yaw
            self.current_yaw = rotation[1]
            
        except Exception as e:
            carb.log_error(f"Error teleporting player: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
    def _calculate_distance(self, pos1: Gf.Vec3d, pos2: Gf.Vec3d) -> float:
        """Calculate 3D distance between two points"""
        dx = pos1[0] - pos2[0]
        dy = pos1[1] - pos2[1]
        dz = pos1[2] - pos2[2]
        return math.sqrt(dx*dx + dy*dy + dz*dz)
    
    def _send_interaction_message(self, action, box_name=None):
        """Send interaction message to web UI"""
        try:
            carb.log_info(f"Sending basic interaction message: {action} - {box_name}")
            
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
            message_bus.pump()  # Ensure the message is processed
            
            carb.log_info(f"Successfully sent interaction message: {action} - {box_name}")
            
        except Exception as e:
            carb.log_error(f"Error sending interaction message: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")
    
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
        """Handle movement command from web viewer - FPS-style controls"""
        # Retry initialization if needed
        if not self.player_prim or not self.stage:
            if not self.retry_initialization():
                return
        
        # Always try to reconnect to physics API to get latest controller/flags
        self._connect_to_physics_api()
        
        # Throttle movement to prevent continuous movement issues
        import time
        current_time = time.time()
        if current_time - self.last_movement_time < self.movement_throttle_interval:
            return
        self.last_movement_time = current_time
        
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
            
            # Calculate movement vector relative to player orientation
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
            
            # Up/down movement (jump/crouch) - use physics for jumping
            if up:
                # Debug: Check physics API connection for jump
                # print(f"🔧 Jump debug - physics_api: {self.physics_api is not None}")
                if self.physics_api:
                    # print(f"🔧 Jump debug - is_initialized: {self.physics_api.is_initialized()}")
                    if hasattr(self.physics_api, 'physics_controller'):
                        pc = self.physics_api.physics_controller
                        # print(f"🔧 Jump debug - physics_controller: {pc is not None}")
                        if pc:
                            # print(f"🔧 Jump debug - physics_enabled: {getattr(pc, 'physics_enabled', 'N/A')}")
                            # print(f"🔧 Jump debug - physx_interface: {getattr(pc, 'physx_interface', 'N/A')}")
                            if hasattr(pc, 'physx_interface') and pc.physx_interface:
                                # print(f"🔧 Jump debug - physx_running: {pc.physx_interface.is_running()}")
                                pass
                
                if self.physics_api and self.physics_api.is_initialized():
                    self.physics_api.apply_jump()
                else:
                    movement += Gf.Vec3d(0, speed * self.movement_speed, 0)
            if down:
                if self.physics_api and self.physics_api.is_initialized():
                    # In physics mode, down movement should be handled by physics (gravity)
                    # print("🔧 Physics active - ignoring manual down movement (gravity will handle it)")
                    carb.log_info("Physics active - ignoring manual down movement (gravity will handle it)")
                else:
                    movement += Gf.Vec3d(0, -speed * self.movement_speed, 0)
            
            # Handle rotation
            rotation_delta = 0.0
            if rotate_left:
                rotation_delta += 2.0
            if rotate_right:
                rotation_delta -= 2.0
            
            # Apply movement
            if movement != Gf.Vec3d(0, 0, 0):
                # Debug: Check physics API connection
                # print(f"🔧 Movement debug - physics_api: {self.physics_api is not None}")
                if self.physics_api:
                    # print(f"🔧 Movement debug - is_initialized: {self.physics_api.is_initialized()}")
                    if hasattr(self.physics_api, 'physics_controller'):
                        pc = self.physics_api.physics_controller
                        # print(f"🔧 Movement debug - physics_controller: {pc is not None}")
                        if pc:
                            # print(f"🔧 Movement debug - physics_enabled: {getattr(pc, 'physics_enabled', 'N/A')}")
                            # print(f"🔧 Movement debug - physx_interface: {getattr(pc, 'physx_interface', 'N/A')}")
                            if hasattr(pc, 'physx_interface') and pc.physx_interface:
                                # print(f"🔧 Movement debug - physx_running: {pc.physx_interface.is_running()}")
                                pass
                
                # Check if physics is active and use physics-based movement
                if self.physics_api and self.physics_api.is_initialized():
                    # print(f"🔧 Using physics-based movement: {movement}")
                    carb.log_info(f"Using physics-based movement: {movement}")
                    self.physics_api.apply_movement(movement)
                else:
                    # If physics has been requested (Start Physics clicked), do NOT fallback
                    requested = False
                    try:
                        settings = carb.settings.get_settings()
                        requested = settings.get_as_bool("/younite/physics/requested")
                    except Exception:
                        requested = False
                    if requested:
                        # print("❌ Physics requested but not initialized - movement ignored (no fallback)")
                        carb.log_warn("Physics requested but not initialized - movement ignored (no fallback)")
                        return
                    
                    # Physics not requested yet → allow direct movement
                    # print(f"🔧 Using direct position movement: {movement}")
                    carb.log_info(f"Using direct position movement: {movement}")
                    self._apply_movement(movement)
            
            # Apply rotation
            if rotation_delta != 0.0:
                self._apply_rotation_delta(rotation_delta)
            
            # Check for interactions
            self._check_interaction()
        except Exception as e:
            carb.log_error(f"Error handling movement command: {e}")
    
    def handle_mouse_look_command(self, delta_x, delta_y):
        """Handle mouse look command from web viewer"""
        # Mouse look is disabled for now
        pass
    
    def _apply_movement(self, movement):
        """Apply movement to the player - direct transform movement only here"""
        if not self.player_prim:
            return
        
        try:
            # If physics has been requested, do NOT move directly
            if self.physics_api and hasattr(self.physics_api, 'physics_controller') and self.physics_api.physics_controller:
                pc = self.physics_api.physics_controller
                if hasattr(pc, '_physics_requested') and pc._physics_requested and not self.physics_api.is_initialized():
                    # print("❌ Physics requested - direct movement disabled (no fallback)")
                    carb.log_warn("Physics requested - direct movement disabled (no fallback)")
                    return
            
            # Direct position manipulation
            # print(f"🔧 Using direct position movement: {movement}")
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
                
                # Force immediate update by setting the time
                rotate_op.Set(new_rotation, 0.0)  # Set at time 0
                
                # Also update the physics controller if it's available
                if self.physics_api and self.physics_api.is_initialized():
                    # Update physics controller rotation as well
                    self._update_physics_rotation()
            
            # Camera is a child of player, so it should inherit the rotation automatically
            # No need to explicitly rotate the camera
            
        except Exception as e:
            carb.log_error(f"Error applying rotation delta: {e}")
    
    def _update_physics_rotation(self):
        """Update physics controller rotation to match player rotation"""
        try:
            if not self.physics_api or not self.physics_api.is_initialized():
                return
            
            # Get the physics controller and update its rotation
            physics_controller = self.physics_api.physics_controller
            if physics_controller and hasattr(physics_controller, '_set_player_rotation'):
                physics_controller._set_player_rotation(self.current_yaw)
            
        except Exception as e:
            carb.log_error(f"Error updating physics rotation: {e}")
    
    
    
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
    
    def set_movement_speed(self, speed_multiplier):
        """Set the movement speed multiplier (1.0 = normal, 0.5 = half speed, 2.0 = double speed)"""
        base_speed = 120.0  # Base movement speed in units per second
        self.movement_speed = base_speed * speed_multiplier
        carb.log_info(f"Movement speed set to {speed_multiplier}x (actual speed: {self.movement_speed})")
    
    def _control_player_visibility(self):
        """Control player capsule visibility for viewer/streamer context"""
        try:
            if not self.stage or not self.player_prim:
                return False
            
            # Find the player capsule
            model_prim = self.player_prim.GetChild("model")
            if not model_prim:
                carb.log_warn("Player model not found")
                return False
                
            capsule_prim = model_prim.GetChild("collision_capsule")
            if not capsule_prim:
                carb.log_warn("Player capsule not found")
                return False
            
            # In viewer/streamer context, make capsule invisible
            # This gives a clean first-person view
            capsule_prim.GetAttribute("visibility").Set("invisible")
            carb.log_info("Player capsule set to invisible (viewer/streamer context)")
            
            return True
            
        except Exception as e:
            carb.log_error(f"Error controlling player visibility: {e}")
            return False
        
