"""
NavMesh Bake Orchestrator

Centralises the rebake lifecycle so that every bake automatically
includes all currently-active area providers (cameras, incidents,
sound areas, etc.).  Callers only need to call
``orchestrator.request_rebake()`` — they never have to know about
other providers.

Provider protocol
-----------------
Any object with ``name``, ``is_active()``, ``prepare_for_bake()``,
``after_bake()``, and ``remove_areas()`` can be registered.
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable, Awaitable, Dict, List, Optional, Protocol, runtime_checkable


# ---------------------------------------------------------------------------
# Provider protocol
# ---------------------------------------------------------------------------

@runtime_checkable
class NavMeshAreaProvider(Protocol):
    @property
    def name(self) -> str: ...

    def is_active(self) -> bool:
        """True when this provider's areas should be included in the bake."""
        ...

    def prepare_for_bake(self) -> None:
        """Ensure area prims exist on the nav layer (synchronous)."""
        ...

    def after_bake(self) -> None:
        """Post-bake cleanup (e.g. hide debug visuals)."""
        ...

    def remove_areas(self) -> None:
        """Delete area prims from the nav layer."""
        ...


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class NavMeshBakeOrchestrator:
    """Single entry-point for all NavMesh rebakes.

    * Maintains a registry of ``NavMeshAreaProvider`` instances.
    * Before every bake, calls ``prepare_for_bake()`` on each *active*
      provider so its area prims are present for the baker.
    * After every bake, calls ``after_bake()`` on each *active* provider
      (e.g. to hide debug visuals).
    * Serialises concurrent rebake requests with an ``asyncio.Lock``.
    """

    def __init__(
        self,
        do_rebake: Callable[[], Awaitable[bool]],
        do_step_height_rebake: Callable[[float], Awaitable[bool]],
        recalc_routes: Callable[[], None],
    ):
        self._do_rebake = do_rebake
        self._do_step_height_rebake = do_step_height_rebake
        self._recalc_routes = recalc_routes
        self._providers: Dict[str, NavMeshAreaProvider] = {}
        self._bake_lock = asyncio.Lock()

    # -- Provider registry --------------------------------------------------

    def register_provider(self, provider: NavMeshAreaProvider) -> None:
        self._providers[provider.name] = provider
        print(f"[BAKE_ORCH] Registered provider '{provider.name}'")

    def unregister_provider(self, name: str) -> None:
        removed = self._providers.pop(name, None)
        if removed:
            print(f"[BAKE_ORCH] Unregistered provider '{name}'")

    def get_provider(self, name: str) -> Optional[NavMeshAreaProvider]:
        return self._providers.get(name)

    # -- Rebake entry-point -------------------------------------------------

    async def request_rebake(self, *, step_height: Optional[float] = None) -> bool:
        """The single entry-point every caller should use.

        Returns True when the bake succeeds.
        """
        async with self._bake_lock:
            active_names: List[str] = []

            # 1. Pre-bake: ensure every active provider's prims are on the
            #    nav layer so the baker picks them up.
            for provider in self._providers.values():
                if provider.is_active():
                    active_names.append(provider.name)
                    try:
                        provider.prepare_for_bake()
                    except Exception as exc:
                        print(f"[BAKE_ORCH] prepare_for_bake failed for '{provider.name}': {exc}")

            print(f"[BAKE_ORCH] Rebaking (active providers: {active_names or 'none'}"
                  f"{f', step_height={step_height}' if step_height is not None else ''})")

            # 2. Actual bake.
            if step_height is not None:
                ok = await self._do_step_height_rebake(step_height)
            else:
                ok = await self._do_rebake()

            # 3. Post-bake: let active providers clean up (e.g. hide visuals).
            for provider in self._providers.values():
                if provider.is_active():
                    try:
                        provider.after_bake()
                    except Exception as exc:
                        print(f"[BAKE_ORCH] after_bake failed for '{provider.name}': {exc}")

            # 4. Recalculate all active routes with the fresh NavMesh.
            try:
                self._recalc_routes()
            except Exception as exc:
                print(f"[BAKE_ORCH] recalc_routes failed: {exc}")

            return ok


# ---------------------------------------------------------------------------
# Concrete providers
# ---------------------------------------------------------------------------

class CameraAreaProvider:
    """Wraps ``camera_navmesh_areas.py`` functions."""

    def __init__(self) -> None:
        self._active = False
        self._show_areas = False

    @property
    def name(self) -> str:
        return "camera_areas"

    def is_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        self._active = bool(active)

    @property
    def show_areas(self) -> bool:
        return self._show_areas

    def set_show_areas(self, visible: bool) -> None:
        self._show_areas = bool(visible)
        from ...scripts.camera_navmesh_areas import set_camera_area_cubes_visible
        set_camera_area_cubes_visible(visible)

    def prepare_for_bake(self) -> None:
        from ...scripts.camera_navmesh_areas import apply_navmesh_api_to_areas, set_camera_area_cubes_visible
        apply_navmesh_api_to_areas()
        set_camera_area_cubes_visible(True)

    def after_bake(self) -> None:
        if not self._show_areas:
            from ...scripts.camera_navmesh_areas import set_camera_area_cubes_visible
            set_camera_area_cubes_visible(False)

    def remove_areas(self) -> None:
        from ...scripts.camera_navmesh_areas import remove_navmesh_api_from_areas
        remove_navmesh_api_from_areas()


