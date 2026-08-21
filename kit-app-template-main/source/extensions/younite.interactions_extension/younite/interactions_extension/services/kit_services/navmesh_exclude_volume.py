"""Navigation-layer helpers — remove obsolete NavMeshVolume exclusion prims.

Superseded by session-layer ``NavMeshExcludeAPI`` on CMS placements and avatars
(see ``session_navmesh_exclude.py``). Purge runs on config apply when old prims
remain on ``navigation_layer.usda``.
"""
from __future__ import annotations

AVATAR_EXCLUSIONS_PARENT_PATH = "/World/AvatarNavExclusions"
CMS_MEDIA_EXCLUSIONS_PARENT_PATH = "/World/CmsMediaNavExclusions"
NAV_LAYER_FILENAME = "navigation_layer.usda"


def find_nav_layer(stage):
    from pxr import Sdf

    root_layer = stage.GetRootLayer()
    for sub_path in root_layer.subLayerPaths:
        if NAV_LAYER_FILENAME in sub_path:
            layer = Sdf.Layer.FindRelativeToLayer(root_layer, sub_path)
            if layer:
                return layer
    return None


def _purge_nav_exclusion_parent(stage, nav_layer, parent_path: str, *, label: str) -> int:
    try:
        from pxr import Usd

        parent = stage.GetPrimAtPath(parent_path)
        if not parent or not parent.IsValid():
            return 0

        stale = [str(child.GetPath()) for child in parent.GetChildren()]
        if not stale:
            with Usd.EditContext(stage, nav_layer):
                stage.RemovePrim(parent_path)
            return 0

        removed = 0
        with Usd.EditContext(stage, nav_layer):
            for path in stale:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    stage.RemovePrim(path)
                    removed += 1
            parent = stage.GetPrimAtPath(parent_path)
            if parent and parent.IsValid() and not list(parent.GetChildren()):
                stage.RemovePrim(parent_path)

        if removed:
            print(f"[interactions] {label} nav exclusions purged: {removed}")
        return removed
    except Exception as ex:
        print(f"[interactions] purge {label} nav exclusions failed: {ex}")
        return 0


def purge_avatar_nav_exclusions(stage) -> int:
    """Remove obsolete avatar NavMeshVolume excludes from ``navigation_layer``."""
    nav_layer = find_nav_layer(stage)
    if nav_layer is None:
        return 0
    return _purge_nav_exclusion_parent(
        stage, nav_layer, AVATAR_EXCLUSIONS_PARENT_PATH, label="Avatar"
    )


def purge_cms_media_nav_exclusions(stage) -> int:
    """Remove obsolete CMS media NavMeshVolume excludes from ``navigation_layer``."""
    nav_layer = find_nav_layer(stage)
    if nav_layer is None:
        return 0
    return _purge_nav_exclusion_parent(
        stage, nav_layer, CMS_MEDIA_EXCLUSIONS_PARENT_PATH, label="CMS media"
    )
