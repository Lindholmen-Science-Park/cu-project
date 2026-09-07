"""Session-layer pick colliders and payload visibility."""
from __future__ import annotations

from typing import Iterable, Optional, Tuple

from .... import usd_helpers

_USD_CUBE_EDGE = 2.0
_PICK_BOUNDS_PADDING_M = 0.02
# Leftover cm-stage fallback was (0, 15, 0) / (10, 17.5, 10) → 20×35×20 m on
# metre main_scene. These are physical metres (icon + pyramid stack).
_FALLBACK_COLLIDER_TRANSLATE_M = (0.0, 0.15, 0.0)
_FALLBACK_COLLIDER_SIZE_M = (0.40, 0.70, 0.40)
_MIN_PICK_EDGE_M = 0.12
# Headphones/VR/iPad are ~0.4 m after unitsResolve. A 8 m+ AABB is leftover
# centimetre extents composed as metres — ignore and keep pyramid + fallback.
_MAX_ICON_AABB_M = 8.0

def pick_collider_path(prim_path: str) -> str:
    path = str(prim_path or "").strip().rstrip("/")
    return f"{path}/Collider" if path else ""


def _world_aabb_for_prim(stage, prim_path: str) -> Optional[tuple[float, float, float, float, float, float]]:
    """Return ``(x0, y0, z0, x1, y1, z1)`` world-aligned bounds for a prim."""
    from pxr import Usd, UsdGeom

    prim = stage.GetPrimAtPath(str(prim_path or "").strip())
    if not prim or not prim.IsValid():
        return None
    for factory in (UsdGeom.Boundable, UsdGeom.Imageable):
        try:
            api = factory(prim)
            if not api:
                continue
            wb = api.ComputeWorldBound(Usd.TimeCode.Default(), UsdGeom.Tokens.default_)
            box = wb.ComputeAlignedBox()
            if box.IsEmpty():
                continue
            mn = box.GetMin()
            mx = box.GetMax()
            return (
                float(mn[0]),
                float(mn[1]),
                float(mn[2]),
                float(mx[0]),
                float(mx[1]),
                float(mx[2]),
            )
        except Exception:
            continue
    return None


def _box_max_axis_m(box, meters_per_unit: float) -> float:
    x0, y0, z0, x1, y1, z1 = box
    mpu = float(meters_per_unit) if meters_per_unit > 0.0 else 1.0
    return max(x1 - x0, y1 - y0, z1 - z0) * mpu


def _fallback_collider_ops(stage) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    """Metre-sized pick cube when icon AABB is missing or still centimetre-huge."""
    mpu = usd_helpers.get_stage_meters_per_unit(stage)
    if mpu <= 0.0:
        mpu = 1.0
    inv = 1.0 / mpu
    tx, ty, tz = _FALLBACK_COLLIDER_TRANSLATE_M
    sx, sy, sz = _FALLBACK_COLLIDER_SIZE_M
    translate = (tx * inv, ty * inv, tz * inv)
    scale = (
        (sx * inv) / _USD_CUBE_EDGE,
        (sy * inv) / _USD_CUBE_EDGE,
        (sz * inv) / _USD_CUBE_EDGE,
    )
    return translate, scale


def _placement_visual_world_aabb(stage, placement_path: str) -> Optional[tuple[float, float, float, float, float, float]]:
    """World bounds of the scaled ``IconModel`` payload (not the placement Xform)."""
    from pxr import Usd

    placement_path = str(placement_path or "").strip().rstrip("/")
    icon_model = f"{placement_path}/IconModel"
    measure_path = icon_model
    root = stage.GetPrimAtPath(icon_model)
    if not root or not root.IsValid():
        measure_path = placement_path
        root = stage.GetPrimAtPath(placement_path)
    if not root or not root.IsValid():
        return None
    boxes: list[tuple[float, float, float, float, float, float]] = []
    root_box = _world_aabb_for_prim(stage, measure_path)
    if root_box is not None:
        boxes.append(root_box)
    try:
        for desc in Usd.PrimRange(root):
            if desc.GetPath() == root.GetPath():
                continue
            child_box = _world_aabb_for_prim(stage, str(desc.GetPath()))
            if child_box is not None:
                boxes.append(child_box)
    except Exception:
        pass
    merged = _merge_world_aabbs(boxes)
    if merged is None:
        return None
    mpu = usd_helpers.get_stage_meters_per_unit(stage)
    if _box_max_axis_m(merged, mpu) > _MAX_ICON_AABB_M:
        return None
    return merged


