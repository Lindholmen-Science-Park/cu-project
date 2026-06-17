"""Session-layer USD authoring: payloads, colliders, NPC spawn Xforms."""
from __future__ import annotations

from typing import Optional, Tuple

from .cms_normalize import CMS_PLACEMENTS_ROOT

from .... import usd_helpers


def position_offset_tuple(pos_cfg: Optional[dict]) -> Optional[Tuple[float, float, float]]:
    """Parse ``position.positionOffset`` from an interaction point (stage units, typically cm)."""
    if not isinstance(pos_cfg, dict):
        return None
    offset = pos_cfg.get("positionOffset")
    if not isinstance(offset, (list, tuple)) or len(offset) < 3:
        return None
    return (float(offset[0]), float(offset[1]), float(offset[2]))


def _ensure_invisible_pick_collider(
    *,
    stage,
    session_layer,
    parent_spec,
    prim_path: str,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
) -> None:
    """Create or refresh session-layer ``Collider`` cube (pick + nav-tour frustum).

    Idempotent: always re-applies translate/scale and physics APIs. Never skip
    when a collider prim already exists — a prior partial attach must not leave
    Saga clickable without PhysX after scene reload or anchor moves.
    """
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics, Gf

    collider_path = Sdf.Path(prim_path).AppendChild("Collider")
    if session_layer.GetPrimAtPath(collider_path) is None:
        Sdf.PrimSpec(parent_spec, "Collider", Sdf.SpecifierDef, "Cube")

    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        cube_prim = stage.GetPrimAtPath(collider_path)
        if not cube_prim or not cube_prim.IsValid():
            UsdGeom.Cube.Define(stage, str(collider_path))
            cube_prim = stage.GetPrimAtPath(collider_path)
        if not cube_prim or not cube_prim.IsValid():
            return

        cube = UsdGeom.Cube(cube_prim)
        xf = UsdGeom.Xformable(cube_prim)

        t_op = None
        s_op = None
        for op in xf.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                t_op = op
            elif op.GetOpType() == UsdGeom.XformOp.TypeScale:
                s_op = op

        if t_op:
            t_op.Set(Gf.Vec3d(collider_translate[0], collider_translate[1], collider_translate[2]))
        else:
            xf.AddTranslateOp().Set(
                Gf.Vec3d(collider_translate[0], collider_translate[1], collider_translate[2])
            )

        if s_op:
            s_op.Set(Gf.Vec3f(collider_scale[0], collider_scale[1], collider_scale[2]))
        else:
            xf.AddScaleOp().Set(
                Gf.Vec3f(collider_scale[0], collider_scale[1], collider_scale[2])
            )

        cube.CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
        try:
            collision = UsdPhysics.CollisionAPI.Apply(cube_prim)
            collision.CreateCollisionEnabledAttr().Set(True)
        except Exception:
            pass
        try:
            from pxr import PhysxSchema

            PhysxSchema.PhysxCollisionAPI.Apply(cube_prim)
        except Exception:
            pass


def attach_payload_and_collider(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
    purpose_label: str = "iconGroup",
) -> None:
    """Attach a payload reference + invisible Collider child via session-layer override."""
    try:
        import omni.usd
        from pxr import Sdf, Usd, UsdGeom, UsdPhysics, Gf

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return

        if not data_root:
            return
        abs_asset = (data_root / asset_rel_path).resolve()
        if not abs_asset.is_file():
            print(
                f"[interactions] {purpose_label}: avatar asset not found: {abs_asset} "
                f"(prim={prim_path})"
            )
            return
        asset_str = str(abs_asset).replace("\\", "/")

        session_layer = stage.GetSessionLayer()

        parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(prim_path))
        if parent_spec is None:
            print(
                f"[interactions] {purpose_label}: cannot create primSpec on session layer for {prim_path}"
            )
            return

        existing_assets = {str(item.assetPath) for item in
                           list(parent_spec.payloadList.prependedItems) +
                           list(parent_spec.payloadList.appendedItems)}
        if asset_str not in existing_assets:
            parent_spec.payloadList.prependedItems.append(Sdf.Payload(asset_str))

        _ensure_invisible_pick_collider(
            stage=stage,
            session_layer=session_layer,
            parent_spec=parent_spec,
            prim_path=prim_path,
            collider_translate=collider_translate,
            collider_scale=collider_scale,
        )
    except Exception as ex:
        print(f"[interactions] {purpose_label}: attach_payload_and_collider failed for {prim_path}: {ex}")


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


