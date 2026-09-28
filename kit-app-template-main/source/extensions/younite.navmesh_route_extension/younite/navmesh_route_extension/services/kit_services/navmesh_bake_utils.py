"""
Shared NavMesh baking utilities.

Standalone async functions for ensuring NavMesh readiness, changing agent
settings, and triggering rebakes.  Used by both NavMeshRouteService (service-
level pre-bake) and RouteInstance (per-route initial wait).
"""
from __future__ import annotations

import time

_NAVMESH_BAKE_TIMEOUT_SEC = 30.0
_NAVMESH_SETTINGS_REBAKE_TIMEOUT_SEC = 120.0
_CFG = "/exts/omni.anim.navigation.core/navMesh/config"

# omni.anim.navigation carb agent lengths are centimetres. USD customLayerData
# and our Python presets are metres. Recast converts; baked handles report metres.
_CARB_CM_PER_METRE = 100.0
_LENGTH_KEYS = frozenset(
    {
        "agentMaxRadius",
        "agentMaxStepHeight",
        "agentMinHeight",
        "agentMinIslandRadius",
        "agentMinRadius",
        "agentSamplingDistance",
        "voxelCeiling",
        "agentHeight",
        "agentRadius",
        "cellSize",
        "cellHeight",
    }
)


def _to_carb_cm(key: str, metres: float) -> float:
    """Map a metre Python/USD length onto Kit carb centimetres."""
    if key not in _LENGTH_KEYS:
        return metres
    return metres * _CARB_CM_PER_METRE


async def wait_for_navmesh_ready(*, timeout_sec: float = _NAVMESH_BAKE_TIMEOUT_SEC, log_prefix: str = "NAVMESH") -> bool:
    """Ensure a baked NavMesh is available, triggering a bake if needed.

    All waits are predicate-driven with a wall-clock deadline.
    """
    try:
        import omni.kit.app as kit_app
        import omni.anim.navigation.core as nav_module

        inav = nav_module.acquire_interface()
        if not inav:
            print(f"[{log_prefix}] No navigation interface for pre-bake")
            return True

        deadline = time.monotonic() + timeout_sec

        if hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking():
            print(f"[{log_prefix}] NavMesh bake already in progress, waiting...")
            while time.monotonic() < deadline:
                await kit_app.get_app().next_update_async()
                if not inav.is_navmesh_baking():
                    print(f"[{log_prefix}] NavMesh bake completed")
                    return True
            print(f"[{log_prefix}] NavMesh bake timed out (already-in-progress)")
            return False

        navmesh = inav.get_navmesh()
        if navmesh:
            return True

        print(f"[{log_prefix}] No baked NavMesh found — triggering auto-bake...")
        _trigger_bake(inav, log_prefix)

        for _ in range(10):
            await kit_app.get_app().next_update_async()

        frame = 0
        while time.monotonic() < deadline:
            await kit_app.get_app().next_update_async()
            is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
            if not is_baking:
                nm = inav.get_navmesh()
                if nm:
                    print(f"[{log_prefix}] NavMesh auto-bake completed successfully")
                    return True
                if frame < 30:
                    frame += 1
                    continue
                print(f"[{log_prefix}] Bake finished but no navmesh available")
                return False
            frame += 1
            if frame % 60 == 0:
                print(f"[{log_prefix}] Auto-bake in progress... ({frame / 60:.1f}s)")

        print(f"[{log_prefix}] Auto-bake timed out")
        return False
    except Exception as e:
        print(f"[{log_prefix}] wait_for_navmesh_ready exception: {e}")
        return True


def _trigger_bake(inav, log_prefix: str = "NAVMESH") -> None:
    """Call whichever bake API exists on the navigation interface."""
    try:
        if hasattr(inav, "start_navmesh_baking"):
            inav.start_navmesh_baking()
        elif hasattr(inav, "bake"):
            inav.bake()
        elif hasattr(inav, "bake_navmesh"):
            inav.bake_navmesh()
        else:
            print(f"[{log_prefix}] No bake API found on navigation interface")
    except Exception as e:
        print(f"[{log_prefix}] Bake trigger failed: {e}")


