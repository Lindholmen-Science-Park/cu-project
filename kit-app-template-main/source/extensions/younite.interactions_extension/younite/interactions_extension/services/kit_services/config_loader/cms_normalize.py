"""Normalize CMS manifest placements into ``interactionPoints`` rows."""
from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import coins_loader
from . import legacy_media


def load_kind_defaults(data_root: Optional[Path]) -> Dict[str, dict]:
    if not data_root:
        return {}
    path = data_root / "interactions" / "kind_defaults.json"
    if not path.is_file():
        return {}
    try:
        import json

        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f) or {}
        kinds = raw.get("kinds") or {}
        return kinds if isinstance(kinds, dict) else {}
    except Exception:
        return {}


def _pick_locale_string(value: Any, locale_default: str) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        loc = str(locale_default or "en").strip() or "en"
        for key in (loc, "en"):
            v = value.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
        for v in value.values():
            if isinstance(v, str) and v.strip():
                return v.strip()
    return ""


def _scene_list(scene_id: str) -> Any:
    sid = str(scene_id or "main_scene").strip() or "main_scene"
    if sid == "main_scene":
        return ["main_scene", "main_scene_light"]
    return sid


CMS_PLACEMENTS_ROOT = "/World/CmsPlacements"


def cms_dynamic_prim_path(placement_id: str) -> str:
    """Stable session-layer Xform path for a CMS placement row (no scene anchor)."""
    safe = re.sub(r"[^A-Za-z0-9_]", "_", str(placement_id or "").strip())
    safe = safe.strip("_") or "placement"
    return f"{CMS_PLACEMENTS_ROOT}/{safe}"


def _parse_euler_deg(placement: dict) -> Optional[Tuple[float, float, float]]:
    rot = placement.get("rotationEulerDeg")
    if rot is None:
        rot = placement.get("rotation")
    if not isinstance(rot, (list, tuple)) or len(rot) < 3:
        return None
    return (float(rot[0]), float(rot[1]), float(rot[2]))


def _resolve_position(placement: dict, *, placement_id: str = "") -> Optional[dict]:
    if not isinstance(placement, dict):
        return None
    mode = str(placement.get("mode") or "anchor").strip().lower()
    offset = placement.get("offset")
    if not isinstance(offset, (list, tuple)) or len(offset) < 3:
        offset = None

    if mode == "anchor":
        anchor_id = str(placement.get("anchorId") or placement.get("primName") or "").strip()
        if not anchor_id:
            return None
        pos: dict = {"type": "xform", "primName": anchor_id}
        if offset is not None:
            pos["positionOffset"] = [float(offset[0]), float(offset[1]), float(offset[2])]
        return pos

    if mode in ("transform", "world"):
        coords = placement.get("position") or placement.get("coordinates")
        if not isinstance(coords, (list, tuple)) or len(coords) < 3:
            return None
        pid = str(placement_id or "").strip()
        if not pid:
            return None
        pos: dict = {
            "type": "xform",
            "primPath": cms_dynamic_prim_path(pid),
            "_cmsDynamicPlacement": True,
            "coordinates": [float(coords[0]), float(coords[1]), float(coords[2])],
        }
        rot = _parse_euler_deg(placement)
        if rot is not None:
            pos["rotationEulerDeg"] = [rot[0], rot[1], rot[2]]
        if offset is not None:
            pos["positionOffset"] = [float(offset[0]), float(offset[1]), float(offset[2])]
        return pos

    if mode == "geo":
        lat = placement.get("latitude")
        lon = placement.get("longitude")
        if lat is None or lon is None:
            return None
        try:
            height = float(placement.get("height") or 0.0)
        except (TypeError, ValueError):
            height = 0.0
        snap = bool(placement.get("snapToGround", True))
        try:
            from younite.usd_viewer_stage_core_extension import latlon_to_scene_xyz_for_teleport

            x, y, z = latlon_to_scene_xyz_for_teleport(
                float(lat), float(lon), height, snap_to_ground=snap,
            )
            pid = str(placement_id or "").strip()
            if not pid:
                return None
            pos = {
                "type": "xform",
                "primPath": cms_dynamic_prim_path(pid),
                "_cmsDynamicPlacement": True,
                "coordinates": [float(x), float(y), float(z)],
            }
            rot = _parse_euler_deg(placement)
            if rot is not None:
                pos["rotationEulerDeg"] = [rot[0], rot[1], rot[2]]
            if offset is not None:
                pos["positionOffset"] = [float(offset[0]), float(offset[1]), float(offset[2])]
            return pos
        except Exception as exc:
            print(f"[interactions] cms geo placement failed: {exc}")
            return None

    return None