def attach_coin_payload(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    model_rotation_xyz=(0.0, 90.0, 0.0),
    model_scale_xyz=(0.25, 0.25, 0.25),
    spin_axis: str = "z",
    spin_enabled: bool = True,
) -> None:
    """Attach a POI coin asset on a session-layer ``CoinModel`` child xForm.

    Why a child wrapper: the coin asset's "arrow forward" is baked along
    one local axis but the user-authored coin xForm rotation expresses
    *where* they want the arrow to point. The wrapper holds a fixed
    asset-axis correction (``model_rotation_xyz``) so the parent xForm
    stays free for the author and the registry / asset can be swapped
    without re-authoring every coin xForm.

    ``model_scale_xyz`` is applied on ``CoinModel`` (not the anchor xForm)
    so ``coins_layer`` anchors stay translate + rotate only; tune size in
    ``coins_registry.json`` via ``modelScale``. It is authored as a
    suffixed ``xformOp:scale:registry`` op so it **multiplies with**
    rather than overrides any ``xformOp:scale`` baked into the asset's
    defaultPrim — Y-up ``coin_toilet_unisex.usd`` has scale ``1`` while
    every Z-up ``other_coins/*.usdc`` bakes in scale ``100``, so a
    single ``modelScale: 0.25`` keeps both at the same final visual
    size (``0.25 × 1`` and ``0.25 × 100`` respectively).

    When ``spin_enabled`` is true (default), a ``xformOp:rotate*:spin``
    op is authored at ``0`` on ``CoinModel`` and
    ``InteractionMarkerService`` drives it per frame (see
    ``register_coin_spinners``). Set false (or ``spinAxis: none`` in
    ``coins_registry.json`` via ``coins_loader``) for a static coin.

    A standard invisible ``Cube "Collider"`` is added on the **parent**
    coin xForm (not the wrapper) so the existing click-router parent-walk
    keeps matching the registered click prim path. Collider size is
    scaled by ``model_scale_xyz`` so picking stays consistent when the
    anchor no longer carries a scale op.

    ``NavMeshExcludeAPI`` is applied on the coin asset root and pick
    collider so the baker ignores floating coin geometry (no floor
    carve-out — unlike avatar ``NavMeshVolume`` excludes).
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
        asset_str = str(abs_asset).replace("\\", "/")

        session_layer = stage.GetSessionLayer()

        parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(prim_path))
        if parent_spec is None:
            print(f"[interactions] coin: cannot create primSpec on session layer for {prim_path}")
            return

        model_path = Sdf.Path(prim_path).AppendChild("CoinModel")
        model_spec = session_layer.GetPrimAtPath(model_path)
        if model_spec is None:
            model_spec = Sdf.PrimSpec(parent_spec, "CoinModel", Sdf.SpecifierDef, "Xform")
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

        sx = float(model_scale_xyz[0])
        sy = float(model_scale_xyz[1])
        sz = float(model_scale_xyz[2])

        with Usd.EditContext(stage, session_layer):
            model_prim = stage.GetPrimAtPath(model_path)
            if model_prim and model_prim.IsValid():
                xf = UsdGeom.Xformable(model_prim)
                rot_value = Gf.Vec3f(
                    float(model_rotation_xyz[0]),
                    float(model_rotation_xyz[1]),
                    float(model_rotation_xyz[2]),
                )
                # The asset payload contributes its own xformOps onto
                # CoinModel (defaultPrim "World" usually authors
                # translate/rotateXYZ/scale). Author a session-layer
                # opinion on the existing rotateXYZ op when present;
                # otherwise add a fresh op. Either way the session
                # layer wins composition, so the parent xForm rotation
                # remains the per-instance "where the arrow points"
                # knob and this op is just the asset-axis correction.
                existing_rot_op = None
                for op in xf.GetOrderedXformOps():
                    if op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
                        existing_rot_op = op
                        break
                if existing_rot_op is not None:
                    existing_rot_op.Set(rot_value)
                else:
                    xf.AddRotateXYZOp().Set(rot_value)

                # Registry scale op. Suffixed (`xformOp:scale:registry`)
                # so it MULTIPLIES with the asset's authored `xformOp:scale`
                # instead of overriding it. Z-up `.usdc` coins bake in
                # scale 100; overriding with 0.25 shrinks them ~400x.
                scale_attr_name = "xformOp:scale:registry"
                scale_op = None
                for op in xf.GetOrderedXformOps():
                    if str(op.GetOpName()) == scale_attr_name:
                        scale_op = op
                        break
                if scale_op is None:
                    scale_op = xf.AddScaleOp(opSuffix="registry")
                scale_op.Set(Gf.Vec3f(sx, sy, sz))

                spin_attr_name: Optional[str] = None
                if spin_enabled:
                    # Per-frame spin op in CoinModel-local space (see
                    # ``InteractionMarkerService`` mode ``coin``). The
                    # ``:spin`` suffix avoids colliding with asset ops.
                    axis = (spin_axis or "z").lower().strip()
                    if axis == "x":
                        spin_attr_name = "xformOp:rotateX:spin"
                    elif axis == "y":
                        spin_attr_name = "xformOp:rotateY:spin"
                    else:
                        spin_attr_name = "xformOp:rotateZ:spin"

                    spin_op = None
                    for op in xf.GetOrderedXformOps():
                        if str(op.GetOpName()) == spin_attr_name:
                            spin_op = op
                            break
                    if spin_op is None:
                        if axis == "x":
                            spin_op = xf.AddRotateXOp(opSuffix="spin")
                        elif axis == "y":
                            spin_op = xf.AddRotateYOp(opSuffix="spin")
                        else:
                            spin_op = xf.AddRotateZOp(opSuffix="spin")
                    spin_op.Set(0.0)

                # Outer transforms first in xformOpOrder (USD: first =
                # outermost). Optional spin, then registry scale, then
                # payload/asset ops.
                order_attr = xf.GetXformOpOrderAttr()
                current_order = list(order_attr.Get() or [])
                if not current_order:
                    current_order = [
                        str(o.GetOpName())
                        for o in xf.GetOrderedXformOps()
                        if o.GetOpType() != UsdGeom.XformOp.TypeInvalid
                    ]
                outer: list[str] = []
                if spin_attr_name:
                    while spin_attr_name in current_order:
                        current_order.remove(spin_attr_name)
                    outer.append(spin_attr_name)
                while scale_attr_name in current_order:
                    current_order.remove(scale_attr_name)
                outer.append(scale_attr_name)
                new_order = outer + current_order
                if new_order:
                    order_attr.Set(new_order)

        collider_path = Sdf.Path(prim_path).AppendChild("Collider")
        collider_existing = stage.GetPrimAtPath(collider_path)
        need_collider = not (
            (collider_existing and collider_existing.IsValid())
            or session_layer.GetPrimAtPath(collider_path) is not None
        )
        if need_collider:
            Sdf.PrimSpec(parent_spec, "Collider", Sdf.SpecifierDef, "Cube")

            with Usd.EditContext(stage, session_layer):
                cube_prim = stage.GetPrimAtPath(collider_path)
                if cube_prim and cube_prim.IsValid():
                    cube = UsdGeom.Cube(cube_prim)
                    cube.AddTranslateOp().Set(Gf.Vec3d(0.0, 30.0 * sy, 0.0))
                    cube.AddScaleOp().Set(Gf.Vec3f(20.0 * sx, 30.0 * sy, 20.0 * sz))
                    cube.CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
                    try:
                        UsdPhysics.CollisionAPI.Apply(cube_prim).CreateCollisionEnabledAttr().Set(True)
                    except Exception:
                        pass
                    try:
                        from pxr import PhysxSchema
                        PhysxSchema.PhysxCollisionAPI.Apply(cube_prim)
                    except Exception:
                        pass

        _apply_navmesh_exclude_on_coin_payload(prim_path)
    except Exception as ex:
        print(f"[interactions] coin: attach_coin_payload failed for {prim_path}: {ex}")


def _prepend_navmesh_exclude_api(stage, session_layer, asset_root_path: str) -> bool:
    """Session-layer ``NavMeshExcludeAPI`` so bake ignores decorative mesh geometry."""
    from pxr import Sdf, Usd

    with Usd.EditContext(stage, session_layer):
        edit_prim = stage.GetPrimAtPath(asset_root_path)
        if not (edit_prim and edit_prim.IsValid()):
            spec = session_layer.GetPrimAtPath(Sdf.Path(asset_root_path))
            if spec is None:
                spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(asset_root_path))
            if spec is None:
                return False
            edit_prim = stage.GetPrimAtPath(asset_root_path)
        if not (edit_prim and edit_prim.IsValid()):
            return False
        existing = edit_prim.GetMetadata("apiSchemas")
        tokens: list = []
        if existing:
            try:
                tokens = list(existing.prependedItems or [])
            except Exception:
                tokens = []
        if "NavMeshExcludeAPI" in tokens:
            return False
        tokens.insert(0, "NavMeshExcludeAPI")
        edit_prim.SetMetadata(
            "apiSchemas",
            Sdf.TokenListOp.Create(tokens, [], []),
        )
    return True


def _first_valid_prim_path(stage, candidates: list[str]) -> str:
    for candidate in candidates:
        prim = stage.GetPrimAtPath(candidate)
        if prim and prim.IsValid():
            return str(candidate)
    return ""


def _coin_payload_candidate_paths(prim_path: str) -> list[str]:
    """Paths that may host the loaded coin asset root (for NavMesh mesh exclude)."""
    mount = f"{prim_path}/CoinModel"
    return [mount, f"{mount}/World", f"{mount}/root"]


def _apply_navmesh_exclude_on_coin_payload(prim_path: str) -> None:
    """Exclude coin mesh + pick collider from NavMesh baking (no floor carve-out)."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return

        asset_root = _first_valid_prim_path(stage, _coin_payload_candidate_paths(prim_path))
        if asset_root:
            _prepend_navmesh_exclude_api(stage, session_layer, asset_root)

        collider_path = f"{prim_path}/Collider"
        if stage.GetPrimAtPath(collider_path).IsValid():
            _prepend_navmesh_exclude_api(stage, session_layer, collider_path)
    except Exception as ex:
        print(f"[interactions] coin: NavMeshExcludeAPI failed for {prim_path}: {ex}")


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