def _marker_pyramid_world_boxes(frame) -> list[tuple[float, float, float, float, float, float]]:
    """World AABBs for top/bottom click pyramids from marker layout constants."""
    from ..interaction_marker_service import (
        _BASE_RADIUS,
        _BOB_AMPLITUDE,
        _PYRAMID_HEIGHT,
    )

    cx, y_top, y_bot, cz, _ = frame
    r = float(_BASE_RADIUS)
    h = float(_PYRAMID_HEIGHT)
    bob = float(_BOB_AMPLITUDE)
    # Down pyramid at y_top (apex at y_top - h); up pyramid at y_bot (apex at y_bot + h).
    top = (cx - r, y_top - h, cz - r, cx + r, y_top + bob, cz + r)
    bot = (cx - r, y_bot - bob, cz - r, cx + r, y_bot + h, cz + r)
    return [top, bot]


def _merge_world_aabbs(
    boxes: Iterable[tuple[float, float, float, float, float, float]],
) -> Optional[tuple[float, float, float, float, float, float]]:
    merged = None
    for box in boxes:
        if box is None:
            continue
        x0, y0, z0, x1, y1, z1 = box
        if merged is None:
            merged = (x0, y0, z0, x1, y1, z1)
            continue
        merged = (
            min(merged[0], x0),
            min(merged[1], y0),
            min(merged[2], z0),
            max(merged[3], x1),
            max(merged[4], y1),
            max(merged[5], z1),
        )
    return merged


def _local_aabb_from_world(
    stage,
    anchor_path: str,
    world_box: tuple[float, float, float, float, float, float],
) -> Optional[tuple[float, float, float, float, float, float]]:
    """Transform a world AABB into the pick-anchor local frame (axis-aligned)."""
    from pxr import Gf, Usd, UsdGeom

    anchor = stage.GetPrimAtPath(str(anchor_path or "").strip())
    if not anchor or not anchor.IsValid():
        return None
    x0, y0, z0, x1, y1, z1 = world_box
    cache = UsdGeom.XformCache(Usd.TimeCode.Default())
    w2l = cache.GetLocalToWorldTransform(anchor).GetInverse()
    corners = [
        Gf.Vec3d(x0, y0, z0),
        Gf.Vec3d(x1, y0, z0),
        Gf.Vec3d(x0, y1, z0),
        Gf.Vec3d(x1, y1, z0),
        Gf.Vec3d(x0, y0, z1),
        Gf.Vec3d(x1, y0, z1),
        Gf.Vec3d(x0, y1, z1),
        Gf.Vec3d(x1, y1, z1),
    ]
    local = [w2l.Transform(c) for c in corners]
    lx = [float(p[0]) for p in local]
    ly = [float(p[1]) for p in local]
    lz = [float(p[2]) for p in local]
    return (min(lx), min(ly), min(lz), max(lx), max(ly), max(lz))


def _collider_ops_from_local_aabb(
    local_box: tuple[float, float, float, float, float, float],
    *,
    padding_m: float = _PICK_BOUNDS_PADDING_M,
    min_edge_m: float = _MIN_PICK_EDGE_M,
    meters_per_unit: float = 1.0,
) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    """``UsdGeom.Cube`` edge length = ``_USD_CUBE_EDGE * scale`` per axis."""
    mpu = float(meters_per_unit) if meters_per_unit > 0.0 else 1.0
    pad = float(padding_m) / mpu
    min_edge = float(min_edge_m) / mpu
    x0, y0, z0, x1, y1, z1 = local_box
    x0 -= pad
    y0 -= pad
    z0 -= pad
    x1 += pad
    y1 += pad
    z1 += pad
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    cz = (z0 + z1) * 0.5
    ex = max(x1 - x0, min_edge)
    ey = max(y1 - y0, min_edge)
    ez = max(z1 - z0, min_edge)
    translate = (cx, cy, cz)
    scale = (ex / _USD_CUBE_EDGE, ey / _USD_CUBE_EDGE, ez / _USD_CUBE_EDGE)
    return translate, scale


def compute_icon_pick_collider_bounds(
    stage,
    placement_path: str,
    pick_anchor_path: str,
) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    """Tight pick cube around icon payload + top/bottom click pyramids (world-fit)."""
    from ..interaction_marker_service import InteractionMarkerService

    placement_path = str(placement_path or "").strip().rstrip("/")
    pick_anchor_path = str(pick_anchor_path or "").strip().rstrip("/")
    if not placement_path or not pick_anchor_path:
        return _fallback_collider_ops(stage)

    frame = InteractionMarkerService._resolve_icon_marker_frame(stage, placement_path)
    if frame is None:
        return _fallback_collider_ops(stage)

    world_boxes = list(_marker_pyramid_world_boxes(frame))
    icon_box = _placement_visual_world_aabb(stage, placement_path)
    if icon_box is not None:
        world_boxes.append(icon_box)

    world_box = _merge_world_aabbs(world_boxes)
    if world_box is None:
        return _fallback_collider_ops(stage)

    local_box = _local_aabb_from_world(stage, pick_anchor_path, world_box)
    if local_box is None:
        return _fallback_collider_ops(stage)
    return _collider_ops_from_local_aabb(
        local_box,
        meters_per_unit=usd_helpers.get_stage_meters_per_unit(stage),
    )


