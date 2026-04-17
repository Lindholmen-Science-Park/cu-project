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

# Agent setting keys read from customLayerData.navmeshSettings
_AGENT_KEYS = (
    "agentMaxFloorSlope", "agentMaxRadius", "agentMaxStepHeight",
    "agentMinHeight", "agentMinIslandRadius", "agentMinRadius",
    "agentSamplingDistance",
)

# Complete wheelchair agent settings — fully explicit, never inherits
# from the scene defaults so the two modes can evolve independently.
_WHEELCHAIR_SETTINGS: Dict[str, float] = {
    "agentMaxFloorSlope": 45.0,
    "agentMaxRadius": 50.0,
    "agentMaxStepHeight": 5.0,
    "agentMinHeight": 150.0,
    "agentMinIslandRadius": 500.0,
    "agentMinRadius": 20.0,
    "agentSamplingDistance": 20.0,
}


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
        do_settings_rebake: Callable[[dict], Awaitable[bool]],
        recalc_routes: Callable[[], None],
    ):
        self._do_rebake = do_rebake
        self._do_settings_rebake = do_settings_rebake
        self._recalc_routes = recalc_routes
        self._providers: Dict[str, NavMeshAreaProvider] = {}
        self._bake_lock = asyncio.Lock()
        self._scene_agent_defaults: Dict[str, float] = {}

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

    # -- Agent defaults (single source of truth) -----------------------------

    def read_scene_agent_defaults(self) -> None:
        """Read the walking-mode agent settings from the scene's customLayerData.

        Called once at first bake.  The values in ``main_scene.usda``
        ``customLayerData.navmeshSettings`` are the single source of truth
        for the walking preset.
        """
        import omni.usd

        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return

        root_layer = stage.GetRootLayer()
        custom_data = root_layer.customLayerData or {}
        nav_settings = custom_data.get("navmeshSettings", {})

        defaults: Dict[str, float] = {}
        for key in _AGENT_KEYS:
            val = nav_settings.get(key)
            if val is not None:
                defaults[key] = float(val)

        if defaults:
            self._scene_agent_defaults = defaults
            print(f"[BAKE_ORCH] Walking defaults from scene: {defaults}")
        else:
            print("[BAKE_ORCH] ⚠ No agent settings found in customLayerData")

    def get_agent_settings_for_mode(self, mode: str) -> Optional[Dict[str, float]]:
        """Return the full agent settings dict for a given mode.

        ``"walking"`` returns the scene defaults (from USD).
        ``"wheelchair"`` returns ``_WHEELCHAIR_SETTINGS`` (fully explicit,
        independent of scene defaults).
        Returns ``None`` for unknown modes.
        """
        mode = mode.strip().lower()
        if mode == "walking":
            if not self._scene_agent_defaults:
                self.read_scene_agent_defaults()
            return dict(self._scene_agent_defaults)
        if mode == "wheelchair":
            return dict(_WHEELCHAIR_SETTINGS)
        return None

    # -- Area registration ---------------------------------------------------

    def ensure_areas_registered(self) -> None:
        """Check that every provider-declared area already exists in customLayerData.

        The baker reads ``customLayerData.navmeshSettings.areas`` **once at
        stage load** — runtime additions are ignored until the scene is saved
        and reloaded.  This method detects missing entries so a warning can
        be logged; it still writes them to ``customLayerData`` so that a
        subsequent save captures them for the next session.
        """
        if not self._scene_agent_defaults:
            self.read_scene_agent_defaults()

        import omni.usd
        from pxr import Gf

        ctx = omni.usd.get_context()
        stage = ctx.get_stage()
        if not stage:
            return

        root_layer = stage.GetRootLayer()
        custom_data = dict(root_layer.customLayerData)
        nav_settings = dict(custom_data.get("navmeshSettings", {}))
        raw_areas = nav_settings.get("areas", {})
        areas = dict(raw_areas) if raw_areas else {}

        existing_names: set = set()
        for v in areas.values():
            try:
                name = v.get("areaName") if hasattr(v, "get") else None
                if name:
                    existing_names.add(str(name))
            except Exception:
                pass

        next_id = max((int(k) for k in areas if str(k).isdigit()), default=-1) + 1

        provider_defs: list = []
        for provider in self._providers.values():
            if hasattr(provider, "get_area_definitions"):
                try:
                    provider_defs.extend(provider.get_area_definitions())
                except Exception as exc:
                    print(f"[BAKE_ORCH] get_area_definitions failed for "
                          f"'{provider.name}': {exc}")

        added: List[str] = []
        for defn in provider_defs:
            name = defn.get("areaName")
            if not name or name in existing_names:
                continue
            raw_color = defn.get("color", [0.5, 0.5, 0.5])
            if isinstance(raw_color, (list, tuple)):
                color = Gf.Vec3f(float(raw_color[0]), float(raw_color[1]),
                                 float(raw_color[2]))
            else:
                color = raw_color
            areas[str(next_id)] = {
                "areaName": str(name),
                "color": color,
                "defaultCost": float(defn.get("defaultCost", 1.0)),
            }
            existing_names.add(name)
            added.append(name)
            next_id += 1

        if added:
            nav_settings["areas"] = areas
            custom_data["navmeshSettings"] = nav_settings
            try:
                root_layer.customLayerData = custom_data
            except Exception as exc:
                print(f"[BAKE_ORCH] customLayerData write failed: {exc}")

            print(f"[BAKE_ORCH] ⚠ {len(added)} area(s) missing from main_scene.usda: "
                  f"{added}  — add them to customLayerData.navmeshSettings.areas, "
                  f"save, and reload for the baker to recognise them")
        else:
            print(f"[BAKE_ORCH] All {len(existing_names)} area(s) present in customLayerData — OK")

    @staticmethod
    def log_baked_navmesh_areas() -> None:
        """Diagnostic: print what areas the baked navmesh actually contains."""
        try:
            import omni.anim.navigation.core as nav_module
            inav = nav_module.acquire_interface()
            if not inav:
                return
            nm = inav.get_navmesh()
            if not nm:
                return
            count = nm.get_area_count()
            names = []
            for i in range(count):
                n = nm.get_area_name(i)
                names.append(n)
            print(f"[BAKE_ORCH] Baked navmesh has {count} area(s): {names}")
        except Exception as exc:
            print(f"[BAKE_ORCH] navmesh area diagnostic failed: {exc}")

    # -- LOD coordination ---------------------------------------------------
    #
    # In bird-eye view the stadium uses the "light" LOD which deactivates
    # interior prims (corridors, stairs, etc.). The NavMesh baker reads
    # currently-loaded geometry, so a bake performed while light LOD is
    # active produces an incomplete navmesh missing all interior walkable
    # surfaces. Before any bake we therefore force the stadium back to the
    # "full" LOD; once the bake finishes we restore "light" so the user's
    # bird-eye view is unaffected. The interior pop-in is invisible from
    # above (the roof occludes it).

    async def _ensure_full_lod_for_bake(self) -> Optional[str]:
        """If currently in bird-eye with light LOD, switch to full and wait.

        Returns the LOD value to restore after the bake (``"light"``) or
        ``None`` when no switch was needed / possible.
        """
        try:
            import carb
            settings = carb.settings.get_settings()

            view_type = str(settings.get("/younite/camera/viewType") or "").strip()
            if view_type != "birdEye":
                return None

            current_lod = str(settings.get("/younite/stadium/currentLod") or "").strip()
            if current_lod != "light":
                return None

            try:
                import carb.eventdispatcher as _ed
                _ed.get_eventdispatcher().dispatch_event(
                    "stadiumLodToggle", {"lod": "full"}
                )
            except Exception as exc:
                print(f"[BAKE_ORCH] failed to dispatch stadiumLodToggle (full): {exc}")
                return None

            ok = await self._await_lod("full", deadline_sec=10.0)
            if not ok:
                print("[BAKE_ORCH] timed out waiting for full LOD before bake — proceeding anyway")
            else:
                print("[BAKE_ORCH] LOD switched to full for bake (will restore to light)")
            return "light"
        except Exception as exc:
            print(f"[BAKE_ORCH] _ensure_full_lod_for_bake error: {exc}")
            return None

    async def _restore_lod(self, target_lod: str) -> None:
        try:
            import carb.eventdispatcher as _ed
            _ed.get_eventdispatcher().dispatch_event(
                "stadiumLodToggle", {"lod": target_lod}
            )
            ok = await self._await_lod(target_lod, deadline_sec=10.0)
            if not ok:
                print(f"[BAKE_ORCH] timed out waiting for LOD restore to '{target_lod}'")
            else:
                print(f"[BAKE_ORCH] LOD restored to '{target_lod}' after bake")
        except Exception as exc:
            print(f"[BAKE_ORCH] failed to restore LOD '{target_lod}': {exc}")

    @staticmethod
    async def _await_lod(target: str, *, deadline_sec: float) -> bool:
        import time
        import carb
        import omni.kit.app as kit_app

        deadline = time.monotonic() + deadline_sec
        settings = carb.settings.get_settings()
        app = kit_app.get_app()
        while time.monotonic() < deadline:
            cur = str(settings.get("/younite/stadium/currentLod") or "").strip()
            if cur == target:
                return True
            await app.next_update_async()
        return False

    # -- Rebake entry-point -------------------------------------------------

    async def request_rebake(self, *, agent_settings: Optional[Dict[str, float]] = None) -> bool:
        """The single entry-point every caller should use.

        ``agent_settings`` is an optional dict of navmesh agent config
        overrides (e.g. ``{"agentMaxStepHeight": 50, "agentMaxRadius": 15}``).
        When provided, all listed settings are applied before baking.
        Returns True when the bake succeeds.
        """
        async with self._bake_lock:
            self.ensure_areas_registered()

            # Force full LOD before bake so the navmesh covers stadium
            # interiors even when the user is currently in bird-eye view.
            lod_to_restore = await self._ensure_full_lod_for_bake()

            try:
                active_names: List[str] = []

                for provider in self._providers.values():
                    if provider.is_active():
                        active_names.append(provider.name)
                        try:
                            provider.prepare_for_bake()
                        except Exception as exc:
                            print(f"[BAKE_ORCH] prepare_for_bake failed for '{provider.name}': {exc}")

                settings_summary = f", settings={agent_settings}" if agent_settings else ""
                print(f"[BAKE_ORCH] Rebaking (active providers: {active_names or 'none'}{settings_summary})")

                if agent_settings:
                    ok = await self._do_settings_rebake(agent_settings)
                else:
                    ok = await self._do_rebake()

                # 3. Post-bake diagnostics: what did the baker actually produce?
                self.log_baked_navmesh_areas()

                # 4. Post-bake: let active providers clean up (e.g. hide visuals).
                for provider in self._providers.values():
                    if provider.is_active():
                        try:
                            provider.after_bake()
                        except Exception as exc:
                            print(f"[BAKE_ORCH] after_bake failed for '{provider.name}': {exc}")

                # 5. Recalculate all active routes with the fresh NavMesh.
                try:
                    self._recalc_routes()
                except Exception as exc:
                    print(f"[BAKE_ORCH] recalc_routes failed: {exc}")

                return ok
            finally:
                if lod_to_restore:
                    await self._restore_lod(lod_to_restore)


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

    def get_area_definitions(self) -> list:
        """Return one area definition per discovered camera."""
        try:
            from ...scripts.camera_navmesh_areas import get_camera_area_names, _CAMERA_COLORS
            names = get_camera_area_names()
            defs = []
            for i, area_name in enumerate(names.values()):
                color = _CAMERA_COLORS[i % len(_CAMERA_COLORS)][0]
                defs.append({
                    "areaName": area_name,
                    "color": list(color),
                    "defaultCost": 1.0,
                })
            return defs
        except Exception:
            return []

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

    def get_area_definitions(self) -> list:
        """Return one area definition per discovered sound location."""
        try:
            from younite.sound_area_extension.scripts.sound_navmesh_areas import (
                get_sound_location_names, _SOUND_COLORS,
            )
            names = get_sound_location_names()
            defs = []
            for i, area_name in enumerate(names.values()):
                color = _SOUND_COLORS[i % len(_SOUND_COLORS)][0]
                defs.append({
                    "areaName": area_name,
                    "color": list(color),
                    "defaultCost": 1.0,
                })
            return defs
        except Exception:
            return []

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
