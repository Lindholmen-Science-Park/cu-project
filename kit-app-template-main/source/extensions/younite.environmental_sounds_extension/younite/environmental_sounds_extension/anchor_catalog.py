"""Discover environmental_sound_node_* anchors and build v3 zone catalog."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

SOUNDS_TUNING_RELATIVE = ("source", "data", "environmental_sounds.json")
ANCHOR_PREFIX = "environmental_sound_node_"


def _group_id_prim_token(group_id: str) -> str:
    """Map JSON group id to the USD prim segment (hyphens → underscores)."""
    return str(group_id).replace("-", "_")


def _parse_anchor_name(name: str, known_group_ids: List[str]) -> Optional[Tuple[str, str]]:
    """Return (canonical group id, suffix) for an environmental_sound_node_* prim name."""
    if not name.startswith(ANCHOR_PREFIX):
        return None
    rest = name[len(ANCHOR_PREFIX) :]
    for group_id in sorted(known_group_ids, key=lambda g: len(_group_id_prim_token(g)), reverse=True):
        token = _group_id_prim_token(group_id)
        prefix = f"{token}_"
        if rest.startswith(prefix) and len(rest) > len(prefix):
            return group_id, rest[len(prefix) :]
    return None

DEFAULT_LISTENER_HEIGHT_M = 1.70
DEFAULT_LOS_MAX_RADIUS_M = 55.0
DEFAULT_FALLOFF_START_M = 6.0
DEFAULT_FALLOFF_END_M = 50.0
DEFAULT_Y_SLAB_PADDING_M = 1.75
DEFAULT_LOS_MISS_CLEAR_MAX_M = 20.0
DEFAULT_LATERAL_SKIP_DIST_M = 20.0
DEFAULT_CHECK_INTERVAL_SEC = 2.0

# Logged once per stretch with an empty CMS registry. Cleared when groups appear
# so the next empty selection can log again without a 2s retry spam.
_logged_no_cms_groups = False


def get_tuning_config_path() -> str:
    try:
        here = Path(__file__).resolve()
        probe = here
        for _ in range(12):
            if probe.name.lower() == "kit-app-template-main":
                candidate = probe.joinpath(*SOUNDS_TUNING_RELATIVE)
                if candidate.exists():
                    return str(candidate)
            if probe.name.lower() == "source":
                candidate = probe.joinpath(*SOUNDS_TUNING_RELATIVE[1:])
                if candidate.exists():
                    return str(candidate)
            if probe.parent == probe:
                break
            probe = probe.parent
    except Exception:
        pass
    return ""


def get_current_stage() -> Optional[object]:
    try:
        import omni.usd

        return omni.usd.get_context().get_stage()
    except Exception:
        return None


def _scene_candidates_from_stage(stage) -> Set[str]:
    out: Set[str] = set()
    if stage is None:
        return out
    try:
        root_id = str(stage.GetRootLayer().identifier or "")
        if root_id:
            stem = os.path.splitext(os.path.basename(root_id))[0]
            if stem:
                out.add(stem)
    except Exception:
        pass
    return out


def _matches_scene(scene_filter: Any, candidates: Set[str]) -> bool:
    if scene_filter is None:
        return True
    if not isinstance(scene_filter, list) or not scene_filter:
        return True
    if not candidates:
        return True
    allowed = {str(s) for s in scene_filter}
    return bool(candidates & allowed)


def _read_json(path: str) -> Optional[Dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except Exception as e:
        print(f"[environmental_sounds] failed to read {path}: {e}")
        return None


def _discover_anchors(stage, known_group_ids: List[str]) -> List[Tuple[str, str, str]]:
    """Return (prim_path, anchor_name, group_id)."""
    from pxr import Usd

    world = stage.GetPrimAtPath("/World")
    if not world or not world.IsValid():
        return []

    results: List[Tuple[str, str, str]] = []
    for prim in Usd.PrimRange(world):
        if not prim.IsValid() or prim.GetTypeName() != "Xform":
            continue
        name = prim.GetName()
        parsed = _parse_anchor_name(name, known_group_ids)
        if not parsed:
            continue
        group_id, _suffix = parsed
        results.append((str(prim.GetPath()), name, group_id))

    results.sort(key=lambda t: t[1])
    return results


def _anchor_suffix(anchor_name: str, known_group_ids: List[str]) -> str:
    parsed = _parse_anchor_name(anchor_name, known_group_ids)
    return parsed[1] if parsed else anchor_name


def _world_position(stage, prim_path: str) -> Optional[Tuple[float, float, float]]:
    from pxr import Gf, Usd, UsdGeom

    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return None
    xformable = UsdGeom.Xformable(prim)
    world_mtx = xformable.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    pos = Gf.Vec3d(world_mtx.ExtractTranslation())
    return float(pos[0]), float(pos[1]), float(pos[2])


def _load_tuning_config(stage) -> Optional[Dict[str, Any]]:
    """Load LOS tuning + listener height from ``environmental_sounds.json`` (no loop files)."""
    path = get_tuning_config_path()
    if not path:
        print("[environmental_sounds] environmental_sounds.json not found — disabled")
        return None
    raw = _read_json(path)
    if not raw:
        return None
    candidates = _scene_candidates_from_stage(stage)
    if not _matches_scene(raw.get("scene"), candidates):
        print(f"[environmental_sounds] sound config scene filter mismatch (candidates={candidates!r})")
        return None
    return raw


def _cms_sound_groups() -> Dict[str, Any]:
    try:
        from younite.cms_extension.cms_environmental_sounds_registry import (
            get_cms_environmental_sound_groups,
        )

        return get_cms_environmental_sound_groups()
    except Exception:
        return {}


def _float_setting(raw: Dict[str, Any], key: str, default: float) -> float:
    try:
        return float(raw.get(key, default))
    except (TypeError, ValueError):
        return default


def build_zone_catalog(stage) -> Optional[Dict[str, Any]]:
    """Build enabled v3 catalog from stage anchors + CMS event environmentalSound rows."""
    global _logged_no_cms_groups

    raw = _load_tuning_config(stage)
    if not raw:
        return None

    sounds: Dict[str, Any] = _cms_sound_groups()
    if not sounds:
        if not _logged_no_cms_groups:
            print("[environmental_sounds] no CMS environmentalSound groups — disabled")
            _logged_no_cms_groups = True
        return None
    _logged_no_cms_groups = False

    known_group_ids = list(sounds.keys())
    anchors = _discover_anchors(stage, known_group_ids) if stage else []
    if not anchors:
        print("[environmental_sounds] no environmental_sound_node_* anchors under /World — disabled")
        return None

    pending: Dict[str, List[Dict[str, Any]]] = {}
    for prim_path, anchor_name, group_id in anchors:
        sound_entry = sounds.get(group_id)
        if not isinstance(sound_entry, dict):
            continue
        if not str(sound_entry.get("file", "")).strip():
            continue
        world_pos = _world_position(stage, prim_path)
        if world_pos is None:
            continue
        pending.setdefault(group_id, []).append(
            {
                "id": _anchor_suffix(anchor_name, known_group_ids),
                "primPath": prim_path,
                "position": [world_pos[0], world_pos[1], world_pos[2]],
            }
        )

    zones: List[Dict[str, Any]] = []
    for group_id in sorted(pending.keys()):
        anchor_list = pending.get(group_id) or []
        if not anchor_list:
            continue
        sound_entry = sounds.get(group_id) or {}
        file_val = str(sound_entry.get("file", "")).strip()
        if not file_val:
            continue
        zones.append(
            {
                "id": group_id,
                "file": file_val,
                "volume": float(sound_entry.get("volume", 1.0)),
                "anchors": anchor_list,
            }
        )

    if not zones:
        print("[environmental_sounds] no valid zone groups after anchor discovery — disabled")
        return None

    los = raw.get("los") if isinstance(raw.get("los"), dict) else {}
    return {
        "enabled": True,
        "schemaVersion": 3,
        "listenerHeightM": _float_setting(raw, "listenerHeightM", DEFAULT_LISTENER_HEIGHT_M),
        "checkIntervalSec": _float_setting(los, "checkIntervalSec", DEFAULT_CHECK_INTERVAL_SEC),
        "losMaxRadiusM": _float_setting(los, "losMaxRadiusM", DEFAULT_LOS_MAX_RADIUS_M),
        "falloffStartM": _float_setting(los, "falloffStartM", DEFAULT_FALLOFF_START_M),
        "falloffEndM": _float_setting(los, "falloffEndM", DEFAULT_FALLOFF_END_M),
        "ySlabPaddingM": _float_setting(los, "ySlabPaddingM", DEFAULT_Y_SLAB_PADDING_M),
        "losMissClearMaxM": _float_setting(los, "losMissClearMaxM", DEFAULT_LOS_MISS_CLEAR_MAX_M),
        "losLateralSkipDistM": _float_setting(
            los, "losLateralSkipDistM", DEFAULT_LATERAL_SKIP_DIST_M
        ),
        "zones": zones,
    }


def log_published_catalog(config: Optional[Dict[str, Any]], reason: str) -> None:
    if not config or not config.get("enabled"):
        print(f"[environmental_sounds] disabled (reason={reason})")
        return
    zone_list = config.get("zones") or []
    anchor_count = sum(len(z.get("anchors") or []) for z in zone_list if isinstance(z, dict))
    print(
        f"[environmental_sounds] catalog published — {len(zone_list)} group(s), "
        f"{anchor_count} anchor(s) (reason={reason})"
    )
    for zone in zone_list:
        if not isinstance(zone, dict):
            continue
        zid = zone.get("id", "?")
        zfile = zone.get("file", "?")
        n = len(zone.get("anchors") or [])
        print(f"[environmental_sounds]   {zid} -> {zfile} ({n} anchor(s))")
