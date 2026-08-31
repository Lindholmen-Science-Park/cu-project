"""Toggle composed event-scene payload roots when a CMS event is selected."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Set, Tuple

from .cms_api.catalog import CatalogEntry, pick_display_name

_SOURCE = "cms:event_scene"
_REGISTRY_FILENAME = "event_scene_layers.json"
_BIND_RETRY_FRAMES = 90
_last_active_keys: Set[str] = set()
_logged_missing_assets: Set[str] = set()
_bind_task = None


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


def _payload_prim_paths(cfg: Dict[str, Any]) -> List[str]:
    primary = str(cfg.get("payloadPrimPath") or "/").strip() or "/"
    paths = [primary]
    extra = cfg.get("extraPayloadPrimPaths")
    if isinstance(extra, list):
        for raw in extra:
            token = str(raw or "").strip()
            if token and token not in paths:
                paths.append(token)
    return paths


def _iter_existing_payloads(prim) -> List[Any]:
    try:
        list_op = prim.GetMetadata("payload")
    except Exception:
        return []
    if list_op is None:
        return []
    getter = getattr(list_op, "GetAddedOrExplicitItems", None)
    if callable(getter):
        try:
            return list(getter())
        except Exception:
            return []
    if isinstance(list_op, (list, tuple)):
        return list(list_op)
    return []


def _replace_stale_payloads(prim, asset_path: str, wanted_prims: List[str]) -> bool:
    """Drop leftover event-pack arcs (old show file / ComposerSequences)."""
    from pxr import Sdf

    want_name = os.path.basename(asset_path.replace("\\", "/")).lower()
    wanted = {(want_name, str(Sdf.Path(p))) for p in wanted_prims}
    removed = False
    for item in list(_iter_existing_payloads(prim)):
        asset = str(getattr(item, "assetPath", "") or "").replace("\\", "/")
        path = str(getattr(item, "primPath", "") or "")
        key = (os.path.basename(asset).lower(), path)
        if key in wanted:
            continue
        try:
            prim.GetPayloads().RemovePayload(item)
            removed = True
            print(
                f"[cms:event_scene] removed stale payload on {prim.GetPath()} "
                f"({os.path.basename(asset)} {path})"
            )
        except Exception as exc:
            print(f"[cms:event_scene] stale payload remove failed: {exc}")
    return removed


def _has_payload(prim, asset_path: str, prim_path: str) -> bool:
    from pxr import Sdf

    want_name = os.path.basename(asset_path.replace("\\", "/")).lower()
    want_prim = str(Sdf.Path(prim_path))
    for item in _iter_existing_payloads(prim):
        asset = str(getattr(item, "assetPath", "") or "").replace("\\", "/")
        path = str(getattr(item, "primPath", "") or "")
        if os.path.basename(asset).lower() == want_name and path == want_prim:
            return True
    return False


def _wants_local_clip(cfg: Dict[str, Any]) -> bool:
    return bool(cfg.get("localClipPlayback"))


def ensure_event_scene_payloads(
    stage=None,
    *,
    registry: Optional[Dict[str, Any]] = None,
    data_dir: Optional[str] = None,
) -> bool:
    """Mount optional event payloads when pulled Nucleus files exist locally.

    Returns True if at least one new payload arc was added.
    """
    global _logged_missing_assets

    added = False
    reg = registry if registry is not None else load_event_scene_layer_registry()
    layers = reg.get("layers") if isinstance(reg, dict) else None
    if not isinstance(layers, dict) or not layers:
        return False

    if stage is None:
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            return False
    if not stage:
        return False

    root = data_dir or _find_data_dir()
    if not root:
        return False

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
            wanted_prims = _payload_prim_paths(cfg)
            if _replace_stale_payloads(prim, asset_path, wanted_prims):
                added = True
            for payload_prim in wanted_prims:
                if _has_payload(prim, asset_path, payload_prim):
                    continue
                try:
                    prim.GetPayloads().AddPayload(
                        Sdf.Payload(asset_path, Sdf.Path(payload_prim))
                    )
                    added = True
                    print(
                        f"[cms:event_scene] mounted payload on {path} "
                        f"({payload_asset} {payload_prim})"
                    )
                except Exception as exc:
                    print(f"[cms:event_scene] payload mount failed for {path}: {exc}")
    return added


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


def _bind_baked_skel_animations(stage, mount_path: str) -> bool:
    """Point horse/rider skeletons at Composer-baked SkelAnimation prims.

    Wait until baked clips and skeletons have both composed. Extra unmatched
    ``*BakedAnimation`` prims are skipped so bind can finish.
    """
    from pxr import Usd, UsdSkel
    from younite.payload_orchestrator_core_extension import Priority, load_prim, show

    mount = stage.GetPrimAtPath(mount_path)
    if not mount or not mount.IsValid():
        return False

    baked: Dict[str, Any] = {}
    skeletons: List[Any] = []
    already = 0
    for prim in Usd.PrimRange(mount):
        type_name = prim.GetTypeName()
        name = prim.GetName()
        if type_name == "SkelAnimation" and name.endswith("BakedAnimation"):
            baked[name] = prim.GetPath()
        elif type_name == "Skeleton":
            skeletons.append(prim)
            rel = prim.GetRelationship("skel:animationSource")
            if rel and rel.IsValid() and rel.GetTargets():
                already += 1

    if skeletons and already == len(skeletons) and not baked:
        print(
            f"[cms:event_scene] skeletons already bound on {mount_path} ({already})"
        )
        return True

    if not baked or not skeletons:
        return False

    session = stage.GetSessionLayer()
    if session is None:
        return False

    bound = 0
    unmatched: List[str] = []
    with Usd.EditContext(stage, session):
        for anim_name, anim_path in baked.items():
            needle = (
                anim_name[: -len("_BakedAnimation")]
                if anim_name.endswith("_BakedAnimation")
                else anim_name
            )
            target = None
            for skel in skeletons:
                path_str = str(skel.GetPath())
                if needle and f"/{needle}/" in path_str:
                    target = skel
                    break
            if target is None:
                unmatched.append(anim_name)
                continue
            rel = target.GetRelationship("skel:animationSource")
            if not rel or not rel.IsValid():
                rel = UsdSkel.Skeleton(target).GetAnimationSourceRel()
            rel.SetTargets([anim_path])
            bound += 1
            try:
                load_prim(str(anim_path), Priority.HIGH, source=_SOURCE)
                show(str(anim_path), Priority.HIGH, source=_SOURCE)
            except Exception:
                pass
    if bound:
        print(f"[cms:event_scene] bound {bound} baked SkelAnimation(s) on {mount_path}")
        if unmatched:
            print(
                f"[cms:event_scene] skipped unmatched baked clip(s): {', '.join(unmatched)}"
            )
    return bound > 0


def _cancel_bind_task() -> None:
    global _bind_task
    task = _bind_task
    _bind_task = None
    if task is None:
        return
    try:
        task.cancel()
    except Exception:
        pass


def _schedule_baked_skel_bind(mount_paths: List[str]) -> None:
    global _bind_task
    _cancel_bind_task()

    async def _retry() -> None:
        import omni.kit.app
        import omni.usd

        app = omni.kit.app.get_app()
        for _attempt in range(_BIND_RETRY_FRAMES):
            await app.next_update_async()
            stage = omni.usd.get_context().get_stage()
            if not stage:
                continue
            ok = True
            for path in mount_paths:
                if not _bind_baked_skel_animations(stage, path):
                    ok = False
            if ok:
                return
        print(f"[cms:event_scene] baked SkelAnimation bind timed out on {mount_paths}")

    def _start_bind_task() -> None:
        global _bind_task
        try:
            import asyncio

            _bind_task = asyncio.ensure_future(_retry())
        except Exception as exc:
            print(f"[cms:event_scene] could not schedule skel bind: {exc}")

    try:
        import asyncio

        asyncio.get_running_loop()
        _start_bind_task()
    except RuntimeError:
        try:
            import asyncio

            asyncio.get_event_loop().call_soon_threadsafe(_start_bind_task)
        except Exception as exc:
            print(f"[cms:event_scene] could not schedule skel bind: {exc}")


def _active_clip_layer(
    layers: Dict[str, Any],
    active_keys: Set[str],
    data_dir: Optional[str],
) -> Optional[Tuple[str, Dict[str, Any]]]:
    for key in active_keys:
        cfg = layers.get(key)
        if not isinstance(cfg, dict) or not _wants_local_clip(cfg):
            continue
        payload_asset = cfg.get("payloadAsset")
        if not isinstance(payload_asset, str) or not payload_asset.strip():
            continue
        resolved = _resolve_data_asset(payload_asset.strip(), data_dir)
        if resolved:
            return resolved, cfg
    return None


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

    extras_added = False
    try:
        extras_added = bool(ensure_event_scene_payloads(stage, registry=reg))
    except Exception as exc:
        print(f"[cms:event_scene] optional payload mount skipped: {exc}")

    cat = list(catalog or [])
    active_keys = resolve_active_layer_keys(selected_event_id, cat, reg)

    if not force and active_keys == _last_active_keys and not extras_added:
        return

    toggled: List[str] = []
    visible_mounts: List[str] = []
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
            if visible:
                visible_mounts.append(path)

    _last_active_keys = set(active_keys)
    if toggled:
        label = str(selected_event_id or "(none)")
        print(f"[cms:event_scene] synced event={label} — {', '.join(toggled)}")

    clip = _active_clip_layer(layers, active_keys, _find_data_dir())
    if clip:
        from .event_clip_player import prepare_event_clip

        asset_path, cfg = clip
        try:
            prepare_event_clip(
                asset_path=asset_path,
                mount_paths=visible_mounts,
                payload_prim_paths=_payload_prim_paths(cfg),
            )
        except Exception as exc:
            print(f"[cms:event_scene] local clip prepare failed: {exc}")
        _schedule_baked_skel_bind(visible_mounts)
    else:
        from .event_clip_player import stop_event_clip

        _cancel_bind_task()
        stop_event_clip()


def event_scene_bootstrap_pending(
    selected_event_id: Optional[str],
    catalog: Optional[List[CatalogEntry]] = None,
    *,
    registry: Optional[Dict[str, Any]] = None,
) -> bool:
    """True when the selected event expects local payloads that are not mounted yet."""
    reg = registry if registry is not None else load_event_scene_layer_registry()
    layers = reg.get("layers") if isinstance(reg, dict) else None
    if not isinstance(layers, dict) or not layers:
        return False

    active_keys = resolve_active_layer_keys(selected_event_id, list(catalog or []), reg)
    if not active_keys:
        return False

    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return True
    except Exception:
        return True

    root = _find_data_dir()
    for key in active_keys:
        cfg = layers.get(key)
        if not isinstance(cfg, dict):
            continue
        payload_asset = cfg.get("payloadAsset")
        if not isinstance(payload_asset, str) or not payload_asset.strip():
            continue
        asset_path = _resolve_data_asset(payload_asset.strip(), root)
        if not asset_path:
            continue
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
            for payload_prim in _payload_prim_paths(cfg):
                if not _has_payload(prim, asset_path, payload_prim):
                    return True
    return False


def reset_event_scene_layer_cache() -> None:
    """Clear last-sync cache (stage reload)."""
    global _last_active_keys, _logged_missing_assets
    _last_active_keys = set()
    _logged_missing_assets = set()
    _cancel_bind_task()
    from .event_clip_player import stop_event_clip

    stop_event_clip()
