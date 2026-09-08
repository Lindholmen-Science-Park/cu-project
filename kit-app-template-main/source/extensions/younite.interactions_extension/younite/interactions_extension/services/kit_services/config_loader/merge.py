"""Merge engine ``interactionPoints`` with CMS-normalized placements."""
from __future__ import annotations

from typing import Dict, List

from .cms_npc_registry import spawn_leaf_for_name

_MAP_MARKER_BY_AVATAR_ID = {
    "saga": "map_marker_saga",
    "oliv": "map_marker_oliv",
    "vera": "map_marker_vera",
}


def _https_icon(value: object) -> str:
    raw = str(value or "").strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    return ""


def _retarget_cms_avatar_map_markers(merged: dict) -> None:
    """Point engine avatar map pins at CMS placement prims (by avatarId)."""
    points = merged.get("interactionPoints") or []
    prim_by_avatar_id: Dict[str, str] = {}
    spawn_leaf_by_avatar_id: Dict[str, str] = {}
    portrait_by_avatar_id: Dict[str, str] = {}
    for pt in points:
        if not isinstance(pt, dict):
            continue
        npc = pt.get("npcConfig") if isinstance(pt.get("npcConfig"), dict) else {}
        if not npc:
            continue
        aid = str(npc.get("avatarId") or "").strip().lower()
        prim = str(npc.get("primPath") or "").strip()
        if aid and prim:
            prim_by_avatar_id[aid] = prim
            spawn_leaf_by_avatar_id[aid] = spawn_leaf_for_name(
                str(npc.get("avatarName") or aid)
            )
            portrait = _https_icon(npc.get("avatarImage"))
            if portrait:
                portrait_by_avatar_id[aid] = portrait

    for aid, marker_id in _MAP_MARKER_BY_AVATAR_ID.items():
        guide_prim = prim_by_avatar_id.get(aid)
        if not guide_prim:
            continue
        spawn_leaf = spawn_leaf_by_avatar_id.get(aid) or spawn_leaf_for_name(aid)
        portrait = portrait_by_avatar_id.get(aid, "")
        for pt in points:
            if not isinstance(pt, dict) or str(pt.get("id") or "") != marker_id:
                continue
            pos = dict(pt.get("position") or {})
            pos["type"] = "xform"
            pos["primPath"] = guide_prim
            pos.pop("primName", None)
            pt["position"] = pos
            for behavior in pt.get("behaviors") or []:
                if not isinstance(behavior, dict):
                    continue
                ui = behavior.get("ui")
                if not isinstance(ui, dict):
                    continue
                if ui.get("routingPrimPath"):
                    ui["routingPrimPath"] = f"{guide_prim}/{spawn_leaf}"
                    ui["spawnPoint"] = spawn_leaf
                if portrait:
                    ui["avatarIcon"] = portrait
                else:
                    ui.pop("avatarIcon", None)


def merge_interaction_config(
    engine_raw: dict,
    cms_points: List[dict],
) -> dict:
    """Return a combined config dict. CMS entries with the same ``id`` replace engine rows."""
    version = engine_raw.get("version", 2)
    engine_points = [
        pt for pt in (engine_raw.get("interactionPoints") or []) if isinstance(pt, dict)
    ]
    cms_list = [pt for pt in cms_points if isinstance(pt, dict)]

    by_id: Dict[str, dict] = {}
    order: List[str] = []

    def _add(pt: dict) -> None:
        pid = str(pt.get("id") or "").strip()
        if not pid:
            return
        if pid not in by_id:
            order.append(pid)
        by_id[pid] = pt

    for pt in engine_points:
        _add(pt)
    for pt in cms_list:
        _add(pt)

    merged_points = [by_id[pid] for pid in order]
    merged: dict = {"version": version, "interactionPoints": merged_points}
    nav_tour = engine_raw.get("navTour")
    if isinstance(nav_tour, dict):
        merged["navTour"] = nav_tour
    _retarget_cms_avatar_map_markers(merged)
    return merged


def load_json_file(path: str) -> dict:
    if not path:
        return {}
    try:
        import json

        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f) or {}
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}
