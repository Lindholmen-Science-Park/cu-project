"""Shared NavMeshVolume Exclude authoring (navigation_layer, not session).

Used by CMS rich-media widget holes. The baker ignores session-only prims —
volumes must live on ``navigation_layer.usda``.
"""
from __future__ import annotations

from typing import Optional, Tuple

AVATAR_EXCLUSIONS_PARENT_PATH = "/World/AvatarNavExclusions"
NAV_LAYER_FILENAME = "navigation_layer.usda"
VOLUME_HALF_EXTENT_CM = 50.0
POI_VOLUME_Y_SCALE = 2.0
ANCHOR_EPS_CM = 0.5


def find_nav_layer(stage):
    from pxr import Sdf

    root_layer = stage.GetRootLayer()
    for sub_path in root_layer.subLayerPaths:
        if NAV_LAYER_FILENAME in sub_path:
            layer = Sdf.Layer.FindRelativeToLayer(root_layer, sub_path)
            if layer:
                return layer
    return None


def leaf_name(prim_path: str, *, fallback: str = "Volume") -> str:
    return str(prim_path or "").rstrip("/").split("/")[-1] or fallback


def world_translation(stage, prim_path: str) -> Optional[Tuple[float, float, float]]:
    from pxr import Usd, UsdGeom

    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return None
    xf = UsdGeom.Xformable(prim)
    t = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default()).ExtractTranslation()
    return float(t[0]), float(t[1]), float(t[2])


def exclude_volume_scale(half_x_cm: float, half_z_cm: float) -> Tuple[float, float, float]:
    """Scale for a ±50 cm NavMeshVolume box so world half-extents match ``half_*``."""
    base = VOLUME_HALF_EXTENT_CM * 2.0
    return (
        (max(float(half_x_cm), 0.0) * 2.0) / base,
        POI_VOLUME_Y_SCALE,
        (max(float(half_z_cm), 0.0) * 2.0) / base,
    )


def author_exclude_volume(stage, path: str, *, scale: Tuple[float, float, float]) -> None:
    from pxr import Gf, Sdf, UsdGeom

    half = VOLUME_HALF_EXTENT_CM
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        prim = stage.DefinePrim(path, "NavMeshVolume")

    prim.SetMetadata("apiSchemas", Sdf.TokenListOp.Create({"NavMeshAreaAPI"}))
    gprim = UsdGeom.Gprim(prim)
    gprim.CreateExtentAttr().Set(
        [
            Gf.Vec3f(-half, -half, -half),
            Gf.Vec3f(half, half, half),
        ]
    )
    xf = UsdGeom.Xformable(prim)
    xf.ClearXformOpOrder()
    xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Vec3d(0.0, 0.0, 0.0))
    xf.AddScaleOp().Set(Gf.Vec3f(scale[0], scale[1], scale[2]))

    prim.CreateAttribute("nav:area", Sdf.ValueTypeNames.String).Set("Walkable")
    prim.CreateAttribute("nav:volume:type", Sdf.ValueTypeNames.Token).Set("Exclude")


def exclusion_matches(
    stage,
    root_path: str,
    volume_path: str,
    anchor: Tuple[float, float, float],
    vol_scale: Tuple[float, float, float],
    *,
    eps_cm: float = ANCHOR_EPS_CM,
) -> bool:
    from pxr import UsdGeom

    root = stage.GetPrimAtPath(root_path)
    volume = stage.GetPrimAtPath(volume_path)
    if not root or not root.IsValid() or not volume or not volume.IsValid():
        return False
    vol_type = volume.GetAttribute("nav:volume:type")
    if not vol_type or vol_type.Get() != "Exclude":
        return False

    xf = UsdGeom.Xformable(root)
    ops = xf.GetOrderedXformOps()
    if not ops:
        return False
    t = ops[0].Get()
    if t is None:
        return False
    wx, wy, wz = anchor
    if (
        abs(float(t[0]) - wx) > eps_cm
        or abs(float(t[1]) - wy) > eps_cm
        or abs(float(t[2]) - wz) > eps_cm
    ):
        return False

    vol_xf = UsdGeom.Xformable(volume)
    vol_ops = vol_xf.GetOrderedXformOps()
    if len(vol_ops) < 2:
        return False
    s = vol_ops[-1].Get()
    if s is None:
        return False
    sx, sy, sz = vol_scale
    return (
        abs(float(s[0]) - sx) < 0.01
        and abs(float(s[1]) - sy) < 0.01
        and abs(float(s[2]) - sz) < 0.01
    )


def show_exclusion_paths(
    parent_path: str,
    root_path: str,
    volume_path: str,
    *,
    source: str,
) -> None:
    try:
        from younite.payload_orchestrator_core_extension import Priority, show

        show(parent_path, Priority.HIGH, source=source)
        show(root_path, Priority.HIGH, source=source)
        show(volume_path, Priority.HIGH, source=source)
    except Exception as ex:
        print(f"[interactions] {source}: show() failed: {ex}")


def purge_avatar_nav_exclusions(stage) -> int:
    """Remove legacy runtime avatar exclude volumes from ``navigation_layer``."""
    try:
        from pxr import Usd

        nav_layer = find_nav_layer(stage)
        if nav_layer is None:
            return 0

        parent = stage.GetPrimAtPath(AVATAR_EXCLUSIONS_PARENT_PATH)
        if not parent or not parent.IsValid():
            return 0

        stale = [str(child.GetPath()) for child in parent.GetChildren()]
        if not stale:
            return 0

        removed = 0
        with Usd.EditContext(stage, nav_layer):
            for path in stale:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    stage.RemovePrim(path)
                    removed += 1
            parent = stage.GetPrimAtPath(AVATAR_EXCLUSIONS_PARENT_PATH)
            if parent and parent.IsValid() and not list(parent.GetChildren()):
                stage.RemovePrim(AVATAR_EXCLUSIONS_PARENT_PATH)

        if removed:
            print(f"[interactions] Avatar nav exclusions purged: {removed}")
        return removed
    except Exception as ex:
        print(f"[interactions] purge_avatar_nav_exclusions failed: {ex}")
        return 0
