"""CMS ``kind: toilet`` — nav target plus optional per-icon coins."""
from __future__ import annotations

from typing import Any, Dict, List

from . import coins_loader
from .cms_normalize import (
    _resolve_position,
    cms_dynamic_prim_path,
)
from .toilet_registry import set_cms_toilets


_CAMEL_TO_SNAKE = {
    "forMen": "for_men",
    "forWomen": "for_women",
    "isUnisex": "is_unisex",
    "isAccessible": "is_accessible",
    "hasChangingTable": "has_changing_table",
    "toiletSeats": "toilet_seats",
    "cleaningSchedule": "cleaning_schedule",
}

# CMS ``icons[].type`` → ``coins_registry.json`` coinTypes key (3D asset + labelIcon).
_CMS_TOILET_ICON_TYPE_ALIASES: Dict[str, str] = {
    "accessibleToilet": "accessible",
    "changingTable": "changing_table",
}


def resolve_cms_toilet_icon_type(
    raw_type: str,
    registry: Dict[str, Dict[str, Any]],
) -> str | None:
    """Map CMS toilet icon type to a registry coinTypes key."""
    key = str(raw_type or "").strip()
    if not key:
        return None
    resolved = _CMS_TOILET_ICON_TYPE_ALIASES.get(key, key)
    if resolved in registry:
        return resolved
    return None


def normalize_toilet_metadata(row: dict, *, row_id: str) -> dict:
    """Map CMS camelCase toilet fields to snake_case metadata for route/list UI."""
    meta: Dict[str, Any] = {"xform_id": row_id, "in_use": row.get("enabled", True) is not False}

    nested = row.get("metadata")
    if isinstance(nested, dict):
        for key, value in nested.items():
            if key == "name" or key == "display_name":
                continue
            meta[_CAMEL_TO_SNAKE.get(key, key)] = value

    for camel, snake in _CAMEL_TO_SNAKE.items():
        if camel in row and snake not in meta:
            meta[snake] = row[camel]

    if "fee" in row and "fee" not in meta:
        meta["fee"] = row["fee"]

    return meta


def _adapt_icon_placement(icon: dict, *, placement_id: str):
    placement = icon.get("placement") if isinstance(icon.get("placement"), dict) else {}
    return _resolve_position(placement, placement_id=placement_id)


def build_toilet_cms_batch(
    rows: List[dict],
    *,
    template_entry: dict,
    data_root,
    scene_id: str,
) -> List[dict]:
    """Build optional coin interaction points and publish the CMS toilet nav registry."""
    registry, registry_spin_default = coins_loader._load_coin_registry(data_root)
    registry_ok = bool(registry)

    out: List[dict] = []
    nav_specs: List[dict] = []
    toilets: List[dict] = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("kind") or "").strip() != "toilet":
            continue
        if row.get("enabled") is False:
            continue

        row_id = str(row.get("id") or "").strip()
        if not row_id:
            continue

        nav_pos = _resolve_position(row.get("placement") or {}, placement_id=row_id)
        if nav_pos is None:
            print(f"[interactions] cms toilet: invalid nav placement for id={row_id}")
            continue

        metadata = normalize_toilet_metadata(row, row_id=row_id)
        nav_prim_path = str(nav_pos.get("primPath") or cms_dynamic_prim_path(row_id))
        toilets.append({"id": row_id, "prim_path": nav_prim_path, "metadata": metadata})
        nav_specs.append(nav_pos)

        icons_raw = row.get("icons") if isinstance(row.get("icons"), list) else []
        if not icons_raw or not registry_ok:
            continue

        base_trigger = dict(template_entry.get("trigger") or {})
        trigger_override = row.get("trigger")
        if isinstance(trigger_override, dict) and trigger_override:
            base_trigger = {**base_trigger, **trigger_override}

        approach_cfg = template_entry.get("approach")
        approach_override = row.get("approach")
        if isinstance(approach_override, dict):
            approach_cfg = approach_override

        scene = template_entry.get("scene") or [scene_id]

        for idx, icon in enumerate(icons_raw):
            if not isinstance(icon, dict):
                continue
            raw_icon_type = str(icon.get("type") or "").strip()
            coin_type = resolve_cms_toilet_icon_type(raw_icon_type, registry)
            if not coin_type:
                print(
                    f"[interactions] cms toilet: unknown icon type '{raw_icon_type}' "
                    f"for id={row_id} icons[{idx}]"
                )
                continue

            icon_placement_id = f"{row_id}_coin_{coin_type}_{idx}"
            icon_pos = _adapt_icon_placement(icon, placement_id=icon_placement_id)
            if icon_pos is None:
                print(f"[interactions] cms toilet: invalid icon placement for id={row_id} icons[{idx}]")
                continue

            coin_def = registry[coin_type]
            synth_id = f"coin_cms_{row_id}_{coin_type}_{idx}"
            coin_prim_path = cms_dynamic_prim_path(icon_placement_id)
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
                    "poiType": "restroom",
                    "xformId": row_id,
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
            # CMS icon placements are absolute world coords — do not add the
            # engine template positionOffset used for USD-anchored coins.
            out.append(coin_entry)

    set_cms_toilets(toilets, nav_xform_specs=nav_specs)
    return out
