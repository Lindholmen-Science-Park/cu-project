"""Normalize CMS manifest placements into ``interactionPoints`` rows."""
from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import coins_loader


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
# PhysX pick cubes live here — decoupled from payload-orchestrator hide/show on placements.
CMS_PICK_COLLIDERS_ROOT = "/World/CmsPickColliders"


def cms_pick_anchor_path(placement_prim_path: str) -> str:
    """Session pick anchor for a CMS placement (sibling tree, not under payload)."""
    name = str(placement_prim_path or "").strip().rstrip("/").rsplit("/", 1)[-1]
    if not name:
        return ""
    return f"{CMS_PICK_COLLIDERS_ROOT}/{name}"


def cms_placement_path_from_any(prim_path: str) -> str:
    """Map placement, pick-anchor, or pick-collider path → ``CmsPlacements/{id}``."""
    path = str(prim_path or "").strip().rstrip("/")
    if not path:
        return ""
    if path.endswith("/Collider"):
        path = path[: -len("/Collider")]
    if path.startswith(CMS_PICK_COLLIDERS_ROOT):
        name = path.rsplit("/", 1)[-1]
        if name:
            return f"{CMS_PLACEMENTS_ROOT}/{name}"
    return path


def cms_pick_collider_path_for_placement(placement_prim_path: str) -> str:
    """PhysX pick cube for a CMS placement (``CmsPickColliders/{id}/Collider``)."""
    pick_anchor = cms_pick_anchor_path(placement_prim_path)
    if not pick_anchor:
        return ""
    return f"{pick_anchor}/Collider"


def cms_dynamic_prim_path(placement_id: str) -> str:
    """Stable session-layer Xform path for a CMS placement row (no scene anchor)."""
    safe = re.sub(r"[^A-Za-z0-9_]", "_", str(placement_id or "").strip())
    safe = safe.strip("_") or "placement"
    # USD prim names must not start with a digit — CMS UUIDs often do.
    if safe[0].isdigit():
        safe = f"cms_{safe}"
    return f"{CMS_PLACEMENTS_ROOT}/{safe}"


def cms_dynamic_child_prim_path(parent_id: str, child_suffix: str) -> str:
    """Session-layer child Xform under a CMS placement row (e.g. per-icon coins)."""
    parent = cms_dynamic_prim_path(parent_id)
    safe = re.sub(r"[^A-Za-z0-9_]", "_", str(child_suffix or "").strip())
    safe = safe.strip("_") or "child"
    if safe[0].isdigit():
        safe = f"cms_{safe}"
    return f"{parent}/{safe}"


def _parse_euler_deg(placement: dict) -> Optional[Tuple[float, float, float]]:
    rot = placement.get("rotationEulerDeg")
    if rot is None:
        rot = placement.get("rotation")
    if not isinstance(rot, (list, tuple)) or len(rot) < 3:
        return None
    return (float(rot[0]), float(rot[1]), float(rot[2]))


def _latlon_height_from_geo_placement(placement: dict) -> Optional[Tuple[float, float, float]]:
    """Legacy flat WGS84 latitude/longitude on a geo placement."""
    lat = placement.get("latitude")
    lon = placement.get("longitude")
    if lat is None or lon is None:
        return None
    try:
        h = float(placement.get("height") if placement.get("height") is not None else 0.0)
    except (TypeError, ValueError):
        h = 0.0
    return float(lat), float(lon), h


def _is_wgs_crs(crs: str) -> bool:
    c = str(crs or "").upper()
    return "4326" in c or c in ("WGS84", "GOOGLE")


def _latlon_height_from_geo_block(geo: dict) -> Optional[Tuple[float, float, float]]:
    """WGS84 lat/lon/height from a CRS ``geo`` block."""
    if not isinstance(geo, dict):
        return None
    coords = geo.get("coordinates")
    if not isinstance(coords, (list, tuple)) or len(coords) < 2:
        return None
    axis = str(geo.get("axisOrder") or "lonLatHeight").lower().replace("_", "")
    if axis in ("latlonheight", "latlon"):
        lat, lon = float(coords[0]), float(coords[1])
    else:
        lon, lat = float(coords[0]), float(coords[1])
    height = float(coords[2]) if len(coords) >= 3 else 0.0
    return lat, lon, height


def _geo_dict_from_placement(placement: dict) -> Optional[dict]:
    """CRS block from flat placement or legacy nested ``geo`` / ``mode: geo``."""
    if not isinstance(placement, dict):
        return None
    if placement.get("crs") and placement.get("coordinates"):
        return {
            "crs": placement["crs"],
            "coordinates": placement["coordinates"],
            "axisOrder": placement.get("axisOrder"),
        }
    nested = placement.get("geo")
    if isinstance(nested, dict) and nested.get("crs") and nested.get("coordinates"):
        return nested
    return None


def _snap_to_ground_default(placement: dict, coord_count: int) -> bool:
    """2 coords (no height) → snap by default; 3 coords → use height as-is."""
    if "snapToGround" in placement:
        return bool(placement.get("snapToGround"))
    return coord_count < 3


