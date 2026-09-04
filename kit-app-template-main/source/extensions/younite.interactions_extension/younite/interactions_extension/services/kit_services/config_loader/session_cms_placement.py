"""Session-layer CMS placement tree — shared mount for rich media and future bake assets.

Visual payloads live under ``/World/CmsPlacements/{id}``; PhysX pick cubes under
``/World/CmsPickColliders/{id}/Collider``. Payload orchestrator hide/show never
touches the pick tree. Decorative mesh gets session ``NavMeshExcludeAPI``.
"""
from __future__ import annotations

from typing import Optional, Set, Tuple

from .... import usd_helpers
from .cms_normalize import (
    CMS_PICK_COLLIDERS_ROOT,
    CMS_PLACEMENTS_ROOT,
    cms_pick_anchor_path,
)
from .session_collider import (
    compute_icon_pick_collider_bounds,
    ensure_pick_collider,
    mount_interaction_payload_and_collider,
    replace_pick_collider,
    show_interaction_payload,
)
from .session_navmesh_exclude import prepend_navmesh_exclude_api

DEFAULT_COLLIDER_SCALE = (0.20, 0.30, 0.20)
DEFAULT_COLLIDER_TRANSLATE = (0.0, 0.0, 0.0)


def position_offset_tuple(pos_cfg: Optional[dict]) -> Optional[Tuple[float, float, float]]:
    """Parse ``position.positionOffset`` as a stage-metre triple."""
    if not isinstance(pos_cfg, dict):
        return None
    offset = pos_cfg.get("positionOffset")
    if not isinstance(offset, (list, tuple)) or len(offset) < 3:
        return None
    return (float(offset[0]), float(offset[1]), float(offset[2]))


def _set_placement_visual_offset(
    prim_path: str,
    offset: Tuple[float, float, float],
    *,
    stage,
    session_layer,
) -> None:
    """Session-layer vertical offset for CMS ``placement.offset`` (mesh + markers)."""
    from pxr import Gf, Usd, UsdGeom

    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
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


def _ensure_session_root(*, stage, session_layer, root_path: str) -> bool:
    from pxr import Sdf, Usd, UsdGeom

    path = Sdf.Path(root_path)
    if not path.IsAbsolutePath():
        return False
    if session_layer.GetPrimAtPath(path) is None:
        root_spec = Sdf.CreatePrimInLayer(session_layer, path)
        if root_spec is None:
            return False
        root_spec.specifier = Sdf.SpecifierDef
        root_spec.typeName = "Xform"
    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        root_prim = stage.GetPrimAtPath(path)
        if root_prim and root_prim.IsValid() and not root_prim.IsA(UsdGeom.Xform):
            UsdGeom.Xform.Define(stage, str(path))
    return True


def _ensure_cms_placements_root(*, stage, session_layer) -> bool:
    return _ensure_session_root(stage=stage, session_layer=session_layer, root_path=CMS_PLACEMENTS_ROOT)


def _ensure_cms_pick_colliders_root(*, stage, session_layer) -> bool:
    return _ensure_session_root(stage=stage, session_layer=session_layer, root_path=CMS_PICK_COLLIDERS_ROOT)


def _remove_session_subtree_children(stage, session_layer, root_path: str) -> int:
    """Remove every child under ``root_path`` from the session layer."""
    from pxr import Sdf, Usd

    removed = 0
    root = Sdf.Path(root_path)
    root_spec = session_layer.GetPrimAtPath(root)
    if root_spec is None:
        return 0
    child_paths = [
        str(root.AppendChild(name))
        for name in list(root_spec.nameChildren.keys())
    ]
    if not child_paths:
        return 0
    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        for path in child_paths:
            prim = stage.GetPrimAtPath(path)
            if prim and prim.IsValid():
                stage.RemovePrim(path)
                removed += 1
    return removed


