"""Direct movement driver used when physics is stopped or body is kinematic."""
from pxr import UsdGeom, Gf
import math


def apply_move(player_prim, direction, movement_speed, dt, speed_multiplier=1.0):
    """Apply FPS-style direct movement (local WASD + space/shift for Y).

    - Rotates X/Z by player yaw so movement is relative to facing direction.
    - Applies a small dt-scaled translate step for smooth motion.
    """
    if not player_prim:
        return

    xform = UsdGeom.Xformable(player_prim)
    if not xform:
        return

    translate_op = xform.GetTranslateOp()
    if not translate_op:
        translate_op = xform.AddTranslateOp()

    current_position = translate_op.Get()

    # Scale by dt and multiplier
    movement = direction * movement_speed * speed_multiplier * dt

    # Read yaw (Y rotation) from common API; fall back to 0 if missing
    try:
        common = UsdGeom.XformCommonAPI(player_prim)
        _, rot, _ = common.GetXformVectors()
        yaw_deg = float(rot[1]) if rot is not None else 0.0
    except Exception:
        yaw_deg = 0.0

    yaw_rad = math.radians(yaw_deg)
    cos_y = math.cos(yaw_rad)
    sin_y = math.sin(yaw_rad)

    mx = float(movement[0])
    my = float(movement[1])
    mz = float(movement[2])

    # Rotate X/Z in the horizontal plane by yaw
    rotated_x = mx * cos_y + mz * sin_y
    rotated_z = -mx * sin_y + mz * cos_y

    new_position = Gf.Vec3d(
        current_position[0] + rotated_x,
        current_position[1] + my,
        current_position[2] + rotated_z,
    )

    translate_op.Set(new_position)

