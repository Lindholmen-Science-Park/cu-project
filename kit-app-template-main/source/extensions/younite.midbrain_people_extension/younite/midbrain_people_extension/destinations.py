"""Resolve walk-to names to USD prims for the people-agents showcase."""
from __future__ import annotations

from typing import List, Optional, Tuple


LOG_TAG = "[people_agents]"

NPC_ALIASES = {
    "saga": "/World/Saga",
    "oliv": "/World/Oliv",
    "vera": "/World/Vera",
}

KIOSK_PATHS = [f"/World/coin_kiosk_{i:02d}" for i in range(1, 7)]


def _stage():
    import omni.usd

    return omni.usd.get_context().get_stage()


def _valid_path(stage, path: str) -> bool:
    if not stage or not path:
        return False
    prim = stage.GetPrimAtPath(path)
    return bool(prim and prim.IsValid())


def _kiosk_paths(stage) -> List[str]:
    return [p for p in KIOSK_PATHS if _valid_path(stage, p)]


def _toilet_paths() -> List[str]:
    try:
        from younite.cms_extension.toilet_registry import get_cms_restroom_prim_paths

        return [p for p in get_cms_restroom_prim_paths() if p]
    except Exception:
        return []


def _first_valid(stage, paths: List[str]) -> Optional[str]:
    for path in paths:
        if _valid_path(stage, path):
            return path
    return None


def list_named_targets() -> List[str]:
    """Stable alias ids the overlay can show as buttons / suggestions."""
    stage = _stage()
    if not stage:
        return []
    names = []
    for alias, path in NPC_ALIASES.items():
        if _valid_path(stage, path):
            names.append(alias)
    if _kiosk_paths(stage):
        names.append("kiosk")
    if _first_valid(stage, _toilet_paths()):
        names.append("toilet")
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
        path = NPC_ALIASES[key]
        if _valid_path(stage, path):
            return path, ""
        return None, f"{raw} is not in the scene."

    if key in ("kiosk", "kiosks"):
        path = _first_valid(stage, _kiosk_paths(stage))
        if path:
            return path, ""
        return None, "No kiosk coin in the scene."

    if key in ("toilet", "toilets", "restroom", "restrooms"):
        path = _first_valid(stage, _toilet_paths())
        if path:
            return path, ""
        return None, "No toilet in the scene (select a CMS event that has restrooms)."

    return None, f"Unknown destination '{raw}'."
