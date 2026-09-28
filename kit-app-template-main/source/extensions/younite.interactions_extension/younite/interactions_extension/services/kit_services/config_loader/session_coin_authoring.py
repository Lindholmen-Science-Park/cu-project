"""Session-layer POI coin payload authoring."""
from __future__ import annotations

from typing import Optional

from .... import usd_helpers
from .session_navmesh_exclude import (
    first_valid_prim_path,
    prepend_navmesh_exclude_api,
)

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

    Coin USDs are still ``metersPerUnit = 0.01``. Payload attach does not
    convert units, so ``CoinModel`` also authors
    ``xformOp:scale:unitsResolve`` = asset MPU / stage MPU (``0.01`` on
    metre ``main_scene``). Do not fold that into ``modelScale`` — the
    registry value stays the artistic size knob.

    When ``spin_enabled`` is true (default), a ``xformOp:rotate*:spin``
    op is authored at ``0`` on ``CoinModel`` and
    ``InteractionMarkerService`` drives it per frame (see
    ``register_coin_spinners``). Set false (or ``spinAxis: none`` in
    ``coins_registry.json`` via ``coins_loader``) for a static coin.

    POI coins are **proximity-only** (bottom pill when in range) — no
    invisible pick cube and no viewport click. ``NavMeshExcludeAPI`` is
    applied on the coin asset root so the baker ignores floating geometry.
    """
    try:
        import omni.usd
        from pxr import Sdf, Usd, UsdGeom, Gf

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
        units = float(usd_helpers.payload_to_stage_scale(stage, asset_str))
        if units <= 0.0:
            units = 1.0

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

                units_attr_name = "xformOp:scale:unitsResolve"
                units_op = None
                for op in xf.GetOrderedXformOps():
                    if str(op.GetOpName()) == units_attr_name:
                        units_op = op
                        break
                if units_op is None:
                    units_op = xf.AddScaleOp(
                        UsdGeom.XformOp.PrecisionDouble, opSuffix="unitsResolve"
                    )
                units_op.Set(Gf.Vec3d(units, units, units))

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
                # outermost). Optional spin, then unit convert, then
                # registry scale, then payload/asset ops.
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
                while units_attr_name in current_order:
                    current_order.remove(units_attr_name)
                outer.append(units_attr_name)
                while scale_attr_name in current_order:
                    current_order.remove(scale_attr_name)
                outer.append(scale_attr_name)
                new_order = outer + current_order
                if new_order:
                    order_attr.Set(new_order)

        _apply_navmesh_exclude_on_coin_payload(prim_path)
    except Exception as ex:
        print(f"[interactions] coin: attach_coin_payload failed for {prim_path}: {ex}")

def _coin_payload_candidate_paths(prim_path: str) -> list[str]:
    """Paths that may host the loaded coin asset root (for NavMesh mesh exclude)."""
    mount = f"{prim_path}/CoinModel"
    return [mount, f"{mount}/World", f"{mount}/root"]


def _apply_navmesh_exclude_on_coin_payload(prim_path: str) -> None:
    """Exclude coin mesh from NavMesh baking (no pick collider)."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return

        asset_root = first_valid_prim_path(stage, _coin_payload_candidate_paths(prim_path))
        if asset_root:
            prepend_navmesh_exclude_api(stage, session_layer, asset_root)
    except Exception as ex:
        print(f"[interactions] coin: NavMeshExcludeAPI failed for {prim_path}: {ex}")
