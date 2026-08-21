"""CMS ``kind: elevator`` — per-floor nav targets, optional coin icons, shortcut ride metadata."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from . import coins_loader
from .cms_normalize import (
    _resolve_position,
    cms_dynamic_prim_path,
)
from younite.cms_extension.elevator_registry import set_cms_elevators


def resolve_cms_elevator_icon_type(
    raw_type: str,
    registry: Dict[str, Dict[str, Any]],
) -> str | None:
    """Map CMS elevator icon type to a registry coinTypes key."""
    key = str(raw_type or "").strip()
    if not key:
        return None
    if key in registry:
        return key
    return None


def _floor_level(floor: dict) -> Optional[int]:
    level = floor.get("level")
    if isinstance(level, bool):
        return None
    if isinstance(level, (int, float)):
        return int(level)
    return None


def _levels_in_floors(floors: List[dict]) -> set[int]:
    out: set[int] = set()
    for floor in floors:
        if not isinstance(floor, dict):
            continue
        level = _floor_level(floor)
        if level is not None:
            out.add(level)
    return out


def _match_shortcut_group(
    floors: List[dict],
    shortcuts_groups: Dict[str, Dict[str, Any]],
) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """Pick the shortcuts.json elevator group whose node levels match CMS floors exactly."""
    cms_levels = _levels_in_floors(floors)
    if not cms_levels:
        return None, None
    matches: List[Tuple[str, Dict[str, Any]]] = []
    for gid, group in shortcuts_groups.items():
        if str(group.get("type") or "").strip() != "elevator":
            continue
        node_levels: set[int] = set()
        for node in group.get("nodes") or []:
            if not isinstance(node, dict):
                continue
            level = node.get("level")
            if isinstance(level, (int, float)):
                node_levels.add(int(level))
        if node_levels == cms_levels:
            matches.append((gid, group))
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        print(
            "[interactions] cms elevator: ambiguous shortcut group match for levels "
            f"{sorted(cms_levels)} — using '{matches[0][0]}'"
        )
        return matches[0]
    print(
        "[interactions] cms elevator: no shortcuts.json group matches floor levels "
        f"{sorted(cms_levels)}"
    )
    return None, None


def _node_id_for_level(group: Dict[str, Any], level: int) -> Optional[str]:
    for node in group.get("nodes") or []:
        if not isinstance(node, dict):
            continue
        node_level = node.get("level")
        if isinstance(node_level, (int, float)) and int(node_level) == level:
            return str(node.get("id") or "").strip() or None
    return None


def _corridor_elevator_xform_id(group_id: str, node_id: str, level: int) -> str:
    """Stable floor xformId for ``corridor_map.json`` graph POI keys (derived from shortcuts group + level)."""
    match = re.match(r"^elevator_(\d+)$", str(group_id or "").strip())
    base = f"elevator_{int(match.group(1)):02d}" if match else str(group_id or "elevator")
    if node_id == "floor_1" and level == 1:
        return base
    if node_id == "floor_0":
        return f"{base}_floor0"
    if node_id.startswith("floor_"):
        suffix = node_id[len("floor_") :]
        if suffix.isdigit():
            return f"{base}_floor{suffix}"
    safe_node = re.sub(r"[^a-zA-Z0-9_]+", "_", node_id or f"level_{level}").strip("_")
    return f"{base}_{safe_node}" if safe_node else base


def _cms_name_label_en(name: Any) -> Optional[str]:
    if isinstance(name, dict):
        for key in ("en", "sv", "fr", "es"):
            raw = name.get(key)
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
    elif isinstance(name, str) and name.strip():
        return name.strip()
    return None


def _build_cms_elevator_ride_metadata(
    row_floors: List[Dict[str, Any]],
    *,
    current_node_id: str,
    group_id: str,
    shortcuts_groups: Dict[str, Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Other CMS floor nav targets in the same lift → ``elevator_ride`` for the web UI."""
    if not row_floors or not group_id or not current_node_id:
        return None
    group = shortcuts_groups.get(group_id) or {}
    nodes_raw = group.get("nodes") or []
    nodes: Dict[str, Dict[str, Any]] = {}
    for node in nodes_raw:
        if isinstance(node, dict):
            nid = str(node.get("id") or "").strip()
            if nid:
                nodes[nid] = node

    destinations: List[Dict[str, Any]] = []
    for floor in row_floors:
        node_id = str(floor.get("node_id") or "").strip()
        if not node_id or node_id == current_node_id:
            continue
        prim_path = str(floor.get("nav_prim_path") or "").strip()
        if not prim_path:
            continue
        node = nodes.get(node_id) or {}
        dest: Dict[str, Any] = {
            "node_id": node_id,
            "prim_path": prim_path,
            "label_en": str(node.get("labelEn") or node_id),
        }
        i18n_key = str(node.get("i18nKey") or "").strip()
        if i18n_key:
            dest["i18n_key"] = i18n_key
        label = _cms_name_label_en(floor.get("name"))
        if label:
            dest["label_en"] = label
        level = floor.get("level")
        if isinstance(level, (int, float)):
            dest["level"] = int(level)
        destinations.append(dest)

    destinations.sort(
        key=lambda d: (
            d.get("level") is None,
            d.get("level", 0),
            str(d.get("label_en") or ""),
        )
    )
    if not destinations:
        return None
    return {
        "group_id": group_id,
        "current_node_id": current_node_id,
        "destinations": destinations,
    }