def _apply_navmesh_exclude_on_asset_root(prim_path: str, payload_mount: str = "") -> None:
    """Exclude the loaded avatar payload meshes from NavMesh baking."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return

        mount = str(payload_mount or "").strip()
        candidates: list[str] = []
        if mount:
            candidates.append(f"{prim_path}/{mount}")
        candidates.extend(_npc_payload_candidate_paths(prim_path, payload_mount))
        asset_root_path = _first_valid_prim_path(stage, candidates)
        if not asset_root_path:
            return

        _prepend_navmesh_exclude_api(stage, session_layer, asset_root_path)
    except Exception as ex:
        print(
            f"[interactions] npc: NavMeshExcludeAPI on asset root failed for {prim_path}: {ex}"
        )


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

        with Usd.EditContext(stage, session_layer):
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

        _ensure_invisible_pick_collider(
            stage=stage,
            session_layer=session_layer,
            parent_spec=parent_spec,
            prim_path=prim_path,
            collider_translate=collider_translate,
            collider_scale=collider_scale,
        )
    except Exception as ex:
        print(f"[interactions] npc: attach_npc_payload_on_mount failed for {prim_path}: {ex}")


def attach_npc_payload(prim_path: str, npc_cfg: dict, *, data_root) -> None:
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
        attach_payload_and_collider(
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
        load_prim(prim_path, Priority.HIGH, source="interactions_npc")
        show(prim_path, Priority.HIGH, source="interactions_npc")
        if stage:
            for nested in _npc_payload_candidate_paths(prim_path, payload_mount):
                if stage.GetPrimAtPath(nested).IsValid():
                    load_prim(nested, Priority.HIGH, source="interactions_npc")
                    show(nested, Priority.HIGH, source="interactions_npc")
    except Exception as ex:
        print(f"[interactions] npc: load/show payload skipped for {prim_path}: {ex}")
    _apply_navmesh_exclude_on_asset_root(prim_path, payload_mount)
    create_or_update_npc_spawn_point(prim_path, npc_cfg)
    try:
        from ..avatar_nav_exclusion import register_avatar_nav_exclusion

        # Place volume before bake; Y is refined on navmeshDualBakeComplete + one rebake.
        register_avatar_nav_exclusion(prim_path)
    except Exception as ex:
        print(f"[interactions] npc: avatar nav exclusion skipped for {prim_path}: {ex}")


def create_or_update_npc_spawn_point(avatar_prim_path: str, npc_cfg: dict) -> None:
    """Session-layer ``<avatar>/PlayerSpawnPoint_*`` — child of the NPC."""
    if npc_cfg.get("skipNpcSpawn"):
        return
    try:
        import re

        import omni.usd
        from pxr import Gf, Sdf, Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        avatar_prim = stage.GetPrimAtPath(avatar_prim_path)
        if not avatar_prim or not avatar_prim.IsValid():
            return

        name_hint = str(npc_cfg.get("spawnPointPrimName") or "").strip()
        if name_hint:
            spawn_leaf = name_hint.split("/")[-1].strip()
            if not spawn_leaf.startswith("PlayerSpawnPoint_"):
                spawn_leaf = f"PlayerSpawnPoint_{spawn_leaf}"
        else:
            raw = str(npc_cfg.get("avatarName") or "NPC").strip()
            suffix = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_") or "NPC"
            spawn_leaf = f"PlayerSpawnPoint_{suffix}"

        mpu = float(usd_helpers.get_stage_meters_per_unit(stage) or 0.01)
        if mpu <= 0.0:
            mpu = 0.01
        dist_m = float(npc_cfg.get("npcSpawnMeters", 1.0) or 1.0)
        step = dist_m / mpu

        z_sign = float(npc_cfg.get("npcSpawnForwardLocalZ", 1.0) or 1.0)
        if z_sign not in (-1.0, 1.0):
            z_sign = 1.0

        session_layer = stage.GetSessionLayer()

        legacy_path = f"/World/{spawn_leaf}"
        try:
            legacy_spec = session_layer.GetPrimAtPath(Sdf.Path(legacy_path))
            if legacy_spec is not None:
                session_layer.RemovePrim(legacy_spec)
        except Exception:
            pass

        parent_path = str(avatar_prim_path).rstrip("/")
        nested_path = f"{parent_path}/{spawn_leaf}"

        parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(parent_path))
        if parent_spec is None:
            return
        spawn_spec = session_layer.GetPrimAtPath(Sdf.Path(nested_path))
        if spawn_spec is None:
            spawn_spec = Sdf.PrimSpec(parent_spec, spawn_leaf, Sdf.SpecifierDef, "Xform")
        else:
            spawn_spec.specifier = Sdf.SpecifierDef
            if not spawn_spec.typeName:
                spawn_spec.typeName = "Xform"

        with Usd.EditContext(stage, session_layer):
            sp = stage.GetPrimAtPath(nested_path)
            if not sp or not sp.IsValid():
                return
            xf = UsdGeom.Xformable(sp)
            xf.ClearXformOpOrder()
            xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                Gf.Vec3d(0.0, 0.0, z_sign * step)
            )
    except Exception as ex:
        print(f"[interactions] npc spawn point failed for {avatar_prim_path}: {ex}")
