"""Session-layer NPC avatar payload authoring."""
from __future__ import annotations

from typing import Optional, Tuple

from .... import usd_helpers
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

_METRE_STAGE_MPU = 0.5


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


def _session_drop_cm_wrapper_scale(stage, session_layer, model_path: str) -> None:
    """On mpu≈1, set wrapper scale 100 → 1 (keep −90° X). Do not add a 0.01 bridge.

    Shared wrappers stay at scale 100 for ``main_scene_old``. A second 0.01
    multiply makes people centimetre-tall.
    """
    from pxr import Sdf, Usd, UsdGeom

    if usd_helpers.get_stage_meters_per_unit(stage) < _METRE_STAGE_MPU:
        return
    root = str(model_path).rstrip("/")
    found = False
    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        for path in (root, f"{root}/World"):
            prim = stage.GetPrimAtPath(path)
            if not prim or not prim.IsValid():
                continue
            xf = UsdGeom.Xformable(prim)
            for op in xf.GetOrderedXformOps():
                if op.GetOpType() != UsdGeom.XformOp.TypeScale:
                    continue
                name = str(op.GetOpName())
                val = op.Get()
                if name.endswith(":unitsResolve"):
                    if _set_scale_op(op, (1.0, 1.0, 1.0)):
                        print(f"[interactions] npc: neutralized {name} on {path}")
                        found = True
                    continue
                mag = 0.0
                if val is not None:
                    mag = max(abs(float(val[0])), abs(float(val[1])), abs(float(val[2])))
                if mag > 50.0 and _set_scale_op(op, (1.0, 1.0, 1.0)):
                    print(f"[interactions] npc: wrapper scale {mag:.0f} → 1 on {path}")
                    found = True
    if found:
        return
    world_path = f"{root}/World"
    spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(world_path))
    if spec is None:
        return
    spec.specifier = Sdf.SpecifierOver
    attr = spec.attributes.get("xformOp:scale")
    if attr is None:
        attr = Sdf.AttributeSpec(spec, "xformOp:scale", Sdf.ValueTypeNames.Double3)
    attr.default = (1.0, 1.0, 1.0)
    print(f"[interactions] npc: session-over scale 1 on {world_path}")


def _npc_payload_candidate_paths(prim_path: str, payload_mount: str = "") -> list[str]:
    """Prim paths that may host the loaded avatar asset root (for load/show / nav exclude)."""
    mount = str(payload_mount or "").strip()
    candidates: list[str] = []
    if mount:
        candidates.append(f"{prim_path}/{mount}")
    candidates.append(prim_path)
    out: list[str] = []
    for prefix in candidates:
        for child_name in ("World", "root"):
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
) -> None:
    """Payload on a child xform so wrapper defaultPrim xforms are not flattened away.

    When ``avatarAsset`` defaultPrim is ``World`` but the scene anchor is e.g. ``Oliv``,
    a direct payload on the anchor merges the asset's children into the anchor and drops
    the wrapper rotate/scale (Blender Z-up correction). A ``CoinModel``-style child mount
    preserves those ops — required for ``Oliv.usda``.
    """
    try:
        import omni.usd
        from pxr import Sdf, Usd, UsdGeom, UsdPhysics, Gf

        stage = omni.usd.get_context().get_stage()
        if stage is None or not data_root:
            return
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return

        abs_asset = (data_root / asset_rel_path).resolve()
        if not abs_asset.is_file():
            print(
                f"[interactions] npc: avatar asset not found: {abs_asset} "
                f"(prim={prim_path})"
            )
            return
        asset_str = str(abs_asset).replace("\\", "/")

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
            model_spec.payloadList.prependedItems.append(Sdf.Payload(asset_str))

        _session_drop_cm_wrapper_scale(stage, session_layer, str(model_path))

        with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
            model_prim = stage.GetPrimAtPath(model_path)
            if model_prim and model_prim.IsValid():
                ry = float(mount_rotate_y_deg or 0.0)
                if abs(ry) > 1e-6:
                    try:
                        xf = UsdGeom.Xformable(model_prim)
                        op = xf.GetXformOp(UsdGeom.XformOp.TypeRotateY, "mountFacing")
                        if not op:
                            for existing in xf.GetOrderedXformOps():
                                if existing.GetOpType() == UsdGeom.XformOp.TypeRotateY:
                                    op = existing
                                    break
                        if not op:
                            op = xf.AddRotateYOp(
                                precision=UsdGeom.XformOp.PrecisionDouble,
                                opSuffix="mountFacing",
                            )
                        op.Set(ry)
                    except Exception as rot_ex:
                        print(
                            f"[interactions] npc: mount rotate Y skipped for {model_path}: {rot_ex}"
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
    tx, ty, tz = 0.0, 90.0, 0.0
    sx, sy, sz = 30.0, 90.0, 20.0
    cc = npc_cfg.get("collider")
    if isinstance(cc, dict):
        tr = cc.get("translate")
        if isinstance(tr, (list, tuple)) and len(tr) >= 3:
            tx, ty, tz = float(tr[0]), float(tr[1]), float(tr[2])
        sc = cc.get("scale")
        if isinstance(sc, (list, tuple)) and len(sc) >= 3:
            sx, sy, sz = float(sc[0]), float(sc[1]), float(sc[2])
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is not None:
            tx, ty, tz = usd_helpers.cm_offset_to_stage(stage, (tx, ty, tz))
            sx, sy, sz = usd_helpers.cm_offset_to_stage(stage, (sx, sy, sz))
    except Exception:
        pass
    payload_mount = str(npc_cfg.get("avatarPayloadMount") or "").strip()
    mount_rotate_y = 0.0
    try:
        mount_rotate_y = float(npc_cfg.get("avatarMountRotateYDeg", 0.0) or 0.0)
    except (TypeError, ValueError):
        mount_rotate_y = 0.0
    if payload_mount:
        attach_npc_payload_on_mount(
            prim_path,
            asset_rel,
            data_root=data_root,
            payload_mount=payload_mount,
            collider_translate=(tx, ty, tz),
            collider_scale=(sx, sy, sz),
            mount_rotate_y_deg=mount_rotate_y,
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
            session_layer = stage.GetSessionLayer()
            for nested in _npc_payload_candidate_paths(prim_path, payload_mount):
                if stage.GetPrimAtPath(nested).IsValid():
                    load_prim(nested, Priority.HIGH, source="interactions_npc")
                    show(nested, Priority.HIGH, source="interactions_npc")
            if session_layer is not None:
                scale_root = f"{prim_path}/{payload_mount}" if payload_mount else prim_path
                _session_drop_cm_wrapper_scale(stage, session_layer, scale_root)
    except Exception as ex:
        print(f"[interactions] npc: load/show payload skipped for {prim_path}: {ex}")
    _apply_navmesh_exclude_on_placement(prim_path)
    create_or_update_npc_spawn_point(prim_path, npc_cfg)
    create_or_update_tutorial_spawn_point(
        prim_path,
        interaction_id=interaction_id,
        nav_tour_cfg=nav_tour_cfg,
    )
