"""Rotation read/nudge helpers for marker Xforms (rotateXYZ and orient)."""


def read_panel_rotation_euler(prim) -> tuple:
    """Return local-panel (rx, ry, rz) degrees from rotateXYZ or orient."""
    from pxr import UsdGeom, Gf

    xformable = UsdGeom.Xformable(prim)
    for op in xformable.GetOrderedXformOps():
        op_type = op.GetOpType()
        val = op.Get()
        if val is None:
            continue
        if op_type == UsdGeom.XformOp.TypeRotateXYZ:
            return float(val[0]), float(val[1]), float(val[2])
        if op_type == UsdGeom.XformOp.TypeOrient:
            rot = Gf.Rotation(Gf.Quatf(val))
            try:
                angles = rot.Decompose(
                    Gf.Vec3d(1, 0, 0),
                    Gf.Vec3d(0, 1, 0),
                    Gf.Vec3d(0, 0, 1),
                )
                return float(angles[0]), float(angles[1]), float(angles[2])
            except Exception:
                return 0.0, 0.0, 0.0
    return 0.0, 0.0, 0.0


def euler_deg_xyz_to_quatf(rx: float, ry: float, rz: float):
    from pxr import Gf

    rot = (
        Gf.Rotation(Gf.Vec3d(1, 0, 0), rx)
        * Gf.Rotation(Gf.Vec3d(0, 1, 0), ry)
        * Gf.Rotation(Gf.Vec3d(0, 0, 1), rz)
    )
    q = rot.GetQuaternion()
    return Gf.Quatf(float(q.GetReal()), Gf.Vec3f(q.GetImaginary()))


def decompose_rotation_to_euler(rot) -> tuple:
    """XYZ Euler degrees for panel display."""
    from pxr import Gf

    try:
        angles = rot.Decompose(
            Gf.Vec3d(1, 0, 0),
            Gf.Vec3d(0, 1, 0),
            Gf.Vec3d(0, 0, 1),
        )
        return float(angles[0]), float(angles[1]), float(angles[2])
    except Exception:
        return 0.0, 0.0, 0.0


def read_orient_rotation(prim):
    """Current ``xformOp:orient`` as ``Gf.Rotation`` (identity if missing)."""
    from pxr import UsdGeom, Gf

    for op in UsdGeom.Xformable(prim).GetOrderedXformOps():
        if op.GetOpType() == UsdGeom.XformOp.TypeOrient:
            val = op.Get()
            if val is not None:
                return Gf.Rotation(Gf.Quatf(val))
    return Gf.Rotation(Gf.Vec3d(1, 0, 0), 0.0)


def nudge_orient_rotation(current, dx: float, dy: float, dz: float):
    """Incremental rotation for any marker using ``xformOp:orient``."""
    from pxr import Gf

    result = current
    if abs(dx) > 1e-9:
        result = Gf.Rotation(Gf.Vec3d(1, 0, 0), dx) * result
    if abs(dy) > 1e-9:
        result = Gf.Rotation(Gf.Vec3d(0, 1, 0), dy) * result
    if abs(dz) > 1e-9:
        result = result * Gf.Rotation(Gf.Vec3d(0, 0, 1), dz)
    return result


def prim_authored_orient_rotation(prim) -> bool:
    from pxr import UsdGeom

    for op in UsdGeom.Xformable(prim).GetOrderedXformOps():
        if op.GetOpType() == UsdGeom.XformOp.TypeOrient:
            return True
        if op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
            return False
    return False
