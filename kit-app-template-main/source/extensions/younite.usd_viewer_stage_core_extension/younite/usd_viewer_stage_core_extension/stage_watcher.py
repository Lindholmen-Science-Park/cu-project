import asyncio
import math

import carb
import omni.kit.app as kit_app

from .stage_readiness import stage_readiness
from .stage_loading_phase import (
    stage_loading_phase,
    PHASE_LOADING_ASSETS,
    PHASE_INITIALIZING,
    PHASE_READY_FOR_PLAYER,
    PHASE_IDLE,
)


class StageWatcher:
    """
    Watches Kit stage events and runs the stage init timing sequence:
    OPENED -> ASSETS_LOADED -> settle waits -> timeline start -> signal player init.

    This is extracted from the old monolithic extension.py and kept behaviorally similar,
    but without owning the per-frame update loop (PlayerCore owns that).
    """

    READY_FOR_PLAYER_SETTING = "/younite/player/readyForPlayer"

    def __init__(self, *, settings=None, track_task_cb=None):
        self._settings = settings
        self._track_task = track_task_cb or (lambda t: t)

        self._stage_opened = False
        self._assets_loaded = False
        self._timeline_started = False
        self._initialization_in_progress = False
        self._initialization_complete = False

        self._stage_subscription = None

    def start(self):
        """Subscribe to stage events early (before SetupExtension opens the stage)."""
        try:
            import omni.usd

            usd_context = omni.usd.get_context()
            self._stage_subscription = usd_context.get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event, name="StageCore Stage Event Watcher"
            )

            # Initialize the settings-backed gate to a known value
            try:
                s = self._settings if self._settings else carb.settings.get_settings()
                s.set(self.READY_FOR_PLAYER_SETTING, False)
            except Exception:
                pass

            # If stage already open, mark it but still wait for ASSETS_LOADED
            stage = usd_context.get_stage()
            if stage:
                self._stage_opened = True
        except Exception as e:
            print(f"[stage_core] stage watcher start failed: {e}")

    def stop(self):
        self._stage_subscription = None

    def _on_stage_event(self, event):
        try:
            import omni.usd

            event_type = event.type if hasattr(event, "type") else None
            if event_type is None:
                return

            if event_type == int(omni.usd.StageEventType.OPENED):
                print("[stage_core] [STAGE] ✓ Stage OPENED")
                self._stage_opened = True
                try:
                    stage_readiness.mark_opened()
                except Exception:
                    pass
                try:
                    stage_loading_phase.set_phase(PHASE_LOADING_ASSETS, "Loading assets...")
                except Exception:
                    pass

            elif event_type == int(omni.usd.StageEventType.ASSETS_LOADED):
                if self._assets_loaded and self._initialization_complete:
                    return
                self._assets_loaded = True
                try:
                    stage_readiness.mark_assets_loaded()
                except Exception:
                    pass
                self._track_task(asyncio.ensure_future(self._wait_then_initialize()))

            elif event_type == int(omni.usd.StageEventType.CLOSED):
                self._stage_opened = False
                self._assets_loaded = False
                self._timeline_started = False
                self._initialization_in_progress = False
                self._initialization_complete = False
                try:
                    stage_readiness.mark_closed()
                except Exception:
                    pass
                try:
                    stage_loading_phase.set_phase(PHASE_IDLE, "Stage closed")
                except Exception:
                    pass
                try:
                    s = self._settings if self._settings else carb.settings.get_settings()
                    s.set(self.READY_FOR_PLAYER_SETTING, False)
                except Exception:
                    pass
        except Exception:
            pass

    async def _wait_then_initialize(self):
        try:
            print("[stage_core] ⏳ Waiting for Hydra to start processing instancers (60 frames)...")
            for _ in range(60):
                await kit_app.get_app().next_update_async()
            self._check_and_start_initialization()
        except Exception as e:
            print(f"[stage_core] wait_then_initialize error: {e}")
            self._check_and_start_initialization()

    def _check_and_start_initialization(self):
        if self._initialization_complete or self._initialization_in_progress:
            return
        print(f"[stage_core] init readiness: opened={self._stage_opened}, assetsLoaded={self._assets_loaded}")
        if self._stage_opened and self._assets_loaded:
            self._track_task(asyncio.ensure_future(self._initialize_after_loading()))

    def _ensure_terrain_payloads_loaded(self):
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                print("[stage_core] ⚠️ No stage for terrain payload load")
                return
            terrain_paths = [
                "/main_scene/World/City_tile_01/Root/_0071_CU_DT_8km2_Terrain_Generation",
                "/World/City_tile_01/Root/_0071_CU_DT_8km2_Terrain_Generation",
            ]
            for path in terrain_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    if prim.HasPayload() and not prim.IsLoaded():
                        prim.Load()
                        print(f"[stage_core] ✓ Loaded terrain payload at {path}")
                    break
        except Exception as e:
            print(f"[stage_core] terrain payload load error: {e}")

    async def _initialize_after_loading(self):
        try:
            if self._initialization_in_progress:
                return
            self._initialization_in_progress = True
            try:
                stage_loading_phase.set_phase(PHASE_INITIALIZING, "Initializing simulation...")
            except Exception:
                pass

            # Step 1: enable simulation loop
            try:
                s = self._settings if self._settings else carb.settings.get_settings()
                s.set("/app/runLoops/mainLoop/simulationEnabled", True)
                print("[stage_core] ✓ Simulation enabled")
            except Exception as e:
                print(f"[stage_core] ⚠️ Could not set simulationEnabled: {e}")

            # Step 1.5: ensure terrain payloads loaded
            self._ensure_terrain_payloads_loaded()

            # Step 1.6: instancer settle wait (copied behavior)
            print("[stage_core] ⏳ Waiting for instanced geometry to initialize (120 frames)...")
            for _ in range(120):
                await kit_app.get_app().next_update_async()

            # Step 2: start timeline
            import omni.timeline

            timeline = omni.timeline.get_timeline_interface()
            if not timeline:
                print("[stage_core] ❌ Timeline interface not available")
                self._initialization_in_progress = False
                return
            if not timeline.is_playing():
                timeline.play()
                await kit_app.get_app().next_update_async()

            self._timeline_started = bool(timeline.is_playing())
            if not self._timeline_started:
                print("[stage_core] ❌ Timeline failed to start")
                self._initialization_in_progress = False
                return

            try:
                stage_readiness.mark_timeline_started()
            except Exception:
                pass

            # Step 3: wait one frame for physics to initialize
            await kit_app.get_app().next_update_async()

            # Instead of setting up CCT here, signal PlayerCore via settings-backed gate
            try:
                stage_loading_phase.set_phase(PHASE_READY_FOR_PLAYER, "Preparing player...")
            except Exception:
                pass
            try:
                s = self._settings if self._settings else carb.settings.get_settings()
                s.set(self.READY_FOR_PLAYER_SETTING, True)
                print("[stage_core] ✓ readyForPlayer set (settings-backed)")
            except Exception as e:
                print(f"[stage_core] could not set readyForPlayer: {e}")

            self._initialization_complete = True
            self._initialization_in_progress = False
        except Exception as e:
            print(f"[stage_core] initialize_after_loading error: {e}")
            self._initialization_in_progress = False

