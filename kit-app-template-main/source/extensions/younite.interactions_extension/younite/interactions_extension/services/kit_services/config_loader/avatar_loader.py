"""CMS ``kind: avatar`` — CloudFront https mesh + placement (no engine copy)."""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

from .cms_normalize import _resolve_position, cms_dynamic_prim_path, _scene_list
from .cms_npc_registry import remember_cms_npc_prim, stable_ids


def _locale_map(value: Any) -> Optional[Dict[str, str]]:
    if isinstance(value, dict):
        cleaned = {
            str(k).lower(): str(v).strip()
            for k, v in value.items()
            if isinstance(v, str) and str(v).strip()
        }
        return cleaned if cleaned else None
    if isinstance(value, str) and value.strip():
        return {"en": value.strip()}
    return None


def _xyz3(value: Any) -> Optional[Tuple[float, float, float]]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            return (float(value[0]), float(value[1]), float(value[2]))
        except (TypeError, ValueError):
            return None
    return None


def _scale_xyz(value: Any) -> Optional[Tuple[float, float, float]]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        s = float(value)
        return (s, s, s)
    return _xyz3(value)


def _direct_https(value: Any) -> str:
    """Query-free CloudFront (or other) https — not a private object key."""
    raw = str(value or "").strip()
    if not (raw.startswith("http://") or raw.startswith("https://")):
        return ""
    if "?" in raw:
        return ""
    return raw


def _greeting_value(row: dict) -> Any:
    greeting = row.get("greeting")
    mapped = _locale_map(greeting) if isinstance(greeting, dict) else None
    if mapped:
        return mapped
    if isinstance(greeting, str) and greeting.strip():
        return greeting.strip()
    return None


def _quick_actions_from_chat(chat: dict) -> List[dict]:
    prompts = chat.get("suggestedPrompts")
    if not isinstance(prompts, list):
        return []
    out: List[dict] = []
    for idx, prompt in enumerate(prompts):
        if not isinstance(prompt, dict):
            continue
        pid = str(prompt.get("id") or "").strip() or f"prompt_{idx + 1}"
        label = _locale_map(prompt.get("label"))
        if not label:
            continue
        out.append({"id": pid, "label": label})
    return out


def build_avatar_cms_batch(
    rows: List[dict],
    *,
    template_entry: Optional[dict],
    data_root,
    scene_id: str,
) -> List[dict]:
    """Build NPC interaction points from CMS avatar rows only."""
    del data_root
    out: List[dict] = []
    template = copy.deepcopy(template_entry) if isinstance(template_entry, dict) else {}

    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("kind") or "").strip() != "avatar":
            continue
        if row.get("enabled") is False:
            continue
        row_id = str(row.get("id") or "").strip()
        if not row_id:
            continue
        avatar_url = _direct_https(row.get("avatarUrl"))
        if not avatar_url:
            print(
                f"[interactions] cms avatar: need query-free https avatarUrl "
                f"for id={row_id}: {row.get('avatarUrl') or '(empty)'}"
            )
            continue

        pos = _resolve_position(row.get("placement") or {}, placement_id=row_id)
        if pos is None:
            print(f"[interactions] cms avatar: invalid placement for id={row_id}")
            continue

        name = str(row.get("name") or "").strip()
        point_id, avatar_id = stable_ids(name, row_id)

        entry = copy.deepcopy(template) if template else {
            "interactionType": "npc",
            "trigger": {"type": "proximity", "radiusMeters": 4, "activation": "always"},
            "approach": {"distanceMeters": 3.0},
        }
        template_pos = entry.get("position") if isinstance(entry.get("position"), dict) else {}
        if pos.get("positionOffset") is None and isinstance(template_pos.get("positionOffset"), list):
            pos["positionOffset"] = list(template_pos["positionOffset"])
        elif pos.get("positionOffset") is None:
            pos["positionOffset"] = [0, 1.70, 0]

        entry["id"] = point_id
        entry["interactionType"] = "npc"
        entry["scene"] = _scene_list(scene_id)
        entry["_source"] = "cms"
        entry["position"] = pos

        try:
            radius = float(row.get("interactionRangeMeters"))
        except (TypeError, ValueError):
            radius = None
        trigger = dict(entry.get("trigger") or {"type": "proximity", "activation": "always"})
        if radius is not None and radius > 0:
            trigger["radiusMeters"] = radius
        entry["trigger"] = trigger

        try:
            spawn_m = float(row.get("teleportDistanceMeters"))
        except (TypeError, ValueError):
            spawn_m = None
        approach = dict(entry.get("approach") or {})
        if spawn_m is not None and spawn_m > 0:
            approach["distanceMeters"] = spawn_m
            entry["approach"] = approach

        npc = dict(entry.get("npcConfig") or {})
        npc["avatarId"] = avatar_id
        npc["avatarName"] = name or "Guide"
        npc["avatarAsset"] = avatar_url
        npc["avatarPayloadMount"] = str(npc.get("avatarPayloadMount") or "AvatarModel")
        greeting = _greeting_value(row)
        if greeting is not None:
            npc["greeting"] = greeting
        if spawn_m is not None and spawn_m > 0:
            npc["npcSpawnMeters"] = spawn_m
        npc["primPath"] = cms_dynamic_prim_path(row_id)
        remember_cms_npc_prim(avatar_id, npc["primPath"])
        model_id = str(row.get("modelId") or "").strip()
        if model_id:
            npc["modelId"] = model_id
        scale_xyz = _scale_xyz(row.get("scale"))
        if scale_xyz is not None:
            npc["modelScale"] = list(scale_xyz)
        rotate_xyz = _xyz3(row.get("modelRotation"))
        if rotate_xyz is not None:
            npc["modelRotation"] = list(rotate_xyz)

        chat = row.get("chat")
        raw_icon = str(row.get("iconUrl") or "").strip()
        portrait = _direct_https(raw_icon)
        if raw_icon and not portrait:
            print(
                f"[interactions] cms avatar: iconUrl is not query-free https "
                f"for id={row_id}"
            )
        chat_bg = ""
        if isinstance(chat, dict):
            raw_bg = str(chat.get("imgUrl") or "").strip()
            chat_bg = _direct_https(raw_bg)
            if raw_bg and not chat_bg:
                print(
                    f"[interactions] cms avatar: chat.imgUrl is not query-free https "
                    f"for id={row_id}"
                )
        if portrait:
            npc["avatarImage"] = portrait
        else:
            npc.pop("avatarImage", None)
        if chat_bg:
            npc["chatBackgroundImage"] = chat_bg
        else:
            npc.pop("chatBackgroundImage", None)

        if isinstance(chat, dict):
            if "enabled" in chat:
                npc["chatEnabled"] = bool(chat.get("enabled"))
            agent_id = str(chat.get("agentId") or "").strip()
            if agent_id:
                npc["chatAgentId"] = agent_id
            api_url = str(chat.get("apiUrl") or "").strip()
            if api_url:
                npc["chatApiUrl"] = api_url
            npc["quickActions"] = _quick_actions_from_chat(chat)
        else:
            npc["quickActions"] = []

        entry["npcConfig"] = npc
        out.append(entry)
        print(
            f"[interactions] cms avatar: '{npc.get('avatarName')}' "
            f"id={point_id} prim={npc['primPath']}"
        )

    return out