def refresh_cms_pick_collider_bounds_for_placements(
    stage,
    placement_paths: Iterable[str],
) -> int:
    """Re-fit CMS pick cubes after marker meshes are authored."""
    from .cms_normalize import CMS_PLACEMENTS_ROOT, cms_pick_anchor_path

    if stage is None:
        return 0
    session_layer = stage.GetSessionLayer()
    if session_layer is None:
        return 0

    updated = 0
    for placement_path in placement_paths:
        placement_path = str(placement_path or "").strip().rstrip("/")
        if not placement_path.startswith(CMS_PLACEMENTS_ROOT):
            continue
        pick_anchor = cms_pick_anchor_path(placement_path)
        if not pick_anchor:
            continue
        translate, scale = compute_icon_pick_collider_bounds(
            stage, placement_path, pick_anchor
        )
        if replace_pick_collider(
            stage=stage,
            session_layer=session_layer,
            prim_path=pick_anchor,
            collider_translate=translate,
            collider_scale=scale,
        ):
            updated += 1
    return updated


def show_interaction_payload(prim_path: str, *, source: str) -> None:
    """Load and show a session-layer interaction anchor (payload subtree)."""
    path = str(prim_path or "").strip()
    if not path:
        return
    try:
        from younite.payload_orchestrator_core_extension import Priority, load_prim, show

        load_prim(path, Priority.HIGH, source=source)
        show(path, Priority.HIGH, source=source)
    except Exception as ex:
        print(f"[interactions] show payload skipped for {path}: {ex}")


def _session_edit(stage, session_layer):
    from pxr import Usd

    return Usd.EditContext(stage, Usd.EditTarget(session_layer))


def _apply_collision_schemas(cube_prim) -> None:
    """Apply full UsdPhysics + PhysX collision APIs (required for PhysX cooking)."""
    from pxr import PhysxSchema, Sdf, UsdPhysics

    collision = UsdPhysics.CollisionAPI(cube_prim)
    if not collision:
        collision = UsdPhysics.CollisionAPI.Apply(cube_prim)
    collision.CreateCollisionEnabledAttr().Set(True)

    if not PhysxSchema.PhysxCollisionAPI(cube_prim):
        PhysxSchema.PhysxCollisionAPI.Apply(cube_prim)

    # Approximation is authored as physics:approximation (not on PhysxCollisionAPI in this Kit).
    approx = cube_prim.GetAttribute("physics:approximation")
    if not approx or not approx.IsValid():
        approx = cube_prim.CreateAttribute("physics:approximation", Sdf.ValueTypeNames.Token)
    approx.Set("none")


def _apply_pick_collider_geometry(
    *,
    stage,
    session_layer,
    cube_prim,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
) -> None:
    from pxr import Gf, UsdGeom

    with _session_edit(stage, session_layer):
        cube = UsdGeom.Cube(cube_prim)
        xf = UsdGeom.Xformable(cube_prim)
        xf.ClearXformOpOrder()
        xf.AddTranslateOp().Set(
            Gf.Vec3d(collider_translate[0], collider_translate[1], collider_translate[2])
        )
        xf.AddScaleOp().Set(
            Gf.Vec3f(collider_scale[0], collider_scale[1], collider_scale[2])
        )
        cube.CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
        _apply_collision_schemas(cube_prim)


def remove_pick_collider(stage, session_layer, prim_path: str) -> None:
    """Delete ``{prim_path}/Collider`` from the session layer."""
    from pxr import Sdf

    collider_path = Sdf.Path(prim_path).AppendChild("Collider")
    with _session_edit(stage, session_layer):
        prim = stage.GetPrimAtPath(collider_path)
        if prim and prim.IsValid():
            stage.RemovePrim(collider_path)


def load_pick_collider_prim(anchor_path: str, *, source: str = "interactions_pick_collider") -> None:
    """Ensure the pick cube prim is loaded so PhysX can register it."""
    collider_path = pick_collider_path(anchor_path)
    if not collider_path:
        return
    try:
        from younite.payload_orchestrator_core_extension import Priority, load_prim

        load_prim(collider_path, Priority.HIGH, source=source)
    except Exception:
        pass


