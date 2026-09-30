"""Mouse look for point-and-click and dev WASD.

Point-and-click is grab-the-world (mouse right looks left). WASD is FPS: mouse
right looks right, mouse up looks up. WASD reads browser pointer-lock pixels
(``wasdLookDelta``). ``dy`` is positive when the mouse moves down and positive
camera pitch looks up, so FPS pitch uses ``-dy``.

Both modes write the camera's local ``rotateXYZ`` as ``(pitch, yaw, 0)``: pitch
about the camera's X, then yaw about the parent's Y. That is FPS order only while
the parent (``PlayerCharacter``) is upright. Bird-eye and teleports can leave the
body tilted, and then a steep pitch rolls the view. WASD levels the body once on
entry and moves its heading into the camera yaw, so the view does not jump.
"""

from __future__ import annotations

import math

WASD_DEG_PER_PX = 0.15
# Near ±90° (straight up/down) any sideways mouse spins the view around its
# center. Stop well before that.
WASD_PITCH_LIMIT_DEG = 70.0


def apply_mouse_look(yaw_deg: float, pitch_deg: float, dx: float, dy: float, *, fps: bool) -> tuple[float, float]:
    if fps:
        yaw_deg += -float(dx)
        pitch_deg += -float(dy)
    else:
        yaw_deg += float(dx)
        pitch_deg += -float(dy)
    return yaw_deg, pitch_deg


def clamp_wasd_pitch(pitch_deg: float) -> float:
    limit = float(WASD_PITCH_LIMIT_DEG)
    return max(-limit, min(limit, float(pitch_deg)))


def write_camera_look(cam_prim, pitch_deg: float, yaw_deg: float) -> None:
    """The only camera look write: local rotateXYZ = (pitch, yaw, 0).

    The camera USD also authors an identity ``rotateYXZ``. Keep it at zero so
    the two ops never stack.
    """
    from pxr import Gf, UsdGeom

    xf = UsdGeom.Xformable(cam_prim)
    op = xf.GetRotateXYZOp() or xf.AddRotateXYZOp()
    op.Set(Gf.Vec3d(float(pitch_deg), float(yaw_deg), 0.0))
    yxz = xf.GetRotateYXZOp()
    if yxz:
        yxz.Set(Gf.Vec3d(0.0, 0.0, 0.0))


def level_body_keep_view(cam_prim) -> tuple[float, float]:
    """Zero the body's rotation and return camera local (yaw, pitch) for the same view."""
    from pxr import Gf, Usd, UsdGeom

    t = Usd.TimeCode.Default()
    view_dir = UsdGeom.Xformable(cam_prim).ComputeLocalToWorldTransform(t).TransformDir(Gf.Vec3d(0.0, 0.0, -1.0))

    body = cam_prim.GetParent()
    if body and body.IsValid():
        _zero_rotation_ops(UsdGeom.Xformable(body))
        parent_world = UsdGeom.Xformable(body).ComputeLocalToWorldTransform(t)
        view_dir = parent_world.GetInverse().TransformDir(view_dir)

    return _yaw_pitch_from_forward(view_dir)

def _yaw_pitch_from_forward(forward) -> tuple[float, float]:
    """Inverse of rotateXYZ(pitch, yaw, 0) applied to the camera's -Z."""
    x, y, z = float(forward[0]), float(forward[1]), float(forward[2])
    length = math.sqrt(x * x + y * y + z * z)
    if length < 1e-9:
        return 0.0, 0.0
    x, y, z = x / length, y / length, z / length
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, y))))
    yaw = math.degrees(math.atan2(-x, -z))
    return yaw, clamp_wasd_pitch(pitch)


def _zero_rotation_ops(xformable) -> None:
    from pxr import Gf, UsdGeom

    three_axis = {
        UsdGeom.XformOp.TypeRotateXYZ,
        UsdGeom.XformOp.TypeRotateXZY,
        UsdGeom.XformOp.TypeRotateYXZ,
        UsdGeom.XformOp.TypeRotateYZX,
        UsdGeom.XformOp.TypeRotateZXY,
        UsdGeom.XformOp.TypeRotateZYX,
    }
    one_axis = {
        UsdGeom.XformOp.TypeRotateX,
        UsdGeom.XformOp.TypeRotateY,
        UsdGeom.XformOp.TypeRotateZ,
    }
    for op in xformable.GetOrderedXformOps():
        op_type = op.GetOpType()
        is_float = op.GetPrecision() == UsdGeom.XformOp.PrecisionFloat
        if op_type in three_axis:
            op.Set(Gf.Vec3f(0.0, 0.0, 0.0) if is_float else Gf.Vec3d(0.0, 0.0, 0.0))
        elif op_type in one_axis:
            op.Set(0.0)
        elif op_type == UsdGeom.XformOp.TypeOrient:
            op.Set(Gf.Quatf(1.0) if is_float else Gf.Quatd(1.0))
