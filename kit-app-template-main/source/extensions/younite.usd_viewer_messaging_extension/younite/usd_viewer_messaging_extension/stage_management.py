# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
# property and proprietary rights in and to this material, related
# documentation and any modifications thereto. Any use, reproduction,
# disclosure or distribution of this material and related documentation
# without an express license agreement from NVIDIA CORPORATION or
# its affiliates is strictly prohibited.

from pxr import UsdGeom, Usd

import carb
import carb.dictionary
import carb.events
import carb.settings
import carb.tokens
import omni.client.utils
import omni.ext
import omni.usd
import omni.kit.app
import omni.kit.livestream.messaging as messaging
from omni.kit.viewport.utility import get_active_viewport_camera_string
from .movement_handler import MovementHandler

class StageManager:
    """This class manages the stage and its related events."""
    def __init__(self):
        # Internal messaging state
        self._is_external_update: bool = False
        self._camera_attrs = {}
        self._subscriptions = []
        
        # Initialize movement handler
        self._movement_handler = MovementHandler()

        # -- register outgoing events/messages
        outgoing = [
            # notify when user selects something in the viewport.
            "stageSelectionChanged",
            # response to request for children of a prim
            "getChildrenResponse",
            # response to request for primitive being pickable.
            "makePrimsPickableResponse",
            # response to the request to reset camera attributes
            "resetStageResponse",
            # response to camera view switch request
            "cameraViewSwitchResponse",
            # player interaction events
            "playerInteractionEvent",
        ]

        for o in outgoing:
            messaging.register_event_type_to_send(o)
            

        # -- register incoming events/messages
        incoming = {
            # request to get children of a prim
            'getChildrenRequest': self._on_get_children,
            # request to select a prim
            'selectPrimsRequest': self._on_select_prims,
            # request to make primitives pickable
            'makePrimsPickable': self._on_make_pickable,
            # request to make primitives pickable
            'resetStage': self._on_reset_camera,
            # request to switch camera view
            'cameraViewSwitchRequest': self._on_camera_view_switch,
            # physics control request
            'physicsControlRequest': self._on_physics_control,
            # movement commands
            'movement': self._on_movement_command,
            # mouse look commands
            'mouseLook': self._on_mouse_look_command,
            # teleport confirmation
            'teleportConfirmation': self._on_teleport_confirmation,
            # test button click
            'test_button_clicked': self._on_test_button_clicked,
            # UI interaction events
            'ui_interaction': self._on_ui_interaction,
            # movement speed change
            'movementSpeedChange': self._on_movement_speed_change,
            # fog control request
            'fogControlRequest': self._on_fog_control,
        }

        for event_type, handler in incoming.items():
            self._subscriptions.append(
                omni.kit.app.get_app().get_message_bus_event_stream().
                create_subscription_to_pop_by_type(
                    carb.events.type_from_string(event_type), handler
                )
            )

        # -- subscribe to stage events
        event_stream = omni.usd.get_context().get_stage_event_stream()
        self._subscriptions.append(
            event_stream.create_subscription_to_pop(self._on_stage_event)
        )
        
        

    def get_children(self, prim_path, filters=None):
        """
        Collect any children of the given `prim_path`, potentially filtered by `filters`
        """
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return []
        prim = stage.GetPrimAtPath(prim_path)
        if not prim:
            return []

        filter_types = {
            "USDGeom": UsdGeom.Mesh,
            "mesh": UsdGeom.Mesh,
            "xform": UsdGeom.Xform,
            "scope": UsdGeom.Scope,
        }

        children = []
        for child in prim.GetChildren():
            # If a child doesn't pass any filter, we skip it.
            if filters is not None:
                if not any(child.IsA(filter_types[filt]) for filt in filters if filt in filter_types):
                    continue

            child_name = child.GetName()
            child_path = str(prim.GetPath())
            # Skipping over cameras
            if child_name.startswith('OmniverseKit_'):
                continue
            # Also skipping rendering primitives.
            if prim_path == '/' and child_name == 'Render':
                continue
            child_path = child_path if child_path != '/' else ''
            carb.log_info(f'child_path: {child_path}')
            info = {"name": child_name, "path": f'{child_path}/{child_name}'}

            # We return an empty list here to indicate that children are
            # available, but the current app does not support pagination,
            # so we use this to lazy load the stage tree.
            if child.GetChildren():
                info["children"] = []

            children.append(info)

        return children

    def _on_get_children(self, event: carb.events.IEvent) -> None:
        """
        Handler for the `getChildrenRequest` event
        Collects a filtered collection of a given primitives children.
        """
        if event.type == carb.events.type_from_string("getChildrenRequest"):
            carb.log_info(
                "Received message to return list of a prim\'s children"
            )
            message_bus = omni.kit.app.get_app().get_message_bus_event_stream()
            event_type = carb.events.type_from_string("getChildrenResponse")
            children = self.get_children(
                prim_path=event.payload["prim_path"],
                filters=event.payload["filters"]
            )
            payload = {
                "prim_path": event.payload["prim_path"],
                "children": children
            }
            message_bus.dispatch(event_type, payload=payload)
            message_bus.pump()

    def _on_select_prims(self, event: carb.events.IEvent) -> None:
        """
        Handler for `selectPrimsRequest` event.
        Disabled to prevent object highlighting.
        """
        pass

    def _on_stage_event(self, event):
        """
        Hanles all stage related events.

        `omni.usd.StageEventType.SELECTION_CHANGED`:
            Informs the StreamerApp that the selection has changed.
        `omni.usd.StageEventType.ASSETS_LOADED`:
            Informs the StreamerApp that a stage has finished loading
            its assets.
        `omni.usd.StageEventType.OPENED`:
            On stage opened, we collect some of the camera properties
            to allow for them to be reset.
        """
        # Selection changed events disabled to prevent highlighting
        if event.type == int(omni.usd.StageEventType.OPENED):
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            stage_url = stage.GetRootLayer().identifier

            if stage_url:
                # Set the entire stage to not be pickable.
                ctx = omni.usd.get_context()
                ctx.set_pickable("/", False)
                # Clear before using, so that we're sure the data is only
                # from the new stage.
                self._camera_attrs.clear()
                # Capture the active camera's camera data, used to reset
                # the scene to a known good state.
                camera_prim = stage.GetPrimAtPath(get_active_viewport_camera_string())
                if camera_prim:
                    for attr in camera_prim.GetAttributes():
                        self._camera_attrs[attr.GetName()] = attr.Get()

    def _on_reset_camera(self, event: carb.events.IEvent):
        """
        Handler for `resetStage` event.

        Resets the camera back to values collected when the stage was opened.
        A success message is sent if all attributes are succesfully reset, and error message is set otherwise.
        """
        if event.type == carb.events.type_from_string("resetStage"):
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            try:
                if not stage:
                    raise RuntimeError("No stage available for camera reset")

                # Reset the camera.
                # The camera lives on the session layer, which has a higher
                # opinion than the root stage. So we need to explicitly target
                # the session layer when resetting the camera's attributes.
                camera_prim = stage.GetPrimAtPath(
                    get_active_viewport_camera_string()
                )
                if not camera_prim:
                    raise RuntimeError("Active camera prim not found")

                edit_context = Usd.EditContext(
                    stage, Usd.EditTarget(stage.GetSessionLayer())
                )
                with edit_context:
                    for name, value in self._camera_attrs.items():
                        attr = camera_prim.GetAttribute(name)
                        attr.Set(value)
            except Exception as e:
                payload = {"result": "error", "error": str(e)}
            else:
                payload = {"result": "success", "error": ""}
            message_bus = omni.kit.app.get_app().get_message_bus_event_stream()
            event_type = carb.events.type_from_string("resetStageResponse")
            message_bus.dispatch(event_type, payload=payload)
            message_bus.pump()

    def _on_make_pickable(self, event: carb.events.IEvent):
        """
        Handler for `makePrimsPickable` event.
        Disabled to prevent object highlighting.
        """
        if event.type == carb.events.type_from_string("makePrimsPickable"):
            message_bus = omni.kit.app.get_app().get_message_bus_event_stream()
            event_type = carb.events.type_from_string("makePrimsPickableResponse")
            
            # Ensure nothing is pickable
            ctx = omni.usd.get_context()
            ctx.set_pickable("/", False)
            
            # Return success without making anything pickable
            payload = {"result": "success", "error": ""}
            message_bus.dispatch(event_type, payload=payload)
            message_bus.pump()

    def _on_camera_view_switch(self, event: carb.events.IEvent):
        """
        Handler for `cameraViewSwitchRequest` event.
        
        Switches camera view between first person and bird's eye cameras.
        Sends 'cameraViewSwitchResponse' back to streamer with success status.
        """
        if event.type == carb.events.type_from_string("cameraViewSwitchRequest"):
            try:
                view_type = event.payload.get("viewType", "firstPerson")
                carb.log_info(f"Camera view switch request: {view_type}")
                
                # Switch camera view based on type
                success = self._switch_camera_view(view_type)
                
                # Send response
                self._send_camera_view_response(success, "")
                
            except Exception as e:
                carb.log_error(f"Camera view switch error: {e}")
                self._send_camera_view_response(False, str(e))

    def _switch_camera_view(self, view_type):
        """Switch camera view between first person and bird's eye"""
        try:
            from omni.kit.viewport.utility import get_active_viewport
            import omni.usd
            
            # Get the USD context and stage
            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage()
            if not stage:
                carb.log_warn("No USD stage found")
                return False
            
            if view_type == "firstPerson":
                # Switch to first person view (player camera)
                camera_path = "/main_scene/Player/first_person_camera"
                carb.log_info("Switching to first person view (player camera)")
                
            elif view_type == "birdEye":
                # Switch to bird's eye view
                camera_path = "/main_scene/Player/bird_eye_camera"
                carb.log_info("Switching to bird's eye view")
                
            else:
                carb.log_warn(f"Unknown view type: {view_type}")
                return False
            
            # Check if camera exists
            camera_prim = stage.GetPrimAtPath(camera_path)
            if not camera_prim:
                carb.log_warn(f"Camera not found at {camera_path}")
                
                # Debug: List all available prims to help diagnose the issue
                carb.log_info("Available prims in stage:")
                for prim in stage.Traverse():
                    if "camera" in prim.GetName().lower() or "player" in prim.GetName().lower():
                        carb.log_info(f"  Found prim: {prim.GetPath()}")
                
                # Try alternative paths
                alternative_paths = [
                    "/World/Player/bird_eye_camera",
                    "/World/Player/first_person_camera", 
                    "/main_scene/Player/bird_eye_camera",
                    "/main_scene/Player/first_person_camera"
                ]
                
                for alt_path in alternative_paths:
                    alt_prim = stage.GetPrimAtPath(alt_path)
                    if alt_prim:
                        carb.log_info(f"Found camera at alternative path: {alt_path}")
                        camera_path = alt_path
                        camera_prim = alt_prim
                        break
                
                if not camera_prim:
                    return False
            
            # Get the active viewport and set the camera
            viewport = get_active_viewport()
            if not viewport:
                carb.log_warn("No active viewport found")
                return False
            
            # Set the active camera on the viewport
            viewport.set_active_camera(camera_path)
            
            carb.log_info(f"Successfully switched to {view_type} view")
            return True
            
        except Exception as e:
            carb.log_error(f"Switch camera view error: {e}")
            return False

    def _send_camera_view_response(self, success, error_msg):
        """Send camera view switch response message"""
        try:
            message_bus = omni.kit.app.get_app().get_message_bus_event_stream()
            event_type = carb.events.type_from_string("cameraViewSwitchResponse")
            payload = {"result": "success" if success else "error", "error": error_msg}
            message_bus.dispatch(event_type, payload=payload)
            message_bus.pump()
        except Exception as e:
            carb.log_error(f"Send camera view response error: {e}")

    def _on_physics_control(self, event: carb.events.IEvent):
        """
        Handler for `physicsControlRequest` event.
        Controls physics simulation start/stop.
        """
        if event.type == carb.events.type_from_string("physicsControlRequest"):
            try:
                payload = event.payload
                action = payload.get('action', 'start')
                
                carb.log_info(f"Physics control request: {action}")
                
                # Use simple physics handler
                try:
                    from younite.physics_controller_extension.physics_handler import handle_physics_request
                    
                    result = handle_physics_request(action)
                    if result:
                        carb.log_info(f"Physics {action} successful")
                        self._send_physics_response(True, f"Physics {action} successful")
                    else:
                        carb.log_error(f"Physics {action} failed")
                        self._send_physics_response(False, f"Physics {action} failed")
                        
                except ImportError:
                    carb.log_error("Simple physics handler not available")
                    self._send_physics_response(False, "Simple physics handler not available")
                except Exception as e:
                    carb.log_error(f"Error in physics control: {e}")
                    self._send_physics_response(False, f"Error in physics control: {e}")
                    
            except Exception as e:
                carb.log_error(f"Error handling physics control request: {e}")

    def _send_physics_response(self, success, message):
        """Send physics control response back to web viewer"""
        try:
            # Use message bus like camera response
            message_bus = omni.kit.app.get_app().get_message_bus_event_stream()
            event_type = carb.events.type_from_string("physicsControlResponse")
            payload = {"result": "success" if success else "error", "message": message}
            message_bus.dispatch(event_type, payload=payload)
            message_bus.pump()
            carb.log_info(f"Physics response sent: {payload}")
        except Exception as e:
            carb.log_error(f"Error sending physics response: {e}")

    def _on_movement_command(self, event: carb.events.IEvent):
        """Handle movement command from web viewer"""
        try:
            # Extract movement data from payload
            movement_data = {
                'forward': event.payload.get('forward', False),
                'backward': event.payload.get('backward', False),
                'left': event.payload.get('left', False),
                'right': event.payload.get('right', False),
                'up': event.payload.get('up', False),
                'down': event.payload.get('down', False),
                'rotateLeft': event.payload.get('rotateLeft', False),
                'rotateRight': event.payload.get('rotateRight', False),
                'speed': event.payload.get('speed', 0.1)
            }
            
            # Initialize movement handler if not already done
            if not self._movement_handler.is_initialized():
                if not self._movement_handler.initialize():
                    carb.log_error("Failed to initialize movement handler")
                    return
            
            # Handle the movement command
            self._movement_handler.handle_movement_command(movement_data)
                
        except Exception as e:
            carb.log_error(f"Error handling movement command: {e}")

    def _on_mouse_look_command(self, event: carb.events.IEvent):
        """Handle mouse look command from web viewer"""
        try:
            # Extract mouse data from payload
            delta_x = event.payload.get('deltaX', 0)
            delta_y = event.payload.get('deltaY', 0)
            
            # Initialize movement handler if not already done
            if not self._movement_handler.stage:
                if not self._movement_handler.initialize():
                    carb.log_error("Failed to initialize movement handler")
                    return
            
            # Handle the mouse look command
            self._movement_handler.handle_mouse_look_command(delta_x, delta_y)
            
        except Exception as e:
            carb.log_error(f"Error handling mouse look command: {e}")

    def _on_teleport_confirmation(self, event: carb.events.IEvent):
        """Handle teleport confirmation from web viewer"""
        try:
            # Extract teleport data from payload
            teleport_data = {
                'target_position': event.payload.get('target_position', (0, 0, 0)),
                'target_rotation': event.payload.get('target_rotation', (0, 0, 0))
            }
            
            # Initialize movement handler if not already done
            if not self._movement_handler.stage:
                if not self._movement_handler.initialize():
                    carb.log_error("Failed to initialize movement handler")
                    return
            
            # Handle the teleport confirmation
            self._movement_handler.handle_teleport_confirmation(teleport_data)
            
        except Exception as e:
            carb.log_error(f"Error handling teleport confirmation: {e}")

    def _on_test_button_clicked(self, event: carb.events.IEvent):
        """Handle test button click from web viewer"""
        try:
            carb.log_info("Test button clicked - handling teleport to arena")
            
            # Initialize movement handler if not already done
            if not self._movement_handler.stage:
                if not self._movement_handler.initialize():
                    carb.log_error("Failed to initialize movement handler")
                    return
            
            # Teleport player to arena center
            arena_position = (0, 100, 0)  # Arena center, elevated
            arena_rotation = (0, 0, 0)    # Face forward
            
            self._movement_handler._teleport_player_to_location(arena_position, arena_rotation)
            carb.log_info(f"Player teleported to arena center: {arena_position}")
            
        except Exception as e:
            carb.log_error(f"Error handling test button click: {e}")

    def _on_ui_interaction(self, event: carb.events.IEvent):
        """Handle UI interaction events from web viewer"""
        try:
            # Check if this is a test button click by looking at the message content
            message = event.payload.get('message', '')
            if 'Test button clicked' in message:
                # Initialize movement handler if not already done
                if not self._movement_handler.stage:
                    if not self._movement_handler.initialize():
                        carb.log_error("Failed to initialize movement handler")
                        return
                
                # Teleport player to arena center
                arena_position = (0, 1500, 0)  # Arena center, elevated by 15 meters (1500cm)
                arena_rotation = (0, 0, 0)    # Face forward
                
                self._movement_handler._teleport_player_to_location(arena_position, arena_rotation)
            else:
                # Try to extract action from payload
                action = event.payload.get('action', '')
                if not action:
                    # Try to get action from nested payload
                    payload = event.payload.get('payload', {})
                    if isinstance(payload, dict):
                        action = payload.get('action', '')
                
                carb.log_warn(f"Unknown UI interaction action: {action}")
            
        except Exception as e:
            carb.log_error(f"Error handling UI interaction: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")

    def _on_movement_speed_change(self, event: carb.events.IEvent):
        """Handle movement speed change from web viewer"""
        try:
            speed = event.payload.get('speed', 1.0)
            carb.log_info(f"Movement speed changed to: {speed}x")
            
            # Initialize movement handler if not already done
            if not self._movement_handler.is_initialized():
                if not self._movement_handler.initialize():
                    carb.log_error("Failed to initialize movement handler")
                    return
            
            # Update movement speed in the movement handler
            self._movement_handler.set_movement_speed(speed)
            carb.log_info(f"Movement speed updated to {speed}x")
            
        except Exception as e:
            carb.log_error(f"Error handling movement speed change: {e}")

    def _on_fog_control(self, event: carb.events.IEvent):
        """Handle fog control request from web viewer"""
        try:
            enabled = event.payload.get('enabled', True)
            intensity = event.payload.get('intensity', 1.0)
            carb.log_info(f"Fog control request: {'enable' if enabled else 'disable'}, intensity: {intensity}")
            
            # Set the RTX fog settings using carb.settings
            settings = carb.settings.get_settings()
            settings.set('/rtx/fog/enabled', enabled)
            
            # Set fog intensity (fogColorIntensity controls the overall intensity)
            settings.set('/rtx/fog/fogColorIntensity', intensity)
            
            # Log the change
            carb.log_info(f"Fog {'enabled' if enabled else 'disabled'} with intensity {intensity}")
            
        except Exception as e:
            carb.log_error(f"Error handling fog control: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")

    def on_shutdown(self):
        """This is called every time the extension is deactivated. It is used
        to clean up the extension state."""
        # Reseting the state.
        self._subscriptions.clear()
        self._is_external_update = False
        self._camera_attrs.clear()
