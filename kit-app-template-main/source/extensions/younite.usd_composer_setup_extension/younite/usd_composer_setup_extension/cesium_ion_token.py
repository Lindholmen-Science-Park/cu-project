"""Apply Cesium Ion access token from CESIUM_ION_TOKEN onto the session layer.

Keep in sync with stage_core:
younite.usd_viewer_stage_core_extension/.../services/core_services/cesium_ion_token.py
"""

from __future__ import annotations

import os
from typing import Optional

_ION_SERVER_PATH = "/CesiumServers/IonOfficial"
_TILESET_PATH = "/Cesium_World_Terrain"
_TILESET_TYPES = frozenset({"CesiumTilesetPrim", "CesiumIonRasterOverlayPrim"})
_applied = False


def get_cesium_ion_token_from_env() -> Optional[str]:
    token = os.environ.get("CESIUM_ION_TOKEN", "").strip()
    return token or None


def configure_cesium_ion_token_from_env() -> bool:
    token = get_cesium_ion_token_from_env()
    if not token:
        return False
    try:
        import carb.settings

        carb.settings.get_settings().set("/exts/cesium.omniverse/defaultAccessToken", token)
        return True
    except Exception:
        return False


def _apply_token_to_usd_session(token: str) -> bool:
    try:
        import omni.usd
        from pxr import Usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False

        session = stage.GetSessionLayer()
        if not session:
            return False

        wrote = False
        with Usd.EditContext(stage, session):
            server = stage.GetPrimAtPath(_ION_SERVER_PATH)
            if server and server.IsValid():
                attr = server.GetAttribute("cesium:projectDefaultIonAccessToken")
                if attr and attr.IsValid():
                    attr.Set(token)
                    wrote = True

            for prim in stage.Traverse():
                if prim.GetTypeName() not in _TILESET_TYPES:
                    continue
                attr = prim.GetAttribute("cesium:ionAccessToken")
                if attr and attr.IsValid():
                    attr.Set(token)
                    wrote = True

        return wrote
    except Exception as e:
        print(f"[cesium_ion_token] USD session override failed: {e}")
        return False


def _apply_token_via_cesium_interface(token: str) -> bool:
    try:
        from cesium.omniverse.bindings import acquire_cesium_omniverse_interface

        iface = acquire_cesium_omniverse_interface()
        if iface is None:
            return False
        iface.specify_token(token)
        return True
    except Exception as e:
        print(f"[cesium_ion_token] specify_token failed: {e}")
        return False


def _reload_cesium_tileset() -> None:
    try:
        from cesium.omniverse.bindings import acquire_cesium_omniverse_interface

        iface = acquire_cesium_omniverse_interface()
        if iface is None:
            return
        iface.reload_tileset(_TILESET_PATH)
    except Exception as e:
        print(f"[cesium_ion_token] reload_tileset failed: {e}")


def apply_cesium_ion_token_from_env(*, reload_tileset: bool = False) -> bool:
    global _applied
    if _applied:
        return True

    token = get_cesium_ion_token_from_env()
    if not token:
        print("[cesium_ion_token] CESIUM_ION_TOKEN is not set — Cesium tiles will 401")
        return False

    configure_cesium_ion_token_from_env()

    if not _apply_token_to_usd_session(token):
        return False

    _apply_token_via_cesium_interface(token)
    print(f"[cesium_ion_token] Ion token applied from env ({len(token)} chars)")
    if reload_tileset:
        _reload_cesium_tileset()
    _applied = True
    return True
