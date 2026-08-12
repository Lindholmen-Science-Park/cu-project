"""USD layer detection and prim translation helpers for marker editing."""

import os

from ..edit_layer_manager import _get_stage, save_layer_to_disk


def layer_display_name(layer) -> str:
    if not layer:
        return ""
    name = os.path.basename(layer.identifier)
    if name.endswith(".usda") or name.endswith(".usd"):
        name = name.rsplit(".", 1)[0]
    return name


def find_defining_layer(prim):
    """Return the strongest layer that has a def/over spec for *prim*.

    We want the layer where the prim was originally **defined** (a `def`
    spec), not just any `over` higher in composition. Otherwise an
    ``over`` written elsewhere (e.g. an empty placeholder in
    ``usd_edits.usda`` or a stray override in ``main_scene.usda``) would
    win and the panel would mis-report the source layer + nudges with
    ``Edit original layer`` would target the wrong file.
    """
    from pxr import Sdf

    for spec in prim.GetPrimStack():
        layer = spec.layer
        if not layer or layer.anonymous:
            continue
        if spec.specifier == Sdf.SpecifierDef:
            return layer

    for spec in prim.GetPrimStack():
        layer = spec.layer
        if layer and not layer.anonymous:
            return layer
    return None


def strip_stronger_rotation_opinions(prim, target_layer) -> None:
    """Remove ``xformOp:rotateXYZ`` opinions in any layer stronger than *target_layer*."""
    from pxr import Sdf

    stage = _get_stage()
    if not stage:
        return
    prim_stack = prim.GetPrimStack()
    if not prim_stack:
        return

    target_id = target_layer.identifier if target_layer else None
    cleared = 0
    for spec in prim_stack:
        layer = spec.layer
        if not layer:
            continue
        if target_id is not None and layer.identifier == target_id:
            break
        prim_spec = layer.GetPrimAtPath(Sdf.Path(prim.GetPath()))
        if not prim_spec:
            continue
        for attr_name in ("xformOp:rotateXYZ", "xformOp:orient"):
            attr_spec = prim_spec.attributes.get(attr_name)
            if attr_spec is None:
                continue
            try:
                prim_spec.RemoveProperty(attr_spec)
                cleared += 1
                if not layer.anonymous:
                    try:
                        save_layer_to_disk(layer, stage)
                    except Exception:
                        pass
            except Exception as exc:
                print(f"[usd_edit:marker] could not strip rotation on {layer.identifier}: {exc}")
    if cleared:
        print(
            f"[usd_edit:marker] stripped {cleared} stronger rotation opinion(s) "
            f"before writing to {layer_display_name(target_layer)}"
        )


def world_translation_for_prim(prim) -> tuple:
    """Return (x, y, z) world translation for an Xformable prim."""
    from pxr import UsdGeom

    xformable = UsdGeom.Xformable(prim)
    try:
        world_m = xformable.ComputeLocalToWorldTransform(0)
        t = world_m.ExtractTranslation()
        return float(t[0]), float(t[1]), float(t[2])
    except Exception:
        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                val = op.Get()
                if val is not None:
                    return float(val[0]), float(val[1]), float(val[2])
        return 0.0, 0.0, 0.0
