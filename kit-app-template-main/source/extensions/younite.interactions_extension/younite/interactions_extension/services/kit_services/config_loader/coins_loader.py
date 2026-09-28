"""POI coin (round-sign) iconGroup expansion.

All POI coin types (elevator, restroom, quiet-area, emergency-exit, kiosk, ticket
office) are **CMS-only** — synthesized under ``/World/CmsPlacements/`` when an event
is selected (see topic docs).

``expand_coin_group_entry`` still scans ``coins_layer.usda`` for legacy ``coin_*``
xForms (layer is empty today). ``_resolve_coin_name`` keeps the variant form
``coin_<hint>_<registryKey>`` for any future engine anchor.

CMS coins are synthesized by the kind loaders and do not use a POI JSON index.

For each valid coin xForm the loader synthesises a single ``icon``-shaped
entry with ``iconConfig.mediaType = "coinPoi"``. Proximity-only: the
bottom-pill :file:`IconBubbleOverlay` when in range (no viewport click or
3D pointer). Registered in the icon registry so ``nearestIcon`` drives the pill.

Side-effects: attaches the registry coin asset as a payload on a session-layer
``CoinModel`` child — no pick collider.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

from .... import usd_helpers
from . import expansion as exp
from . import session_authoring as sess


_COIN_NAME_PREFIX = "coin_"


def _load_json(abs_path: str) -> Optional[dict]:
    try:
        with open(abs_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as ex:
        print(f"[interactions] coins: failed to read {abs_path}: {ex}")
        return None


def _coerce_spin_enabled(value: Any, *, default: bool = True) -> bool:
    """JSON-friendly truthiness for ``spinEnabled`` flags."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("false", "0", "no", "off", "none"):
            return False
        if s in ("true", "1", "yes", "on"):
            return True
        return default
    return default


def _load_coin_registry(data_root) -> Tuple[Dict[str, Dict[str, Any]], bool]:
    """Load ``coins_registry.json`` → ``(coin_types, default_spin_enabled)``."""
    if not data_root:
        return {}, True
    path = str((data_root / "coins_registry.json").resolve())
    if not os.path.isfile(path):
        return {}, True
    raw = _load_json(path) or {}
    types = raw.get("coinTypes")
    if not isinstance(types, dict):
        return {}, _coerce_spin_enabled(raw.get("spinEnabled"), default=True)
    out: Dict[str, Dict[str, Any]] = {}
    for k, v in types.items():
        if not isinstance(k, str) or not isinstance(v, dict):
            continue
        out[k.strip()] = dict(v)
    default_spin = _coerce_spin_enabled(raw.get("spinEnabled"), default=True)
    return out, default_spin


def _resolve_coin_name(
    leaf_name: str,
    registry: Dict[str, Dict[str, Any]],
) -> Optional[Tuple[str, str]]:
    """Resolve ``coin_*`` leaf name to ``(poi_id_hint, coin_type)``.

    Variant form only: ``coin_<poi_id_hint>_<coin_type>`` with a
    longest-suffix match against ``registry`` keys (``changing_table``
    wins over a shorter suffix).
    """
    if not leaf_name.startswith(_COIN_NAME_PREFIX):
        return None
    rest = leaf_name[len(_COIN_NAME_PREFIX):]
    if not rest:
        return None

    for ct in sorted(registry.keys(), key=len, reverse=True):
        suffix = "_" + ct
        if rest.endswith(suffix):
            prefix = rest[: -len(suffix)]
            if prefix:
                return prefix, ct

    return None


