"""POI coin (round-sign) iconGroup expansion.

Naming convention for coin xForms in ``coins_layer.usda``::

    coin_<poi_xform_id>_<coin_type>

Where ``poi_xform_id`` matches an ``xform_id`` declared in any of the
registered POI data files (``restroom_data.json``, ``quiet_zone_data.json``,
``exit_data.json``) and ``coin_type`` is a key in ``coins_registry.json``.

For each valid coin xForm the loader synthesises a single ``icon``-shaped
entry with ``iconConfig.mediaType = "coinPoi"``. The standard
:func:`expansion.expand_icon_entry` then auto-creates the click sub-point
that dispatches the ``coinPoi.open`` web action, and the entry is
registered in the icon registry so the existing ``nearestIcon`` tracker
drives the bottom-pill :file:`IconBubbleOverlay` (same UX as spatial-sound
and 360° video icons). The POI metadata travels inside ``iconConfig``
itself, so the click payload reaches the web side without an extra Kit
round-trip.

Side-effects: attaches the registry coin asset as a payload + invisible
``Cube "Collider"`` child on the coin xForm via the shared
:mod:`session_authoring` helpers — same path used by spatial-sound icons.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

from .... import usd_helpers
from . import expansion as exp
from . import session_authoring as sess


# Same map the POI route extension uses to load metadata files. Kept local
# so this loader does not import navmesh_route_extension.
_POI_DATA_FILES: Dict[str, str] = {
    "restroom": "restroom_data.json",
    "quiet_zone": "quiet_zone_data.json",
    "exit": "exit_data.json",
}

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


def _load_poi_index(
    data_root,
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, str]]:
    """Build a ``xform_id -> entry`` map and a ``xform_id -> poiType`` map."""
    entries: Dict[str, Dict[str, Any]] = {}
    types: Dict[str, str] = {}
    if not data_root:
        return entries, types
    for poi_type, filename in _POI_DATA_FILES.items():
        path = str((data_root / filename).resolve())
        if not os.path.isfile(path):
            continue
        raw = _load_json(path) or {}
        rows = raw.get("entries") if isinstance(raw, dict) else None
        if not isinstance(rows, list):
            rows = raw if isinstance(raw, list) else []
        for entry in rows:
            if not isinstance(entry, dict):
                continue
            xid = str(entry.get("xform_id") or "").strip()
            if not xid:
                continue
            entries[xid] = entry
            types[xid] = poi_type
    return entries, types


def _split_coin_name(
    leaf_name: str, known_xform_ids: List[str]
) -> Optional[Tuple[str, str]]:
    """Split ``coin_<poi_id>_<coin_type>`` into ``(poi_id, coin_type)``.

    POI ids may themselves contain underscores (``restroom_05``) so we match
    by **longest prefix** against the union of known POI xform ids.
    """
    if not leaf_name.startswith(_COIN_NAME_PREFIX):
        return None
    rest = leaf_name[len(_COIN_NAME_PREFIX):]
    for xid in known_xform_ids:
        prefix = f"{xid}_"
        if rest.startswith(prefix):
            coin_type = rest[len(prefix):]
            if coin_type:
                return xid, coin_type
    return None


def expand_coin_group_entry(
    pt: dict,
    *,
    data_root,
) -> List[dict]:
    """Expand a coin-flavored ``iconGroup`` template entry into per-coin points.

    Returns synthesised entries that flow through the standard parse loop
    (proximity speechBubble + click action). The coin USD asset is attached
    on the spot via session-layer payload.
    """
    pattern = str(pt.get("primNamePattern") or "").strip()
    if not pattern:
        return []

    matches = usd_helpers.find_xforms_by_glob(pattern)
    if not matches:
        if usd_helpers.stage_has_world_children():
            print(f"[interactions] coin iconGroup '{pt.get('id')}': no Xforms match pattern '{pattern}'")
        return []

    registry, registry_spin_default = _load_coin_registry(data_root)
    if not registry:
        print("[interactions] coins: coins_registry.json missing or empty — coin xForms ignored")
        return []

    poi_entries, poi_types = _load_poi_index(data_root)
    if not poi_entries:
        print("[interactions] coins: no POI data files found — coin xForms ignored")
        return []

    # Sort xform ids by length desc so longest-prefix wins for names like
    # `restroom_05_unisex` where `restroom_05` is the POI id.
    xform_ids_sorted = sorted(poi_entries.keys(), key=len, reverse=True)

    base_trigger = dict(pt.get("trigger") or {})
    if not base_trigger:
        base_trigger = {"type": "proximity", "radiusMeters": 4, "activation": "always"}

    approach_cfg = pt.get("approach")
    scene = pt.get("scene")
    pos_offset = (pt.get("position") or {}).get("positionOffset")

    expanded: List[dict] = []
    for prim_path, leaf_name in matches:
        # ``find_xforms_by_glob`` uses ``fnmatch``, which is case-insensitive on
        # Windows — ``coin_*`` falsely matches prims like ``Coin_inner`` under
        # authored coin assets. Only treat lowercase ``coin_`` anchors.
        if not leaf_name.startswith(_COIN_NAME_PREFIX):
            continue
        parsed = _split_coin_name(leaf_name, xform_ids_sorted)
        if parsed is None:
            print(
                f"[interactions] coins: '{leaf_name}' does not match "
                f"coin_<poi_id>_<coin_type> against any known POI id, skipping"
            )
            continue
        poi_id, coin_type = parsed

        entry = poi_entries.get(poi_id) or {}
        if entry.get("in_use") is False:
            continue
        coin_def = registry.get(coin_type)
        if not coin_def:
            print(
                f"[interactions] coins: '{leaf_name}' uses unknown coin_type "
                f"'{coin_type}' (registry keys: {list(registry.keys())}), skipping"
            )
            continue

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
            sess.attach_coin_payload(
                prim_path,
                asset_rel,
                data_root=data_root,
                model_rotation_xyz=model_rotation,
                spin_axis=spin_axis,
                spin_enabled=spin_enabled,
            )

        poi_type = poi_types.get(poi_id, "")
        display_name = str(entry.get("display_name") or leaf_name)
        synth_id = f"coin_{leaf_name}"

        # Single icon-flavored entry. `expand_icon_entry` (same module that
        # handles spatial sound / 360° video / video book icons) auto-adds
        # the click sub-point and dispatches `coinPoi.open` because of
        # `mediaType: "coinPoi"`. The full iconConfig becomes the click
        # payload, so all POI fields the info card needs travel through.
        icon_entry = {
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
                "metadata": dict(entry),
            },
        }
        if approach_cfg:
            icon_entry["approach"] = dict(approach_cfg)

        # Run through the standard icon auto-expansion so the click
        # sub-point + action dispatch are generated identically to
        # spatial-sound / 360° video / video-book icons.
        expanded.extend(exp.expand_icon_entry(icon_entry))

    return expanded
