"""Read marker-related patterns and avatar anchors from interactions/engine.json."""

import json
import os

from ..edit_layer_manager import _get_stage
from .constants import RICH_MEDIA_ANCHOR_PATTERNS


def _interactions_engine_path():
    stage = _get_stage()
    if not stage:
        return None
    root_layer = stage.GetRootLayer()
    if not root_layer or not root_layer.realPath:
        return None
    scenes_dir = os.path.dirname(root_layer.realPath)
    data_dir = os.path.dirname(scenes_dir)
    interactions_path = os.path.join(data_dir, "interactions", "engine.json")
    if not os.path.isfile(interactions_path):
        return None
    return interactions_path


def _load_engine_json():
    interactions_path = _interactions_engine_path()
    if not interactions_path:
        return None
    try:
        with open(interactions_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        print(f"[usd_edit:marker] could not read interactions/engine.json: {exc}")
        return None


def _interaction_entries(cfg: dict) -> list:
    return (
        cfg.get("interactionPoints")
        or cfg.get("interactions")
        or cfg.get("entries")
        or []
    )


def npc_body_forward_local_z(npc: dict) -> float:
    """Which local Z axis the NPC body faces on its anchor (+1 = +Z, −1 = −Z)."""
    try:
        z = float(npc.get("npcSpawnForwardLocalZ", 1.0) or 1.0)
    except (TypeError, ValueError):
        z = 1.0
    return -1.0 if z < 0.0 else 1.0


def load_icon_group_patterns() -> list:
    """Return fnmatch globs for editable icon-group-style anchors (hide mesh, show dot).

    Sources: ``iconGroup`` ``primNamePattern`` rows in engine.json (e.g. ``coin_*``),
    plus fixed CMS rich-media anchor globs (spatial sound, 360°, videobook) that no
    longer have engine iconGroup templates after the CMS manifest split.
    """
    patterns: list = list(RICH_MEDIA_ANCHOR_PATTERNS)

    cfg = _load_engine_json()
    if not cfg:
        return patterns

    for entry in _interaction_entries(cfg):
        if not isinstance(entry, dict):
            continue
        if entry.get("interactionType") != "iconGroup":
            continue
        pat = str(entry.get("primNamePattern") or "").strip()
        if not pat:
            continue
        for segment in (s.strip() for s in pat.split(",")):
            if segment and segment not in patterns:
                patterns.append(segment)
    return patterns


def load_avatar_anchors() -> dict:
    """Return ``{ primName: { mount, forwardLocalZ } }`` for NPC avatar anchors."""
    cfg = _load_engine_json()
    if not cfg:
        return {}

    anchors: dict = {}
    for entry in _interaction_entries(cfg):
        if not isinstance(entry, dict):
            continue
        npc = entry.get("npcConfig")
        if not isinstance(npc, dict) or not npc.get("avatarAsset"):
            continue
        pos = entry.get("position") or {}
        prim_name = str(pos.get("primName") or npc.get("avatarName") or "").strip()
        if not prim_name:
            continue
        mount = str(npc.get("avatarPayloadMount") or "AvatarModel").strip() or "AvatarModel"
        anchors[prim_name] = {
            "mount": mount,
            "forwardLocalZ": npc_body_forward_local_z(npc),
        }
    return anchors
