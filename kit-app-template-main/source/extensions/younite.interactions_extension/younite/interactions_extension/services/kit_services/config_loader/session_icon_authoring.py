"""Session-layer CMS placement and icon-group payload authoring."""
from __future__ import annotations

from typing import Optional, Tuple

from .cms_normalize import CMS_PLACEMENTS_ROOT
from .session_collider import attach_payload_and_collider

def position_offset_tuple(pos_cfg: Optional[dict]) -> Optional[Tuple[float, float, float]]:
    """Parse ``position.positionOffset`` from an interaction point (stage units, typically cm)."""
    if not isinstance(pos_cfg, dict):
        return None
    offset = pos_cfg.get("positionOffset")
    if not isinstance(offset, (list, tuple)) or len(offset) < 3:
        return None
    return (float(offset[0]), float(offset[1]), float(offset[2]))

def _set_icon_visual_offset(
    prim_path: str,
    offset: Tuple[float, float, float],
    *,
    stage,
    session_layer,
) -> None:
    """Session-layer vertical offset for CMS ``placement.offset`` (mesh + markers)."""
    from pxr import Usd, UsdGeom, Gf

    with Usd.EditContext(stage, session_layer):
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return
        xf = UsdGeom.Xformable(prim)
        translate_attr = "xformOp:translate:offset"
        translate_op = None
        for op in xf.GetOrderedXformOps():
            if str(op.GetOpName()) == translate_attr:
                translate_op = op
                break
        if translate_op is None:
            translate_op = xf.AddTranslateOp(
                UsdGeom.XformOp.PrecisionDouble, opSuffix="offset"
            )
            order = list(xf.GetXformOpOrderAttr().Get() or [])
            if translate_attr not in order:
                xf.GetXformOpOrderAttr().Set([translate_attr] + order)
        translate_op.Set(Gf.Vec3d(float(offset[0]), float(offset[1]), float(offset[2])))


def ensure_cms_placement_xform(
    prim_path: str,
    coordinates: Tuple[float, float, float],
    *,
    rotation_euler_deg: Optional[Tuple[float, float, float]] = None,
    offset: Optional[Tuple[float, float, float]] = None,
) -> bool:
    """Create or update a session-layer Xform for CMS transform/geo placement.

    Used when there is no pre-authored anchor in scene USD. Pose is re-applied on
    each config reload so manifest edits hot-update.
    """
    try:
        import omni.usd
        from pxr import Usd, UsdGeom, Gf

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return False
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return False

        rot = rotation_euler_deg or (0.0, 0.0, 0.0)
        translate = (
            float(coordinates[0]),
            float(coordinates[1]),
            float(coordinates[2]),
        )

        with Usd.EditContext(stage, session_layer):
            root = stage.GetPrimAtPath(CMS_PLACEMENTS_ROOT)
            if not root or not root.IsValid():
                UsdGeom.Xform.Define(stage, CMS_PLACEMENTS_ROOT)

            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                UsdGeom.Xform.Define(stage, prim_path)
                prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                return False

            xf = UsdGeom.Xformable(prim)
            xf.ClearXformOpOrder()
            xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                Gf.Vec3d(translate[0], translate[1], translate[2])
            )
            xf.AddRotateXYZOp(UsdGeom.XformOp.PrecisionDouble).Set(
                Gf.Vec3f(float(rot[0]), float(rot[1]), float(rot[2]))
            )
            xf.AddScaleOp().Set(Gf.Vec3f(1.0, 1.0, 1.0))
            # Icon spin drives ``rotateY:spin`` only — never overwrites placement
            # ``rotateXYZ`` (see InteractionMarkerService + enter_xform_view).
            xf.AddRotateYOp(opSuffix="spin").Set(0.0)

        if offset is not None:
            apply_icon_visual_offset(prim_path, offset)
        return True
    except Exception as ex:
        print(f"[interactions] cms placement xform failed for {prim_path}: {ex}")
        return False


def apply_icon_visual_offset(
    prim_path: str,
    offset: Tuple[float, float, float],
) -> None:
    """Session-layer offset on anchor — moves payload, Collider, and dev pyramid markers."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return
        _set_icon_visual_offset(
            prim_path,
            (float(offset[0]), float(offset[1]), float(offset[2])),
            stage=stage,
            session_layer=session_layer,
        )
    except Exception as ex:
        print(f"[interactions] icon visual offset failed for {prim_path}: {ex}")


def attach_icon_payload(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    model_translate: Optional[Tuple[float, float, float]] = None,
) -> None:
    """Payload on anchor (Kit-visible) + optional CMS offset + waist-height collider.

    ``model_translate`` is applied on the anchor Xform so the payload, pick Collider,
    and dev pyramid markers (via ``xformOp:translate:offset``) share the same offset.
    """
    attach_payload_and_collider(
        prim_path,
        asset_rel_path,
        data_root=data_root,
        collider_translate=(0.0, 30.0, 0.0),
        collider_scale=(20.0, 30.0, 20.0),
        purpose_label="iconGroup",
    )
    if model_translate is not None:
        apply_icon_visual_offset(prim_path, model_translate)
