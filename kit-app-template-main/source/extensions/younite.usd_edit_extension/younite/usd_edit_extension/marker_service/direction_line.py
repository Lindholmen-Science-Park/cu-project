"""Gold direction arrow for the selected marker's facing."""

import math

from ..edit_layer_manager import _get_stage
from ..placement_helpers import (
    DIRECTION_LINE_COLOR,
    DIRECTION_LINE_LENGTH_M,
    DIRECTION_LINE_WIDTH_M,
    clear_facing_direction_line,
)
from ..stage_units import metres_to_stage
from .constants import DIRECTION_LINE_PATH
from .engine_config import load_avatar_anchors
from .layer_utils import world_translation_for_prim


def forward_local_z_for_marker(prim_path: str, leaf_markers: list) -> float:
    """Local Z sign for direction arrow: −1 = USD default −Z; +1 = anchor +Z."""
    for m in leaf_markers:
        if m.get("primPath") == prim_path:
            if m.get("isAvatarAnchor"):
                return float(m.get("forwardLocalZ", 1.0))
            return -1.0
    name = prim_path.rsplit("/", 1)[-1]
    info = load_avatar_anchors().get(name)
    if isinstance(info, dict):
        return float(info.get("forwardLocalZ", 1.0))
    return -1.0


def compute_world_forward(xformable, local_forward_z: float = -1.0) -> tuple:
    """Return normalized world-space forward for a marker Xform on local ±Z."""
    from pxr import Usd, UsdGeom, Gf

    lz = 1.0 if float(local_forward_z) >= 0.0 else -1.0

    try:
        world_m = xformable.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        fwd = world_m.TransformDir(Gf.Vec3d(0.0, 0.0, lz))
        fx, fy, fz = float(fwd[0]), float(fwd[1]), float(fwd[2])
        length = math.sqrt(fx * fx + fy * fy + fz * fz)
        if length > 1e-6:
            return fx / length, fy / length, fz / length
    except Exception:
        pass

    rx = ry = rz = 0.0
    for op in xformable.GetOrderedXformOps():
        if op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
            val = op.Get()
            if val is not None:
                rx, ry, rz = float(val[0]), float(val[1]), float(val[2])
            break

    rxr = math.radians(rx)
    ryr = math.radians(ry)
    sign = lz
    fx = sign * math.sin(ryr) * math.cos(rxr)
    fy = -sign * math.sin(rxr)
    fz = sign * math.cos(ryr) * math.cos(rxr)
    length = math.sqrt(fx * fx + fy * fy + fz * fz) or 1.0
    return fx / length, fy / length, fz / length


def show_direction_line(prim_path: str, leaf_markers: list) -> None:
    """Draw a BasisCurves arrow from the marker in its forward direction."""
    from pxr import Usd, UsdGeom, Gf

    stage = _get_stage()
    if not stage:
        return
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return

    xformable = UsdGeom.Xformable(prim)
    wx, wy, wz = world_translation_for_prim(prim)
    local_z = forward_local_z_for_marker(prim_path, leaf_markers)
    fwd_x, fwd_y, fwd_z = compute_world_forward(xformable, local_z)

    length = metres_to_stage(DIRECTION_LINE_LENGTH_M, stage)
    width = metres_to_stage(DIRECTION_LINE_WIDTH_M, stage)
    start = Gf.Vec3f(wx, wy, wz)
    end = Gf.Vec3f(
        wx + fwd_x * length,
        wy + fwd_y * length,
        wz + fwd_z * length,
    )

    head_len = length * 0.18
    head_spread = head_len * 0.45
    back_x, back_y, back_z = -fwd_x, -fwd_y, -fwd_z

    ref = Gf.Vec3d(0.0, 1.0, 0.0)
    if abs(Gf.Dot(Gf.Vec3d(fwd_x, fwd_y, fwd_z), ref)) > 0.92:
        ref = Gf.Vec3d(1.0, 0.0, 0.0)
    perp = Gf.Cross(Gf.Vec3d(fwd_x, fwd_y, fwd_z), ref)
    if perp.GetLength() < 1e-9:
        perp = Gf.Vec3d(0.0, 0.0, 1.0)
    else:
        perp.Normalize()

    arrow_l = Gf.Vec3f(
        float(end[0] + back_x * head_len + perp[0] * head_spread),
        float(end[1] + back_y * head_len + perp[1] * head_spread),
        float(end[2] + back_z * head_len + perp[2] * head_spread),
    )
    arrow_r = Gf.Vec3f(
        float(end[0] + back_x * head_len - perp[0] * head_spread),
        float(end[1] + back_y * head_len - perp[1] * head_spread),
        float(end[2] + back_z * head_len - perp[2] * head_spread),
    )

    clear_direction_line()

    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, Usd.EditTarget(session)):
        curves = UsdGeom.BasisCurves.Define(stage, DIRECTION_LINE_PATH)
        curves.CreateTypeAttr("linear")
        curves.CreateCurveVertexCountsAttr([2, 2, 2])
        curves.CreatePointsAttr([start, end, end, arrow_l, end, arrow_r])
        curves.CreateWidthsAttr([width] * 6)
        curves.GetDisplayColorAttr().Set([Gf.Vec3f(*DIRECTION_LINE_COLOR)])
        UsdGeom.Imageable(curves).MakeVisible()


def clear_direction_line() -> None:
    stage = _get_stage()
    if stage:
        clear_facing_direction_line(stage, DIRECTION_LINE_PATH)
