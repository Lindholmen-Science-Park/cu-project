"""First-person camera local Y (eye height above player origin, cm)."""

from __future__ import annotations

# Default eye height (cm): 1m70 nominal − 45 cm offset = 125 — matches 168 cm Saga in scene.
DEFAULT_FIRST_PERSON_CAMERA_HEIGHT_CM = 125.0


def read_first_person_camera_height_cm(
    fallback: float = DEFAULT_FIRST_PERSON_CAMERA_HEIGHT_CM,
) -> float:
    """Read ``first_person_camera`` local translate Y (cm), or ``fallback``."""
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


def apply_first_person_camera_height_cm(height_cm: float) -> bool:
    """Set ``first_person_camera`` local translate Y to ``height_cm``."""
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
        translate_op.Set(Gf.Vec3d(float(cur[0]), float(height_cm), float(cur[2])))
        return True
    except Exception:
        return False
