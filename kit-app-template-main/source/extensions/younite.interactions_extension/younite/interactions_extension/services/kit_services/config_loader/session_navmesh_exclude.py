"""Session-layer NavMeshExcludeAPI helpers."""
from __future__ import annotations


def prepend_navmesh_exclude_api(stage, session_layer, prim_path: str) -> bool:
    """Session-layer ``NavMeshExcludeAPI`` on ``prim_path`` (subtree ignored by baker)."""
    from pxr import Sdf, Usd

    path = str(prim_path or "").strip()
    if not path:
        return False

    with Usd.EditContext(stage, session_layer):
        edit_prim = stage.GetPrimAtPath(path)
        if not (edit_prim and edit_prim.IsValid()):
            spec = session_layer.GetPrimAtPath(Sdf.Path(path))
            if spec is None:
                spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(path))
            if spec is None:
                return False
            edit_prim = stage.GetPrimAtPath(path)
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


def first_valid_prim_path(stage, candidates: list[str]) -> str:
    for candidate in candidates:
        prim = stage.GetPrimAtPath(candidate)
        if prim and prim.IsValid():
            return str(candidate)
    return ""