class SoundAreaProvider:
    """Wraps ``sound_navmesh_areas.py`` functions (fixed-size areas, cost-only sliders)."""

    def __init__(self) -> None:
        self._active = False
        self._show_areas = False

    @property
    def name(self) -> str:
        return "sound_areas"

    def is_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        self._active = bool(active)

    @property
    def show_areas(self) -> bool:
        return self._show_areas

    def set_show_areas(self, visible: bool) -> None:
        self._show_areas = bool(visible)
        from younite.sound_area_extension.scripts.sound_navmesh_areas import set_sound_areas_visible
        set_sound_areas_visible(visible)

    def prepare_for_bake(self) -> None:
        from younite.sound_area_extension.scripts.sound_navmesh_areas import ensure_sound_areas, set_sound_areas_visible
        ensure_sound_areas()
        set_sound_areas_visible(True)

    def after_bake(self) -> None:
        if not self._show_areas:
            from younite.sound_area_extension.scripts.sound_navmesh_areas import set_sound_areas_visible
            set_sound_areas_visible(False)

    def remove_areas(self) -> None:
        from younite.sound_area_extension.scripts.sound_navmesh_areas import remove_sound_areas
        remove_sound_areas()


class IncidentAreaProvider:
    """Wraps incident placement service.

    Incident prims live permanently on the nav layer once placed, so
    ``prepare_for_bake`` / ``after_bake`` are no-ops.  The provider is
    active whenever at least one incident exists on the stage.
    """

    def __init__(self) -> None:
        self._active = True

    @property
    def name(self) -> str:
        return "incidents"

    def is_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        self._active = bool(active)

    def prepare_for_bake(self) -> None:
        pass

    def after_bake(self) -> None:
        pass

    def remove_areas(self) -> None:
        try:
            from younite.incident_extension.incident_placement_service import (
                remove_all_incidents,
            )
            remove_all_incidents()
        except Exception as exc:
            print(f"[BAKE_ORCH] incident remove_areas failed: {exc}")


class CameraDepthObstacleProvider:
    """Wraps camera-depth obstacle detection.

    Follows the same pattern as ``CameraAreaProvider``: visibility is
    toggled via ``set_camera_depth_areas_visible()`` which lives in this
    module so it runs in the navmesh-route-extension context.
    """

    def __init__(self) -> None:
        self._active = True
        self._show_areas = False

    @property
    def name(self) -> str:
        return "camera_depth_obstacles"

    def is_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        self._active = bool(active)

    @property
    def show_areas(self) -> bool:
        return self._show_areas

    def set_show_areas(self, visible: bool) -> None:
        self._show_areas = bool(visible)
        set_camera_depth_areas_visible(visible)

    def prepare_for_bake(self) -> None:
        set_camera_depth_areas_visible(True)

    def after_bake(self) -> None:
        if not self._show_areas:
            set_camera_depth_areas_visible(False)

    def remove_areas(self) -> None:
        try:
            from younite.camera_depth_extension.obstacle_detection import (
                remove_obstacle_areas,
            )
            remove_obstacle_areas()
        except Exception as exc:
            print(f"[BAKE_ORCH] camera_depth remove_areas failed: {exc}")


# Path must match obstacle_detection.OBSTACLES_PARENT_PATH
_DEPTH_OBSTACLES_ROOT = "/World/CameraDepthObstacles"


def set_camera_depth_areas_visible(visible: bool) -> None:
    """Show / hide the camera-depth obstacle area meshes.

    Routes through the payload orchestrator when available. Falls back
    to direct attr manipulation so the bake orchestrator still works
    if the payload orchestrator hasn't started yet.
    """
    try:
        import omni.usd
        from pxr import Usd, UsdGeom

        ctx = omni.usd.get_context()
        stage = ctx.get_stage()
        if not stage:
            return
        root = stage.GetPrimAtPath(_DEPTH_OBSTACLES_ROOT)
        if not root or not root.IsValid():
            return

        from younite.payload_orchestrator_core_extension import batch_show_hide, Priority
        items = [
            (prim.GetPath().pathString, visible)
            for prim in Usd.PrimRange(root)
            if prim.IsA(UsdGeom.Imageable)
        ]
        if batch_show_hide(items, Priority.MEDIUM, source="camera_depth_obstacles", group="camera_depth_areas"):
            print(f"[BAKE_ORCH] camera_depth areas visible={visible} ({len(items)} prims) -> orchestrator")
            return

        token = UsdGeom.Tokens.inherited if visible else UsdGeom.Tokens.invisible
        count = 0
        for prim in Usd.PrimRange(root):
            if prim.IsA(UsdGeom.Imageable):
                UsdGeom.Imageable(prim).CreateVisibilityAttr().Set(token)
                count += 1
        print(f"[BAKE_ORCH] camera_depth areas visible={visible} ({count} prims)")
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"[BAKE_ORCH] set_camera_depth_areas_visible({visible}) failed: {exc}")
