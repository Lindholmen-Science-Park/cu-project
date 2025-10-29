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
            # sky control request
            'skyControlRequest': self._on_sky_control,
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

    def _on_sky_control(self, event: carb.events.IEvent):
        """Handle sky control request from web viewer"""
        try:
            payload = event.payload
            carb.log_info(f"Sky control request: {payload}")
            
            # Get the USD stage
            stage = omni.usd.get_context().get_stage()
            if not stage:
                carb.log_error("No USD stage available for sky control")
                return
            
            # Find Environment prim (environment.core reads from here)
            env_prim = stage.GetPrimAtPath("/Environment")
            if not env_prim:
                # Try alternative paths
                for alt_path in ["/World/Environment", "/main_scene/Environment"]:
                    alt_prim = stage.GetPrimAtPath(alt_path)
                    if alt_prim:
                        env_prim = alt_prim
                        carb.log_info(f"Found Environment at alternative path: {alt_path}")
                        break
            
            # Find sky shader prim (for shader-level attributes)
            sky_shader_path = "/Environment/sky/Looks/SkyMaterial/Shader"
            sky_shader_prim = stage.GetPrimAtPath(sky_shader_path)
            
            if not sky_shader_prim:
                carb.log_warn(f"Sky shader not found at {sky_shader_path}, trying alternative paths...")
                for alt_path in [
                    "/World/Environment/sky/Looks/SkyMaterial/Shader",
                    "/main_scene/Environment/sky/Looks/SkyMaterial/Shader",
                ]:
                    alt_prim = stage.GetPrimAtPath(alt_path)
                    if alt_prim:
                        carb.log_info(f"Found sky shader at alternative path: {alt_path}")
                        sky_shader_path = alt_path
                        sky_shader_prim = alt_prim
                        break
            
            # Find sun positioning prims for calculating sun position
            axis_sha_paths = [
                "/Environment/sky/AxisNorth/AxisLatitude/AxisSHA",
                "/World/Environment/sky/AxisNorth/AxisLatitude/AxisSHA",
                "/main_scene/Environment/sky/AxisNorth/AxisLatitude/AxisSHA",
            ]
            axis_declination_paths = [
                "/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination",
                "/World/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination",
                "/main_scene/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination",
            ]
            axis_azimuth_paths = [
                "/Environment/sky/AxisNorth/AxisAzimuth",
                "/World/Environment/sky/AxisNorth/AxisAzimuth",
                "/main_scene/Environment/sky/AxisNorth/AxisAzimuth",
            ]
            axis_elevation_paths = [
                "/Environment/sky/AxisNorth/AxisAzimuth/AxisElevation",
                "/World/Environment/sky/AxisNorth/AxisAzimuth/AxisElevation",
                "/main_scene/Environment/sky/AxisNorth/AxisAzimuth/AxisElevation",
            ]
            
            axis_sha_prim = None
            axis_declination_prim = None
            axis_azimuth_prim = None
            axis_elevation_prim = None
            
            for sha_path in axis_sha_paths:
                sha_prim = stage.GetPrimAtPath(sha_path)
                if sha_prim:
                    axis_sha_prim = sha_prim
                    carb.log_info(f"Found AxisSHA at: {sha_path}")
                    break
            
            for dec_path in axis_declination_paths:
                dec_prim = stage.GetPrimAtPath(dec_path)
                if dec_prim:
                    axis_declination_prim = dec_prim
                    carb.log_info(f"Found AxisDeclination at: {dec_path}")
                    break
            
            for az_path in axis_azimuth_paths:
                az_prim = stage.GetPrimAtPath(az_path)
                if az_prim:
                    axis_azimuth_prim = az_prim
                    carb.log_info(f"Found AxisAzimuth at: {az_path}")
                    break
            
            for el_path in axis_elevation_paths:
                el_prim = stage.GetPrimAtPath(el_path)
                if el_prim:
                    axis_elevation_prim = el_prim
                    carb.log_info(f"Found AxisElevation at: {el_path}")
                    break
            
            # Find DistantLight (sun) - this controls directional lighting
            distant_light_paths = [
                "/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination/DistantLight",
                "/World/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination/DistantLight",
                "/main_scene/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination/DistantLight",
            ]
            distant_light_prim = None
            for light_path in distant_light_paths:
                light_prim = stage.GetPrimAtPath(light_path)
                if light_prim:
                    distant_light_prim = light_prim
                    carb.log_info(f"Found DistantLight at: {light_path}")
                    break
            
            # Use session layer to edit attributes (required for referenced USD files)
            edit_context = Usd.EditContext(stage, Usd.EditTarget(stage.GetSessionLayer()))
            
            with edit_context:
                import math
                
                # Helper function to set or create attribute on any prim
                def set_attribute(prim, attr_name, value, attr_type=float):
                    """Set or create an attribute on a prim"""
                    if not prim:
                        return False
                    
                    attr = prim.GetAttribute(attr_name)
                    
                    if not attr:
                        # Create the attribute if it doesn't exist
                        if attr_type == float:
                            attr = prim.CreateAttribute(attr_name, Usd.Tokens.Float)
                        elif attr_type == bool:
                            attr = prim.CreateAttribute(attr_name, Usd.Tokens.Bool)
                        elif attr_type == int:
                            attr = prim.CreateAttribute(attr_name, Usd.Tokens.Int)
                        else:
                            carb.log_warn(f"Unknown attribute type {attr_type} for {attr_name}")
                            return False
                    
                    if attr:
                        try:
                            # Convert value to appropriate type
                            if attr_type == bool:
                                converted_value = bool(value)
                            elif attr_type == int:
                                converted_value = int(value)
                            else:
                                converted_value = float(value)
                            
                            # Set the attribute value
                            success = attr.Set(converted_value)
                            if success:
                                carb.log_info(f"Set {prim.GetPath()}.{attr_name} to {converted_value}")
                            else:
                                carb.log_warn(f"Failed to set {prim.GetPath()}.{attr_name} to {converted_value}")
                            return success
                        except Exception as e:
                            carb.log_error(f"Error setting {attr_name}: {e}")
                            return False
                    return False
                
                # Helper function to calculate solar angles
                def calculate_solar_angles(time_of_day, day_of_year, latitude=51.426):
                    """Calculate solar position angles based on time and date"""
                    # Convert time of day (0-24) to hour angle
                    # Hour angle: 0 at noon, negative before noon, positive after noon
                    # SHA (Solar Hour Angle) in degrees: 15 * (12 - time_of_day)
                    sha_degrees = 15.0 * (12.0 - time_of_day)
                    
                    # Declination: angle of sun above/below equator based on day of year
                    # Formula: 23.45 * sin(360 * (284 + day_of_year) / 365) in degrees
                    declination_rad = math.radians(360.0 * (284.0 + day_of_year) / 365.0)
                    declination_degrees = 23.45 * math.sin(declination_rad)
                    
                    # Calculate elevation and azimuth from SHA and declination
                    # Elevation = arcsin(sin(lat)*sin(dec) + cos(lat)*cos(dec)*cos(SHA))
                    lat_rad = math.radians(latitude)
                    sha_rad = math.radians(sha_degrees)
                    dec_rad = math.radians(declination_degrees)
                    
                    elevation_rad = math.asin(
                        math.sin(lat_rad) * math.sin(dec_rad) + 
                        math.cos(lat_rad) * math.cos(dec_rad) * math.cos(sha_rad)
                    )
                    elevation_degrees = math.degrees(elevation_rad)
                    
                    # Azimuth (0 = north, 90 = east, 180 = south, 270 = west)
                    # Formula depends on elevation and SHA
                    if elevation_degrees > 0:
                        az_cos = (math.sin(dec_rad) - math.sin(elevation_rad) * math.sin(lat_rad)) / (
                            math.cos(elevation_rad) * math.cos(lat_rad)
                        )
                        az_cos = max(-1.0, min(1.0, az_cos))  # Clamp to valid range
                        azimuth_rad = math.acos(az_cos)
                        # Adjust based on SHA sign (morning/afternoon)
                        if sha_degrees > 0:  # Afternoon
                            azimuth_degrees = 180.0 - math.degrees(azimuth_rad)
                        else:  # Morning
                            azimuth_degrees = 180.0 + math.degrees(azimuth_rad)
                    else:
                        azimuth_degrees = 180.0  # Sun below horizon
                    
                    return {
                        'sha': sha_degrees,
                        'declination': declination_degrees,
                        'elevation': elevation_degrees,
                        'azimuth': azimuth_degrees
                    }
                
                # Update BOTH Environment-level AND shader-level attributes
                # Environment-level attributes are used by environment.core extension
                # Shader-level attributes control the actual sky rendering
                
                # Get current values for calculations
                current_time = payload.get('timeOfDay', None)
                current_day = payload.get('dayOfYear', None)
                current_lat = payload.get('latitude', None)
                
                # Get latitude for calculations (use provided or get from stage)
                latitude = 57.7089  # Default: Gothenburg, Sweden
                if current_lat is not None:
                    latitude = float(current_lat)
                elif sky_shader_prim:
                    lat_attr = sky_shader_prim.GetAttribute('inputs:Latitude')
                    if lat_attr:
                        latitude = lat_attr.Get() or latitude
                
                # Get day of year for calculations
                day_of_year = 100  # Default
                if current_day is not None:
                    day_of_year = float(current_day)
                elif sky_shader_prim:
                    day_attr = sky_shader_prim.GetAttribute('inputs:DayOfYear')
                    if day_attr:
                        day_of_year = day_attr.Get() or day_of_year
                
                # Get time of day for calculations
                time_of_day = 14.0  # Default
                if current_time is not None:
                    time_of_day = float(current_time)
                elif sky_shader_prim:
                    time_attr = sky_shader_prim.GetAttribute('inputs:TimeOfDay')
                    if time_attr:
                        time_of_day = time_attr.Get() or time_of_day
                
                # Calculate solar angles if TimeOfDay, DayOfYear, or Latitude are being changed
                recalculate_sun = 'timeOfDay' in payload or 'dayOfYear' in payload or 'latitude' in payload
                if recalculate_sun:
                    solar_angles = calculate_solar_angles(time_of_day, day_of_year, latitude)
                    carb.log_info(f"Calculated solar angles - SHA: {solar_angles['sha']:.2f}°, "
                                f"Declination: {solar_angles['declination']:.2f}°, "
                                f"Elevation: {solar_angles['elevation']:.2f}°, "
                                f"Azimuth: {solar_angles['azimuth']:.2f}°")
                
                # Time of Day (0-24 hours)
                if 'timeOfDay' in payload:
                    time_of_day = float(payload['timeOfDay'])
                    # Set Environment-level attribute (environment.core reads this)
                    if env_prim:
                        set_attribute(env_prim, 'time:current', time_of_day, float)
                    # Set shader-level attribute
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:TimeOfDay', time_of_day, float)
                        # Also update SHA (Solar Hour Angle) if shader has it
                        if recalculate_sun:
                            set_attribute(sky_shader_prim, 'inputs:SHA', solar_angles['sha'], float)
                    
                    # Update sun position via rotation axes
                    if recalculate_sun and axis_sha_prim:
                        # SHA rotation is around X axis (first value in rotateZYX)
                        # Convert SHA to rotation: 0° SHA (noon) = 180° rotation, ±180° SHA = 0° rotation
                        sha_rotation_x = 180.0 - solar_angles['sha']
                        from pxr import Gf
                        rot_attr = axis_sha_prim.GetAttribute('xformOp:rotateZYX')
                        if rot_attr:
                            current_rot = rot_attr.Get()
                            if current_rot:
                                new_rot = Gf.Vec3d(sha_rotation_x, current_rot[1], current_rot[2])
                            else:
                                new_rot = Gf.Vec3d(sha_rotation_x, 0.0, 0.0)
                            rot_attr.Set(new_rot)
                            carb.log_info(f"Set AxisSHA rotation X to {sha_rotation_x}°")
                        else:
                            # Create the transform op if it doesn't exist
                            from pxr import UsdGeom
                            xformable = UsdGeom.Xformable(axis_sha_prim)
                            op = xformable.AddRotateZYXOp()
                            if op:
                                op.Set(Gf.Vec3d(sha_rotation_x, 0.0, 0.0))
                                carb.log_info(f"Created and set AxisSHA rotation X to {sha_rotation_x}°")
                    
                    # Update Azimuth if calculated
                    if recalculate_sun and axis_azimuth_prim:
                        azimuth_rotation_y = solar_angles['azimuth']
                        from pxr import Gf
                        rot_attr = axis_azimuth_prim.GetAttribute('xformOp:rotateZYX')
                        if rot_attr:
                            current_rot = rot_attr.Get()
                            if current_rot:
                                new_rot = Gf.Vec3d(current_rot[0], azimuth_rotation_y, current_rot[2])
                            else:
                                new_rot = Gf.Vec3d(0.0, azimuth_rotation_y, 0.0)
                            rot_attr.Set(new_rot)
                            carb.log_info(f"Set AxisAzimuth rotation Y to {azimuth_rotation_y}°")
                        else:
                            from pxr import UsdGeom
                            xformable = UsdGeom.Xformable(axis_azimuth_prim)
                            op = xformable.AddRotateZYXOp()
                            if op:
                                op.Set(Gf.Vec3d(0.0, azimuth_rotation_y, 0.0))
                                carb.log_info(f"Created and set AxisAzimuth rotation Y to {azimuth_rotation_y}°")
                    
                    # Update Elevation if calculated
                    if recalculate_sun and axis_elevation_prim and sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:Elevation', solar_angles['elevation'], float)
                        elevation_rotation_z = solar_angles['elevation']
                        from pxr import Gf
                        rot_attr = axis_elevation_prim.GetAttribute('xformOp:rotateZYX')
                        if rot_attr:
                            current_rot = rot_attr.Get()
                            if current_rot:
                                new_rot = Gf.Vec3d(current_rot[0], current_rot[1], elevation_rotation_z)
                            else:
                                new_rot = Gf.Vec3d(0.0, 0.0, elevation_rotation_z)
                            rot_attr.Set(new_rot)
                            carb.log_info(f"Set AxisElevation rotation Z to {elevation_rotation_z}°")
                        else:
                            from pxr import UsdGeom
                            xformable = UsdGeom.Xformable(axis_elevation_prim)
                            op = xformable.AddRotateZYXOp()
                            if op:
                                op.Set(Gf.Vec3d(0.0, 0.0, elevation_rotation_z))
                                carb.log_info(f"Created and set AxisElevation rotation Z to {elevation_rotation_z}°")
                    
                    # Update Azimuth value in shader
                    if recalculate_sun and sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:Azimuth', solar_angles['azimuth'], float)
                    
                    # Update sun intensity based on time of day and elevation
                    if distant_light_prim:
                        if recalculate_sun and solar_angles['elevation'] <= 0:
                            # Sun below horizon - no light
                            set_attribute(distant_light_prim, 'inputs:intensity', 0.0, float)
                        elif recalculate_sun and solar_angles['elevation'] < 10:
                            # Low elevation - reduced intensity
                            intensity = 2000.0 * (solar_angles['elevation'] / 10.0)
                            set_attribute(distant_light_prim, 'inputs:intensity', intensity, float)
                        elif time_of_day < 6 or time_of_day >= 20:
                            # Night time - minimal sun
                            set_attribute(distant_light_prim, 'inputs:intensity', 0.0, float)
                        elif time_of_day < 8 or time_of_day >= 18:
                            # Dawn/Dusk - reduced intensity
                            set_attribute(distant_light_prim, 'inputs:intensity', 2000.0, float)
                        else:
                            # Day time - full intensity
                            set_attribute(distant_light_prim, 'inputs:intensity', 5000.0, float)
                    
                    carb.log_info(f"TimeOfDay updated to {time_of_day} - sun position recalculated")
                
                # Cloud Coverage (0-1) - Note: User reports it works inversely (1.0 = clearer)
                # So we keep it as-is since it's working, just documented
                if 'cloudCoverage' in payload:
                    cloud_coverage = float(payload['cloudCoverage'])
                    # Set Environment-level attribute
                    if env_prim:
                        set_attribute(env_prim, 'weather:cloud_coverage', cloud_coverage, float)
                    # Set shader-level attribute
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:CloudCoverage', cloud_coverage, float)
                
                # Haze (0-1)
                if 'haze' in payload:
                    haze_value = float(payload['haze'])
                    # Set Environment-level attribute
                    if env_prim:
                        set_attribute(env_prim, 'weather:haze', haze_value, float)
                    # Set shader-level attribute
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:haze', haze_value, float)
                
                # Day of Year (1-365) - Affects sun position and lighting
                if 'dayOfYear' in payload:
                    day_of_year = float(payload['dayOfYear'])
                    # Set shader-level attribute (DayOfYear affects declination calculation)
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:DayOfYear', day_of_year, float)
                    
                    # Recalculate solar angles if needed
                    if recalculate_sun:
                        # Update Declination rotation axis
                        if axis_declination_prim:
                            from pxr import Gf
                            declination_rotation_z = solar_angles['declination']
                            rot_attr = axis_declination_prim.GetAttribute('xformOp:rotateZYX')
                            if rot_attr:
                                current_rot = rot_attr.Get()
                                if current_rot:
                                    new_rot = Gf.Vec3d(current_rot[0], current_rot[1], declination_rotation_z)
                                else:
                                    new_rot = Gf.Vec3d(0.0, 0.0, declination_rotation_z)
                                rot_attr.Set(new_rot)
                                carb.log_info(f"Set AxisDeclination rotation Z to {declination_rotation_z}°")
                            else:
                                from pxr import UsdGeom
                                xformable = UsdGeom.Xformable(axis_declination_prim)
                                op = xformable.AddRotateZYXOp()
                                if op:
                                    op.Set(Gf.Vec3d(0.0, 0.0, declination_rotation_z))
                                    carb.log_info(f"Created and set AxisDeclination rotation Z to {declination_rotation_z}°")
                        
                        # Update Declination value in shader
                        if sky_shader_prim:
                            set_attribute(sky_shader_prim, 'inputs:Declination', solar_angles['declination'], float)
                            # Also recalculate elevation and azimuth since declination changed
                            set_attribute(sky_shader_prim, 'inputs:Elevation', solar_angles['elevation'], float)
                            set_attribute(sky_shader_prim, 'inputs:Azimuth', solar_angles['azimuth'], float)
                        
                        # Update elevation and azimuth rotations if they need to change
                        if axis_elevation_prim:
                            from pxr import Gf
                            elevation_rotation_z = solar_angles['elevation']
                            rot_attr = axis_elevation_prim.GetAttribute('xformOp:rotateZYX')
                            if rot_attr:
                                current_rot = rot_attr.Get()
                                if current_rot:
                                    new_rot = Gf.Vec3d(current_rot[0], current_rot[1], elevation_rotation_z)
                                else:
                                    new_rot = Gf.Vec3d(0.0, 0.0, elevation_rotation_z)
                                rot_attr.Set(new_rot)
                                carb.log_info(f"Updated AxisElevation rotation Z to {elevation_rotation_z}°")
                        
                        if axis_azimuth_prim:
                            from pxr import Gf
                            azimuth_rotation_y = solar_angles['azimuth']
                            rot_attr = axis_azimuth_prim.GetAttribute('xformOp:rotateZYX')
                            if rot_attr:
                                current_rot = rot_attr.Get()
                                if current_rot:
                                    new_rot = Gf.Vec3d(current_rot[0], azimuth_rotation_y, current_rot[2])
                                else:
                                    new_rot = Gf.Vec3d(0.0, azimuth_rotation_y, 0.0)
                                rot_attr.Set(new_rot)
                                carb.log_info(f"Updated AxisAzimuth rotation Y to {azimuth_rotation_y}°")
                    
                    carb.log_info(f"DayOfYear updated to {day_of_year} - sun position recalculated")
                
                # Latitude
                if 'latitude' in payload:
                    latitude = float(payload['latitude'])
                    if env_prim:
                        set_attribute(env_prim, 'location:latitude', latitude, float)
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:Latitude', latitude, float)
                    
                    # Recalculate solar angles with new latitude
                    solar_angles = calculate_solar_angles(time_of_day, day_of_year, latitude)
                    carb.log_info(f"Recalculated solar angles with new latitude - SHA: {solar_angles['sha']:.2f}°, "
                                f"Declination: {solar_angles['declination']:.2f}°, "
                                f"Elevation: {solar_angles['elevation']:.2f}°, "
                                f"Azimuth: {solar_angles['azimuth']:.2f}°")
                    
                    # Update sun position axes
                    if axis_sha_prim:
                        from pxr import Gf
                        sha_rotation_x = 180.0 - solar_angles['sha']
                        rot_attr = axis_sha_prim.GetAttribute('xformOp:rotateZYX')
                        if rot_attr:
                            current_rot = rot_attr.Get()
                            if current_rot:
                                new_rot = Gf.Vec3d(sha_rotation_x, current_rot[1], current_rot[2])
                            else:
                                new_rot = Gf.Vec3d(sha_rotation_x, 0.0, 0.0)
                            rot_attr.Set(new_rot)
                    
                    if axis_declination_prim:
                        from pxr import Gf
                        declination_rotation_z = solar_angles['declination']
                        rot_attr = axis_declination_prim.GetAttribute('xformOp:rotateZYX')
                        if rot_attr:
                            current_rot = rot_attr.Get()
                            if current_rot:
                                new_rot = Gf.Vec3d(current_rot[0], current_rot[1], declination_rotation_z)
                            else:
                                new_rot = Gf.Vec3d(0.0, 0.0, declination_rotation_z)
                            rot_attr.Set(new_rot)
                    
                    if axis_azimuth_prim:
                        from pxr import Gf
                        azimuth_rotation_y = solar_angles['azimuth']
                        rot_attr = axis_azimuth_prim.GetAttribute('xformOp:rotateZYX')
                        if rot_attr:
                            current_rot = rot_attr.Get()
                            if current_rot:
                                new_rot = Gf.Vec3d(current_rot[0], azimuth_rotation_y, current_rot[2])
                            else:
                                new_rot = Gf.Vec3d(0.0, azimuth_rotation_y, 0.0)
                            rot_attr.Set(new_rot)
                    
                    if axis_elevation_prim:
                        from pxr import Gf
                        elevation_rotation_z = solar_angles['elevation']
                        rot_attr = axis_elevation_prim.GetAttribute('xformOp:rotateZYX')
                        if rot_attr:
                            current_rot = rot_attr.Get()
                            if current_rot:
                                new_rot = Gf.Vec3d(current_rot[0], current_rot[1], elevation_rotation_z)
                            else:
                                new_rot = Gf.Vec3d(0.0, 0.0, elevation_rotation_z)
                            rot_attr.Set(new_rot)
                    
                    # Update shader attributes
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:SHA', solar_angles['sha'], float)
                        set_attribute(sky_shader_prim, 'inputs:Declination', solar_angles['declination'], float)
                        set_attribute(sky_shader_prim, 'inputs:Elevation', solar_angles['elevation'], float)
                        set_attribute(sky_shader_prim, 'inputs:Azimuth', solar_angles['azimuth'], float)
                    
                    carb.log_info(f"Latitude updated to {latitude} - sun position recalculated")
                
                # Longitude
                if 'longitude' in payload:
                    longitude = float(payload['longitude'])
                    if env_prim:
                        set_attribute(env_prim, 'location:longitude', longitude, float)
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:Longitude', longitude, float)
                
                # Cumulus Enabled (bool)
                if 'cumulusEnabled' in payload:
                    cumulus_enabled = bool(payload['cumulusEnabled'])
                    # Set Environment-level attribute
                    if env_prim:
                        set_attribute(env_prim, 'weather:cumulus_enabled', cumulus_enabled, bool)
                    # Set shader-level attribute
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, 'inputs:CumulusEnabled', cumulus_enabled, bool)
            
            # Force render update to pick up sky changes
            try:
                from omni.kit.viewport.utility import get_active_viewport
                viewport = get_active_viewport()
                if viewport:
                    # Force viewport to update
                    viewport.set_active_camera(viewport.get_active_camera())
                    carb.log_info("Forced viewport refresh for sky changes")
            except Exception as e:
                carb.log_warn(f"Could not force viewport refresh: {e}")
            
            carb.log_info("Sky control applied successfully")
            
        except Exception as e:
            carb.log_error(f"Error handling sky control: {e}")
            import traceback
            carb.log_error(f"Traceback: {traceback.format_exc()}")

    def on_shutdown(self):
        """This is called every time the extension is deactivated. It is used
        to clean up the extension state."""
        # Reseting the state.
        self._subscriptions.clear()
        self._is_external_update = False
        self._camera_attrs.clear()
