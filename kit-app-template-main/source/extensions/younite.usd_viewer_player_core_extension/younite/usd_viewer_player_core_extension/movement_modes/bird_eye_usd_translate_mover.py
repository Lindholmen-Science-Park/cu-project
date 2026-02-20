from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple


class BirdEyeUsdTranslateMover:
    """
    Bird-eye movement implementation.

    This is intentionally **not** PhysX/CCT-based: it moves the player prim directly
    by writing a USD translate op, while keeping Y locked to the initial height.
    """

    def __init__(self):
        self._locked_height: Optional[float] = None

    def reset(self) -> None:
        self._locked_height = None

    def drive(
        self,
        *,
        stage: Any,
        player_path: str,
        camera_path: Optional[str],
        movement_state: Dict[str, Any],
        dt: float,
        speed_multiplier: float,
        fallback_yaw_deg: float = 0.0,
    ) -> bool:
        """
        Returns True if handled (bird-eye path), False otherwise.
        """
        if not stage:
            return False

        try:
            from pxr import UsdGeom, Usd, Gf

            prim = stage.GetPrimAtPath(str(player_path))
            if not (prim and prim.IsValid()):
                return False

            xform = UsdGeom.Xformable(prim)
            m = xform.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            pos = (
                m.ExtractTranslation()
                if hasattr(m, "ExtractTranslation")
                else Gf.Vec3d(m[3][0], m[3][1], m[3][2])
            )
            if self._locked_height is None:
                self._locked_height = float(pos[1])

            # Input: analog (mobile) or WASD (desktop)
            if "forward" in movement_state and "right" in movement_state:
                f = float(movement_state.get("forward", 0.0))
                r = float(movement_state.get("right", 0.0))
            else:
                f = (1.0 if movement_state.get("W", False) else 0.0) + (-1.0 if movement_state.get("S", False) else 0.0)
                r = (1.0 if movement_state.get("D", False) else 0.0) + (-1.0 if movement_state.get("A", False) else 0.0)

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

            tr_op = xform.GetTranslateOp() or xform.AddTranslateOp()
            cur_local = tr_op.Get() if tr_op.Get() else Gf.Vec3d(0.0, 0.0, 0.0)

            if f != 0.0 or r != 0.0:
                mag = (f * f + r * r) ** 0.5
                if mag > 0.0:
                    f /= mag
                    r /= mag
                base_speed = 10000.0
                # 4x overall speed in bird's-eye view (WASD, joystick, touch-drag pan).
                bird_eye_speed_multiplier = 4.0
                move_speed = float(base_speed) * float(speed_multiplier) * float(bird_eye_speed_multiplier)
                delta = (forward_dir * (f * move_speed * float(dt))) + (right_dir * (r * move_speed * float(dt)))
                new_pos = Gf.Vec3d(
                    float(cur_local[0] + delta[0]),
                    float(self._locked_height),
                    float(cur_local[2] + delta[2]),
                )
                tr_op.Set(new_pos)
            else:
                # Maintain locked height even if idle
                if cur_local and abs(float(cur_local[1]) - float(self._locked_height)) > 1e-4:
                    tr_op.Set(Gf.Vec3d(float(cur_local[0]), float(self._locked_height), float(cur_local[2])))

            return True
        except Exception:
            return False