def _world_xyz_from_crs_placement(placement: dict, geo: dict) -> Optional[Tuple[float, float, float]]:
    """Composed-world XYZ from a CRS placement (any CRS via goteverse_geo)."""
    coords = geo.get("coordinates")
    if not isinstance(coords, (list, tuple)) or len(coords) < 2:
        return None

    coord_count = len(coords)
    snap = _snap_to_ground_default(placement, coord_count)

    if _is_wgs_crs(str(geo.get("crs"))) and snap and coord_count < 3:
        parsed = _latlon_height_from_geo_block(geo)
        if parsed is not None:
            try:
                from younite.usd_viewer_stage_core_extension import latlon_to_scene_xyz_for_teleport

                lat, lon, _h = parsed
                return latlon_to_scene_xyz_for_teleport(lat, lon, 0.0, snap_to_ground=True)
            except Exception:
                pass

    try:
        from younite.usd_viewer_stage_core_extension import convert_geo_payload_to_results

        result = convert_geo_payload_to_results(geo, include_runtime_usd=True)
        world = result.get("usdWorld") if isinstance(result, dict) else None
        if not isinstance(world, dict):
            return None
        x, y, z = float(world["x"]), float(world["y"]), float(world["z"])
        if snap and coord_count < 3:
            from younite.usd_viewer_stage_core_extension.services.core_services.geo_teleport_transform import (
                snap_geo_scene_position_to_ground,
            )

            return snap_geo_scene_position_to_ground(x, y, z, quiet=True)
        return x, y, z
    except Exception as exc:
        print(f"[interactions] cms CRS placement convert failed: {exc}")
    return None


def _resolve_position(placement: dict, *, placement_id: str = "") -> Optional[dict]:
    if not isinstance(placement, dict):
        return None
    offset = placement.get("offset")
    if not isinstance(offset, (list, tuple)) or len(offset) < 3:
        offset = None

    geo = _geo_dict_from_placement(placement)
    if geo is not None:
        world = _world_xyz_from_crs_placement(placement, geo)
        if world is None:
            parsed = _latlon_height_from_geo_placement(placement)
            if parsed is not None:
                lat, lon, height = parsed
                snap = _snap_to_ground_default(placement, 2)
                try:
                    from younite.usd_viewer_stage_core_extension import latlon_to_scene_xyz_for_teleport

                    world = latlon_to_scene_xyz_for_teleport(
                        float(lat), float(lon), height, snap_to_ground=snap,
                    )
                except Exception as exc:
                    print(f"[interactions] cms geo placement failed: {exc}")
                    return None
            else:
                return None
        x, y, z = world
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

    mode = str(placement.get("mode") or "").strip().lower()
    if not mode:
        coords = placement.get("position") or placement.get("coordinates")
        if isinstance(coords, (list, tuple)) and len(coords) >= 3:
            mode = "transform"
        else:
            return None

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

    return None


def _resolve_captions_from_media(media: dict) -> Any:
    """Return captions URL string, locale map, or omit when CMS sent empty placeholders."""
    raw = media.get("captionsUrl")
    if raw is None:
        raw = media.get("captionUrl")
    if _is_locale_map(raw):
        cleaned = {
            str(k).lower(): str(v).strip()
            for k, v in raw.items()
            if isinstance(v, str) and str(v).strip()
        }
        return cleaned if cleaned else None
    if isinstance(raw, str):
        text = raw.strip()
        return text if text else None
    return None


