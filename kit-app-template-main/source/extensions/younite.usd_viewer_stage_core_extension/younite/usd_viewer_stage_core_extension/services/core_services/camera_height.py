"""First-person camera local Y (eye height above player origin, metres)."""

from __future__ import annotations

# Default eye height: 1.70 m nominal − 0.45 m offset = 1.25 m — matches 1.68 m Saga.
DEFAULT_FIRST_PERSON_CAMERA_HEIGHT_M = 1.25


def camera_height_to_m(value: float) -> float:
    """Stage metres. Values ``> 10`` are treated as leftover centimetre payloads."""
    v = float(value)
    if v > 10.0:
        return v * 0.01
    return v


def read_first_person_camera_height_m(
    fallback: float = DEFAULT_FIRST_PERSON_CAMERA_HEIGHT_M,
) -> float:
    """Read ``first_person_camera`` local translate Y (metres), or ``fallback``."""
    try:
        import omni.usd
        from pxr import UsdGeom

        from .world_conventions import PLAYER_FIRST_PERSON_CAMERA_PATH

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return float(fallback)
        cam_prim = stage.GetPrimAtPath(PLAYER_FIRST_PERSON_CAMERA_PATH)
        if not cam_prim or not cam_prim.IsValid():
            return float(fallback)
        cam_xf = UsdGeom.Xformable(cam_prim)
        translate_op = cam_xf.GetTranslateOp()
        if not translate_op:
            return float(fallback)
        cur = translate_op.Get()
        return float(cur[1])
    except Exception:
        return float(fallback)


def apply_first_person_camera_height_m(height_m: float) -> bool:
    """Set ``first_person_camera`` local translate Y from eye height in metres."""
    try:
        import omni.usd
        from pxr import Gf, UsdGeom

        from .world_conventions import PLAYER_FIRST_PERSON_CAMERA_PATH

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        cam_prim = stage.GetPrimAtPath(PLAYER_FIRST_PERSON_CAMERA_PATH)
        if not cam_prim or not cam_prim.IsValid():
            return False
        cam_xf = UsdGeom.Xformable(cam_prim)
        translate_op = cam_xf.GetTranslateOp()
        if not translate_op:
            return False
        cur = translate_op.Get()
        y = camera_height_to_m(height_m)
        translate_op.Set(Gf.Vec3d(float(cur[0]), float(y), float(cur[2])))
        return True
    except Exception:
        return False