def normalize_elevator_floor_metadata(
    row: dict,
    *,
    row_id: str,
    floor: dict,
    floor_index: int,
    xform_id: str,
    shortcut_group_id: str,
    shortcut_node_id: str,
    elevator_ride: Optional[Dict[str, Any]],
) -> dict:
    """Build camelCase CMS metadata for one floor landing."""
    meta: Dict[str, Any] = {
        "xformId": xform_id,
        "elevatorId": row_id,
        "enabled": row.get("enabled", True) is not False,
        "shortcutGroupId": shortcut_group_id,
        "shortcutNodeId": shortcut_node_id,
    }
    level = _floor_level(floor)
    if level is not None:
        meta["level"] = level
    if row.get("isAccessible") is True:
        meta["isAccessible"] = True

    name = floor.get("name")
    if isinstance(name, dict):
        meta["name"] = dict(name)
    elif isinstance(name, str) and name.strip():
        meta["name"] = name.strip()

    nested = row.get("metadata")
    if isinstance(nested, dict):
        for key, value in nested.items():
            if key in ("name", "displayName", "display_name"):
                continue
            meta[key] = value

    if elevator_ride:
        meta["elevator_ride"] = elevator_ride

    return meta


def _adapt_icon_placement(icon: dict, *, placement_id: str):
    placement = icon.get("placement") if isinstance(icon.get("placement"), dict) else {}
    return _resolve_position(placement, placement_id=placement_id)


def _load_shortcuts_groups(data_root) -> Dict[str, Dict[str, Any]]:
    """``shortcuts.json`` group id → group dict (nodes, labels, prim paths)."""
    if not data_root:
        return {}
    path = str((data_root / "shortcuts.json").resolve())
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f) or {}
    except Exception as ex:
        print(f"[interactions] cms elevator: failed to read {path}: {ex}")
        return {}
    groups: Dict[str, Dict[str, Any]] = {}
    for g in raw.get("groups") or []:
        if not isinstance(g, dict):
            continue
        gid = str(g.get("id") or "").strip()
        if gid:
            groups[gid] = g
    return groups


