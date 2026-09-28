"""Engine-side nav-tour spawn poses — not CMS / ``engine.json`` coordinate data.

``engine.json`` ``navTour`` only names whether the tour is on and which
interaction id is the guide avatar. Offsets and rotation live here so CMS
can move greetings and placement without breaking the look-step pose.
"""
from __future__ import annotations

from typing import Optional, Tuple

TUTORIAL_SPAWN_PRIM_NAME = "tutorial_spawnpoint"

# Session CMS (or engine) guide prim — used by picking for nav-tour look-step.
_guide_prim_path: str = ""


def set_guide_prim_path(prim_path: str) -> None:
    global _guide_prim_path
    _guide_prim_path = str(prim_path or "").strip().rstrip("/")


def guide_prim_path() -> str:
    return _guide_prim_path


def guide_collider_prim_path() -> str:
    if _guide_prim_path:
        return f"{_guide_prim_path}/Collider"
    return ""

# Keyed by interaction point id (e.g. ``avatar_saga``), not ``npcConfig.avatarId``.
_GUIDE_SPAWN_PROFILES: dict[str, dict] = {
    "avatar_saga": {
        "localOffsetMeters": (-1.28406, 0.19157, 6.11056),
        "localRotateYDeg": 44.3234,
    },
}


def parse_nav_tour_cfg(raw: dict) -> Optional[dict]:
    """Return ``{enabled, guideInteractionId}`` or ``None`` when tour is off."""
    block = raw.get("navTour")
    if not isinstance(block, dict):
        return None
    if not block.get("enabled"):
        return None
    guide_id = str(block.get("guideInteractionId") or "").strip()
    if not guide_id:
        return None
    return {"enabled": True, "guideInteractionId": guide_id}


def should_author_tutorial_spawn(
    nav_tour_cfg: Optional[dict], interaction_id: str
) -> bool:
    if not nav_tour_cfg or not interaction_id:
        return False
    guide = str(nav_tour_cfg.get("guideInteractionId") or "").strip()
    return guide == str(interaction_id).strip()


def tutorial_spawn_pose(interaction_id: str) -> Optional[Tuple[Tuple[float, float, float], float]]:
    """Return ``(localOffsetMeters, localRotateYDeg)`` for a guide interaction id."""
    profile = _GUIDE_SPAWN_PROFILES.get(str(interaction_id).strip())
    if not isinstance(profile, dict):
        return None
    offset = profile.get("localOffsetMeters")
    if not isinstance(offset, (list, tuple)) or len(offset) < 3:
        return None
    try:
        local_rotate_y = float(profile.get("localRotateYDeg", 0.0) or 0.0)
    except (TypeError, ValueError):
        local_rotate_y = 0.0
    return (
        (float(offset[0]), float(offset[1]), float(offset[2])),
        local_rotate_y,
    )
