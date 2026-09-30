from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple

from .desktop import KeyboardMouseInput
from .fp_look import (
    WASD_DEG_PER_PX,
    apply_mouse_look,
    clamp_wasd_pitch,
    level_body_keep_view,
    write_camera_look,
)
from .mobile import WebJoystickInput
from .point_click import TouchLookHandler


class PlayerInputController:
    """
    Aggregates multiple input sources into the legacy `movement_state` dict:
    - Desktop: W/A/S/D (+ Q/E for yaw), mouse look, Space jump (fly mode: Space/C vertical)
    - Mobile: web joystick move (forward/right), web joystick look (yaw/pitch)
    - Touch look analog: keyboard pointer, device-orientation, cluster-tap (`touchLookDelta`)
    - World grab: hold+drag on stream viewport (`worldGrabStart` / `Move` / `End`)
    - Bird's-eye WASD: analog pan; finger drag is world-locked grab

    Exposes `get_view_angles`/`set_view_angles` so movement modes (bird-eye, point&click)
    can keep operating without knowing about input sources.
    """

    def __init__(
        self,
        *,
        movement_callback: Optional[Callable[[float, Dict[str, Any]], None]] = None,
        jump_callback: Optional[Callable[[], bool]] = None,
        get_camera_path: Optional[Callable[[], Optional[str]]] = None,
        get_view_type: Optional[Callable[[], str]] = None,
        get_movement_mode: Optional[Callable[[], str]] = None,
        mobile_joystick: Optional[WebJoystickInput] = None,
        touch_look: Optional[TouchLookHandler] = None,
    ):
        self._movement_callback = movement_callback
        self._get_camera_path = get_camera_path
        self._get_view_type = get_view_type
        self._get_movement_mode = get_movement_mode

        self._desktop = KeyboardMouseInput(on_jump=jump_callback)
        self._mobile = mobile_joystick or WebJoystickInput()
        self._touch_look = touch_look
        self._world_grab = None

        self._input_enabled = True
        self._wasd_look_dx = 0.0
        self._wasd_look_dy = 0.0
        self._wasd_look_ready = False

        # View angles (degrees). Shared across all modes.
        self._yaw = 0.0
        self._pitch = 0.0
        self._pitch_min = -89.0
        self._pitch_max = 89.0

        # Desktop yaw from Q/E (kept as previous behavior: per-frame step, not dt-scaled)
        self._qe_yaw_step = 1.6

    @property
    def mobile_joystick(self) -> WebJoystickInput:
        return self._mobile

    def add_wasd_look_delta(self, dx: float, dy: float) -> None:
        """Pixel deltas from the browser while WASD pointer lock is held."""
        try:
            self._wasd_look_dx += float(dx)
            self._wasd_look_dy += float(dy)
        except Exception:
            pass

    def _consume_wasd_look(self) -> Tuple[float, float]:
        dx, dy = self._wasd_look_dx, self._wasd_look_dy
        self._wasd_look_dx = 0.0
        self._wasd_look_dy = 0.0
        return dx, dy

    def set_input_enabled(self, enabled: bool) -> None:
        self._input_enabled = bool(enabled)
        self._desktop.set_input_enabled(self._input_enabled)
        if not self._input_enabled:
            # Keep view angles; just stop applying deltas.
            pass

    def on_shutdown(self) -> None:
        try:
            self._desktop.on_shutdown()
        except Exception:
            pass

    def set_world_grab(self, handler: Any) -> None:
        self._world_grab = handler

    def _world_grab_active(self) -> bool:
        try:
            wg = self._world_grab
            return bool(wg and hasattr(wg, "is_active") and wg.is_active())
        except Exception:
            return False

    def _is_bird_eye(self) -> bool:
        try:
            if callable(self._get_view_type):
                return str(self._get_view_type()) == "birdEye"
        except Exception:
            pass
        return False

    def update(self, dt: float) -> None:
        """
        Called each frame by `PlayerUpdateLoop`.
        - Builds movement_state (digital keys + optional analog forward/right)
        - In bird-eye view: converts touch-drag deltas into XZ movement instead of camera rotation
        - Calls movement_callback(dt, movement_state)
        - Applies view yaw/pitch to camera prim (mouse/QE + mobile look)
        """
        dt = float(dt or 0.0) or (1.0 / 60.0)

        movement_state: Dict[str, Any] = self._desktop.get_movement_state()

        # Prefer mobile analog move when active.
        f, r, mobile_move_active = self._mobile.get_move()
        if self._input_enabled and mobile_move_active:
            movement_state["forward"] = float(f)
            movement_state["right"] = float(r)
        else:
            movement_state.pop("forward", None)
            movement_state.pop("right", None)

        # Bird's-eye analog pan (cluster-tap / leftover touchLookDelta).
        # Finger drag is world-locked (`WorldGrabHandler`) and skips this path.
        bird_eye_touch_active = False
        world_grab_active = self._world_grab_active()
        if (
            self._input_enabled
            and self._is_bird_eye()
            and self._touch_look
            and not world_grab_active
        ):
            pan_f, pan_r = self._touch_look.tick_bird_eye_pan(dt)
            if (
                abs(pan_f) > 1e-6
                or abs(pan_r) > 1e-6
                or (
                    hasattr(self._touch_look, "is_bird_eye_coasting")
                    and self._touch_look.is_bird_eye_coasting()
                )
            ):
                bird_eye_touch_active = True
                # Grab-the-world: TouchLookHandler already applies look signs
                # (-dx yaw, +dy pitch). For top-down pan that is finger-right →
                # player-left. Web sends raw pixel deltas — do not negate again.
                movement_state["forward"] = float(pan_f)
                movement_state["right"] = float(pan_r)
                movement_state["_bird_eye_touch_drag"] = True

        if self._movement_callback:
            try:
                self._movement_callback(float(dt), movement_state)
            except Exception:
                pass

        # Apply view (mouse + Q/E + mobile look) to camera prim
        if not self._input_enabled:
            return

        # In bird-eye mode the camera angle is locked — consume but discard
        # mouse/touch deltas so they don't accumulate for when the user
        # switches back to first-person.
        if self._is_bird_eye():
            self._desktop.consume_mouse_delta()
            self._consume_wasd_look()
            self._wasd_look_ready = False
            return

        if world_grab_active:
            self._desktop.consume_mouse_delta()
            return

        try:
            dx, dy = self._desktop.consume_mouse_delta()
            wdx, wdy = self._consume_wasd_look()

            fps_look = self._is_wasd_mode()
            if fps_look:
                # Browser pointer-lock pixels are the only WASD look input.
                dx = float(wdx) * WASD_DEG_PER_PX
                dy = float(wdy) * WASD_DEG_PER_PX
                if not self._wasd_look_ready:
                    self._enter_wasd_look()
            else:
                self._wasd_look_ready = False

            # Keyboard rotation (Q/E) affects yaw.
            if movement_state.get("Q", False):
                self._yaw += float(self._qe_yaw_step)
            if movement_state.get("E", False):
                self._yaw += -float(self._qe_yaw_step)

            self._yaw, self._pitch = apply_mouse_look(self._yaw, self._pitch, dx, dy, fps=fps_look)
            if fps_look:
                self._pitch = clamp_wasd_pitch(self._pitch)
            else:
                self._pitch = max(self._pitch_min, min(self._pitch_max, float(self._pitch)))

            # Mobile look joystick deltas
            lj_yaw, lj_pitch, mobile_look_active = self._mobile.get_look()
            if mobile_look_active:
                yaw_sens = 1.2
                pitch_sens = 1.0
                self._yaw += float(lj_yaw) * float(yaw_sens)
                self._pitch += float(lj_pitch) * float(pitch_sens)
                pmax = float(getattr(self._mobile, "look_pitch_max_deg", 15.0))
                self._pitch = max(-pmax, min(pmax, float(self._pitch)))

            # Touch look (hold+drag + post-release coast on stream viewport).
            # World-locked grab writes yaw/pitch itself — skip analog look.
            touch_look_active = False
            if self._touch_look and not bird_eye_touch_active and not world_grab_active:
                t_yaw, t_pitch = self._touch_look.tick(dt)
                if abs(t_yaw) > 1e-6 or abs(t_pitch) > 1e-6:
                    touch_look_active = True
                    self._yaw += float(t_yaw)
                    self._pitch += -float(t_pitch)
                    self._pitch = max(self._pitch_min, min(self._pitch_max, float(self._pitch)))
            coasting = (
                self._touch_look
                and not bird_eye_touch_active
                and not world_grab_active
                and hasattr(self._touch_look, "is_coasting")
                and self._touch_look.is_coasting()
            )
            if (
                dx == 0.0
                and dy == 0.0
                and not movement_state.get("Q", False)
                and not movement_state.get("E", False)
                and not mobile_look_active
                and not touch_look_active
                and not coasting
            ):
                return

            cam_prim = self._camera_prim()
            if cam_prim is not None:
                write_camera_look(cam_prim, self._pitch, self._yaw)
        except Exception:
            pass

    def _is_wasd_mode(self) -> bool:
        try:
            return callable(self._get_movement_mode) and str(self._get_movement_mode()) == "wasd"
        except Exception:
            return False

    def _camera_prim(self):
        try:
            cam_path = self._get_camera_path() if callable(self._get_camera_path) else None
            if not cam_path:
                return None
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            cam_prim = stage.GetPrimAtPath(str(cam_path)) if stage else None
            return cam_prim if cam_prim and cam_prim.IsValid() else None
        except Exception:
            return None

    def _enter_wasd_look(self) -> None:
        """Level the body once so rotateXYZ(pitch, yaw) is FPS, keeping the current view."""
        cam_prim = self._camera_prim()
        if cam_prim is None:
            return
        try:
            self._yaw, self._pitch = level_body_keep_view(cam_prim)
            write_camera_look(cam_prim, self._pitch, self._yaw)
            self._wasd_look_ready = True
        except Exception as e:
            print(f"[player_core] WASD look setup failed: {e}")

    def reset_rotation_state(self) -> None:
        self._yaw = 0.0
        self._pitch = 0.0
        self._wasd_look_ready = False

    def get_view_angles(self) -> Tuple[float, float]:
        return float(self._yaw), float(self._pitch)

    def set_view_angles(self, yaw_deg: float, pitch_deg: Optional[float] = None) -> None:
        # Teleports and restores rewrite the body too; re-level before the next WASD look.
        self._wasd_look_ready = False
        try:
            self._yaw = float(yaw_deg)
        except Exception:
            pass
        if pitch_deg is not None:
            try:
                self._pitch = float(pitch_deg)
            except Exception:
                pass

    def set_player_controller(self, pc: Any) -> None:
        """
        Called by physx_bootstrap after camera path is set on the host.
        Camera path is read via get_camera_path() from the host; this exists so bootstrap can call it without error.
        """
        pass