def clear_all_cms_session_placements() -> int:
    """Wipe CMS placement + pick-collider session trees (event change / full remount)."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return 0
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return 0
        removed = 0
        removed += _remove_session_subtree_children(stage, session_layer, CMS_PLACEMENTS_ROOT)
        removed += _remove_session_subtree_children(stage, session_layer, CMS_PICK_COLLIDERS_ROOT)
        if removed:
            print(f"[interactions] cms session cleared: {removed} prim(s)")
        return removed
    except Exception as ex:
        print(f"[interactions] cms session clear failed: {ex}")
        return 0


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

        with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
            for path in stale_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    stage.RemovePrim(path)
                pick_anchor = cms_pick_anchor_path(path)
                if pick_anchor:
                    pick_prim = stage.GetPrimAtPath(pick_anchor)
                    if pick_prim and pick_prim.IsValid():
                        stage.RemovePrim(pick_anchor)
    except Exception as ex:
        print(f"[interactions] cms placement prune failed: {ex}")


def ensure_cms_placement_xform(
    prim_path: str,
    coordinates: Tuple[float, float, float],
    *,
    rotation_euler_deg: Optional[Tuple[float, float, float]] = None,
    offset: Optional[Tuple[float, float, float]] = None,
) -> bool:
    """Create or update a session-layer Xform for CMS transform/geo placement."""
    try:
        from younite.cms_extension.cms_api.settings import skip_cms_session_mount

        if skip_cms_session_mount():
            return False
    except Exception:
        pass
    try:
        import omni.usd
        from pxr import Gf, Sdf, Usd, UsdGeom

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

        with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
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
            xf.AddRotateYOp(opSuffix="spin").Set(0.0)

        if offset is not None and any(abs(float(v)) > 1e-9 for v in offset):
            apply_placement_visual_offset(str(path), offset)
        return True
    except Exception as ex:
        print(f"[interactions] cms placement xform failed for {prim_path}: {ex}")
        return False


def apply_placement_visual_offset(
    prim_path: str,
    offset: Tuple[float, float, float],
) -> None:
    """Session-layer offset on CMS placement Xform — moves payload and dev pyramid markers."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return
        _set_placement_visual_offset(
            prim_path,
            (float(offset[0]), float(offset[1]), float(offset[2])),
            stage=stage,
            session_layer=session_layer,
        )
    except Exception as ex:
        print(f"[interactions] cms placement offset failed for {prim_path}: {ex}")


def _sync_pick_anchor_pose(placement_path: str, pick_anchor_path: str) -> bool:
    """Mirror placement local pose onto the pick-collider anchor Xform."""
    try:
        import omni.usd
        from pxr import Gf, Sdf, Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return False
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return False
        if not _ensure_cms_pick_colliders_root(stage=stage, session_layer=session_layer):
            return False

        placement = stage.GetPrimAtPath(placement_path)
        if not placement or not placement.IsValid():
            return False

        path = Sdf.Path(pick_anchor_path)
        if session_layer.GetPrimAtPath(path) is None:
            spec = Sdf.CreatePrimInLayer(session_layer, path)
            if spec is None:
                return False
            spec.specifier = Sdf.SpecifierDef
            spec.typeName = "Xform"

        placement_xf = UsdGeom.Xformable(placement)
        translate = Gf.Vec3d(0.0, 0.0, 0.0)
        rotate = Gf.Vec3f(0.0, 0.0, 0.0)
        for op in placement_xf.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                val = op.Get()
                if val is not None:
                    translate = Gf.Vec3d(float(val[0]), float(val[1]), float(val[2]))
            elif op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
                val = op.Get()
                if val is not None:
                    rotate = Gf.Vec3f(float(val[0]), float(val[1]), float(val[2]))

        with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
            pick_prim = stage.GetPrimAtPath(path)
            if not pick_prim or not pick_prim.IsValid():
                return False
            xf = UsdGeom.Xformable(pick_prim)
            xf.ClearXformOpOrder()
            xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(translate)
            xf.AddRotateXYZOp(UsdGeom.XformOp.PrecisionDouble).Set(rotate)
            xf.AddScaleOp().Set(Gf.Vec3f(1.0, 1.0, 1.0))
        return True
    except Exception as ex:
        print(f"[interactions] cms pick anchor pose failed for {placement_path}: {ex}")
        return False


def _icon_model_path(prim_path: str) -> str:
    return f"{str(prim_path).rstrip('/')}/IconModel"


def _clear_prim_payloads(spec) -> None:
    if spec is None:
        return
    try:
        spec.payloadList.prependedItems.clear()
    except Exception:
        pass
    try:
        spec.payloadList.appendedItems.clear()
    except Exception:
        pass
    try:
        spec.payloadList.explicitItems.clear()
    except Exception:
        pass


