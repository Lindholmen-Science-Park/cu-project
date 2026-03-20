"""
Predicate-driven readiness for camera / view transitions.

Waits until the stadium LOD variant matches the requested view type,
polling once per Kit update.  A monotonic deadline caps total wait
(safety only); there is no fixed "success path" frame count.

Teleport correctness is *not* verified here — ``move_player_to_spawnpoint``
is synchronous and its return value already indicates success/failure.
"""

from __future__ import annotations

import time
from typing import Optional

_SKANDINAVIUM = "/World/Skandinavium"
_LOD_VARIANT_SET = "lod"


def _expected_stadium_lod_for_view_type(view_type: str) -> Optional[str]:
    if view_type == "birdEye":
        return "light"
    if view_type == "firstPerson":
        return "full"
    return None


def _read_stadium_lod(stage) -> Optional[str]:
    try:
        prim = stage.GetPrimAtPath(_SKANDINAVIUM)
        if not prim or not prim.IsValid():
            return None
        vset = prim.GetVariantSet(_LOD_VARIANT_SET)
        if not vset:
            return None
        return vset.GetVariantSelection()
    except Exception:
        return None


async def await_stadium_lod_for_view_type(view_type: str, *, deadline: float) -> bool:
    """True if LOD matches (or stadium/variant missing — nothing to wait on). False if deadline passed."""
    import omni.kit.app as kit_app
    import omni.usd

    expected = _expected_stadium_lod_for_view_type(view_type)
    if expected is None:
        return True

    while time.monotonic() < deadline:
        stage = omni.usd.get_context().get_stage()
        if stage:
            cur = _read_stadium_lod(stage)
            if cur is None:
                return True
            if cur == expected:
                return True
        await kit_app.get_app().next_update_async()
    return False


async def await_view_transition_scene_ready(
    view_type: str,
    *,
    deadline: float,
) -> None:
    """
    Wait until the stadium LOD variant matches *view_type*.
    Logs on timeout; callers still dispatch viewTransitionReady so the UI never sticks.
    """
    expected = _expected_stadium_lod_for_view_type(view_type)

    if expected is not None:
        lod_ok = await await_stadium_lod_for_view_type(view_type, deadline=deadline)
        if not lod_ok:
            print(
                f"[view_transition_readiness] deadline waiting for stadium LOD "
                f"(want {expected!r} for {view_type})"
            )
