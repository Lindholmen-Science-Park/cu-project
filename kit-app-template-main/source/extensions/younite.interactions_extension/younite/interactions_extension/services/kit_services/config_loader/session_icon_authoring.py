"""Session-layer CMS placement and icon-group payload authoring."""
from __future__ import annotations

from typing import Optional, Set, Tuple

from .cms_normalize import CMS_PLACEMENTS_ROOT
from .session_collider import attach_payload_and_collider

# Default USD Cube spans ±scale on Y after the scale op. translate Y == scale Y
# bottom-aligns the pick volume on the placement anchor (icon at the bottom of the
# box); translate Y == 0 centers the hitbox on that anchor.
_ICON_COLLIDER_SCALE = (20.0, 30.0, 20.0)
_ICON_COLLIDER_TRANSLATE = (0.0, 0.0, 0.0)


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


def _ensure_cms_placements_root(*, stage, session_layer) -> bool:
    """Session-layer folder for CMS transform rows (must exist before children)."""
    from pxr import Sdf, Usd, UsdGeom

    root_path = Sdf.Path(CMS_PLACEMENTS_ROOT)
    if not root_path.IsAbsolutePath():
        return False
    if session_layer.GetPrimAtPath(root_path) is None:
        root_spec = Sdf.CreatePrimInLayer(session_layer, root_path)
        if root_spec is None:
            return False
        root_spec.specifier = Sdf.SpecifierDef
        root_spec.typeName = "Xform"
    with Usd.EditContext(stage, session_layer):
        root_prim = stage.GetPrimAtPath(root_path)
        if root_prim and root_prim.IsValid() and not root_prim.IsA(UsdGeom.Xform):
            UsdGeom.Xform.Define(stage, str(root_path))
    return True


def prune_cms_placements(active_prim_paths: Set[str]) -> None:
    """Remove session-layer CMS Xforms that are no longer in the active manifest."""
    try:
        import omni.usd
        from pxr import Sdf, Usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return

        root_path = Sdf.Path(CMS_PLACEMENTS_ROOT)
        root_spec = session_layer.GetPrimAtPath(root_path)
        if root_spec is None:
            return

        active = {str(path).strip() for path in active_prim_paths if path}
        stale_paths: list[str] = []
        for child_name in list(root_spec.nameChildren.keys()):
            child_path = root_path.AppendChild(child_name)
            if str(child_path) in active:
                continue
            if session_layer.GetPrimAtPath(child_path) is not None:
                stale_paths.append(str(child_path))

        if not stale_paths:
            return

        with Usd.EditContext(stage, session_layer):
            for path in stale_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    stage.RemovePrim(path)
    except Exception as ex:
        print(f"[interactions] cms placement prune failed: {ex}")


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
        from pxr import Sdf, Usd, UsdGeom, Gf

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return False
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return False

        raw_path = str(prim_path or "").strip()
        if not raw_path.startswith("/"):
            print(f"[interactions] cms placement: invalid prim path '{prim_path}'")
            return False
        path = Sdf.Path(raw_path)
        if path.isEmpty:
            print(f"[interactions] cms placement: invalid prim path '{prim_path}'")
            return False

        if not _ensure_cms_placements_root(stage=stage, session_layer=session_layer):
            return False

        if session_layer.GetPrimAtPath(path) is None:
            prim_spec = Sdf.CreatePrimInLayer(session_layer, path)
            if prim_spec is None:
                print(f"[interactions] cms placement: cannot create prim spec for {path}")
                return False
            prim_spec.specifier = Sdf.SpecifierDef
            prim_spec.typeName = "Xform"

        rot = rotation_euler_deg or (0.0, 0.0, 0.0)
        translate = (
            float(coordinates[0]),
            float(coordinates[1]),
            float(coordinates[2]),
        )

        with Usd.EditContext(stage, session_layer):
            prim = stage.GetPrimAtPath(path)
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

        if offset is not None and any(abs(float(v)) > 1e-9 for v in offset):
            apply_icon_visual_offset(str(path), offset)
        return True
    except Exception as ex:
        print(f"[interactions] cms placement xform failed for {prim_path}: {ex}")
        return False


def apply_icon_visual_offset(
    prim_path: str,
    offset: Tuple[float, float, float],
) -> None:
    """Session-layer offset on CMS placement Xform — moves payload, Collider, and dev pyramid markers."""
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
    """Attach icon payload + collider on a CMS placement Xform."""
    attach_payload_and_collider(
        prim_path,
        asset_rel_path,
        data_root=data_root,
        collider_translate=_ICON_COLLIDER_TRANSLATE,
        collider_scale=_ICON_COLLIDER_SCALE,
        purpose_label="cmsIcon",
    )
    if model_translate is not None:
        apply_icon_visual_offset(prim_path, model_translate)
