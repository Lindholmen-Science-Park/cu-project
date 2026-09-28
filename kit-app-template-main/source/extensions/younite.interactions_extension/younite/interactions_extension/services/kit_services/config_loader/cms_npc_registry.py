"""Stable CMS NPC ids (by display name) and runtime placement prims."""
from __future__ import annotations

import re
from typing import Dict, Tuple

# Name → (interaction id, avatarId). Tutorial + map pins key off these.
_STABLE_BY_NAME: Dict[str, Tuple[str, str]] = {
    "saga": ("avatar_saga", "saga"),
    "oliv": ("avatar_oliv", "oliv"),
    "vera": ("avatar_vera", "vera"),
}

_prim_by_avatar_id: Dict[str, str] = {}


def stable_ids(name: str, row_id: str) -> Tuple[str, str]:
    """Keep onboarding / map-pin ids when CMS names Saga, Oliv, or Vera."""
    key = str(name or "").strip().lower()
    if key in _STABLE_BY_NAME:
        return _STABLE_BY_NAME[key]
    rid = str(row_id or "").strip()
    return f"avatar_{rid}", (key if key else rid)


def spawn_leaf_for_name(avatar_name: str) -> str:
    """Session spawn Xform leaf under the CMS placement (matches spawn authoring)."""
    raw = str(avatar_name or "NPC").strip()
    suffix = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_") or "NPC"
    return f"PlayerSpawnPoint_{suffix}"


def spawn_leaf_for_npc(npc_cfg: dict) -> str:
    """Spawn leaf from ``spawnPointPrimName`` or display name — same as session authoring."""
    name_hint = str((npc_cfg or {}).get("spawnPointPrimName") or "").strip()
    if name_hint:
        spawn_leaf = name_hint.split("/")[-1].strip()
        if not spawn_leaf.startswith("PlayerSpawnPoint_"):
            spawn_leaf = f"PlayerSpawnPoint_{spawn_leaf}"
        return spawn_leaf
    raw = str((npc_cfg or {}).get("avatarName") or (npc_cfg or {}).get("avatarId") or "NPC").strip()
    return spawn_leaf_for_name(raw)


def map_marker_id_for_avatar(avatar_id: str) -> str:
    """Overview pin id. Saga/Oliv/Vera stay ``map_marker_saga`` etc. for nav-tour."""
    aid = str(avatar_id or "").strip().lower()
    safe = re.sub(r"[^a-z0-9_]+", "_", aid).strip("_")
    return f"map_marker_{safe}" if safe else ""


def clear_cms_npc_prims() -> None:
    _prim_by_avatar_id.clear()


def remember_cms_npc_prim(avatar_id: str, prim_path: str) -> None:
    aid = str(avatar_id or "").strip().lower()
    path = str(prim_path or "").strip()
    if aid and path:
        _prim_by_avatar_id[aid] = path


def prim_for_avatar_id(avatar_id: str) -> str:
    return _prim_by_avatar_id.get(str(avatar_id or "").strip().lower(), "")
