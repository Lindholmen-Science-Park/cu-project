"""Toggle composed event-scene payload roots when a CMS event is selected."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Set

from .cms_api.catalog import CatalogEntry, pick_display_name

_SOURCE = "cms:event_scene"
_REGISTRY_FILENAME = "event_scene_layers.json"
_last_active_keys: Set[str] = set()
_logged_missing_assets: Set[str] = set()


def _find_data_dir() -> Optional[str]:
    from pathlib import Path

    probe = Path(__file__).resolve().parent
    for _ in range(14):
        for sub in ("data", os.path.join("source", "data")):
            candidate = probe / sub / _REGISTRY_FILENAME
            if candidate.is_file():
                return str((probe / sub).resolve())
        if probe.parent == probe:
            break
        probe = probe.parent
    cwd = os.path.normpath(os.path.join(os.getcwd(), "source", "data"))
    if os.path.isfile(os.path.join(cwd, _REGISTRY_FILENAME)):
        return cwd
    return None


def load_event_scene_layer_registry(data_dir: Optional[str] = None) -> Dict[str, Any]:
    root = data_dir or _find_data_dir()
    if not root:
        return {"layers": {}}
    path = os.path.join(root, _REGISTRY_FILENAME)
    if not os.path.isfile(path):
        return {"layers": {}}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
        layers = raw.get("layers") if isinstance(raw, dict) else None
        return {"layers": layers if isinstance(layers, dict) else {}}
    except Exception as exc:
        print(f"[cms:event_scene] failed to read {path}: {exc}")
        return {"layers": {}}


def _catalog_entry_for_event(catalog: List[CatalogEntry], event_id: str) -> Optional[CatalogEntry]:
    needle = str(event_id or "").strip()
    if not needle:
        return None
    for row in catalog:
        if str(row.get("id") or "").strip() == needle:
            return row
    return None


def resolve_active_layer_keys(
    selected_event_id: Optional[str],
    catalog: List[CatalogEntry],
    registry: Optional[Dict[str, Any]] = None,
) -> Set[str]:
    """Return registry layer keys that should be visible for the selected CMS event."""
    reg = registry if registry is not None else load_event_scene_layer_registry()
    layers = reg.get("layers") if isinstance(reg, dict) else None
    if not isinstance(layers, dict) or not layers:
        return set()

    event_id = str(selected_event_id or "").strip()
    if not event_id:
        return set()

    active: Set[str] = set()
    entry = _catalog_entry_for_event(catalog, event_id)
    display_en = pick_display_name(entry.get("name") if entry else "", locale="en", fallback="").lower()

    for key, cfg in layers.items():
        if not isinstance(cfg, dict):
            continue
        ids = cfg.get("matchEventIds")
        if isinstance(ids, list) and event_id in {str(x).strip() for x in ids if str(x).strip()}:
            active.add(str(key))
            continue
        needles = cfg.get("matchNameContains")
        if not isinstance(needles, list) or not display_en:
            continue
        for needle in needles:
            token = str(needle or "").strip().lower()
            if token and token in display_en:
                active.add(str(key))
                break

    return active


def _resolve_data_asset(rel_path: str, data_dir: Optional[str] = None) -> Optional[str]:
    root = data_dir or _find_data_dir()
    rel = str(rel_path or "").strip().replace("\\", "/")
    if not root or not rel:
        return None
    full = os.path.normpath(os.path.join(root, rel))
    if not os.path.isfile(full):
        return None
    return full.replace("\\", "/")


def ensure_event_scene_payloads(
    stage=None,
    *,
    registry: Optional[Dict[str, Any]] = None,
    data_dir: Optional[str] = None,
) -> None:
    """Mount optional event payloads when pulled Nucleus files exist locally."""
    global _logged_missing_assets

    reg = registry if registry is not None else load_event_scene_layer_registry()
    layers = reg.get("layers") if isinstance(reg, dict) else None
    if not isinstance(layers, dict) or not layers:
        return

    if stage is None:
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
    if not stage:
        return

    root = data_dir or _find_data_dir()
    if not root:
        return

    from pxr import Sdf

    for key, cfg in layers.items():
        if not isinstance(cfg, dict):
            continue
        payload_asset = cfg.get("payloadAsset")
        if not isinstance(payload_asset, str) or not payload_asset.strip():
            continue
        asset_path = _resolve_data_asset(payload_asset.strip(), root)
        if not asset_path:
            if str(key) not in _logged_missing_assets:
                _logged_missing_assets.add(str(key))
                print(
                    f"[cms:event_scene] optional asset not pulled — {key} disabled "
                    f"({payload_asset.strip()}; run pullnucleus.bat)"
                )
            continue

        payload_prim = str(cfg.get("payloadPrimPath") or "/").strip() or "/"
        paths = cfg.get("primPaths")
        if not isinstance(paths, list):
            continue

        for raw_path in paths:
            path = str(raw_path or "").strip()
            if not path:
                continue
            prim = stage.GetPrimAtPath(path)
            if not prim or not prim.IsValid():
                continue
            if prim.HasPayload():
                continue
            try:
                prim.GetPayloads().AddPayload(Sdf.Payload(asset_path, Sdf.Path(payload_prim)))
                print(f"[cms:event_scene] mounted payload on {path} ({payload_asset})")
            except Exception as exc:
                print(f"[cms:event_scene] payload mount failed for {path}: {exc}")


def _set_prim_active(prim_path: str, *, visible: bool) -> None:
    from younite.payload_orchestrator_core_extension import Priority, hide, load_prim, show, unload_prim

    path = str(prim_path or "").strip()
    if not path:
        return
    if visible:
        load_prim(path, Priority.HIGH, source=_SOURCE)
        show(path, Priority.HIGH, source=_SOURCE)
    else:
        hide(path, Priority.HIGH, source=_SOURCE)
        unload_prim(path, Priority.LOW, source=_SOURCE)


def sync_event_scene_layers(
    selected_event_id: Optional[str],
    catalog: Optional[List[CatalogEntry]] = None,
    *,
    registry: Optional[Dict[str, Any]] = None,
    force: bool = False,
) -> None:
    """Load/show or hide/unload event scene prims based on CMS event selection."""
    global _last_active_keys

    reg = registry if registry is not None else load_event_scene_layer_registry()
    layers = reg.get("layers") if isinstance(reg, dict) else None
    if not isinstance(layers, dict) or not layers:
        return

    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
    except Exception:
        return

    try:
        ensure_event_scene_payloads(stage, registry=reg)
    except Exception as exc:
        print(f"[cms:event_scene] optional payload mount skipped: {exc}")

    cat = list(catalog or [])
    active_keys = resolve_active_layer_keys(selected_event_id, cat, reg)

    if not force and active_keys == _last_active_keys:
        return

    toggled: List[str] = []
    for key, cfg in layers.items():
        if not isinstance(cfg, dict):
            continue
        paths = cfg.get("primPaths")
        if not isinstance(paths, list):
            continue
        visible = str(key) in active_keys
        for raw_path in paths:
            path = str(raw_path or "").strip()
            if not path:
                continue
            prim = stage.GetPrimAtPath(path)
            if not prim or not prim.IsValid():
                print(f"[cms:event_scene] skip missing prim {path} (layer={key})")
                continue
            _set_prim_active(path, visible=visible)
            toggled.append(f"{key}:{'on' if visible else 'off'}@{path}")

    _last_active_keys = set(active_keys)
    if toggled:
        label = str(selected_event_id or "(none)")
        print(f"[cms:event_scene] synced event={label} — {', '.join(toggled)}")


def reset_event_scene_layer_cache() -> None:
    """Clear last-sync cache (stage reload)."""
    global _last_active_keys, _logged_missing_assets
    _last_active_keys = set()
    _logged_missing_assets = set()