def apply_agent_settings(agent_settings: dict, *, persist: bool = False) -> None:
    """Write agent keys to live carb (lengths in centimetres).

    ``agent_settings`` is metres (USD / Python). ``persist`` also overwrites
    Kit's persistent store so factory cm defaults stay aligned with walking.
    """
    import carb.settings

    settings = carb.settings.get_settings()
    changed = []
    for key, value in agent_settings.items():
        metres = float(value)
        fv = _to_carb_cm(key, metres)
        path = f"{_CFG}/{key}"
        old_val = settings.get(path)
        settings.set(path, fv)
        if persist:
            settings.set(f"/persistent{path}", fv)
        try:
            old_f = float(old_val) if old_val is not None else None
        except (TypeError, ValueError):
            old_f = None
        if old_f is None or abs(old_f - fv) > 1e-6:
            changed.append(f"{key}: {old_val} -> {fv}")
    if changed:
        dest = "carb+persistent" if persist else "carb"
        print(f"[NAVMESH_ROUTE] navMesh config ({dest}): " + ", ".join(changed))


async def change_agent_settings_and_rebake(agent_settings: dict) -> bool:
    """Update live navmesh agent settings, then rebake.

    Dual-mode swaps must not persist wheelchair values into Kit's settings store
    or overwrite walking ``customLayerData`` on the root layer.
    """
    try:
        import omni.kit.app as kit_app
        import omni.anim.navigation.core as nav_module

        apply_agent_settings(agent_settings, persist=False)

        inav = nav_module.acquire_interface()
        if not inav:
            print("[NAVMESH_ROUTE] No navigation interface for rebake")
            return False

        if hasattr(inav, "clear_cache_dir"):
            try:
                inav.clear_cache_dir()
            except Exception:
                pass

        t0 = time.monotonic()
        _trigger_bake(inav, "NAVMESH_ROUTE")

        for _ in range(10):
            await kit_app.get_app().next_update_async()

        step_height = agent_settings.get("agentMaxStepHeight")
        last_log = 0.0
        while True:
            elapsed = time.monotonic() - t0
            await kit_app.get_app().next_update_async()
            is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
            if not is_baking:
                nm = inav.get_navmesh()
                if nm:
                    actual = nm.get_agent_max_step_height() if hasattr(nm, "get_agent_max_step_height") else "?"
                    print(
                        f"[NAVMESH_ROUTE] Rebake completed in {elapsed:.1f}s "
                        f"(stepHeight requested={step_height}, baked={actual})"
                    )
                    return True
                if elapsed < 2.0:
                    continue
                print(f"[NAVMESH_ROUTE] Rebake finished but no navmesh available ({elapsed:.1f}s)")
                return False
            if elapsed - last_log >= 5.0:
                print(f"[NAVMESH_ROUTE] Rebake in progress... ({elapsed:.1f}s)")
                last_log = elapsed
            if elapsed >= _NAVMESH_SETTINGS_REBAKE_TIMEOUT_SEC:
                print(
                    f"[NAVMESH_ROUTE] Rebake timed out after {elapsed:.1f}s "
                    f"(still baking={is_baking})"
                )
                return False
    except Exception as e:
        print(f"[NAVMESH_ROUTE] change_agent_settings_and_rebake error: {e}")
        return False


async def rebake_navmesh() -> bool:
    """Trigger a NavMesh rebake without changing agent settings."""
    try:
        import omni.kit.app as kit_app
        import omni.anim.navigation.core as nav_module

        inav = nav_module.acquire_interface()
        if not inav:
            print("[NAVMESH_ROUTE] No navigation interface for rebake")
            return False

        if hasattr(inav, "clear_cache_dir"):
            try:
                inav.clear_cache_dir()
            except Exception:
                pass

        t0 = time.monotonic()
        _trigger_bake(inav, "NAVMESH_ROUTE")

        for _ in range(10):
            await kit_app.get_app().next_update_async()

        last_log = 0.0
        while True:
            elapsed = time.monotonic() - t0
            await kit_app.get_app().next_update_async()
            is_baking = hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking()
            if not is_baking:
                nm = inav.get_navmesh()
                if nm:
                    print(f"[NAVMESH_ROUTE] Rebake completed in {elapsed:.1f}s")
                    return True
                if elapsed < 2.0:
                    continue
                print(f"[NAVMESH_ROUTE] Rebake finished but no navmesh available ({elapsed:.1f}s)")
                return False
            if elapsed - last_log >= 5.0:
                print(f"[NAVMESH_ROUTE] Rebake in progress... ({elapsed:.1f}s)")
                last_log = elapsed
            if elapsed >= _NAVMESH_SETTINGS_REBAKE_TIMEOUT_SEC:
                print(
                    f"[NAVMESH_ROUTE] Rebake timed out after {elapsed:.1f}s "
                    f"(still baking={is_baking})"
                )
                return False
    except Exception as e:
        print(f"[NAVMESH_ROUTE] rebake_navmesh error: {e}")
        return False