def _build_coin_icon_entry(
    leaf_name: str,
    *,
    data_root,
    scene,
    base_trigger: dict,
    approach_cfg: Optional[dict],
    pos_offset,
    registry: Dict[str, Dict[str, Any]],
    registry_spin_default: bool,
    entry_id: Optional[str] = None,
    metadata_override: Optional[dict] = None,
) -> Optional[dict]:
    """Build one coin ``icon`` entry (before :func:`expansion.expand_icon_entry`)."""
    if not leaf_name.startswith(_COIN_NAME_PREFIX):
        return None
    parsed = _resolve_coin_name(leaf_name, registry)
    if parsed is None:
        print(
            f"[interactions] coins: '{leaf_name}' does not match "
            f"coin_<poi_id>_<coin_type>, skipping (registry keys: {list(registry.keys())})"
        )
        return None
    poi_id, coin_type = parsed

    coin_def = registry.get(coin_type)
    if not coin_def:
        return None

    metadata = dict(metadata_override) if isinstance(metadata_override, dict) else {}
    poi_type = str(metadata.get("poiType") or "")
    display_name = str(metadata.get("display_name") or leaf_name)

    prim_path = usd_helpers.resolve_prim_path_from_config(
        {"type": "xform", "primName": leaf_name}
    ) or f"/World/{leaf_name}"

    asset_rel = str(coin_def.get("asset") or "").strip()
    spin_axis_raw = str(coin_def.get("spinAxis") or "z").lower().strip()
    spin_enabled = _coerce_spin_enabled(
        coin_def.get("spinEnabled"), default=registry_spin_default
    )
    if spin_axis_raw in ("none", "off"):
        spin_enabled = False
    spin_axis = spin_axis_raw if spin_axis_raw in ("x", "y", "z") else "z"
    if asset_rel and data_root:
        mr = coin_def.get("modelRotation")
        if isinstance(mr, (list, tuple)) and len(mr) >= 3:
            model_rotation = (float(mr[0]), float(mr[1]), float(mr[2]))
        else:
            model_rotation = (0.0, 90.0, 0.0)
        ms = coin_def.get("modelScale")
        if isinstance(ms, (int, float)):
            s = float(ms)
            model_scale = (s, s, s)
        elif isinstance(ms, (list, tuple)) and len(ms) >= 3:
            model_scale = (float(ms[0]), float(ms[1]), float(ms[2]))
        else:
            model_scale = (0.25, 0.25, 0.25)
        sess.attach_coin_payload(
            prim_path,
            asset_rel,
            data_root=data_root,
            model_rotation_xyz=model_rotation,
            model_scale_xyz=model_scale,
            spin_axis=spin_axis,
            spin_enabled=spin_enabled,
        )

    synth_id = str(entry_id or f"coin_{leaf_name}").strip() or f"coin_{leaf_name}"

    icon_entry: dict = {
        "id": synth_id,
        "label": display_name,
        "interactionType": "icon",
        "category": "interactive",
        "scene": scene,
        "position": {
            "type": "xform",
            "primName": leaf_name,
            "positionOffset": pos_offset,
        },
        "trigger": dict(base_trigger),
        "iconConfig": {
            "iconId": synth_id,
            "iconName": leaf_name,
            "mediaType": "coinPoi",
            "title": display_name,
            "iconImage": str(coin_def.get("labelIcon") or ""),
            "poiType": poi_type,
            "xformId": poi_id,
            "coinType": coin_type,
            "displayName": display_name,
            "labelIcon": str(coin_def.get("labelIcon") or ""),
            "spinAxis": spin_axis,
            "spinEnabled": spin_enabled,
            "metadata": metadata,
        },
    }
    if approach_cfg:
        icon_entry["approach"] = dict(approach_cfg)
    return icon_entry


def attach_registry_coin_at_prim(
    prim_path: str,
    coin_type: str,
    *,
    data_root,
) -> bool:
    """Attach a registry coin asset on a session-layer anchor (CMS dynamic coins)."""
    registry, registry_spin_default = _load_coin_registry(data_root)
    coin_def = registry.get(str(coin_type or "").strip())
    if not coin_def:
        return False

    asset_rel = str(coin_def.get("asset") or "").strip()
    if not asset_rel or not data_root:
        return False

    spin_axis_raw = str(coin_def.get("spinAxis") or "z").lower().strip()
    spin_enabled = _coerce_spin_enabled(
        coin_def.get("spinEnabled"), default=registry_spin_default
    )
    if spin_axis_raw in ("none", "off"):
        spin_enabled = False
    spin_axis = spin_axis_raw if spin_axis_raw in ("x", "y", "z") else "z"

    mr = coin_def.get("modelRotation")
    if isinstance(mr, (list, tuple)) and len(mr) >= 3:
        model_rotation = (float(mr[0]), float(mr[1]), float(mr[2]))
    else:
        model_rotation = (0.0, 90.0, 0.0)
    ms = coin_def.get("modelScale")
    if isinstance(ms, (int, float)):
        s = float(ms)
        model_scale = (s, s, s)
    elif isinstance(ms, (list, tuple)) and len(ms) >= 3:
        model_scale = (float(ms[0]), float(ms[1]), float(ms[2]))
    else:
        model_scale = (0.25, 0.25, 0.25)

    sess.attach_coin_payload(
        prim_path,
        asset_rel,
        data_root=data_root,
        model_rotation_xyz=model_rotation,
        model_scale_xyz=model_scale,
        spin_axis=spin_axis,
        spin_enabled=spin_enabled,
    )
    return True