def _apply_icon_model_units_scale(
    model_path: str, stage, session_layer, units_scale: float
) -> None:
    """``xformOp:scale:unitsResolve`` only — IconModel is the unit wrapper, not art scale."""
    from pxr import Gf, Usd, UsdGeom

    scale = float(units_scale)
    if scale <= 0.0:
        scale = 1.0
    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        model_prim = stage.GetPrimAtPath(model_path)
        if not model_prim or not model_prim.IsValid():
            return
        xf = UsdGeom.Xformable(model_prim)
        xf.ClearXformOpOrder()
        op = xf.AddScaleOp(UsdGeom.XformOp.PrecisionDouble, opSuffix="unitsResolve")
        op.Set(Gf.Vec3d(scale, scale, scale))


def _ensure_icon_model(
    prim_path: str, stage, session_layer, *, units_scale: float = 1.0
) -> Optional[str]:
    """Child ``IconModel`` holds the payload so parent xform rebuilds cannot reset unit scale."""
    from pxr import Sdf, Usd, UsdGeom

    parent_path = Sdf.Path(str(prim_path).strip())
    if parent_path.isEmpty:
        return None
    parent_spec = Sdf.CreatePrimInLayer(session_layer, parent_path)
    if parent_spec is None:
        return None
    model_path = parent_path.AppendChild("IconModel")
    model_spec = session_layer.GetPrimAtPath(model_path)
    if model_spec is None:
        model_spec = Sdf.PrimSpec(parent_spec, "IconModel", Sdf.SpecifierDef, "Xform")
    else:
        model_spec.specifier = Sdf.SpecifierDef
        if not model_spec.typeName:
            model_spec.typeName = "Xform"

    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        model_prim = stage.GetPrimAtPath(model_path)
        if not model_prim or not model_prim.IsValid():
            UsdGeom.Xform.Define(stage, str(model_path))
            model_prim = stage.GetPrimAtPath(model_path)
        if not model_prim or not model_prim.IsValid():
            return None
    _apply_icon_model_units_scale(str(model_path), stage, session_layer, units_scale)
    return str(model_path)


def _relocate_parent_payloads_to_icon_model(
    prim_path: str, icon_model_path: str, session_layer
) -> None:
    """Move leftover payloads off the placement prim (previous mounts) onto IconModel."""
    from pxr import Sdf

    parent_spec = session_layer.GetPrimAtPath(Sdf.Path(prim_path))
    model_spec = session_layer.GetPrimAtPath(Sdf.Path(icon_model_path))
    if parent_spec is None or model_spec is None:
        return
    payloads = []
    for item in list(parent_spec.payloadList.prependedItems) + list(
        parent_spec.payloadList.appendedItems
    ):
        payloads.append(item)
    if not payloads:
        return
    existing = {
        str(item.assetPath)
        for item in list(model_spec.payloadList.prependedItems)
        + list(model_spec.payloadList.appendedItems)
    }
    for item in payloads:
        if str(item.assetPath) not in existing:
            model_spec.payloadList.prependedItems.append(item)
            existing.add(str(item.assetPath))
    _clear_prim_payloads(parent_spec)


def _payload_asset_paths(session_layer, *prim_paths: str) -> list:
    paths: list = []
    for prim_path in prim_paths:
        spec = session_layer.GetPrimAtPath(prim_path)
        if spec is None:
            continue
        for item in list(spec.payloadList.prependedItems) + list(
            spec.payloadList.appendedItems
        ):
            asset = str(getattr(item, "assetPath", "") or "").strip()
            if asset:
                paths.append(asset)
    return paths


