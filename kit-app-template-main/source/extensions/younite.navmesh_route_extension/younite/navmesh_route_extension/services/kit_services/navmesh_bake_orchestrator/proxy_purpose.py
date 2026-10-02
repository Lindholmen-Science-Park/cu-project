"""Include ``purpose=proxy`` walk-proxies in the GPU Recast gather.

Kit GPU Recast takes the Hydra triangle list. Streaming leaves
``displayPurpose/proxy`` off so bleacher proxies stay undrawn — and they
are then missing from the bake. Enable proxy purpose for the gather, then
restore. CPU Recast does not fix this: it still skips non-displayed proxy
meshes and pulls extra USD that is not in the viewer Hydra.
"""
from __future__ import annotations

from typing import Dict, Optional

_PROXY_PURPOSE_PATHS = (
    "/persistent/app/hydra/displayPurpose/proxy",
    "/app/hydra/displayPurpose/proxy",
)

_USE_GPU_PATHS = (
    "/persistent/exts/omni.anim.navigation.core/navMesh/useGpu",
    "/exts/omni.anim.navigation.core/navMesh/useGpu",
)

_BLEACHER_PROXIES = (
    "/World/Skandinavium/Bleacher_NavProxy01",
    "/World/Skandinavium/Bleacher_NavProxy02",
)

_SETTLE_FRAMES = 2


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in ("1", "true", "yes")


def force_proxy_purpose_hidden() -> None:
    """Turn Hydra proxy display off.

    Streaming does not load the viewport "Show By Purpose" menu, so
    ``/persistent/app/hydra/displayPurpose/proxy`` is unset until the first
    bake. That bake used to write True and then skip the restore (previous
    was None). The persistent flag stays True and the red bleacher proxies
    stay in the stream. Composer is unaffected: its menu owns the flag.
    """
    try:
        import carb.settings

        settings = carb.settings.get_settings()
        for path in _PROXY_PURPOSE_PATHS:
            settings.set(path, False)
        print("[BAKE_ORCH] hydra displayPurpose/proxy forced False")
    except Exception as exc:
        print(f"[BAKE_ORCH] force_proxy_purpose_hidden failed: {exc}")


def _ensure_gpu_recast() -> None:
    try:
        import carb.settings

        settings = carb.settings.get_settings()
        for path in _USE_GPU_PATHS:
            if not _as_bool(settings.get(path)):
                settings.set(path, True)
                print(f"[BAKE_ORCH] navMesh.useGpu forced True ({path})")
    except Exception as exc:
        print(f"[BAKE_ORCH] ensure GPU Recast failed: {exc}")


def _log_bleacher_proxies() -> None:
    try:
        import omni.usd
        from pxr import UsdGeom

        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if stage is None:
            print("[BAKE_ORCH] bleacher proxies: no stage")
            return
        for path in _BLEACHER_PROXIES:
            prim = stage.GetPrimAtPath(path)
            if not (prim and prim.IsValid()):
                print(f"[BAKE_ORCH] bleacher proxy missing {path}")
                continue
            purpose = "-"
            try:
                purpose = str(UsdGeom.Imageable(prim).GetPurposeAttr().Get() or "-")
            except Exception:
                pass
            loaded = True
            try:
                loaded = bool(prim.IsLoaded())
            except Exception:
                pass
            print(
                f"[BAKE_ORCH] bleacher proxy {path} valid purpose={purpose} "
                f"loaded={loaded}"
            )
    except Exception as exc:
        print(f"[BAKE_ORCH] bleacher proxy probe failed: {exc}")


async def enable_proxy_purpose_for_bake() -> Dict[str, Optional[bool]]:
    """Turn Hydra proxy purpose on for Recast gather. Return previous values."""
    previous: Dict[str, Optional[bool]] = {}
    try:
        import carb.settings
        import omni.kit.app as kit_app

        _ensure_gpu_recast()
        settings = carb.settings.get_settings()
        for path in _PROXY_PURPOSE_PATHS:
            raw = settings.get(path)
            # Unset means hidden. Remembering None made restore skip the
            # path and leave the True this function just wrote.
            was_on = False if raw is None else _as_bool(raw)
            previous[path] = was_on
            if not was_on:
                settings.set(path, True)

        print(
            "[BAKE_ORCH] hydra displayPurpose/proxy for bake: "
            + ", ".join(f"{p}={previous[p]!s}->True" for p in _PROXY_PURPOSE_PATHS)
        )
        _log_bleacher_proxies()

        app = kit_app.get_app()
        for _ in range(_SETTLE_FRAMES):
            await app.next_update_async()
    except Exception as exc:
        print(f"[BAKE_ORCH] enable_proxy_purpose_for_bake error: {exc}")
    return previous


async def restore_proxy_purpose(previous: Dict[str, Optional[bool]]) -> None:
    """Restore Hydra proxy purpose flags from :func:`enable_proxy_purpose_for_bake`."""
    if not previous:
        return
    try:
        import carb.settings
        import omni.kit.app as kit_app

        settings = carb.settings.get_settings()
        restored = []
        for path, old in previous.items():
            show_proxy = False if old is None else bool(old)
            settings.set(path, show_proxy)
            restored.append(f"{path}={show_proxy}")
        if restored:
            print("[BAKE_ORCH] hydra displayPurpose/proxy restored: " + ", ".join(restored))
        app = kit_app.get_app()
        for _ in range(_SETTLE_FRAMES):
            await app.next_update_async()
    except Exception as exc:
        print(f"[BAKE_ORCH] restore_proxy_purpose error: {exc}")