def build_elevator_cms_batch(
    rows: List[dict],
    *,
    template_entry: dict,
    data_root,
    scene_id: str,
) -> List[dict]:
    """Build per-floor coin interaction points and publish the CMS elevator nav registry."""
    registry, registry_spin_default = coins_loader._load_coin_registry(data_root)
    registry_ok = bool(registry)
    shortcuts_groups = _load_shortcuts_groups(data_root)

    out: List[dict] = []
    nav_specs: List[dict] = []
    floor_registry: List[dict] = []
    active_group_ids: set[str] = set()

    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("kind") or "").strip() != "elevator":
            continue
        if row.get("enabled") is False:
            continue

        row_id = str(row.get("id") or "").strip()
        if not row_id:
            continue

        floors_raw = row.get("floors") if isinstance(row.get("floors"), list) else []
        if not floors_raw:
            print(f"[interactions] cms elevator: missing floors[] for id={row_id}")
            continue

        group_id, group = _match_shortcut_group(floors_raw, shortcuts_groups)
        if not group_id or not group:
            continue
        active_group_ids.add(group_id)

        base_trigger = dict(template_entry.get("trigger") or {})
        trigger_override = row.get("trigger")
        if isinstance(trigger_override, dict) and trigger_override:
            base_trigger = {**base_trigger, **trigger_override}

        approach_cfg = template_entry.get("approach")
        approach_override = row.get("approach")
        if isinstance(approach_override, dict):
            approach_cfg = approach_override

        scene = template_entry.get("scene") or [scene_id]

        row_floors: List[Dict[str, Any]] = []
        validated: List[Dict[str, Any]] = []
        for floor_index, floor in enumerate(floors_raw):
            if not isinstance(floor, dict):
                continue
            level = _floor_level(floor)
            if level is None:
                print(
                    f"[interactions] cms elevator: invalid level for id={row_id} floors[{floor_index}]"
                )
                continue

            node_id = _node_id_for_level(group, level)
            if not node_id:
                print(
                    f"[interactions] cms elevator: no shortcut node for group={group_id} level={level}"
                )
                continue

            xform_id = _corridor_elevator_xform_id(group_id, node_id, level)
            nav_pos = _resolve_position(
                floor.get("placement") or {},
                placement_id=f"{row_id}_floor_{level}_nav",
            )
            if nav_pos is None:
                print(
                    f"[interactions] cms elevator: invalid nav placement for id={row_id} level={level}"
                )
                continue

            nav_prim_path = str(nav_pos.get("primPath") or cms_dynamic_prim_path(f"{row_id}_floor_{level}"))
            nav_pos = dict(nav_pos)
            nav_pos["primPath"] = nav_prim_path
            row_floors.append(
                {
                    "level": level,
                    "node_id": node_id,
                    "xform_id": xform_id,
                    "nav_prim_path": nav_prim_path,
                    "name": floor.get("name"),
                }
            )
            validated.append(
                {
                    "floor": floor,
                    "floor_index": floor_index,
                    "level": level,
                    "node_id": node_id,
                    "xform_id": xform_id,
                    "nav_pos": nav_pos,
                    "nav_prim_path": nav_prim_path,
                }
            )

        for vf in validated:
            floor = vf["floor"]
            floor_index = vf["floor_index"]
            level = vf["level"]
            node_id = vf["node_id"]
            xform_id = vf["xform_id"]
            nav_pos = vf["nav_pos"]
            nav_prim_path = vf["nav_prim_path"]

            elevator_ride = _build_cms_elevator_ride_metadata(
                row_floors,
                current_node_id=node_id,
                group_id=group_id,
                shortcuts_groups=shortcuts_groups,
            )

            metadata = normalize_elevator_floor_metadata(
                row,
                row_id=row_id,
                floor=floor,
                floor_index=floor_index,
                xform_id=xform_id,
                shortcut_group_id=group_id,
                shortcut_node_id=node_id,
                elevator_ride=elevator_ride,
            )
            floor_registry.append({"id": xform_id, "prim_path": nav_prim_path, "metadata": metadata})
            nav_specs.append(nav_pos)

            icons_raw = floor.get("icons") if isinstance(floor.get("icons"), list) else []
            if not icons_raw or not registry_ok:
                continue

            for idx, icon in enumerate(icons_raw):
                if not isinstance(icon, dict):
                    continue
                raw_icon_type = str(icon.get("type") or "").strip()
                coin_type = resolve_cms_elevator_icon_type(raw_icon_type, registry)
                if not coin_type:
                    print(
                        f"[interactions] cms elevator: unknown icon type '{raw_icon_type}' "
                        f"for id={row_id} level={level} icons[{idx}]"
                    )
                    continue

                icon_placement_id = f"{row_id}_floor_{level}_coin_{coin_type}_{idx}"
                icon_pos = _adapt_icon_placement(icon, placement_id=icon_placement_id)
                if icon_pos is None:
                    print(
                        f"[interactions] cms elevator: invalid icon placement for id={row_id} "
                        f"level={level} icons[{idx}]"
                    )
                    continue

                coin_def = registry[coin_type]
                synth_id = f"coin_cms_{row_id}_{level}_{coin_type}_{idx}"
                coin_prim_path = cms_dynamic_prim_path(icon_placement_id)
                icon_pos = dict(icon_pos)
                icon_pos["primPath"] = coin_prim_path

                spin_axis_raw = str(coin_def.get("spinAxis") or "z").lower().strip()
                spin_enabled = coins_loader._coerce_spin_enabled(
                    coin_def.get("spinEnabled"), default=registry_spin_default
                )
                if spin_axis_raw in ("none", "off"):
                    spin_enabled = False
                spin_axis = spin_axis_raw if spin_axis_raw in ("x", "y", "z") else "z"

                coin_entry: dict = {
                    "id": synth_id,
                    "label": synth_id,
                    "interactionType": "icon",
                    "category": "interactive",
                    "scene": scene,
                    "position": icon_pos,
                    "trigger": dict(base_trigger),
                    "iconConfig": {
                        "iconId": synth_id,
                        "iconName": synth_id,
                        "mediaType": "coinPoi",
                        "iconImage": str(coin_def.get("labelIcon") or ""),
                        "poiType": "elevator",
                        "xformId": xform_id,
                        "coinType": coin_type,
                        "labelIcon": str(coin_def.get("labelIcon") or ""),
                        "metadata": dict(metadata),
                        "spinAxis": spin_axis,
                        "spinEnabled": spin_enabled,
                    },
                    "_source": "cms",
                }
                if isinstance(approach_cfg, dict):
                    coin_entry["approach"] = dict(approach_cfg)
                out.append(coin_entry)

    set_cms_elevators(
        floor_registry,
        nav_xform_specs=nav_specs,
        active_group_ids=active_group_ids,
    )
    return out
