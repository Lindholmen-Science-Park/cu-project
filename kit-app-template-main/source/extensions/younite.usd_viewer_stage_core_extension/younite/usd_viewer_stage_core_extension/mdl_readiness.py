"""Wait for CumulusLight DomeLight MDL before cycling UsdLux visibility at startup."""

from __future__ import annotations

import time
from typing import Optional

# Authored sky paths — see dynamic_sky_layer.usda / lighting-init.mdc
_DOME_LIGHT_PATH = "/World/Environment/sky/DomeLight"
_SKY_ROOT_PATH = "/World/Environment/sky"
_SKY_SHADER_PATH = "/World/Environment/sky/Looks/SkyMaterial/Shader"

MIN_WAIT_SEC = 0.5
MAX_WAIT_SEC = 5.0
POLL_INTERVAL_FRAMES = 2
STABLE_CHECKS_REQUIRED = 3


def _prim_valid(stage, path: str):
    try:
        prim = stage.GetPrimAtPath(path)
        if prim and prim.IsValid():
            return prim
    except Exception:
        pass
    return None


def _sky_shader_has_mdl(stage) -> bool:
    shader = _prim_valid(stage, _SKY_SHADER_PATH)
    if not shader:
        return False
    try:
        asset = shader.GetAttribute("info:mdl:sourceAsset")
        if asset and asset.IsValid():
            val = asset.Get()
            if val:
                return True
    except Exception:
        pass
    return False


def _dome_light_ready(stage) -> bool:
    dome = _prim_valid(stage, _DOME_LIGHT_PATH)
    if not dome:
        return False
    try:
        sky = _prim_valid(stage, _SKY_ROOT_PATH)
        if sky and sky.HasPayload() and not sky.IsLoaded():
            return False
    except Exception:
        pass
    if _sky_shader_has_mdl(stage):
        return True
    try:
        tex_attr = dome.GetAttribute("inputs:texture:file")
        if tex_attr and tex_attr.IsValid():
            val = tex_attr.Get()
            if val:
                return True
    except Exception:
        pass
    return False


def _neuray_reports_ready(stage) -> Optional[bool]:
    """Return True/False when neuray can answer; None when API unavailable."""
    shader = _prim_valid(stage, _SKY_SHADER_PATH)
    if not shader:
        return None
    try:
        import omni.mdl.neuraylib as neuraylib

        iface = neuraylib.get_neuraylib()
        if iface is None:
            return None
        if hasattr(iface, "is_material_compiled"):
            return bool(iface.is_material_compiled(str(_SKY_SHADER_PATH)))
        if hasattr(iface, "get_mdl_module_loaded"):
            asset_attr = shader.GetAttribute("info:mdl:sourceAsset")
            if not asset_attr or not asset_attr.IsValid():
                return None
            module_path = str(asset_attr.Get() or "")
            if not module_path:
                return None
            return bool(iface.get_mdl_module_loaded(module_path))
    except Exception:
        return None
    return None


def sky_mdl_looks_ready(stage) -> bool:
    if stage is None:
        return False
    if not _dome_light_ready(stage):
        return False
    neuray = _neuray_reports_ready(stage)
    if neuray is False:
        return False
    return True


async def wait_for_cumulus_sky_mdl_ready(app, stage, *, timing=None) -> float:
    """Poll until sky MDL looks ready or MAX_WAIT_SEC elapses. Returns seconds waited."""
    t0 = time.perf_counter()
    deadline = t0 + MAX_WAIT_SEC
    stable = 0
    frames_since_poll = POLL_INTERVAL_FRAMES

    while True:
        await app.next_update_async()
        frames_since_poll += 1
        elapsed = time.perf_counter() - t0
        if elapsed < MIN_WAIT_SEC:
            continue
        if frames_since_poll < POLL_INTERVAL_FRAMES:
            continue
        frames_since_poll = 0

        if sky_mdl_looks_ready(stage):
            stable += 1
            if stable >= STABLE_CHECKS_REQUIRED:
                if timing is not None:
                    timing.mark("mdl_ready", f"{elapsed:.2f}s")
                print(f"[stage_core] Cumulus sky MDL ready after {elapsed:.2f}s")
                return elapsed
        else:
            stable = 0

        if time.perf_counter() >= deadline:
            if timing is not None:
                timing.mark("mdl_ready_timeout", f"{MAX_WAIT_SEC:.1f}s cap")
            print(
                f"[stage_core] Cumulus sky MDL wait timed out after {MAX_WAIT_SEC:.1f}s "
                "(continuing with light cycle)"
            )
            return time.perf_counter() - t0
