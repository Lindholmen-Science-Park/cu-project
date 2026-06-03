"""
Read the first-person player pose from USD (body translate + body/camera rotation).

Single implementation shared by PlayerLocationService (per-frame cache, bookmarks,
interactions range uses translation only) and FpStateStore (bird-eye return).
"""

from __future__ import annotations

from typing import Optional


def _read_body_camera_rotation(prim, stage) -> dict:
    out: dict = {}
    try:
        from pxr import UsdGeom

        from .world_conventions import PLAYER_FIRST_PERSON_CAMERA_PATH

        player_xform = UsdGeom.Xformable(prim)
        body_rot_op = player_xform.GetRotateYXZOp() or player_xform.GetRotateXYZOp()
        if body_rot_op:
            br = body_rot_op.Get()
            if br is not None:
                out["bodyRotX"] = float(br[0])
                out["bodyRotY"] = float(br[1])
                out["bodyRotZ"] = float(br[2])

        cam_prim = stage.GetPrimAtPath(PLAYER_FIRST_PERSON_CAMERA_PATH)
        if cam_prim and cam_prim.IsValid():
            cam_xform = UsdGeom.Xformable(cam_prim)
            cam_rot_op = cam_xform.GetRotateXYZOp()
            if cam_rot_op:
                cr = cam_rot_op.Get()
                if cr is not None:
                    out["camRotX"] = float(cr[0])
                    out["camRotY"] = float(cr[1])
    except Exception:
        pass
    return out


def build_fp_pose_snapshot(
    x: float,
    y: float,
    z: float,
    prim,
    stage,
) -> dict:
    """Build ``{x, y, z, bodyRot*, camRot*}`` from known world position + prims."""
    snap = {"x": float(x), "y": float(y), "z": float(z)}
    snap.update(_read_body_camera_rotation(prim, stage))
    return snap


def read_fp_pose_snapshot() -> Optional[dict]:
    """Full USD read of player world position + body/camera rotation."""
    try:
        import omni.usd
        from pxr import Usd, UsdGeom

        from .world_conventions import PLAYER_CHARACTER_PATH

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return None
        prim = stage.GetPrimAtPath(PLAYER_CHARACTER_PATH)
        if not prim or not prim.IsValid():
            return None
        cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        t = cache.GetLocalToWorldTransform(prim).ExtractTranslation()
        return build_fp_pose_snapshot(float(t[0]), float(t[1]), float(t[2]), prim, stage)
    except Exception:
        return None