def repair_cm_icon_payload_scales() -> int:
    """Move leftover payloads onto IconModel and re-apply payload→stage unit scale."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return 0
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return 0
        root = stage.GetPrimAtPath(CMS_PLACEMENTS_ROOT)
        if not root or not root.IsValid():
            return 0
        repaired = 0
        for child in root.GetChildren():
            path = str(child.GetPath())
            if stage.GetPrimAtPath(f"{path}/CoinModel").IsValid():
                continue
            icon_path = _icon_model_path(path)
            parent_payloads = _payload_asset_paths(session_layer, path)
            model_payloads = _payload_asset_paths(session_layer, icon_path)
            if not parent_payloads and not model_payloads and not stage.GetPrimAtPath(
                icon_path
            ).IsValid():
                continue
            asset_path = (model_payloads or parent_payloads or [""])[0]
            units_scale = usd_helpers.payload_to_stage_scale(stage, asset_path)
            model_path = _ensure_icon_model(
                path, stage, session_layer, units_scale=units_scale
            )
            if not model_path:
                continue
            _relocate_parent_payloads_to_icon_model(path, model_path, session_layer)
            if parent_payloads and not model_payloads:
                units_scale = usd_helpers.payload_to_stage_scale(
                    stage, parent_payloads[0]
                )
                _apply_icon_model_units_scale(
                    model_path, stage, session_layer, units_scale
                )
            repaired += 1
        return repaired
    except Exception as ex:
        print(f"[interactions] cms icon payload repair failed: {ex}")
        return 0


def _apply_navmesh_exclude_on_placement(prim_path: str) -> None:
    """Exclude decorative mesh from NavMesh baking (pick collider is on a separate prim)."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return
        prepend_navmesh_exclude_api(stage, session_layer, prim_path)
    except Exception as ex:
        print(f"[interactions] cms placement: NavMeshExcludeAPI failed for {prim_path}: {ex}")


def mount_cms_session_asset(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    model_translate: Optional[Tuple[float, float, float]] = None,
    replace_collider: bool = False,
    purpose_label: str = "cmsPlacement",
    show_source: str = "interactions_cmsPlacement",
    collider_scale: Tuple[float, float, float] = DEFAULT_COLLIDER_SCALE,
    collider_translate: Tuple[float, float, float] = DEFAULT_COLLIDER_TRANSLATE,
) -> bool:
    """Mount a CMS 3D asset: visual payload on placement, PhysX pick cube on pick anchor."""
    try:
        from younite.cms_extension.cms_api.settings import skip_cms_session_mount

        if skip_cms_session_mount():
            return False
    except Exception:
        pass
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    if stage is None:
        return False
    session_layer = stage.GetSessionLayer()
    if session_layer is None:
        return False
    if not _ensure_cms_placements_root(stage=stage, session_layer=session_layer):
        return False

    abs_asset = ""
    if data_root and asset_rel_path:
        abs_asset = str((data_root / asset_rel_path).resolve())
    units_scale = usd_helpers.payload_to_stage_scale(stage, abs_asset)
    icon_model_path = _ensure_icon_model(
        prim_path, stage, session_layer, units_scale=units_scale
    )
    if not icon_model_path:
        print(f"[interactions] cms session mount: IconModel failed for {prim_path}")
        return False
    _relocate_parent_payloads_to_icon_model(prim_path, icon_model_path, session_layer)

    ok = mount_interaction_payload_and_collider(
        icon_model_path,
        asset_rel_path,
        data_root=data_root,
        collider_translate=collider_translate,
        collider_scale=collider_scale,
        purpose_label=purpose_label,
        attach_collider=False,
    )
    if not ok:
        print(f"[interactions] cms session mount failed for {prim_path}")
        return False

    pick_anchor = cms_pick_anchor_path(prim_path)
    if not pick_anchor:
        return False
    if not _sync_pick_anchor_pose(prim_path, pick_anchor):
        print(f"[interactions] cms pick anchor failed for {prim_path}")
        return False

    _apply_navmesh_exclude_on_placement(prim_path)
    show_interaction_payload(prim_path, source=show_source)
    if model_translate is not None:
        apply_placement_visual_offset(prim_path, model_translate)
        _sync_pick_anchor_pose(prim_path, pick_anchor)

    collider_translate, collider_scale = compute_icon_pick_collider_bounds(
        stage, prim_path, pick_anchor
    )
    collider_fn = replace_pick_collider if replace_collider else ensure_pick_collider
    if not collider_fn(
        stage=stage,
        session_layer=session_layer,
        prim_path=pick_anchor,
        collider_translate=collider_translate,
        collider_scale=collider_scale,
    ):
        print(f"[interactions] cms pick collider failed for {pick_anchor}")
        return False
    return True
