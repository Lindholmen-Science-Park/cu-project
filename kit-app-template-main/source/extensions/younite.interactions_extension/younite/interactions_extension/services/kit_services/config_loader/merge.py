"""Merge engine ``interactionPoints`` with CMS-normalized placements."""
from __future__ import annotations

from typing import Dict, List, Optional

from .cms_npc_registry import map_marker_id_for_avatar, spawn_leaf_for_npc

_AVATAR_PIN_OFFSET = [0, 1.70, 0]
_AVATAR_PIN_ICON = "Pin_scandinavium.svg"


def _https_icon(value: object) -> str:
    raw = str(value or "").strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    return ""


def _is_pin_only_map_marker(pt: dict) -> bool:
    if str(pt.get("category") or "") != "mapMarker":
        return False
    for behavior in pt.get("behaviors") or []:
        if not isinstance(behavior, dict):
            continue
        ui = behavior.get("ui")
        if isinstance(ui, dict) and ui.get("markerVariant") == "pinOnly":
            return True
    return False


def _spawn_routing_path(npc: dict, guide_prim: str, spawn_leaf: str) -> str:
    leaf = str(spawn_leaf or "").strip()
    if npc.get("npcSpawnFixedWorldFacing"):
        return f"/World/{leaf}" if leaf else ""
    prim = str(guide_prim or "").rstrip("/")
    if not prim or not leaf:
        return prim
    return f"{prim}/{leaf}"


def _apply_avatar_pin_target(
    pt: dict,
    *,
    display_name: str,
    guide_prim: str,
    spawn_leaf: str,
    routing_path: str,
    portrait: str,
    scene,
) -> None:
    pt["label"] = display_name
    if scene is not None:
        pt["scene"] = scene
    pos = dict(pt.get("position") or {})
    pos["type"] = "xform"
    pos["primPath"] = guide_prim
    pos.pop("primName", None)
    if not isinstance(pos.get("positionOffset"), list):
        pos["positionOffset"] = list(_AVATAR_PIN_OFFSET)
    pt["position"] = pos
    for behavior in pt.get("behaviors") or []:
        if not isinstance(behavior, dict):
            continue
        ui = behavior.get("ui")
        if not isinstance(ui, dict):
            continue
        ui["title"] = display_name
        ui["style"] = "mapMarker"
        ui["markerVariant"] = "pinOnly"
        ui["icon"] = ui.get("icon") or _AVATAR_PIN_ICON
        ui["spawnPoint"] = spawn_leaf
        ui["routingPrimPath"] = routing_path
        ui["is_accessible"] = True
        if portrait:
            ui["avatarIcon"] = portrait
        else:
            ui.pop("avatarIcon", None)


def _new_avatar_map_marker(
    marker_id: str,
    *,
    display_name: str,
    guide_prim: str,
    spawn_leaf: str,
    routing_path: str,
    portrait: str,
    scene,
) -> dict:
    ui = {
        "title": display_name,
        "style": "mapMarker",
        "markerVariant": "pinOnly",
        "icon": _AVATAR_PIN_ICON,
        "spawnPoint": spawn_leaf,
        "routingPrimPath": routing_path,
        "is_accessible": True,
    }
    if portrait:
        ui["avatarIcon"] = portrait
    return {
        "id": marker_id,
        "label": display_name,
        "interactionType": "area",
        "category": "mapMarker",
        "scene": scene if scene is not None else ["main_scene", "main_scene_light"],
        "_source": "cms",
        "position": {
            "type": "xform",
            "primPath": guide_prim,
            "positionOffset": list(_AVATAR_PIN_OFFSET),
        },
        "trigger": {"type": "proximity", "activation": "always"},
        "behaviors": [{"type": "projectable", "ui": ui}],
    }


def _sync_cms_avatar_map_markers(merged: dict) -> None:
    """Upsert a ``pinOnly`` Overview pin for every CMS avatar; drop unused engine stubs."""
    points: List[dict] = list(merged.get("interactionPoints") or [])
    by_id: Dict[str, dict] = {}
    for pt in points:
        if isinstance(pt, dict):
            pid = str(pt.get("id") or "").strip()
            if pid:
                by_id[pid] = pt

    live_marker_ids = set()
    for pt in points:
        if not isinstance(pt, dict):
            continue
        npc = pt.get("npcConfig") if isinstance(pt.get("npcConfig"), dict) else {}
        if not npc:
            continue
        aid = str(npc.get("avatarId") or "").strip().lower()
        guide_prim = str(npc.get("primPath") or "").strip()
        if not aid or not guide_prim:
            continue
        marker_id = map_marker_id_for_avatar(aid)
        if not marker_id:
            continue
        display_name = str(npc.get("avatarName") or aid).strip() or aid
        spawn_leaf = spawn_leaf_for_npc(npc)
        routing_path = _spawn_routing_path(npc, guide_prim, spawn_leaf)
        portrait = _https_icon(npc.get("avatarImage"))
        scene = pt.get("scene")
        existing: Optional[dict] = by_id.get(marker_id)
        if existing is not None:
            _apply_avatar_pin_target(
                existing,
                display_name=display_name,
                guide_prim=guide_prim,
                spawn_leaf=spawn_leaf,
                routing_path=routing_path,
                portrait=portrait,
                scene=scene,
            )
        else:
            created = _new_avatar_map_marker(
                marker_id,
                display_name=display_name,
                guide_prim=guide_prim,
                spawn_leaf=spawn_leaf,
                routing_path=routing_path,
                portrait=portrait,
                scene=scene,
            )
            points.append(created)
            by_id[marker_id] = created
            print(
                f"[interactions] cms avatar map pin: '{display_name}' "
                f"id={marker_id} prim={guide_prim}"
            )
        live_marker_ids.add(marker_id)

    kept: List[dict] = []
    for pt in points:
        if not isinstance(pt, dict):
            continue
        pid = str(pt.get("id") or "").strip()
        if _is_pin_only_map_marker(pt) and pid not in live_marker_ids:
            continue
        kept.append(pt)
    merged["interactionPoints"] = kept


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
    _sync_cms_avatar_map_markers(merged)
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