def _apply_cms_media(
    icon_cfg: dict,
    media: dict,
    *,
    placement_row: dict,
    data_root: Optional[Path],
) -> bool:
    """Fill iconConfig media fields. Return False if spatial/360 row cannot resolve any file."""
    mt = str(icon_cfg.get("mediaType") or "")
    placement = placement_row.get("placement") or {}
    anchor_id = legacy_media.anchor_id_from_placement(placement)
    if not anchor_id:
        # Transform/geo rows: resolve NN_* media from row id (e.g. icon_spatial_sound_01 → 01).
        anchor_id = str(placement_row.get("id") or "").strip()
    inherit = bool(media.get("inheritEngineMedia"))

    if mt == "spatialSound":
        url = str(media.get("soundUrl") or "").strip()
        if inherit or not url or legacy_media.is_placeholder_media_url(url):
            url = legacy_media.resolve_sound_for_anchor(anchor_id, data_root=data_root) or ""
        if url:
            icon_cfg["soundUrl"] = url
        captions = str(media.get("captionsUrl") or "").strip()
        if inherit or not captions or legacy_media.is_placeholder_media_url(captions):
            captions = legacy_media.resolve_captions_for_anchor(anchor_id, data_root=data_root) or ""
        if captions:
            icon_cfg["captionsUrl"] = captions
        return bool(icon_cfg.get("soundUrl"))

    if mt == "video360":
        url = str(media.get("videoUrl") or "").strip()
        if inherit or not url or legacy_media.is_placeholder_media_url(url):
            url = legacy_media.resolve_video_for_anchor(anchor_id, data_root=data_root) or ""
        if url:
            icon_cfg["videoUrl"] = url
        captions = str(media.get("captionsUrl") or "").strip()
        if inherit or not captions or legacy_media.is_placeholder_media_url(captions):
            captions = (
                legacy_media.resolve_captions_for_video_anchor(anchor_id, data_root=data_root) or ""
            )
        if captions:
            icon_cfg["captionsUrl"] = captions
        return bool(icon_cfg.get("videoUrl"))

    if mt == "videobook":
        url = str(media.get("videoUrl") or "").strip()
        if url:
            icon_cfg["videoUrl"] = url
        captions = str(media.get("captionsUrl") or "").strip()
        if inherit or not captions or legacy_media.is_placeholder_media_url(captions):
            captions = (
                legacy_media.resolve_captions_for_video_basename(url, data_root=data_root) or ""
            )
        if captions:
            icon_cfg["captionsUrl"] = captions
        if isinstance(media.get("chapters"), list):
            icon_cfg["chapters"] = _normalize_chapter_list(media["chapters"])
        return bool(icon_cfg.get("videoUrl"))

    if media.get("captionsUrl"):
        icon_cfg["captionsUrl"] = str(media["captionsUrl"])
    return True


def _normalize_chapter_list(chapters: list) -> List[dict]:
    out: List[dict] = []
    for ch in chapters:
        if not isinstance(ch, dict):
            continue
        cid = str(ch.get("id") or "").strip()
        if not cid:
            continue
        try:
            ts = float(ch.get("timestampSeconds") or 0.0)
        except (TypeError, ValueError):
            ts = 0.0
        row: dict = {"id": cid, "timestampSeconds": ts}
        label = ch.get("label")
        if _is_locale_map(label):
            row["label"] = dict(label)
        elif label is not None:
            row["label"] = str(label)
        out.append(row)
    return out


def _is_locale_map(value: Any) -> bool:
    """True when ``value`` is a CMS inline locale object (not a nested i18n key map)."""
    if not isinstance(value, dict) or not value:
        return False
    keys = {str(k).lower() for k in value.keys()}
    return bool(keys & {"en", "sv", "fr", "es", "de", "no", "da", "fi"})


def _apply_strings_to_icon_config(icon_cfg: dict, strings: dict, locale_default: str) -> None:
    if not isinstance(strings, dict):
        return
    for key in ("title", "soundTitle", "videoTitle", "greeting", "subtitle"):
        if key not in strings:
            continue
        raw = strings.get(key)
        # Keep full locale maps for the web — UI language is chosen in the browser.
        if _is_locale_map(raw):
            icon_cfg[key] = dict(raw)
            continue
        picked = _pick_locale_string(raw, locale_default)
        if picked:
            icon_cfg[key] = picked


