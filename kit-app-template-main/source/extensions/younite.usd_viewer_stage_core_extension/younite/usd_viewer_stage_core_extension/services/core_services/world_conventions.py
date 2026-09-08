from __future__ import annotations

from typing import Optional, Tuple


# Canonical prim paths for this app (scenes are expected to follow these conventions).
WORLD_ROOT_PATH = "/World"

PLAYER_CHARACTER_NAME = "PlayerCharacter"
PLAYER_CHARACTER_PATH = f"{WORLD_ROOT_PATH}/{PLAYER_CHARACTER_NAME}"

PLAYER_FIRST_PERSON_CAMERA_NAME = "first_person_camera"
PLAYER_FIRST_PERSON_CAMERA_PATH = f"{PLAYER_CHARACTER_PATH}/{PLAYER_FIRST_PERSON_CAMERA_NAME}"

DEFAULT_PLAYER_SPAWNPOINT_NAME = "PlayerSpawnPoint_02"

_DEFAULT_VIEW_TYPE_SETTING = "/younite/camera/defaultViewType"
_SPAWNPOINTS_FOR_VIEW = {
    "firstPerson": "PlayerSpawnPoint_01",
    "birdEye": "PlayerSpawnPoint_02",
}


def get_default_view_type() -> str:
    """Read the configured default view type from carb settings, falling back to 'firstPerson'."""
    try:
        import carb
        val = carb.settings.get_settings().get(_DEFAULT_VIEW_TYPE_SETTING)
        if val and str(val).strip() in ("firstPerson", "birdEye"):
            return str(val).strip()
    except Exception:
        pass
    return "firstPerson"


def default_spawnpoint_for_view(view_type: str) -> str:
    return _SPAWNPOINTS_FOR_VIEW.get(view_type, DEFAULT_PLAYER_SPAWNPOINT_NAME)


def spawn_point_path(spawn_point_name: str) -> str:
    return f"{WORLD_ROOT_PATH}/{str(spawn_point_name).strip('/')}"


def player_camera_path(
    *,
    player_path: str = PLAYER_CHARACTER_PATH,
    camera_name: str = PLAYER_FIRST_PERSON_CAMERA_NAME,
) -> str:
    return f"{str(player_path).rstrip('/')}/{str(camera_name).lstrip('/')}"


def get_valid_prim(stage, path: str):
    """Return prim at path if valid, else None."""
    try:
        prim = stage.GetPrimAtPath(str(path))
        if prim and prim.IsValid():
            return prim
    except Exception:
        pass
    return None


def find_spawn_point_prim(stage, spawn_point_name: str):
    """
    Find a spawn point Xform prim under /World.

    - Absolute prim path (``/World/CmsPlacements/<id>/tutorial_spawnpoint``)
    - ``/World/<name>``
    - One level down (``/World/<child>/<name>``) — nav-tour spawn under the guide
    - Last resort: PrimRange of ``/World`` (expensive on the city+stadium stage)
    """
    try:
        from pxr import Usd, UsdGeom
    except Exception:
        Usd = None
        UsdGeom = None

    name = str(spawn_point_name or "").strip()
    if not name or not stage:
        return None, None

    def _as_xform(prim, path):
        if prim and (UsdGeom is None or prim.IsA(UsdGeom.Xform)):
            return prim, path
        return None, None

    if name.startswith("/"):
        found = _as_xform(get_valid_prim(stage, name), name)
        if found[0]:
            return found
        return None, None

    direct_path = spawn_point_path(name)
    found = _as_xform(get_valid_prim(stage, direct_path), direct_path)
    if found[0]:
        return found

    # Session tutorial spawn is a child of the guide avatar, not /World/<name>.
    # Check /World/*/<name> before PrimRange — a full city walk hitch is visible.
    world = get_valid_prim(stage, WORLD_ROOT_PATH)
    if world:
        try:
            for child in world.GetChildren():
                try:
                    nested = child.GetChild(name)
                    if not nested or not nested.IsValid():
                        continue
                    hit = _as_xform(nested, str(nested.GetPath()))
                    if hit[0]:
                        return hit
                except Exception:
                    continue
        except Exception:
            pass

    if not world or (Usd is None):
        return None, None

    try:
        for p in Usd.PrimRange(world):
            try:
                if not (p and p.IsValid()):
                    continue
                if UsdGeom is not None and (not p.IsA(UsdGeom.Xform)):
                    continue
                if p.GetName() == name:
                    return p, str(p.GetPath())
                dn = p.GetDisplayName() or p.GetMetadata("displayName")
                if dn == name:
                    return p, str(p.GetPath())
            except Exception:
                continue
    except Exception:
        pass

    return None, None
