"""NavMesh exclusion under CMS rich-media widgets (spatial / 360 / videobook).

Same ``NavMeshVolume`` Exclude pattern as avatar holes. Toilets and quiet areas
are not included — they use coin POI colliders, not these widgets.
"""
from __future__ import annotations

from typing import Iterable, Optional, Set, Tuple

from .navmesh_exclude_volume import (
    author_exclude_volume,
    exclusion_matches,
    exclude_volume_scale,
    find_nav_layer,
    leaf_name,
    show_exclusion_paths,
    world_translation,
)

EXCLUSIONS_PARENT_PATH = "/World/CmsMediaNavExclusions"
# Pick collider is 20×30×20 cm scale (40×60×40 cm box). Agent radius is 35 cm,
# so a hole that only matches the cube still lets the capsule overlap it.
# Floor XZ half-extent at 75 cm (same as avatar exclusion).
MIN_XZ_HALF_EXTENT_CM = 75.0

RICH_MEDIA_TYPES = frozenset({"spatialSound", "video360", "videobook"})


def rich_media_prim_paths_from_icon_registry(icon_registry: Optional[dict]) -> Set[str]:
    """Prim paths for CMS spatial / 360 / videobook widgets (not toilets / quiet)."""
    paths: Set[str] = set()
    if not isinstance(icon_registry, dict):
        return paths
    for entry in icon_registry.values():
        if not isinstance(entry, dict):
            continue
        cfg = entry.get("icon_config") or {}
        if not isinstance(cfg, dict):
            continue
        if str(cfg.get("mediaType") or "") not in RICH_MEDIA_TYPES:
            continue
        path = str(entry.get("prim_path") or cfg.get("primPath") or "").strip()
        if path:
            paths.add(path)
    return paths


def _collider_xz_half_extents_cm(stage, prim_path: str) -> Tuple[float, float]:
    """XZ half-extents from the pick ``Collider`` cube, with a minimum."""
    try:
        from pxr import UsdGeom

        from .config_loader.session_icon_authoring import ICON_COLLIDER_SCALE

        default_hx = max(float(ICON_COLLIDER_SCALE[0]), MIN_XZ_HALF_EXTENT_CM)
        default_hz = max(float(ICON_COLLIDER_SCALE[2]), MIN_XZ_HALF_EXTENT_CM)
        collider = stage.GetPrimAtPath(f"{prim_path.rstrip('/')}/Collider")
        if not collider or not collider.IsValid():
            return default_hx, default_hz
        xf = UsdGeom.Xformable(collider)
        for op in xf.GetOrderedXformOps():
            if op.GetOpType() != UsdGeom.XformOp.TypeScale:
                continue
            s = op.Get()
            if s is None:
                break
            return (
                max(abs(float(s[0])), MIN_XZ_HALF_EXTENT_CM),
                max(abs(float(s[2])), MIN_XZ_HALF_EXTENT_CM),
            )
        return default_hx, default_hz
    except Exception:
        return MIN_XZ_HALF_EXTENT_CM, MIN_XZ_HALF_EXTENT_CM


def _ensure_one(stage, nav_layer, prim_path: str) -> Optional[str]:
    from pxr import Gf, Usd, UsdGeom

    anchor = world_translation(stage, prim_path)
    if anchor is None:
        return None

    wx, wy, wz = anchor
    leaf = leaf_name(prim_path, fallback="Media")
    root_path = f"{EXCLUSIONS_PARENT_PATH}/{leaf}"
    volume_path = f"{root_path}/ExcludeVolume"
    hx, hz = _collider_xz_half_extents_cm(stage, prim_path)
    vol_scale = exclude_volume_scale(hx, hz)

    if exclusion_matches(stage, root_path, volume_path, (wx, wy, wz), vol_scale):
        return root_path

    with Usd.EditContext(stage, nav_layer):
        parent = stage.GetPrimAtPath(EXCLUSIONS_PARENT_PATH)
        if not parent or not parent.IsValid():
            stage.DefinePrim(EXCLUSIONS_PARENT_PATH, "Xform")
        existing = stage.GetPrimAtPath(root_path)
        if existing and existing.IsValid():
            stage.RemovePrim(root_path)
        stage.DefinePrim(root_path, "Xform")
        root_xf = UsdGeom.Xformable(stage.GetPrimAtPath(root_path))
        root_xf.ClearXformOpOrder()
        root_xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Vec3d(wx, wy, wz))
        author_exclude_volume(stage, volume_path, scale=vol_scale)

    show_exclusion_paths(
        EXCLUSIONS_PARENT_PATH,
        root_path,
        volume_path,
        source="cms_media_nav_exclusion",
    )
    return root_path


def sync_cms_media_nav_exclusions(
    active_prim_paths: Iterable[str],
    *,
    author_volumes: bool = True,
) -> None:
    """Author exclude volumes for active rich-media prims; purge stale ones.

    When ``author_volumes`` is False (ignore-only event swap, no heal rebake),
    only stale children are removed — existing holes are left untouched and
    navigation_layer is not edited for current widgets (avoids Kit picking up
    new Exclude volumes without a dual-mode rebake).
    """
    try:
        import omni.usd
        from pxr import Usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            print("[interactions] cms media nav exclusion: no stage")
            return

        nav_layer = find_nav_layer(stage) or stage.GetRootLayer()
        wanted = {str(p).strip() for p in active_prim_paths if str(p or "").strip()}

        kept_leaves: Set[str] = set()
        authored = 0
        if author_volumes:
            for path in wanted:
                root = _ensure_one(stage, nav_layer, path)
                if root:
                    kept_leaves.add(leaf_name(root))
                    authored += 1
        else:
            kept_leaves = {leaf_name(path, fallback="Media") for path in wanted}

        stale: list[str] = []
        parent = stage.GetPrimAtPath(EXCLUSIONS_PARENT_PATH)
        if parent and parent.IsValid():
            stale = [
                str(child.GetPath())
                for child in parent.GetChildren()
                if child.GetName() not in kept_leaves
            ]
            if stale:
                with Usd.EditContext(stage, nav_layer):
                    for path in stale:
                        prim = stage.GetPrimAtPath(path)
                        if prim and prim.IsValid():
                            stage.RemovePrim(path)

        if authored or stale:
            suffix = "" if author_volumes else ", purge-only"
            print(
                f"[interactions] CMS media nav exclusions: {authored} active, "
                f"{len(stale)} removed{suffix}"
            )
    except Exception as ex:
        print(f"[interactions] cms media nav exclusion sync failed: {ex}")
