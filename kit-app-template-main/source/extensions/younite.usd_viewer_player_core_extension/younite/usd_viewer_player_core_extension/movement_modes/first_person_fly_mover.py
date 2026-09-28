from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from .cct_driver import drive_control_state_inputs
from ..player_core.fly_mode import teleport_cct
from ..player_core.speed_tuner import BASE_CCT_SPEED


class FirstPersonFlyMover:
    """Dev noclip: USD-translate the player along the camera look axes."""

    def drive(
        self,
        *,
        stage: Any,
        player_path: str,
        camera_path: Optional[str],
        movement_state: Dict[str, Any],
        dt: float,
        speed_multiplier: float,
        cct: Any = None,
        character_controller: Any = None,
    ) -> bool:
        if not stage:
            return False
        try:
            from pxr import Gf, UsdGeom

            prim = stage.GetPrimAtPath(str(player_path))
            if not (prim and prim.IsValid()):
                return False

            f, r, up = _axes_from_state(movement_state)
            if abs(f) < 1e-6 and abs(r) < 1e-6 and abs(up) < 1e-6:
                _zero_cct_inputs(character_controller)
                return True

            forward_dir, right_dir = _camera_axes(stage, camera_path)
            horiz = (f * f + r * r) ** 0.5
            if horiz > 1e-6:
                f /= horiz
                r /= horiz
            delta = (forward_dir * f) + (right_dir * r)
            if abs(up) > 1e-6:
                delta = delta + Gf.Vec3d(0.0, float(up), 0.0)
            dlen = delta.GetLength()
            if dlen > 1e-6:
                delta = delta / dlen

            step = delta * (float(BASE_CCT_SPEED) * float(speed_multiplier) * float(dt))
            xform = UsdGeom.Xformable(prim)
            tr_op = xform.GetTranslateOp() or xform.AddTranslateOp()
            cur = tr_op.Get() if tr_op.Get() else Gf.Vec3d(0.0, 0.0, 0.0)
            new_pos = Gf.Vec3d(
                float(cur[0]) + float(step[0]),
                float(cur[1]) + float(step[1]),
                float(cur[2]) + float(step[2]),
            )
            tr_op.Set(new_pos)
            _zero_cct_inputs(character_controller)
            teleport_cct(cct, player_path, float(new_pos[0]), float(new_pos[1]), float(new_pos[2]))
            return True
        except Exception:
            return False


def _axes_from_state(movement_state: Dict[str, Any]) -> Tuple[float, float, float]:
    if "forward" in movement_state and "right" in movement_state:
        f = float(movement_state.get("forward", 0.0))
        r = float(movement_state.get("right", 0.0))
    else:
        f = (1.0 if movement_state.get("W", False) else 0.0) + (
            -1.0 if movement_state.get("S", False) else 0.0
        )
        r = (1.0 if movement_state.get("D", False) else 0.0) + (
            -1.0 if movement_state.get("A", False) else 0.0
        )
    up = 0.0
    if movement_state.get("Space", False):
        up += 1.0
    if movement_state.get("C", False) or movement_state.get("Ctrl", False):
        up -= 1.0
    return f, r, up


def _camera_axes(stage: Any, camera_path: Optional[str]):
    from pxr import Gf, Usd, UsdGeom

    forward_dir = Gf.Vec3d(0.0, 0.0, -1.0)
    right_dir = Gf.Vec3d(1.0, 0.0, 0.0)
    if not camera_path:
        return forward_dir, right_dir
    try:
        cam_prim = stage.GetPrimAtPath(str(camera_path))
        if not (cam_prim and cam_prim.IsValid()):
            return forward_dir, right_dir
        cam_m = UsdGeom.Xformable(cam_prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        fwd_w = cam_m.TransformDir(Gf.Vec3d(0.0, 0.0, -1.0))
        rgt_w = cam_m.TransformDir(Gf.Vec3d(1.0, 0.0, 0.0))
        fl = Gf.Vec3d(fwd_w).GetLength()
        rl = Gf.Vec3d(rgt_w).GetLength()
        if fl > 1e-6:
            forward_dir = Gf.Vec3d(fwd_w) / fl
        if rl > 1e-6:
            right_dir = Gf.Vec3d(rgt_w) / rl
    except Exception:
        pass
    return forward_dir, right_dir


def _zero_cct_inputs(character_controller: Any) -> None:
    if not character_controller:
        return
    try:
        drive_control_state_inputs(character_controller, {"forward": 0.0, "right": 0.0})
    except Exception:
        pass
