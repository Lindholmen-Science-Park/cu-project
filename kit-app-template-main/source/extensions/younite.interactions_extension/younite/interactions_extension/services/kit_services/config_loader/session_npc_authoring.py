"""Session-layer NPC avatar payload authoring."""
from __future__ import annotations

from typing import Optional, Tuple

from .session_collider import (
    ensure_pick_collider,
    mount_interaction_payload_and_collider,
    show_interaction_payload,
)
from .session_navmesh_exclude import prepend_navmesh_exclude_api
from .session_spawn_authoring import (
    create_or_update_npc_spawn_point,
    create_or_update_tutorial_spawn_point,
)
from .tutorial_spawn_config import remember_guide_spawn_context, should_author_tutorial_spawn


def _set_scale_op(op, xyz) -> bool:
    from pxr import Gf

    try:
        op.Set(Gf.Vec3d(float(xyz[0]), float(xyz[1]), float(xyz[2])))
        return True
    except Exception:
        try:
            op.Set(Gf.Vec3f(float(xyz[0]), float(xyz[1]), float(xyz[2])))
            return True
        except Exception:
            return False


def _is_usd_safe_https_asset(url: str) -> bool:
    """True for query-free http(s) paths USD can AddPayload/reference (CloudFront)."""
    raw = str(url or "").strip()
    if not (raw.startswith("http://") or raw.startswith("https://")):
        return False
    return "?" not in raw


def _resolve_avatar_asset_path(
    asset_rel: str,
    *,
    data_root,
) -> Optional[str]:
    """Query-free https (CloudFront). Local wrapper paths are no longer used."""
    del data_root
    raw = str(asset_rel or "").strip()
    if _is_usd_safe_https_asset(raw):
        return raw
    if raw:
        print(
            f"[interactions] npc: avatarUrl is not a query-free https USD asset: {raw}"
        )
    return None


def _xyz3(value) -> Optional[Tuple[float, float, float]]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            return (float(value[0]), float(value[1]), float(value[2]))
        except (TypeError, ValueError):
            return None
    return None


def _apply_cms_model_xform(
    stage,
    session_layer,
    model_path: str,
    *,
    rotate_xyz: Optional[Tuple[float, float, float]] = None,
    mount_rotate_y_deg: float = 0.0,
    scale_xyz: Optional[Tuple[float, float, float]] = None,
) -> None:
    """Mesh-only xform on session ``AvatarModel`` — never the wrapper/placement.

    CMS ``modelRotation`` is one ``rotateXYZ`` Euler (typically −90 X upright,
    optional Y facing). Do **not** split Y onto a later ``rotateY`` — that axis
    is no longer world-up after −90 X and the mesh goes upside down.

    ``avatarMountRotateYDeg`` is an extra ``rotateY:mountFacing`` *before* that
    Euler (Blender-space yaw while the mesh is still Y-up).
    """
    try:
        extra_yaw = float(mount_rotate_y_deg or 0.0)
    except (TypeError, ValueError):
        extra_yaw = 0.0
    has_euler = rotate_xyz is not None
    has_extra_yaw = abs(extra_yaw) > 1e-6
    if not has_euler and not has_extra_yaw and scale_xyz is None:
        return

    from pxr import Gf, Usd, UsdGeom

    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        prim = stage.GetPrimAtPath(model_path)
        if not prim or not prim.IsValid():
            return
        xf = UsdGeom.Xformable(prim)
        rotate_op = None
        yaw_op = None
        scale_op = None
        units_op = None
        for op in xf.GetOrderedXformOps():
            name = str(op.GetOpName())
            op_type = op.GetOpType()
            if op_type == UsdGeom.XformOp.TypeRotateY and (
                name.endswith(":mountFacing") or yaw_op is None
            ):
                yaw_op = op
            elif op_type == UsdGeom.XformOp.TypeRotateXYZ:
                rotate_op = op
            elif op_type == UsdGeom.XformOp.TypeScale and name.endswith(":unitsResolve"):
                units_op = op
            elif op_type == UsdGeom.XformOp.TypeScale:
                scale_op = op

        order = []
        if has_extra_yaw:
            if yaw_op is None:
                yaw_op = xf.AddRotateYOp(
                    precision=UsdGeom.XformOp.PrecisionDouble,
                    opSuffix="mountFacing",
                )
            yaw_op.Set(float(extra_yaw))
            order.append(yaw_op)
        elif yaw_op is not None:
            try:
                yaw_op.Set(0.0)
            except Exception:
                pass
        if has_euler:
            if rotate_op is None:
                rotate_op = xf.AddRotateXYZOp(precision=UsdGeom.XformOp.PrecisionDouble)
            rotate_op.Set(Gf.Vec3d(*rotate_xyz))
            order.append(rotate_op)
        if scale_xyz is not None:
            if scale_op is None:
                scale_op = xf.AddScaleOp(precision=UsdGeom.XformOp.PrecisionDouble)
            _set_scale_op(scale_op, scale_xyz)
        if scale_op is not None:
            order.append(scale_op)
        if units_op is not None:
            order.append(units_op)
        if order:
            xf.SetXformOpOrder(order, resetXformStack=False)


