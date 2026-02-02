# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# Copied from the old monolith (keep behavior).

"""
Modern Movement Controller for Kit 108
Uses carb.input for WASD movement and Events 2.0 for custom commands
"""

import omni.appwindow
import carb.input as ci
import carb.events as ev
import carb
import omni.kit.app
import omni.timeline
from typing import Dict, Optional, Callable


class ModernMovementController:
    """
    Modern movement controller using Kit 108 recommended patterns:
    - carb.input for WASD movement (no JSON parsing)
    - Events 2.0 for custom app-specific commands
    - WebRTC data channel for browser communication
    """

    def __init__(self, movement_callback: Optional[Callable] = None):
        """
        Initialize the modern movement controller

        Args:
            movement_callback: Callback function to handle movement updates
                              Called with (dt: float, movement_state: Dict[str, bool])
        """
        self._movement_callback = movement_callback

        # Initialize carb.input for WASD movement
        self._setup_keyboard_input()

        # Initialize Events 2.0 for custom commands (when needed)
        # self._setup_events_2_0()  # Skip for now - not needed for basic movement

        # Movement state tracking (desktop + mobile-friendly)
        self._moving = {"W": False, "A": False, "S": False, "D": False, "Q": False, "E": False}

        # Joystick input from web (mobile view) - normalized -1..1
        self._joystick_forward = 0.0
        self._joystick_right = 0.0
        self._joystick_deadzone = 0.1

        # Look joystick (right joystick) - yaw (turn), pitch (look up/down) - normalized -1..1
        self._look_joystick_yaw = 0.0
        self._look_joystick_pitch = 0.0
        self._look_joystick_deadzone = 0.1
        self._look_joystick_pitch_max = 15.0  # Max look up/down in degrees

        # Input enabled/disabled state (for chat input focus)
        self._input_enabled = True

        # Player controller for actual movement
        self._player_controller = None

        # Timeline interface for play/pause
        self._timeline = None
        try:
            self._timeline = omni.timeline.get_timeline_interface()
        except Exception as e:
            print(f"Timeline interface not available: {e}")

        # Mouse look state
        self._mouse_sensitivity = 0.1
        self._mouse_delta = [0.0, 0.0]  # [delta_x, delta_y]
        self._yaw = 0.0
        self._pitch = 0.0
        self._pitch_min = -89.0
        self._pitch_max = 89.0

        # Setup mouse input for mouselook
        self._mouse = None
        self._mouse_sub_id = None
        self._setup_mouse_input()

        print("Modern Movement Controller initialized with carb.input + Events 2.0")

    def _setup_keyboard_input(self):
        """Setup direct keyboard input using carb.input"""
        try:
            win = omni.appwindow.get_default_app_window()
            self._keyboard = win.get_keyboard()
            self._input = ci.acquire_input_interface()

            # Subscribe to keyboard events
            self._sub_id = self._input.subscribe_to_keyboard_events(
                self._keyboard, self._on_keyboard_event
            )

            print("Keyboard input setup complete - WASD movement ready")

        except Exception as e:
            print(f"Failed to setup keyboard input: {e}")
            self._keyboard = None
            self._input = None
            self._sub_id = None

    def _setup_mouse_input(self):
        """Setup mouse input for mouselook"""
        try:
            win = omni.appwindow.get_default_app_window()
            self._mouse = win.get_mouse()

            if self._input and self._mouse:
                # Subscribe to mouse events (carb.input uses subscribe_to_mouse_events)
                try:
                    self._mouse_sub_id = self._input.subscribe_to_mouse_events(
                        self._mouse, self._on_mouse_event
                    )
                except AttributeError:
                    # Mouse events might not be available in this version
                    print("Mouse events subscription not available - mouselook disabled")
                    self._mouse_sub_id = None
            else:
                print("Mouse or input interface not available")

        except Exception as e:
            print(f"Failed to setup mouse input: {e}")
            self._mouse = None
            self._mouse_sub_id = None

    def _on_mouse_event(self, e: ci.MouseEvent):
        """Enable pointer lock/mouse capture for mouselook on RMB."""
        if not self._input:
            return 0
        try:
            import omni.kit.viewport.utility as vp_utils, omni.appwindow as aw
            vp = vp_utils.get_active_viewport()
            win = aw.get_default_app_window()
            # Use explicit DOWN/UP event types for RMB
            if e.type == ci.MouseEventType.RIGHT_BUTTON_DOWN and vp:
                try:
                    if hasattr(vp, 'set_mouse_capture'):
                        vp.set_mouse_capture(True)
                    if hasattr(vp, 'set_mouse_input_enabled'):
                        vp.set_mouse_input_enabled(True)
                    if hasattr(vp, 'set_keyboard_input_enabled'):
                        vp.set_keyboard_input_enabled(True)
                    if hasattr(win, 'set_cursor_visible'):
                        win.set_cursor_visible(False)
                    print("Viewport mouse capture enabled (RMB)")
                except Exception:
                    pass
                return 0
            if e.type == ci.MouseEventType.RIGHT_BUTTON_UP and vp:
                try:
                    if hasattr(vp, 'set_mouse_capture'):
                        vp.set_mouse_capture(False)
                    if hasattr(win, 'set_cursor_visible'):
                        win.set_cursor_visible(True)
                    print("Viewport mouse capture released (RMB)")
                except Exception:
                    pass
                return 0
        except Exception:
            pass
        # Track deltas (optional)
        try:
            if e.type == ci.MouseEventType.MOVE and hasattr(e, 'mouse_delta_x') and hasattr(e, 'mouse_delta_y'):
                self._mouse_delta = [e.mouse_delta_x * self._mouse_sensitivity, e.mouse_delta_y * self._mouse_sensitivity]
        except Exception:
            pass
        return 0

    def _setup_events_2_0(self):
        """Setup Events 2.0 for custom app-specific commands"""
        try:
            # For now, skip Events 2.0 setup to avoid errors
            # We'll implement this later when we have proper custom commands
            print("Events 2.0 setup skipped - will implement when needed")
            self._dispatcher = None
            self._event_subscriptions = []

        except Exception as e:
            print(f"Failed to setup Events 2.0: {e}")
            self._dispatcher = None
            self._event_subscriptions = []

    def _on_keyboard_event(self, e: ci.KeyboardEvent):
        """
        Handle keyboard events for WASD movement
        This replaces the deprecated message bus approach
        """
        if not self._input:
            return 0  # EVENT_HANDLED

        # If input is disabled (e.g., chat input is focused), ignore movement keys
        if not self._input_enabled:
            # Still handle ESC and other non-movement keys
            if hasattr(ci.KeyboardInput, 'ESCAPE') and e.input == ci.KeyboardInput.ESCAPE:
                if e.type == ci.KeyboardEventType.KEY_PRESS:
                    try:
                        import omni.kit.viewport.utility as vp_utils
                        vp = vp_utils.get_active_viewport()
                        if vp and hasattr(vp, 'set_mouse_capture'):
                            vp.set_mouse_capture(False)
                            print("Viewport mouse capture released (ESC)")
                    except Exception:
                        pass
                return 0
            # Ignore all movement keys when input is disabled
            return 0  # EVENT_HANDLED

        # Handle Space key for jump (timeline runs globally in background)
        if e.input == ci.KeyboardInput.SPACE:
            if e.type == ci.KeyboardEventType.KEY_PRESS:
                # Trigger jump and suppress stray strafe this frame
                self._handle_jump()
                self._moving["A"] = False
                self._moving["D"] = False
            return 0  # EVENT_HANDLED
        # ESC releases pointer lock if captured
        if hasattr(ci.KeyboardInput, 'ESCAPE') and e.input == ci.KeyboardInput.ESCAPE:
            if e.type == ci.KeyboardEventType.KEY_PRESS:
                try:
                    import omni.kit.viewport.utility as vp_utils
                    vp = vp_utils.get_active_viewport()
                    if vp and hasattr(vp, 'set_mouse_capture'):
                        vp.set_mouse_capture(False)
                        print("Viewport mouse capture released (ESC)")
                except Exception:
                    pass
            return 0

        # Map keyboard inputs to movement/rotation keys (support enum name variants)
        def _is_input(inp, names):
            for n in names:
                if hasattr(ci.KeyboardInput, n) and inp == getattr(ci.KeyboardInput, n):
                    return True
            return False

        key = None
        if _is_input(e.input, ["W", "KEY_W", "LetterW", "LETTER_W"]):
            key = "W"
        elif _is_input(e.input, ["A", "KEY_A", "LetterA", "LETTER_A"]):
            key = "A"
        elif _is_input(e.input, ["S", "KEY_S", "LetterS", "LETTER_S"]):
            key = "S"
        elif _is_input(e.input, ["D", "KEY_D", "LetterD", "LETTER_D"]):
            key = "D"
        elif _is_input(e.input, ["Q", "KEY_Q", "LetterQ", "LETTER_Q"]):
            key = "Q"  # rotate left (yaw -)
        elif _is_input(e.input, ["E", "KEY_E", "LetterE", "LETTER_E"]):
            key = "E"  # rotate right (yaw +)

        if key is None:
            return 0  # EVENT_HANDLED

        # Update movement state
        if e.type in (ci.KeyboardEventType.KEY_PRESS, ci.KeyboardEventType.KEY_REPEAT):
            self._moving[key] = True
        elif e.type == ci.KeyboardEventType.KEY_RELEASE:
            self._moving[key] = False

        return 0  # EVENT_HANDLED

    def _handle_jump(self):
        """Handle jump action (Space key)"""
        try:
            if self._player_controller and hasattr(self._player_controller, 'jump'):
                result = self._player_controller.jump()
                if not result:
                    print("[JUMP] ⚠️ Jump action called but returned False")
            else:
                print("[JUMP] ❌ Jump not available - no player controller or jump method")
        except Exception as e:
            print(f"[JUMP] ❌ Error handling jump: {e}")
            import traceback
            traceback.print_exc()

    def update(self, dt: float):
        """
        Update movement - called each frame
        Merges joystick (mobile) and keyboard (WASD) input. Joystick takes precedence when active.
        """
        movement_state = self._moving.copy()

        # Joystick active when beyond deadzone
        jf = self._joystick_forward
        jr = self._joystick_right
        joystick_active = abs(jf) > self._joystick_deadzone or abs(jr) > self._joystick_deadzone

        if joystick_active:
            # Use joystick: pass analog forward/right (extension will use these)
            movement_state["forward"] = jf
            movement_state["right"] = jr
        else:
            # Ensure no analog keys when using keyboard
            movement_state.pop("forward", None)
            movement_state.pop("right", None)

        if self._movement_callback:
            self._movement_callback(dt, movement_state)

        # Apply yaw/pitch to first_person_camera from mouse, Q/E keys, and look joystick
        try:
            import omni.usd
            from pxr import UsdGeom, Gf
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            dx, dy = self._mouse_delta
            self._mouse_delta = [0.0, 0.0]
            # Keyboard rotation (Q/E): gentle yaw when held
            yaw_step = 1.6  # 2x base yaw (~96 deg/s at 60fps)
            if self._moving.get("Q", False):
                self._yaw += yaw_step
            if self._moving.get("E", False):
                self._yaw += -yaw_step
            # Mouse delta
            self._yaw += dx
            self._pitch += -dy
            self._pitch = max(self._pitch_min, min(self._pitch_max, self._pitch))
            # Look joystick (right joystick - mobile): yaw like Q/E, pitch clamped to ±45 deg
            ljy = self._look_joystick_yaw
            ljp = self._look_joystick_pitch
            look_joystick_yaw_active = abs(ljy) > self._look_joystick_deadzone
            look_joystick_pitch_active = abs(ljp) > self._look_joystick_deadzone
            look_joystick_active = look_joystick_yaw_active or look_joystick_pitch_active
            if look_joystick_active:
                yaw_sens = 1.2  # Same as Q/E
                pitch_sens = 1.0
                self._yaw += ljy * yaw_sens
                if look_joystick_pitch_active:
                    self._pitch += ljp * pitch_sens
                    # Look joystick pitch: clamp to ±45 deg (look up/down only)
                    self._pitch = max(-self._look_joystick_pitch_max, min(self._look_joystick_pitch_max, self._pitch))
            # Apply to camera if any rotation changed
            if dx != 0.0 or dy != 0.0 or self._moving.get("Q", False) or self._moving.get("E", False) or look_joystick_active:
                if hasattr(self, '_player_controller') and self._player_controller and hasattr(self._player_controller, 'camera_path'):
                    cam_prim = stage.GetPrimAtPath(self._player_controller.camera_path)
                    if cam_prim and cam_prim.IsValid():
                        xform = UsdGeom.Xformable(cam_prim)
                        rot_op = xform.GetRotateXYZOp()
                        if not rot_op:
                            rot_op = xform.AddRotateXYZOp()
                        rot_op.Set(Gf.Vec3d(self._pitch, self._yaw, 0.0))
        except Exception:
            pass

    def set_joystick_input(self, forward: float, right: float):
        """
        Set joystick input from web (mobile view).
        forward, right: normalized -1..1 (0 = center)
        """
        self._joystick_forward = max(-1.0, min(1.0, float(forward)))
        self._joystick_right = max(-1.0, min(1.0, float(right)))

    def set_look_joystick_input(self, yaw: float, pitch: float):
        """
        Set look joystick input from web (right joystick - mobile view).
        yaw, pitch: normalized -1..1 (0 = center)
        yaw: turn left/right (like Q/E)
        pitch: look up/down (camera only, clamped to ±45 deg)
        """
        self._look_joystick_yaw = max(-1.0, min(1.0, float(yaw)))
        self._look_joystick_pitch = max(-1.0, min(1.0, float(pitch)))

    def set_player_controller(self, player_controller):
        """Set the player controller for actual movement"""
        self._player_controller = player_controller

    def reset_rotation_state(self):
        """Reset the internal rotation state (yaw and pitch) to zero"""
        self._yaw = 0.0
        self._pitch = 0.0
        self._mouse_delta = [0.0, 0.0]
        self._look_joystick_yaw = 0.0
        self._look_joystick_pitch = 0.0

    def dispatch_custom_command(self, command: str, payload: dict):
        """
        Dispatch a custom command using Events 2.0
        This replaces deprecated message bus dispatching

        Args:
            command: Command name (e.g., "weather.toggle")
            payload: Command payload data
        """
        if not self._dispatcher:
            # Use print(): carb logs may not be visible in this environment
            print("Events 2.0 dispatcher not available")
            return

        try:
            self._dispatcher.dispatch_event(command, payload=payload)
            print(f"Dispatched custom command: {command}")
        except Exception as e:
            print(f"Failed to dispatch command {command}: {e}")

    # Custom command handlers
    def _on_weather_toggle(self, event: ev.IEvent):
        """Handle weather toggle command"""
        print(f"Weather toggle command received: {event.payload}")
        if hasattr(self, '_weather_handler'):
            self._weather_handler(event.payload)

    def _on_camera_switch(self, event: ev.IEvent):
        """Handle camera switch command"""
        print(f"Camera switch command received: {event.payload}")
        if hasattr(self, '_camera_handler'):
            self._camera_handler(event.payload)

    def _on_player_interact(self, event: ev.IEvent):
        """Handle player interaction command"""
        print(f"Player interaction command received: {event.payload}")
        if hasattr(self, '_interaction_handler'):
            self._interaction_handler(event.payload)

    def _on_fog_control(self, event: ev.IEvent):
        """Handle fog control command"""
        print(f"Fog control command received: {event.payload}")
        if hasattr(self, '_fog_handler'):
            self._fog_handler(event.payload)

    def _on_physics_control(self, event: ev.IEvent):
        """Handle physics control command"""
        print(f"Physics control command received: {event.payload}")
        if hasattr(self, '_physics_handler'):
            self._physics_handler(event.payload)

    def set_command_handlers(self, **handlers):
        for handler_name, handler_func in handlers.items():
            setattr(self, f"_{handler_name}", handler_func)

    def set_input_enabled(self, enabled: bool):
        self._input_enabled = enabled
        if enabled:
            for key in self._moving:
                self._moving[key] = False
            print(f"Movement input {'enabled' if enabled else 'disabled'}")
        else:
            print(f"Movement input {'enabled' if enabled else 'disabled'}")

    def is_input_enabled(self) -> bool:
        return self._input_enabled

    def on_shutdown(self):
        if self._input and self._keyboard and self._sub_id is not None:
            try:
                if hasattr(self._input, 'unsubscribe_from_keyboard_events'):
                    self._input.unsubscribe_from_keyboard_events(self._keyboard, self._sub_id)
                elif hasattr(self._input, 'unsubscribe'):
                    self._input.unsubscribe(self._sub_id)
            except Exception as e:
                print(f"Error unsubscribing keyboard events: {e}")

        if self._input and self._mouse and self._mouse_sub_id is not None:
            try:
                if hasattr(self._input, 'unsubscribe_from_mouse_events'):
                    self._input.unsubscribe_from_mouse_events(self._mouse, self._mouse_sub_id)
                elif hasattr(self._input, 'unsubscribe'):
                    self._input.unsubscribe(self._mouse_sub_id)
            except Exception as e:
                print(f"Error unsubscribing mouse events: {e}")

        if hasattr(self, "_event_subscriptions") and self._event_subscriptions:
            for sub in self._event_subscriptions:
                try:
                    sub.unsubscribe()
                except Exception:
                    pass

        print("Modern Movement Controller shutdown complete")