def normalize_placement(
    placement_row: dict,
    *,
    kind_defaults: Dict[str, dict],
    locale_default: str,
    scene_id: str,
    data_root: Optional[Path] = None,
) -> Optional[dict]:
    if not isinstance(placement_row, dict):
        return None
    if placement_row.get("enabled") is False:
        return None

    kind = str(placement_row.get("kind") or "").strip()
    if not kind:
        return None
    template = kind_defaults.get(kind)
    if not template:
        print(f"[interactions] cms: unknown kind '{kind}' for id={placement_row.get('id')}")
        return None

    if kind == "coin":
        coin_entry = coins_loader.build_coin_cms_entry(
            placement_row,
            template_entry=copy.deepcopy(template),
            data_root=data_root,
        )
        if not coin_entry:
            return None
        presentation = placement_row.get("presentation") or {}
        strings = presentation.get("strings") if isinstance(presentation, dict) else None
        icon_cfg = coin_entry.get("iconConfig")
        if isinstance(icon_cfg, dict) and isinstance(strings, dict):
            _apply_strings_to_icon_config(icon_cfg, strings, locale_default)
        return coin_entry

    pid = str(placement_row.get("id") or "").strip()
    if not pid:
        return None

    pos = _resolve_position(placement_row.get("placement") or {}, placement_id=pid)
    if pos is None:
        print(f"[interactions] cms: invalid placement for id={placement_row.get('id')}")
        return None

    entry = copy.deepcopy(template)
    entry["id"] = pid
    entry["scene"] = _scene_list(scene_id)
    entry["position"] = pos
    entry["_source"] = "cms"

    trigger_override = placement_row.get("trigger")
    if isinstance(trigger_override, dict) and trigger_override:
        entry["trigger"] = {**(entry.get("trigger") or {}), **trigger_override}

    approach_override = placement_row.get("approach")
    if isinstance(approach_override, dict):
        entry["approach"] = approach_override

    icon_cfg = entry.get("iconConfig")
    media = placement_row.get("media")
    if isinstance(icon_cfg, dict):
        mt = str(icon_cfg.get("mediaType") or "")
        media_dict = media if isinstance(media, dict) else {}
        if mt in ("spatialSound", "video360"):
            if not _apply_cms_media(
                icon_cfg,
                media_dict,
                placement_row=placement_row,
                data_root=data_root,
            ):
                print(
                    f"[interactions] cms: skipping '{pid}' — no media file for anchor "
                    f"(add NN_* under nucleus or set media.soundUrl / videoUrl)"
                )
                return None
        elif mt == "videobook":
            if not _apply_cms_media(
                icon_cfg,
                media_dict,
                placement_row=placement_row,
                data_root=data_root,
            ):
                print(
                    f"[interactions] cms: skipping '{pid}' — videobook needs media.videoUrl"
                )
                return None
        elif isinstance(media, dict) and media:
            _apply_cms_media(
                icon_cfg,
                media_dict,
                placement_row=placement_row,
                data_root=data_root,
            )

    presentation = placement_row.get("presentation") or {}
    strings = presentation.get("strings") if isinstance(presentation, dict) else None
    if isinstance(icon_cfg, dict) and isinstance(strings, dict):
        _apply_strings_to_icon_config(icon_cfg, strings, locale_default)

    metadata = placement_row.get("metadata")
    if isinstance(metadata, dict) and isinstance(icon_cfg, dict):
        icon_cfg["metadata"] = metadata

    return entry


def _parse_manifest_body(
    manifest: Any,
    *,
    content_pack_id: str,
) -> tuple[List[Any], str, str]:
    """Extract placement rows + optional overrides from a CMS API/file payload.

    Accepted shapes (theme / pack id comes from the Kit request, not the body):

    - ``[ {...}, ... ]`` — API returns the item array only (preferred).
    - ``{ "data": [ ... ] }`` — same array, explicit wrapper (CMS field name).
    - ``{ "placements": [ ... ] }`` — legacy alias for ``data`` (dev files only).
    - ``{ "contentPackId", "sceneId", "localeDefault", "data" }`` — optional file envelope;
      ``contentPackId`` is only validated when present (filename / API path already selects the pack).
    """
    active_pack = str(content_pack_id or "horseshow").strip() or "horseshow"
    locale_default = "en"
    scene_id = "main_scene"
    rows: List[Any] = []

    if isinstance(manifest, list):
        rows = manifest
    elif isinstance(manifest, dict):
        manifest_pack = str(manifest.get("contentPackId") or "").strip()
        if manifest_pack and manifest_pack != active_pack:
            return [], locale_default, scene_id
        locale_default = str(manifest.get("localeDefault") or "en").strip() or "en"
        scene_id = str(manifest.get("sceneId") or "main_scene").strip() or "main_scene"
        rows = manifest.get("data") or manifest.get("placements") or []
    else:
        return [], locale_default, scene_id

    return rows, locale_default, scene_id


def normalize_manifest_placements(
    manifest: Any,
    *,
    data_root: Optional[Path],
    content_pack_id: str,
) -> List[dict]:
    """Return interaction point dicts from a CMS payload (API JSON or dev file)."""
    rows, locale_default, scene_id = _parse_manifest_body(
        manifest, content_pack_id=content_pack_id,
    )
    kinds = load_kind_defaults(data_root)

    out: List[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        pt = normalize_placement(
            row,
            kind_defaults=kinds,
            locale_default=locale_default,
            scene_id=scene_id,
            data_root=data_root,
        )
        if pt:
            out.append(pt)
    return out