def _npc_payload_candidate_paths(prim_path: str, payload_mount: str = "") -> list[str]:
    """Prim paths that may host the loaded avatar asset root (for load/show / nav exclude)."""
    mount = str(payload_mount or "").strip()
    candidates: list[str] = []
    if mount:
        candidates.append(f"{prim_path}/{mount}")
    candidates.append(prim_path)
    out: list[str] = []
    for prefix in candidates:
        for child_name in ("World", "root", "world"):
            out.append(f"{prefix}/{child_name}")
    return out


def _apply_navmesh_exclude_on_placement(prim_path: str) -> None:
    """Exclude the anchor subtree (avatar mesh + Collider) from NavMesh baking."""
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
        print(f"[interactions] npc: NavMeshExcludeAPI failed for {prim_path}: {ex}")


def attach_npc_payload_on_mount(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    payload_mount: str,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
    mount_rotate_y_deg: float = 0.0,
    model_rotation_xyz: Optional[Tuple[float, float, float]] = None,
    model_scale_xyz: Optional[Tuple[float, float, float]] = None,
) -> None:
    """Payload on a child xform so wrapper defaultPrim xforms are not flattened away.

    When ``avatarAsset`` defaultPrim is ``World`` but the scene anchor has a
    different name, a direct payload on the anchor merges the asset's children
    into the anchor and drops the wrapper rotate/scale (Blender Z-up correction).
    A ``CoinModel``-style child mount preserves those ops.
    """
    try:
        import omni.usd
        from pxr import Sdf

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return

        asset_str = _resolve_avatar_asset_path(asset_rel_path, data_root=data_root)
        if not asset_str:
            print(
                f"[interactions] npc: avatar asset not found: {asset_rel_path} "
                f"(prim={prim_path})"
            )
            return

        mount_leaf = str(payload_mount or "").strip() or "AvatarModel"
        session_layer = stage.GetSessionLayer()
        parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(prim_path))
        if parent_spec is None:
            print(
                f"[interactions] npc: cannot create primSpec on session layer for {prim_path}"
            )
            return

        model_path = Sdf.Path(prim_path).AppendChild(mount_leaf)
        model_spec = session_layer.GetPrimAtPath(model_path)
        if model_spec is None:
            model_spec = Sdf.PrimSpec(parent_spec, mount_leaf, Sdf.SpecifierDef, "Xform")
        else:
            model_spec.specifier = Sdf.SpecifierDef
            if not model_spec.typeName:
                model_spec.typeName = "Xform"

        existing_assets = {
            str(item.assetPath)
            for item in list(model_spec.payloadList.prependedItems)
            + list(model_spec.payloadList.appendedItems)
        }
        if asset_str not in existing_assets:
            try:
                model_spec.payloadList.prependedItems.clear()
            except Exception:
                pass
            try:
                model_spec.payloadList.appendedItems.clear()
            except Exception:
                pass
            model_spec.payloadList.prependedItems.append(Sdf.Payload(asset_str))
            if _is_usd_safe_https_asset(asset_str):
                print(f"[interactions] npc: CloudFront/https payload {asset_str}")

        _apply_cms_model_xform(
            stage,
            session_layer,
            str(model_path),
            rotate_xyz=model_rotation_xyz,
            mount_rotate_y_deg=mount_rotate_y_deg,
            scale_xyz=model_scale_xyz,
        )

        if not ensure_pick_collider(
            stage=stage,
            session_layer=session_layer,
            prim_path=prim_path,
            collider_translate=collider_translate,
            collider_scale=collider_scale,
        ):
            print(f"[interactions] npc: pick collider ensure failed for {prim_path}")
            return
        show_interaction_payload(prim_path, source="interactions_npc")
    except Exception as ex:
        print(f"[interactions] npc: attach_npc_payload_on_mount failed for {prim_path}: {ex}")


