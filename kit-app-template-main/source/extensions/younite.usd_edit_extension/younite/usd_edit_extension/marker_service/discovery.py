"""Scan the USD stage for editable leaf markers."""

import fnmatch

from ..edit_layer_manager import _get_stage
from .engine_config import load_avatar_anchors, load_icon_group_patterns
from .layer_utils import find_defining_layer, layer_display_name, world_translation_for_prim
from .rotation_utils import read_panel_rotation_euler


def find_nav_shortcut_markers() -> list:
    """Leaf Xform nodes under /World/NavShortcuts (elevator floor points, etc.)."""
    from pxr import Usd, UsdGeom, Gf

    stage = _get_stage()
    if not stage:
        return []

    root = stage.GetPrimAtPath("/World/NavShortcuts")
    if not root or not root.IsValid():
        return []

    markers = []
    for prim in Usd.PrimRange(root):
        if not prim.IsValid() or prim == root:
            continue
        if not prim.IsA(UsdGeom.Xformable):
            continue
        xform_children = [
            c for c in prim.GetChildren() if c.IsA(UsdGeom.Xformable)
        ]
        if xform_children:
            continue

        xformable = UsdGeom.Xformable(prim)
        rotate = Gf.Vec3d(0, 0, 0)
        for op in xformable.GetOrderedXformOps():
            op_type = op.GetOpType()
            val = op.Get()
            if val is None:
                continue
            if op_type == UsdGeom.XformOp.TypeRotateXYZ:
                rotate = Gf.Vec3d(val)

        wx, wy, wz = world_translation_for_prim(prim)
        defining_layer = find_defining_layer(prim)
        markers.append({
            "primPath": str(prim.GetPath()),
            "name": prim.GetName(),
            "x": wx,
            "y": wy,
            "z": wz,
            "rotX": float(rotate[0]),
            "rotY": float(rotate[1]),
            "rotZ": float(rotate[2]),
            "layerIdentifier": defining_layer.identifier if defining_layer else "",
            "layerDisplayName": layer_display_name(defining_layer),
            "isIconGroup": False,
            "isNavShortcut": True,
        })
    return markers


def find_leaf_markers() -> list:
    from pxr import UsdGeom, Gf

    stage = _get_stage()
    if not stage:
        return []

    world = stage.GetPrimAtPath("/World")
    if not world or not world.IsValid():
        return []

    icon_group_patterns = load_icon_group_patterns()
    avatar_anchors = load_avatar_anchors()

    markers = []
    seen_paths = set()
    icon_group_count = 0
    leaf_count = 0
    avatar_count = 0
    for child in world.GetChildren():
        if not child.IsA(UsdGeom.Xform):
            continue
        if child.IsA(UsdGeom.Mesh) or child.IsA(UsdGeom.Camera):
            continue

        is_leaf = len(child.GetChildren()) == 0
        is_icon_group = any(
            fnmatch.fnmatch(child.GetName(), pat) for pat in icon_group_patterns
        )
        is_avatar_anchor = child.GetName() in avatar_anchors
        if not is_leaf and not is_icon_group and not is_avatar_anchor:
            continue

        xformable = UsdGeom.Xformable(child)
        marker_is_icon_group = is_icon_group and not is_leaf
        if marker_is_icon_group:
            icon_group_count += 1
        elif is_avatar_anchor:
            avatar_count += 1
        else:
            leaf_count += 1

        rot_x, rot_y, rot_z = read_panel_rotation_euler(child)
        if is_avatar_anchor or marker_is_icon_group:
            wx, wy, wz = world_translation_for_prim(child)
            pos_x, pos_y, pos_z = wx, wy, wz
        else:
            translate = Gf.Vec3d(0, 0, 0)
            for op in xformable.GetOrderedXformOps():
                if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                    val = op.Get()
                    if val is not None:
                        translate = Gf.Vec3d(val)
                    break
            pos_x, pos_y, pos_z = float(translate[0]), float(translate[1]), float(translate[2])

        defining_layer = find_defining_layer(child)
        prim_path = str(child.GetPath())
        seen_paths.add(prim_path)
        anchor_info = avatar_anchors.get(child.GetName()) or {}
        mount_leaf = (
            anchor_info.get("mount", "AvatarModel") if is_avatar_anchor else ""
        )
        forward_local_z = (
            float(anchor_info.get("forwardLocalZ", 1.0))
            if is_avatar_anchor
            else -1.0
        )
        markers.append({
            "primPath": prim_path,
            "name": child.GetName(),
            "x": pos_x,
            "y": pos_y,
            "z": pos_z,
            "rotX": rot_x,
            "rotY": rot_y,
            "rotZ": rot_z,
            "layerIdentifier": defining_layer.identifier if defining_layer else "",
            "layerDisplayName": layer_display_name(defining_layer),
            "isIconGroup": marker_is_icon_group,
            "isAvatarAnchor": is_avatar_anchor,
            "avatarModelPath": f"{prim_path}/{mount_leaf}" if is_avatar_anchor else "",
            "forwardLocalZ": forward_local_z,
            "isNavShortcut": False,
        })

    nav_shortcut_count = 0
    for m in find_nav_shortcut_markers():
        if m["primPath"] in seen_paths:
            continue
        seen_paths.add(m["primPath"])
        markers.append(m)
        nav_shortcut_count += 1

    if nav_shortcut_count:
        print(
            f"[usd_edit:marker] Included {nav_shortcut_count} NavShortcuts floor node(s)"
        )
    if avatar_count:
        print(f"[usd_edit:marker] Included {avatar_count} avatar anchor(s)")

    return markers
