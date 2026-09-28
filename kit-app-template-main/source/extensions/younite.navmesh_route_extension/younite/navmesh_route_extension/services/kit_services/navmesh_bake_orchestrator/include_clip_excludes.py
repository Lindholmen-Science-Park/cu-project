"""Session-layer Recast excludes for city tiles outside the Include volume.

Stadium roof/floor excludes live in Git ``navigation_layer.usda`` (WIP names).
Kit GPU Recast gathers unexcluded Hydra meshes; Include alone does not clip the
8 km tile tree — this stamps far tiles so Nucleus is never edited.
"""
from __future__ import annotations

_CITY_ROOT = "/World/CU_DT_8km2_Project_Scene"
_INCLUDE = "/World/NavMeshVolume"


def apply_include_clip_excludes() -> None:
    """Exclude city tiles whose XZ AABB misses the stadium Include volume."""
    import omni.usd

    ctx = omni.usd.get_context()
    stage = ctx.get_stage() if ctx else None
    if stage is None:
        return
    session = stage.GetSessionLayer()
    if session is None:
        return

    include_aabb = _world_aabb(stage.GetPrimAtPath(_INCLUDE))
    city_n, city_keep, city_skip = _exclude_city_tiles_outside_include(
        stage, session, include_aabb
    )
    print(
        f"[NAVMESH_ROUTE] include-clip excludes: city tiles "
        f"excluded={city_n} kept_overlapping={city_keep} skipped_empty={city_skip}"
    )


def _exclude_city_tiles_outside_include(stage, session, include_aabb) -> tuple:
    root = stage.GetPrimAtPath(_CITY_ROOT)
    if not root or not root.IsValid() or include_aabb is None:
        return 0, 0, 0
    excluded = 0
    kept = 0
    skipped = 0
    for child in root.GetChildren():
        if _already_excluded(child):
            kept += 1
            continue
        aabb = _world_aabb(child)
        if aabb is None:
            skipped += 1
            continue
        if _xz_overlaps(aabb, include_aabb):
            kept += 1
            continue
        if _prepend_exclude(stage, session, str(child.GetPath())):
            excluded += 1
        else:
            kept += 1
    return excluded, kept, skipped


def _already_excluded(prim) -> bool:
    try:
        p = prim
        while p and p.IsValid():
            schemas = [str(s) for s in (p.GetAppliedSchemas() or [])]
            if any("NavMeshExclude" in s for s in schemas):
                return True
            p = p.GetParent()
    except Exception:
        pass
    return False


def _xz_overlaps(a, b) -> bool:
    a_mn, a_mx, _sz = a
    b_mn, b_mx, _sz = b
    return not (
        a_mx[0] < b_mn[0]
        or a_mn[0] > b_mx[0]
        or a_mx[2] < b_mn[2]
        or a_mn[2] > b_mx[2]
    )


def _world_aabb(prim):
    from pxr import Usd, UsdGeom

    if not prim or not prim.IsValid():
        return None
    try:
        img = UsdGeom.Imageable(prim)
        bound = img.ComputeWorldBound(Usd.TimeCode.Default(), UsdGeom.Tokens.default_)
        box = bound.ComputeAlignedBox()
        if box.IsEmpty():
            return None
        mn, mx = box.GetMin(), box.GetMax()
        size = mx - mn
        return (
            (float(mn[0]), float(mn[1]), float(mn[2])),
            (float(mx[0]), float(mx[1]), float(mx[2])),
            (float(size[0]), float(size[1]), float(size[2])),
        )
    except Exception:
        return None


def _prepend_exclude(stage, session, prim_path: str) -> bool:
    from pxr import Sdf, Usd

    with Usd.EditContext(stage, session):
        edit_prim = stage.GetPrimAtPath(prim_path)
        if not (edit_prim and edit_prim.IsValid()):
            spec = session.GetPrimAtPath(Sdf.Path(prim_path))
            if spec is None:
                spec = Sdf.CreatePrimInLayer(session, Sdf.Path(prim_path))
            if spec is None:
                return False
            edit_prim = stage.GetPrimAtPath(prim_path)
        if not (edit_prim and edit_prim.IsValid()):
            return False
        existing = edit_prim.GetMetadata("apiSchemas")
        prepended: list = []
        appended: list = []
        deleted: list = []
        if existing:
            try:
                prepended = list(existing.prependedItems or [])
                appended = list(existing.appendedItems or [])
                deleted = list(existing.deletedItems or [])
            except Exception:
                prepended = []
        if "NavMeshExcludeAPI" in prepended or "NavMeshExcludeAPI" in appended:
            return False
        prepended.insert(0, "NavMeshExcludeAPI")
        edit_prim.SetMetadata(
            "apiSchemas",
            Sdf.TokenListOp.Create(prepended, appended, deleted),
        )
    return True
