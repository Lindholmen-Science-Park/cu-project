"""Resolve walk-to names to USD prims for the people-agents showcase."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple


NPC_ALIASES = ("saga", "oliv", "vera")

TOILET_ALIASES = frozenset({"toilet", "toilets", "restroom", "restrooms"})
KIOSK_ALIASES = frozenset({"kiosk", "kiosks"})


def _stage():
    import omni.usd

    return omni.usd.get_context().get_stage()


def _valid_path(stage, path: str) -> bool:
    if not stage or not path:
        return False
    prim = stage.GetPrimAtPath(path)
    return bool(prim and prim.IsValid())


def _cms_npc_prim(alias: str) -> str:
    try:
        from younite.interactions_extension.services.kit_services.config_loader.cms_npc_registry import (
            prim_for_avatar_id,
        )

        return str(prim_for_avatar_id(alias) or "").strip()
    except Exception:
        return ""


def list_kiosk_paths() -> List[str]:
    """Valid CMS kiosk nav prims currently on the stage."""
    try:
        from younite.cms_extension.kiosk_registry import get_cms_kiosk_prim_paths

        paths = [p for p in get_cms_kiosk_prim_paths() if p]
    except Exception:
        return []
    stage = _stage()
    return [p for p in paths if _valid_path(stage, p)]


def list_toilet_paths() -> List[str]:
    """Valid CMS restroom prims currently on the stage."""
    try:
        from younite.cms_extension.toilet_registry import get_cms_restroom_prim_paths

        paths = [p for p in get_cms_restroom_prim_paths() if p]
    except Exception:
        return []
    stage = _stage()
    return [p for p in paths if _valid_path(stage, p)]


def list_exit_paths() -> List[str]:
    """Valid CMS emergency-exit prims currently on the stage."""
    try:
        from younite.cms_extension.emergency_exit_registry import get_cms_emergency_exit_prim_paths

        paths = [p for p in get_cms_emergency_exit_prim_paths() if p]
    except Exception:
        return []
    stage = _stage()
    return [p for p in paths if _valid_path(stage, p)]


def list_named_targets() -> List[str]:
    """Stable alias ids the overlay can show as buttons / suggestions."""
    stage = _stage()
    if not stage:
        return []
    names = [alias for alias in NPC_ALIASES if _valid_path(stage, _cms_npc_prim(alias))]
    if "saga" not in names:
        try:
            from younite.interactions_extension.services.kit_services.config_loader.tutorial_spawn_config import (
                guide_prim_path,
            )

            if _valid_path(stage, str(guide_prim_path() or "").strip()):
                names.insert(0, "saga")
        except Exception:
            pass
    if list_kiosk_paths():
        names.append("kiosk")
    if list_toilet_paths():
        names.append("toilet")
    if list_exit_paths():
        names.append("exit")
    return names


def resolve_walk_target(token: str) -> Tuple[Optional[str], str]:
    """Map a user/LLM token to a prim path.

    Returns (path, error). Path is None when unresolved.
    """
    raw = (token or "").strip()
    if not raw:
        return None, ""
    stage = _stage()
    if not stage:
        return None, "No USD stage."

    if raw.startswith("/"):
        if _valid_path(stage, raw):
            return raw, ""
        return None, f"'{raw}' is not a valid prim."

    key = raw.lower()
    from .spawn_service import list_agent_paths

    for path in list_agent_paths():
        if path.rsplit("/", 1)[-1].lower() == key:
            return path, ""

    if key in NPC_ALIASES:
        path = _cms_npc_prim(key)
        if _valid_path(stage, path):
            return path, ""
        if key == "saga":
            try:
                from younite.interactions_extension.services.kit_services.config_loader.tutorial_spawn_config import (
                    guide_prim_path,
                )

                cms_path = str(guide_prim_path() or "").strip()
                if _valid_path(stage, cms_path):
                    return cms_path, ""
            except Exception:
                pass
        return None, f"{raw} is not in the scene."

    if key in KIOSK_ALIASES:
        paths = list_kiosk_paths()
        if paths:
            return paths[0], ""
        return None, "No kiosk in the scene (select a CMS event that has kiosks)."

    if key in TOILET_ALIASES:
        paths = list_toilet_paths()
        if paths:
            return random.choice(paths), ""
        return None, "No toilet in the scene (select a CMS event that has restrooms)."

    return None, f"Unknown destination '{raw}'."