def _apply_cms_media(icon_cfg: dict, media: dict) -> bool:
    """Fill iconConfig media fields from explicit CMS URLs (post-adapter / signed)."""
    mt = str(icon_cfg.get("mediaType") or "")

    if mt == "spatialSound":
        url = str(media.get("soundUrl") or "").strip()
        if url:
            icon_cfg["soundUrl"] = url
        captions = _resolve_captions_from_media(media)
        if captions:
            icon_cfg["captionsUrl"] = captions
        return bool(icon_cfg.get("soundUrl"))

    if mt == "video360":
        url = str(media.get("videoUrl") or "").strip()
        if url:
            icon_cfg["videoUrl"] = url
        captions = _resolve_captions_from_media(media)
        if captions:
            icon_cfg["captionsUrl"] = captions
        return bool(icon_cfg.get("videoUrl"))

    if mt == "videobook":
        url = str(media.get("videoUrl") or "").strip()
        if url:
            icon_cfg["videoUrl"] = url
        captions = _resolve_captions_from_media(media)
        if isinstance(captions, dict):
            icon_cfg["captionsUrl"] = dict(captions)
        elif isinstance(captions, str) and captions:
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
            if not _apply_cms_media(icon_cfg, media_dict):
                print(
                    f"[interactions] cms: skipping '{pid}' — missing resolvable media URL "
                    f"(set media.mediaUrl on the CMS row)"
                )
                return None
        elif mt == "videobook":
            if not _apply_cms_media(icon_cfg, media_dict):
                print(
                    f"[interactions] cms: skipping '{pid}' — videobook needs media.videoUrl"
                )
                return None
        elif isinstance(media, dict) and media:
            _apply_cms_media(icon_cfg, media_dict)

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
    - ``{ "placements": [ ... ] }`` — alias for ``data`` (some API envelopes).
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
    from younite.cms_extension.cms_environmental_sounds_loader import sync_cms_environmental_sounds_from_rows
    from younite.cms_extension.emergency_exit_registry import clear_cms_emergency_exits
    from younite.cms_extension.kiosk_registry import clear_cms_kiosks
    from younite.cms_extension.quiet_area_registry import clear_cms_quiet_areas
    from younite.cms_extension.elevator_registry import clear_cms_elevators
    from younite.cms_extension.ticket_office_registry import clear_cms_ticket_offices
    from younite.cms_extension.toilet_registry import clear_cms_toilets
    from .avatar_loader import build_avatar_cms_batch
    from .cms_npc_registry import clear_cms_npc_prims
    from .elevator_loader import build_elevator_cms_batch
    from .emergency_exit_loader import build_emergency_exit_cms_batch
    from .kiosk_loader import build_kiosk_cms_batch
    from .quiet_area_loader import build_quiet_area_cms_batch
    from .ticket_office_loader import build_ticket_office_cms_batch
    from .toilet_loader import build_toilet_cms_batch

    rows, locale_default, scene_id = _parse_manifest_body(
        manifest, content_pack_id=content_pack_id,
    )
    kinds = load_kind_defaults(data_root)

    clear_cms_toilets()
    clear_cms_quiet_areas()
    clear_cms_emergency_exits()
    clear_cms_kiosks()
    clear_cms_ticket_offices()
    clear_cms_elevators()
    sync_cms_environmental_sounds_from_rows(rows)
    out: List[dict] = []

    toilet_template = kinds.get("toilet")
    toilet_rows = [
        row for row in rows
        if isinstance(row, dict) and str(row.get("kind") or "").strip() == "toilet"
    ]
    if toilet_template and toilet_rows:
        out.extend(
            build_toilet_cms_batch(
                toilet_rows,
                template_entry=copy.deepcopy(toilet_template),
                data_root=data_root,
                scene_id=scene_id,
            )
        )

    quiet_template = kinds.get("quietArea")
    quiet_rows = [
        row for row in rows
        if isinstance(row, dict) and str(row.get("kind") or "").strip() == "quietArea"
    ]
    if quiet_rows:
        out.extend(
            build_quiet_area_cms_batch(
                quiet_rows,
                template_entry=copy.deepcopy(quiet_template) if quiet_template else None,
                data_root=data_root,
                scene_id=scene_id,
            )
        )

    emergency_exit_template = kinds.get("emergencyExit")
    emergency_exit_rows = [
        row for row in rows
        if isinstance(row, dict) and str(row.get("kind") or "").strip() == "emergencyExit"
    ]
    if emergency_exit_template and emergency_exit_rows:
        out.extend(
            build_emergency_exit_cms_batch(
                emergency_exit_rows,
                template_entry=copy.deepcopy(emergency_exit_template),
                data_root=data_root,
                scene_id=scene_id,
            )
        )

    kiosk_template = kinds.get("kiosk")
    kiosk_rows = [
        row for row in rows
        if isinstance(row, dict) and str(row.get("kind") or "").strip() == "kiosk"
    ]
    if kiosk_template and kiosk_rows:
        out.extend(
            build_kiosk_cms_batch(
                kiosk_rows,
                template_entry=copy.deepcopy(kiosk_template),
                data_root=data_root,
                scene_id=scene_id,
            )
        )

    ticket_office_template = kinds.get("ticketOffice")
    ticket_office_rows = [
        row for row in rows
        if isinstance(row, dict) and str(row.get("kind") or "").strip() == "ticketOffice"
    ]
    if ticket_office_template and ticket_office_rows:
        out.extend(
            build_ticket_office_cms_batch(
                ticket_office_rows,
                template_entry=copy.deepcopy(ticket_office_template),
                data_root=data_root,
                scene_id=scene_id,
            )
        )

    elevator_template = kinds.get("elevator")
    elevator_rows = [
        row for row in rows
        if isinstance(row, dict) and str(row.get("kind") or "").strip() == "elevator"
    ]
    if elevator_template and elevator_rows:
        out.extend(
            build_elevator_cms_batch(
                elevator_rows,
                template_entry=copy.deepcopy(elevator_template),
                data_root=data_root,
                scene_id=scene_id,
            )
        )

    avatar_template = kinds.get("avatar")
    avatar_rows = [
        row for row in rows
        if isinstance(row, dict) and str(row.get("kind") or "").strip() == "avatar"
    ]
    clear_cms_npc_prims()
    if avatar_rows:
        out.extend(
            build_avatar_cms_batch(
                avatar_rows,
                template_entry=copy.deepcopy(avatar_template) if avatar_template else None,
                data_root=data_root,
                scene_id=scene_id,
            )
        )

    for row in rows:
        if not isinstance(row, dict):
            continue
        kind = str(row.get("kind") or "").strip()
        if kind in (
            "toilet",
            "quietArea",
            "emergencyExit",
            "kiosk",
            "ticketOffice",
            "elevator",
            "environmentalSound",
            "avatar",
        ):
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