def ensure_pick_collider(
    *,
    stage,
    session_layer,
    prim_path: str,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
) -> bool:
    """Create or update the session pick cube (geometry + full collision schemas)."""
    from pxr import Sdf, UsdGeom

    raw_path = str(prim_path or "").strip()
    if not raw_path:
        return False

    collider_path = Sdf.Path(raw_path).AppendChild("Collider")
    cube_prim = stage.GetPrimAtPath(collider_path)
    if cube_prim and cube_prim.IsValid() and not cube_prim.IsA(UsdGeom.Cube):
        remove_pick_collider(stage, session_layer, raw_path)
        cube_prim = None

    if cube_prim is None or not cube_prim.IsValid():
        spec = Sdf.CreatePrimInLayer(session_layer, collider_path)
        if spec is None:
            print(f"[interactions] pick collider: cannot create spec for {collider_path}")
            return False
        spec.specifier = Sdf.SpecifierDef
        spec.typeName = "Cube"
        with _session_edit(stage, session_layer):
            cube_prim = stage.GetPrimAtPath(collider_path)
            if not cube_prim or not cube_prim.IsValid():
                UsdGeom.Cube.Define(stage, str(collider_path))
                cube_prim = stage.GetPrimAtPath(collider_path)
        if not cube_prim or not cube_prim.IsValid():
            print(f"[interactions] pick collider: failed to define {collider_path}")
            return False

    _apply_pick_collider_geometry(
        stage=stage,
        session_layer=session_layer,
        cube_prim=cube_prim,
        collider_translate=collider_translate,
        collider_scale=collider_scale,
    )
    load_pick_collider_prim(raw_path)
    return True


def replace_pick_collider(
    *,
    stage,
    session_layer,
    prim_path: str,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
) -> bool:
    """Hard replace — use when PhysX must drop stale handles."""
    remove_pick_collider(stage, session_layer, prim_path)
    return ensure_pick_collider(
        stage=stage,
        session_layer=session_layer,
        prim_path=prim_path,
        collider_translate=collider_translate,
        collider_scale=collider_scale,
    )


def attach_payload_reference(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    purpose_label: str = "interaction",
) -> bool:
    """Session-layer payload on ``prim_path``. Returns False when the anchor or asset is missing."""
    try:
        import omni.usd
        from pxr import Sdf

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return False
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            print(f"[interactions] {purpose_label}: anchor missing {prim_path}")
            return False
        if not data_root:
            return False

        abs_asset = (data_root / asset_rel_path).resolve()
        if not abs_asset.is_file():
            print(
                f"[interactions] {purpose_label}: asset not found: {abs_asset} "
                f"(prim={prim_path})"
            )
            return False
        asset_str = str(abs_asset).replace("\\", "/")

        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return False

        path = Sdf.Path(str(prim_path).strip())
        if path.isEmpty:
            return False

        parent_spec = Sdf.CreatePrimInLayer(session_layer, path)
        if parent_spec is None:
            print(
                f"[interactions] {purpose_label}: cannot create primSpec on session layer "
                f"for {prim_path}"
            )
            return False

        existing_assets = {
            str(item.assetPath)
            for item in list(parent_spec.payloadList.prependedItems)
            + list(parent_spec.payloadList.appendedItems)
        }
        if asset_str not in existing_assets:
            parent_spec.payloadList.prependedItems.append(Sdf.Payload(asset_str))
        return True
    except Exception as ex:
        print(f"[interactions] {purpose_label}: payload attach failed for {prim_path}: {ex}")
        return False


def mount_interaction_payload_and_collider(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
    purpose_label: str = "interaction",
    collider_anchor_path: Optional[str] = None,
    attach_collider: bool = True,
) -> bool:
    """Attach payload and optionally ensure pick collider on an anchor."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return False
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return False

        raw_path = str(prim_path or "").strip()
        if not raw_path.startswith("/"):
            return False

        if not attach_payload_reference(
            raw_path, asset_rel_path, data_root=data_root, purpose_label=purpose_label
        ):
            return False

        if attach_collider:
            collider_path = str(collider_anchor_path or raw_path).strip()
            if not ensure_pick_collider(
                stage=stage,
                session_layer=session_layer,
                prim_path=collider_path,
                collider_translate=collider_translate,
                collider_scale=collider_scale,
            ):
                return False
            show_interaction_payload(raw_path, source=f"interactions_{purpose_label}")
        return True
    except Exception as ex:
        print(
            f"[interactions] {purpose_label}: mount payload+collider failed for {prim_path}: {ex}"
        )
        return False
