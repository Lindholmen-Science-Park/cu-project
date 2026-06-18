"""Session-layer NavMeshExcludeAPI helpers."""
from __future__ import annotations

def prepend_navmesh_exclude_api(stage, session_layer, asset_root_path: str) -> bool:
    """Session-layer ``NavMeshExcludeAPI`` so bake ignores decorative mesh geometry."""
    from pxr import Sdf, Usd

    with Usd.EditContext(stage, session_layer):
        edit_prim = stage.GetPrimAtPath(asset_root_path)
        if not (edit_prim and edit_prim.IsValid()):
            spec = session_layer.GetPrimAtPath(Sdf.Path(asset_root_path))
            if spec is None:
                spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(asset_root_path))
            if spec is None:
                return False
            edit_prim = stage.GetPrimAtPath(asset_root_path)
        if not (edit_prim and edit_prim.IsValid()):
            return False
        existing = edit_prim.GetMetadata("apiSchemas")
        tokens: list = []
        if existing:
            try:
                tokens = list(existing.prependedItems or [])
            except Exception:
                tokens = []
        if "NavMeshExcludeAPI" in tokens:
            return False
        tokens.insert(0, "NavMeshExcludeAPI")
        edit_prim.SetMetadata(
            "apiSchemas",
            Sdf.TokenListOp.Create(tokens, [], []),
        )
    return True


def first_valid_prim_path(stage, candidates: list[str]) -> str:
    for candidate in candidates:
        prim = stage.GetPrimAtPath(candidate)
        if prim and prim.IsValid():
            return str(candidate)
    return ""
