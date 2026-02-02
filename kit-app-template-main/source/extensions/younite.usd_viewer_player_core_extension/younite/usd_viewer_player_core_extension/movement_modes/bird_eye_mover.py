from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple


def try_bird_eye_move(
    *,
    stage: Any,
    player_path: str,
    camera_path: Optional[str],
    movement_state: Dict[str, Any],
    dt: float,
    speed_multiplier: float,
    locked_height: Optional[float],
    fallback_yaw_deg: float = 0.0,
) -> Tuple[bool, Optional[float]]:
    """
    Bird-eye movement: moves the player prim directly in X/Z while keeping Y locked.

    Returns: (handled, new_locked_height)
    """
    try:
        if not stage:
            return False, locked_height

        from pxr import UsdGeom, Usd, Gf

        prim = stage.GetPrimAtPath(str(player_path))
        if not (prim and prim.IsValid()):
            return False, locked_height

        xform = UsdGeom.Xformable(prim)
        m = xform.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        pos = m.ExtractTranslation() if hasattr(m, "ExtractTranslation") else Gf.Vec3d(m[3][0], m[3][1], m[3][2])
        if locked_height is None:
            locked_height = float(pos[1])

        # Joystick analog (mobile) or WASD (desktop)
        if "forward" in movement_state and "right" in movement_state:
            f = float(movement_state.get("forward", 0.0))
            r = float(movement_state.get("right", 0.0))
        else:
            move_forward = 1.0 if movement_state.get("W", False) else 0.0
            move_backward = 1.0 if movement_state.get("S", False) else 0.0
            move_right = 1.0 if movement_state.get("D", False) else 0.0
            move_left = 1.0 if movement_state.get("A", False) else 0.0
            f = move_forward - move_backward
            r = move_right - move_left

        yaw_deg = float(fallback_yaw_deg or 0.0)
        # Read yaw from camera prim if possible
        try:
            if camera_path:
                cam_prim = stage.GetPrimAtPath(str(camera_path))
                if cam_prim and cam_prim.IsValid():
                    cam_xf = UsdGeom.Xformable(cam_prim)
                    rot_op = cam_xf.GetRotateXYZOp()
                    if rot_op:
                        rot = rot_op.Get()
                        yaw_deg = float(rot[1])
        except Exception:
            pass

        yaw_rad = math.radians(yaw_deg)
        forward_dir = Gf.Vec3d(-math.sin(yaw_rad), 0.0, math.cos(yaw_rad))
        right_dir = Gf.Vec3d(-math.cos(yaw_rad), 0.0, -math.sin(yaw_rad))

        tr_op = xform.GetTranslateOp()
        if not tr_op:
            tr_op = xform.AddTranslateOp()
        cur_local = tr_op.Get() if tr_op.Get() else Gf.Vec3d(0.0, 0.0, 0.0)

        if f != 0.0 or r != 0.0:
            mag = (f * f + r * r) ** 0.5
            if mag > 0.0:
                f /= mag
                r /= mag
            base_speed = 10000.0
            move_speed = float(base_speed) * float(speed_multiplier)
            delta = (forward_dir * (f * move_speed * float(dt))) + (right_dir * (r * move_speed * float(dt)))
            new_pos = Gf.Vec3d(float(cur_local[0] + delta[0]), float(locked_height), float(cur_local[2] + delta[2]))
            tr_op.Set(new_pos)
        else:
            # Maintain locked height even if idle
            if cur_local and abs(float(cur_local[1]) - float(locked_height)) > 1e-4:
                tr_op.Set(Gf.Vec3d(float(cur_local[0]), float(locked_height), float(cur_local[2])))

        return True, locked_height
    except Exception:
        return False, locked_height