def build_coin_cms_entry(
    placement_row: dict,
    *,
    template_entry: dict,
    data_root,
) -> Optional[dict]:
    """Normalize one CMS ``kind: coin`` row into an icon-shaped interaction point."""
    placement = placement_row.get("placement") or {}
    mode = str(placement.get("mode") or "anchor").strip().lower()
    if mode != "anchor":
        print(f"[interactions] cms coin: only anchor placement supported for id={placement_row.get('id')}")
        return None
    leaf_name = str(placement.get("anchorId") or placement.get("primName") or "").strip()
    if not leaf_name.startswith(_COIN_NAME_PREFIX):
        print(f"[interactions] cms coin: invalid anchorId '{leaf_name}' for id={placement_row.get('id')}")
        return None

    registry, registry_spin_default = _load_coin_registry(data_root)
    if not registry:
        print("[interactions] cms coin: coins_registry.json missing or empty")
        return None

    base_trigger = dict(template_entry.get("trigger") or {})
    trigger_override = placement_row.get("trigger")
    if isinstance(trigger_override, dict) and trigger_override:
        base_trigger = {**base_trigger, **trigger_override}

    approach_cfg = template_entry.get("approach")
    approach_override = placement_row.get("approach")
    if isinstance(approach_override, dict):
        approach_cfg = approach_override

    pos_offset = (template_entry.get("position") or {}).get("positionOffset")
    placement_offset = placement.get("offset")
    if isinstance(placement_offset, (list, tuple)) and len(placement_offset) >= 3:
        pos_offset = [float(placement_offset[0]), float(placement_offset[1]), float(placement_offset[2])]

    metadata_override = placement_row.get("metadata")
    pid = str(placement_row.get("id") or "").strip() or f"coin_{leaf_name}"

    icon_entry = _build_coin_icon_entry(
        leaf_name,
        data_root=data_root,
        scene=template_entry.get("scene"),
        base_trigger=base_trigger,
        approach_cfg=approach_cfg if isinstance(approach_cfg, dict) else None,
        pos_offset=pos_offset,
        registry=registry,
        registry_spin_default=registry_spin_default,
        entry_id=pid,
        metadata_override=metadata_override if isinstance(metadata_override, dict) else None,
    )
    if not icon_entry:
        return None

    icon_entry["_source"] = "cms"
    return icon_entry


def expand_coin_group_entry(
    pt: dict,
    *,
    data_root,
) -> List[dict]:
    """Expand a coin-flavored ``iconGroup`` template entry into per-coin points.

    Returns synthesised entries that flow through the standard parse loop
    (proximity speechBubble only). The coin USD asset is attached on the spot
    via session-layer payload.
    """
    pattern = str(pt.get("primNamePattern") or "").strip()
    if not pattern:
        return []

    # Comma-separated globs (e.g. ``coin_*,foo_*``) are merged de-duplicated by prim path.
    raw_patterns = [p.strip() for p in pattern.split(",") if p.strip()]
    seen_paths: set = set()
    matches: List[Tuple[str, str]] = []
    for p in raw_patterns:
        for prim_path, leaf_name in usd_helpers.find_xforms_by_glob(p):
            if prim_path in seen_paths:
                continue
            seen_paths.add(prim_path)
            matches.append((prim_path, leaf_name))
    if not matches:
        if usd_helpers.stage_has_world_children():
            print(f"[interactions] coin iconGroup '{pt.get('id')}': no Xforms match pattern '{pattern}'")
        return []

    registry, registry_spin_default = _load_coin_registry(data_root)
    if not registry:
        print("[interactions] coins: coins_registry.json missing or empty — coin xForms ignored")
        return []

    base_trigger = dict(pt.get("trigger") or {})
    if not base_trigger:
        base_trigger = {"type": "proximity", "radiusMeters": 3, "activation": "always"}

    approach_cfg = pt.get("approach")
    scene = pt.get("scene")
    pos_offset = (pt.get("position") or {}).get("positionOffset")

    expanded: List[dict] = []
    for _prim_path, leaf_name in matches:
        icon_entry = _build_coin_icon_entry(
            leaf_name,
            data_root=data_root,
            scene=scene,
            base_trigger=base_trigger,
            approach_cfg=approach_cfg if isinstance(approach_cfg, dict) else None,
            pos_offset=pos_offset,
            registry=registry,
            registry_spin_default=registry_spin_default,
        )
        if icon_entry:
            expanded.extend(exp.expand_icon_entry(icon_entry))

    return expanded
