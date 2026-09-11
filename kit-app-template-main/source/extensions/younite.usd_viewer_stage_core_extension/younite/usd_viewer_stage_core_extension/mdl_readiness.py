"""Clear CumulusLight's missing HDR so RTX uses the procedural MDL dome.

NVIDIA CumulusLight.usd still authors UsdLux ``texture:file`` (and sometimes
``inputs:texture:file``) as ``./textures/office2.hdr``. That file is not
shipped. RTX uploads the empty path, caches black IBL, and the hide/show
light cycle recaches the same black until the file opinion is gone.

A USDA ValueBlock on ``inputs:texture:file`` is not enough — Hydra/RTX
reads the older ``texture:file`` attribute (see omni.kit.environment.core).
"""

from __future__ import annotations

import time

_DOME_LIGHT_PATH = "/World/Environment/sky/DomeLight"
# UsdLux 1.0 + 2.0 names. RTX logs office2.hdr from ``texture:file``.
_TEXTURE_ATTRS = ("texture:file", "inputs:texture:file")


def _prim_valid(stage, path: str):
    try:
        prim = stage.GetPrimAtPath(path)
        if prim and prim.IsValid():
            return prim
    except Exception:
        pass
    return None


def _is_empty_asset_text(text: str) -> bool:
    t = (text or "").strip()
    if not t or t.lower() == "none":
        return True
    # Sdf.AssetPath("") stringifies as "@@"
    return set(t) <= {"@"}


def _asset_path_str(val) -> str:
    if val is None:
        return ""
    try:
        path = getattr(val, "path", None)
        if path is not None:
            text = str(path).strip()
            return "" if _is_empty_asset_text(text) else text
        resolved = getattr(val, "resolvedPath", None)
        if resolved:
            text = str(resolved).strip()
            return "" if _is_empty_asset_text(text) else text
    except Exception:
        pass
    text = str(val).strip()
    return "" if _is_empty_asset_text(text) else text


def _attr_file_path(attr) -> str:
    if not attr or not attr.IsValid():
        return ""
    try:
        conns = attr.GetConnections()
        if conns:
            return " ".join(str(c) for c in conns)
    except Exception:
        pass
    try:
        return _asset_path_str(attr.Get())
    except Exception:
        return ""


def _iter_dome_lights(stage):
    prim = _prim_valid(stage, _DOME_LIGHT_PATH)
    if prim:
        yield prim
        return
    try:
        from pxr import UsdLux

        for p in stage.Traverse():
            try:
                if p.IsA(UsdLux.DomeLight) or p.GetTypeName() == "DomeLight":
                    yield p
                    return
            except Exception:
                continue
    except Exception:
        pass


def dome_file_texture_paths(stage) -> dict:
    """Composed non-empty DomeLight file textures, keyed prim|attr -> path."""
    found = {}
    if stage is None:
        return found
    for prim in _iter_dome_lights(stage):
        prim_path = str(prim.GetPath())
        for name in _TEXTURE_ATTRS:
            try:
                attr = prim.GetAttribute(name)
            except Exception:
                continue
            path = _attr_file_path(attr)
            if path:
                found[f"{prim_path}|{name}"] = path
    return found


def _clear_attr(stage, attr) -> None:
    from pxr import Sdf, Usd

    with Usd.EditContext(stage, stage.GetSessionLayer()):
        try:
            if attr.GetConnections():
                attr.ClearConnections()
        except Exception:
            pass
        try:
            attr.Set(Sdf.AssetPath(""))
        except Exception:
            try:
                attr.Block()
            except Exception:
                pass


def clear_dome_file_textures(stage) -> dict:
    """Clear a real DomeLight file texture (e.g. missing office2.hdr).

    Authored empty ``@@`` is already correct — do not rewrite or log it.
    Returns the non-empty paths that were cleared.
    """
    before = dome_file_texture_paths(stage) if stage is not None else {}
    if stage is None or not before:
        return before
    for prim in _iter_dome_lights(stage):
        prim_path = str(prim.GetPath())
        for name in _TEXTURE_ATTRS:
            if f"{prim_path}|{name}" not in before:
                continue
            try:
                attr = prim.GetAttribute(name)
                if attr and attr.IsValid():
                    _clear_attr(stage, attr)
            except Exception as exc:
                print(f"[sky] DomeLight {name} clear failed: {exc}")
    for key, path in before.items():
        print(f"[sky] cleared DomeLight {key} ({path}) — using procedural MDL")
    return before


# Back-compat name used by stage_watcher at OPENED.
def block_inherited_dome_file_texture(stage) -> bool:
    return bool(clear_dome_file_textures(stage))


async def wait_for_cumulus_sky_mdl_ready(app, stage, *, timing=None) -> float:
    """Clear missing HDR file opinions, then yield one frame for Hydra.

    No timed sleep — proceed as soon as the composed file texture is empty
    (or after one retry if the first session write has not composed yet).
    """
    t0 = time.perf_counter()
    if stage is not None:
        clear_dome_file_textures(stage)
    if app is not None:
        await app.next_update_async()
    leftover = dome_file_texture_paths(stage) if stage is not None else {}
    if leftover and stage is not None:
        clear_dome_file_textures(stage)
        if app is not None:
            await app.next_update_async()
        leftover = dome_file_texture_paths(stage)
    elapsed = time.perf_counter() - t0
    if leftover:
        print(f"[stage_core] DomeLight file texture still composed: {leftover}")
    else:
        print("[stage_core] DomeLight using procedural MDL (no file texture)")
    if timing is not None:
        timing.mark("dome_texture_cleared", f"{elapsed:.2f}s")
    return elapsed
