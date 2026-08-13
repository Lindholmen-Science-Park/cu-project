"""Session-layer invisible pick colliders and generic payload attach."""
from __future__ import annotations

from typing import Tuple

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

        from .session_icon_authoring import _ensure_cms_placements_root

        raw_path = str(prim_path or "").strip()
        if not raw_path.startswith("/"):
            return
        path = Sdf.Path(raw_path)
        if path.isEmpty:
            return
        if str(path).startswith("/World/CmsPlacements/"):
            if not _ensure_cms_placements_root(stage=stage, session_layer=session_layer):
                return

        parent_spec = Sdf.CreatePrimInLayer(session_layer, path)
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