def attach_npc_payload(
    prim_path: str,
    npc_cfg: dict,
    *,
    data_root,
    interaction_id: str = "",
    nav_tour_cfg: Optional[dict] = None,
) -> None:
    """Session-layer character payload + invisible Collider (humanoid defaults)."""
    asset_rel = str(npc_cfg.get("avatarAsset") or "").strip()
    if not asset_rel:
        return
    tx, ty, tz = 0.0, 0.90, 0.0
    sx, sy, sz = 0.30, 0.90, 0.20
    cc = npc_cfg.get("collider")
    if isinstance(cc, dict):
        tr = cc.get("translate")
        if isinstance(tr, (list, tuple)) and len(tr) >= 3:
            tx, ty, tz = float(tr[0]), float(tr[1]), float(tr[2])
        sc = cc.get("scale")
        if isinstance(sc, (list, tuple)) and len(sc) >= 3:
            sx, sy, sz = float(sc[0]), float(sc[1]), float(sc[2])
    payload_mount = str(npc_cfg.get("avatarPayloadMount") or "").strip()
    mount_rotate_y = 0.0
    try:
        mount_rotate_y = float(npc_cfg.get("avatarMountRotateYDeg", 0.0) or 0.0)
    except (TypeError, ValueError):
        mount_rotate_y = 0.0
    model_rotation = _xyz3(npc_cfg.get("modelRotation"))
    model_scale = _xyz3(npc_cfg.get("modelScale"))
    if payload_mount:
        attach_npc_payload_on_mount(
            prim_path,
            asset_rel,
            data_root=data_root,
            payload_mount=payload_mount,
            collider_translate=(tx, ty, tz),
            collider_scale=(sx, sy, sz),
            mount_rotate_y_deg=mount_rotate_y,
            model_rotation_xyz=model_rotation,
            model_scale_xyz=model_scale,
        )
    else:
        mount_interaction_payload_and_collider(
            prim_path,
            asset_rel,
            data_root=data_root,
            collider_translate=(tx, ty, tz),
            collider_scale=(sx, sy, sz),
            purpose_label="npc",
        )
    try:
        import omni.usd
        from younite.payload_orchestrator_core_extension import Priority, load_prim, show

        stage = omni.usd.get_context().get_stage()
        if stage:
            for nested in _npc_payload_candidate_paths(prim_path, payload_mount):
                if stage.GetPrimAtPath(nested).IsValid():
                    load_prim(nested, Priority.HIGH, source="interactions_npc")
                    show(nested, Priority.HIGH, source="interactions_npc")
    except Exception as ex:
        print(f"[interactions] npc: load/show payload skipped for {prim_path}: {ex}")
    _apply_navmesh_exclude_on_placement(prim_path)
    create_or_update_npc_spawn_point(prim_path, npc_cfg)
    create_or_update_tutorial_spawn_point(
        prim_path,
        interaction_id=interaction_id,
        nav_tour_cfg=nav_tour_cfg,
        npc_cfg=npc_cfg,
    )
    if should_author_tutorial_spawn(nav_tour_cfg, interaction_id):
        remember_guide_spawn_context(prim_path, interaction_id, nav_tour_cfg, npc_cfg)
