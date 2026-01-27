# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
# property and proprietary rights in and to this material, related
# documentation and any modifications thereto. Any use, reproduction,
# disclosure or distribution of this material and related documentation
# without an express license agreement from NVIDIA CORPORATION or
# its affiliates is strictly prohibited.

import carb  # Import carb first to ensure it's available
import omni.ext
import omni.kit.app as kit_app
import math

from .stage_loading import LoadingManager
from .stage_management import StageManager
from .services.kit_services.scene_switch_service import SceneSwitchService
from .movement_controller import ModernMovementController
from .messaging_router import MessagingRouter
from .services.kit_services.fog_service import FogService
from .services.kit_services.camera_service import CameraService
from .services.kit_services.weather_service import WeatherService
from .services.kit_services.teleport_service import TeleportService
from .services.kit_services.raycast_service import RaycastService
from .services.kit_services.marker_placement_service import MarkerPlacementService
from .services.kit_services.geo_data_service import GeoDataService
from .services.kit_services.navmesh_route_service import NavMeshRouteService
from .services.api_services.pick_request_service import PickRequestService
from .stage_readiness import stage_readiness


# Any class derived from `omni.ext.IExt` in top level module (defined in
# `python.modules` of `extension.toml`) will be instantiated when extension
# gets enabled and `on_startup(ext_id)` will be called. Later when extension
# gets disabled on_shutdown() is called.
class Extension(omni.ext.IExt):
    """This extension manages creating the loading and stage
    messaging managers with modern Events 2.0 system and carb.input"""
    def on_startup(self):
        """This is called every time the extension is activated."""
        carb.log_info("Messaging extension starting (Events 2.0)")
        
        # Allow legacy messaging extension when present (used to route UI messages in local mode)
        # Movement remains on carb.input; custom UI uses messaging extension data-channel routing.

        # Cache settings interface to avoid repeated acquisitions (performance optimization)
        try:
            import carb.settings as carb_settings
            self._settings = carb_settings.get_settings()
        except Exception:
            self._settings = None

        # Track background tasks we start so they can be cancelled on shutdown
        self._tasks = []

        # Centralized "extra things we do": enabling optional extensions + applying global settings
        try:
            from .services.kit_services.runtime_config_service import configure_runtime
            configure_runtime(settings=self._settings)
        except Exception:
            pass
        
        # Disable manipulator extensions and prim selection for streaming app
        # This ensures prims cannot be selected or manipulated via the viewport
        self._disable_manipulators()
        
        # Initialize retry flag for timeline start
        self._retry_timeline_start = False
        self._verify_timeline_retry = 0  # Counter for verifying timeline actually started
        self._physx_import_retry_count = 0
        self._physx_import_retry_max = 60  # Retry for ~1 second at 60fps
        
        # Initialize NVIDIA controls flag
        self._nvidia_controls_active = False
        self._nvidia_input_bound = False
        
        # Movement speed multiplier (1.0 = normal speed)
        self._movement_speed_multiplier = 1.0
        # Bird-eye mode: lock vertical height (None means unlocked)
        self._bird_eye_locked_height = None

        # Initialize raycast interface for coordinate picking
        self._raycast_interface = None
        try:
            import omni.kit.raycast.query as rcq
            self._raycast_interface = rcq.acquire_raycast_query_interface()
            print("✓ Raycast interface initialized for coordinate picking")
        except Exception as e:
            print(f"⚠️ Failed to initialize raycast interface: {e}")

        # Stage loading state tracking for proper initialization sequence
        self._stage_opened = False
        self._assets_loaded = False
        self._timeline_started = False
        self._initialization_in_progress = False
        self._initialization_complete = False  # Track if initialization has completed successfully

        # Initialize managers
        self._loading_manager: LoadingManager = LoadingManager()
        self._stage_manager: StageManager = StageManager()
        # Scene switching service
        self._scene_switch_service = SceneSwitchService(self)

        # Create our modern movement controller (desktop/mobile-friendly, no pointer lock required)
        try:
            self._movement_controller = ModernMovementController(self._on_movement_update)
        except Exception as e:
            print(f"Could not create ModernMovementController: {e}")

        # DO NOT start timeline immediately - wait for stage and assets to load first
        # Timeline will be started in _initialize_after_loading() after everything is ready

        # Set up stage change watcher to detect when stage is loaded
        self._setup_stage_watcher()
        
        # Check if stage is already loaded (in case we're starting after stage is open)
        import omni.usd
        usd_context = omni.usd.get_context()
        if usd_context.get_stage():
            # Stage already exists - trigger initialization check
            # Note: We'll wait for proper stage events (OPENED + ASSETS_LOADED) before initializing
            # This is handled by the stage watcher, so we don't need to trigger it here
            pass

        # Optional manual trigger for NVIDIA setup (debug only)
        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if stage and not getattr(self, '_physx_initialized', False):
                # Initialize PhysX/CCT for collisions + camera, but we will drive movement ourselves
                self._try_setup_nvidia_controls("/PlayerCharacter")
        except Exception:
            pass

        # Initialize services and central messaging router
        try:
            self._fog_service = FogService()
            # Create callback to reset movement controller rotation state
            def reset_movement_rotation():
                if hasattr(self, '_movement_controller') and self._movement_controller:
                    self._movement_controller.reset_rotation_state()
            self._teleport_service = TeleportService(movement_controller_reset_callback=reset_movement_rotation)
            self._camera_service = CameraService(self._stage_manager, movement_controller_reset_callback=reset_movement_rotation, teleport_service=self._teleport_service)
            self._weather_service = WeatherService()
            
            # Initialize raycast and marker services
            self._marker_service = MarkerPlacementService()
            self._raycast_service = RaycastService(self._raycast_interface, marker_placement_service=self._marker_service)
            self._pick_request_service = PickRequestService(self._raycast_service, marker_placement_service=self._marker_service)
            
            # Initialize geo data service for POI visualization
            self._geo_data_service = GeoDataService()
            # Initialize navmesh route service
            self._navmesh_route_service = NavMeshRouteService()
            # Register legacy messaging outbound event types so AppStreamer forwards them
            # Legacy messaging registration removed (using modern Events 2.0 bridge only)
            try:
                from .services.kit_services.ai_service import AIService
                # Wire direct teleport callback to ensure immediate movement without relying solely on events
                def _teleport_cb(spawnpoint_name: str) -> bool:
                    try:
                        if hasattr(self, "_camera_service") and self._camera_service:
                            return bool(self._camera_service._teleport_player_to_spawn_point(str(spawnpoint_name)))
                    except Exception as _e:
                        print(f"[AI] Teleport callback error: {_e}")
                    return False
                self._ai_service = AIService(teleport_to_spawnpoint_cb=_teleport_cb)
            except Exception as _e:
                self._ai_service = None
                print(f"[AI] ⚠️ Failed to initialize AI service: {_e}")
            self._router = MessagingRouter(
                fog_service=self._fog_service,
                camera_service=self._camera_service,
                weather_service=self._weather_service,
                ai_service=self._ai_service,
                stage_manager=self._stage_manager,
                extension_instance=self,  # Pass extension instance for movement speed control
                pick_request_service=self._pick_request_service,
                geo_data_service=self._geo_data_service,
                navmesh_route_service=self._navmesh_route_service,
                teleport_service=self._teleport_service,
            )
            carb.log_info("Messaging router and services initialized")
            
            # Register outbound events with omni.kit.livestream.messaging
            from .message_utils import register_outbound_events
            outbound_events = [
                "scene.loaded",
                "scene.loading",
                "openedStageResult",
                "updateProgressAmount",
                "updateProgressActivity",
                "loadingStateResponse",
                "getChildrenResponse",
                "makePrimsPickableResponse",
                "resetStageResponse",
                "cameraViewSwitchResponse",
                "physicsControlResponse",
                "pickResult",
                "ai.chat.response",
                "ai.chat.typing",
                "ai.chat.done",
                "movementSpeedChangeResponse",
            ]
            register_outbound_events(outbound_events)
                
        except Exception as e:
            print(f"Failed to initialize router/services: {e}")
        
        # Subscribe to incoming messages from web client via omni.kit.livestream.messaging
        # (single bridge point; semantic events are observed by MessagingRouter)
        try:
            from .services.kit_services.messaging_bridge_service import IncomingMessageBridge
            self._incoming_bridge = IncomingMessageBridge()
            self._incoming_bridge.start()
        except Exception:
            self._incoming_bridge = None
        
        # Subscribe to AI action events
        self._setup_ai_action_handlers()
        
		
        # Spawnpoint teleport events are routed via MessagingRouter.
	
    # ---- Scene switching API ----
    def _reset_runtime_state(self):
        """Reset runtime flags and caches prior to scene switch or re-init."""
        try:
            # Init flags
            self._stage_opened = False
            self._assets_loaded = False
            self._timeline_started = False
            self._initialization_in_progress = False
            self._initialization_complete = False
            # Player/CCT
            self._player_character_path = None
            self._camera_path = None
            self._nv_cct_interface = None
            self._nv_character_controller = None
            self._pending_spawn_rotation = None
            self._physx_initialized = False
            self._nvidia_controls_active = False
            self._nvidia_input_bound = False
            # Movement
            if hasattr(self, '_movement_controller') and self._movement_controller:
                try:
                    self._movement_controller.reset_rotation_state()
                except Exception:
                    pass
        except Exception as e:
            print(f"[SCENE] Reset runtime state failed: {e}")

    def switch_scene(self, target: str):
        """Delegate scene switching to the SceneSwitchService."""
        try:
            self._scene_switch_service.switch_scene(target)
        except Exception as e:
            carb.log_error(f"Scene switch failed: {e}")

    # ---- NavMesh bake hook (stability-first) ----
    def _on_stage_opened(self, resolved_path: str) -> None:
        """
        Called by `SceneSwitchService` after `open_stage_async` completes.

        Important: navmesh *auto* rebake inside `omni.anim.navigation.core` can crash in
        your "light" profile (UJITSO disabled). We keep this best-effort and enforce
        cache-safe settings before starting a bake.
        """
        try:
            import os
            import asyncio

            base = os.path.basename(resolved_path or "").lower()
            if ("navmesh" not in base) and ("nav_mesh" not in base):
                return

            self._track_task(asyncio.ensure_future(self._bake_navmesh_after_stage_settle()))
        except Exception:
            pass

    def _enforce_navmesh_settings(self) -> None:
        """Enforce safe navmesh settings and verify they're applied."""
        import carb.settings
        s = carb.settings.get_settings()
        
        # Set required settings
        settings_map = {
            "/exts/omni.anim.navigation.core/navMesh/cache/enabled": False,
            "/exts/omni.anim.navigation.core/navMesh/cache/enableUjitso": False,
            "/exts/omni.anim.navigation.core/navMesh/config/autoRebakeOnChanges": False,
            "/exts/omni.anim.navigation.core/navMesh/useGpu": True,
        }
        
        for key, value in settings_map.items():
            s.set(key, value)
        
        # Verify critical settings
        auto_rebake = s.get("/exts/omni.anim.navigation.core/navMesh/config/autoRebakeOnChanges")
        if auto_rebake:
            print("[NAVMESH] ⚠️ WARNING: autoRebakeOnChanges is still enabled! This may cause performance issues.")
            s.set("/exts/omni.anim.navigation.core/navMesh/config/autoRebakeOnChanges", False)
        else:
            print("[NAVMESH] ✓ Auto-rebake is disabled (prevents unnecessary re-baking)")
        
        use_gpu = s.get("/exts/omni.anim.navigation.core/navMesh/useGpu")
        if use_gpu:
            print("[NAVMESH] ✓ GPU baking is enabled (faster performance)")
        else:
            print("[NAVMESH] ⚠️ GPU baking is disabled (using CPU - slower but more stable)")
    
    async def _wait_for_existing_bake(self, inav, max_wait_frames: int = 600) -> bool:
        """Wait for an existing navmesh bake to complete.
        
        Returns:
            True if bake completed successfully, False if timeout
        """
        if not hasattr(inav, "is_navmesh_baking") or not inav.is_navmesh_baking():
            return True  # Not baking
        
        print("[NAVMESH] ⏳ Navmesh is already baking, waiting for completion...")
        import omni.kit.app as kit_app
        
        for _ in range(max_wait_frames):
            await kit_app.get_app().next_update_async()
            try:
                if not inav.is_navmesh_baking():
                    navmesh = inav.get_navmesh() if hasattr(inav, "get_navmesh") else None
                    if navmesh:
                        print("[NAVMESH] ✅ Navmesh bake completed (was already in progress)")
                        return True
            except Exception:
                pass
        
        print("[NAVMESH] ⚠️ Timeout waiting for existing bake to complete")
        return False
    
    async def _wait_for_bake_completion(self, inav, max_wait_frames: int = 1200) -> bool:
        """Wait for navmesh baking to complete.
        
        Returns:
            True if bake completed successfully, False if timeout
        """
        import omni.kit.app as kit_app
        
        for frame in range(max_wait_frames):
            await kit_app.get_app().next_update_async()
            try:
                if hasattr(inav, "is_navmesh_baking") and not inav.is_navmesh_baking():
                    navmesh = inav.get_navmesh() if hasattr(inav, "get_navmesh") else None
                    if navmesh:
                        print(f"[NAVMESH] ✅ Navmesh bake completed successfully (took ~{frame/60:.1f}s)")
                        return True
                    else:
                        print("[NAVMESH] ⚠️ Bake finished but no navmesh available")
                        return False
            except Exception:
                pass
            
            # Progress indicator every 5 seconds
            if frame > 0 and frame % 300 == 0:
                print(f"[NAVMESH] ⏳ Still baking... ({frame/60:.1f}s elapsed)")
        
        print("[NAVMESH] ⚠️ Timeout waiting for navmesh bake to complete")
        return False
    
    async def _bake_navmesh_after_stage_settle(self) -> None:
        """Wait a few frames, then trigger navmesh baking and wait for completion."""
        try:
            import omni.kit.app as kit_app
            import omni.anim.navigation.core as nav

            # Let USD/Hydra settle a little after stage open
            for _ in range(10):
                await kit_app.get_app().next_update_async()

            # Enforce safety settings
            self._enforce_navmesh_settings()

            # Acquire navigation interface
            inav = nav.acquire_interface()
            if not inav:
                print("[NAVMESH] ⚠️ Failed to acquire navigation interface (cannot bake).")
                return

            # Check if already baking
            if not await self._wait_for_existing_bake(inav):
                return

            # Check if navmesh already exists
            try:
                existing = inav.get_navmesh() if hasattr(inav, "get_navmesh") else None
                if existing:
                    print("[NAVMESH] ✓ Navmesh already exists, skipping bake")
                    return
            except Exception:
                pass

            # Start baking
            try:
                ok = bool(inav.start_navmesh_baking())
            except Exception:
                ok = False

            if not ok:
                print("[NAVMESH] ⚠️ Navmesh bake did not start (no volumes or API failure)")
                return

            print("[NAVMESH] ⏳ Navmesh bake started, waiting for completion...")
            await self._wait_for_bake_completion(inav)
            
        except Exception as e:
            # Never crash the app from here.
            print(f"[NAVMESH] ❌ Error during navmesh bake: {e}")
            return
    
    def _setup_ai_action_handlers(self):
        """Set up handlers for AI action events"""
        # AI action events (like teleportRequest) are now routed via MessagingRouter.
        # Keep this method for optional integrations that aren't part of the message router.

        # Try to initialize LOD management if available
        self._lod_manager = None
        try:
            # Check if LOD management extension is available
            app = omni.kit.app.get_app()
            if hasattr(app, 'get_extension'):
                lod_ext = app.get_extension("younite.lod_management_extension")
                if lod_ext:
                    self._lod_manager = lod_ext.get_lod_manager()
                    # Quiet by default
        except Exception as e:
            # Quiet by default
            pass
    
    def _start_timeline_globally(self):
        """Start timeline globally (runs in background for all systems) - starts automatically from beginning"""
        try:
            # Set simulation settings to ensure physics runs with timeline
            try:
                settings = self._settings if self._settings else carb.settings.get_settings()
                settings.set("/app/runLoops/mainLoop/simulationEnabled", True)
                print("Simulation enabled for main loop")
            except Exception as e:
                print(f"Could not set simulation settings: {e}")
            
            # Start timeline - try multiple times if needed
            import omni.timeline
            timeline = omni.timeline.get_timeline_interface()
            
            if timeline:
                # Ensure timeline is playing - but don't check immediately (it may take a frame to start)
                if not timeline.is_playing():
                    timeline.play()
                    print("✓ Timeline.play() called - will verify in next frame")
                    # Set flag to verify it actually started
                    self._verify_timeline_retry = 3  # Check for 3 frames
                else:
                    print(f"✓ Timeline already running at {timeline.get_current_time()}s")
                    
                # Don't check immediately - timeline.play() is async and needs a frame to start
                # Verification will happen in _on_update after a few frames
            else:
                # Timeline interface not available yet - try again in update loop
                print("Timeline interface not immediately available - will retry")
                self._retry_timeline_start = True
                
        except Exception as e:
            print(f"Could not start timeline automatically: {e}")
            # Retry in update loop
            self._retry_timeline_start = True
    
    
    def _disable_manipulators(self):
        """
        Disable manipulator extensions and prim selection for streaming app.
        This ensures prims cannot be selected or manipulated via the viewport.
        The streaming app should only show the scene, not allow editing.
        
        Uses the viewport utility API and settings to disable selection and gizmos.
        """
        try:
            from omni.kit.viewport.utility import get_active_viewport, disable_selection
            import omni.usd
            import carb.settings as carb_settings
            
            settings = carb_settings.get_settings()
            
            # Disable transform gizmo via settings
            try:
                settings.set("/app/viewport/defaults/transform/gizmoVisible", False)
                settings.set("/app/viewport/defaults/transform/gizmoEnabled", False)
                settings.set("/persistent/app/viewport/defaults/transform/gizmoVisible", False)
                settings.set("/persistent/app/viewport/defaults/transform/gizmoEnabled", False)
                # Enforce picking mode off at runtime (not just defaults)
                settings.set("/app/viewport/pickingMode", "none")
                settings.set("/persistent/app/viewport/pickingMode", "none")
                # Also disable via transform manipulator extension settings
                settings.set("/exts/omni.kit.manipulator.transform/enabled", False)
                settings.set("/exts/omni.kit.viewport.manipulator.transform/enabled", False)
                settings.set("/exts/omni.kit.manipulator.selector/enabled", False)
                print("Disabled transform gizmo via settings")
            except Exception as e:
                print(f"Could not disable gizmo via settings: {e}")
            
            # Get the active viewport and disable selection (this handles selection, box select, and highlighting)
            viewport = get_active_viewport()
            if viewport:
                disable_selection(viewport)
                print("Disabled viewport selection using viewport utility API")
            else:
                print("Viewport not ready yet; selection disable skipped")
            
            # Clear any existing selection and ensure nothing is pickable
            try:
                ctx = omni.usd.get_context()
                if ctx:
                    selection = ctx.get_selection()
                    if selection:
                        selection.clear_selected_prim_paths()
                    # Ensure stage is not pickable
                    ctx.set_pickable("/", False)
                    print("Cleared existing selection and set stage to not pickable")
            except Exception as e:
                print(f"Could not clear selection: {e}")
            
            # Force tools off so transform gizmo cannot be activated
            self._setup_tool_blocker()

            # Set up a handler to clear selection whenever it changes (prevents gizmo from appearing)
            self._setup_selection_clearer()
                
        except Exception as e:
            print(f"Error disabling manipulators: {e}")
    def _setup_tool_blocker(self):
        """
        Force viewport tools to "none" and block re-activation.
        This disables the transform gizmo without a frame loop.
        """
        try:
            import carb.settings as carb_settings

            settings = self._settings if getattr(self, "_settings", None) else carb_settings.get_settings()
            if not settings:
                return

            current_tool_path = "/app/viewport/currentTool"
            modal_tool_active_path = "/app/tools/modal_tool_active"

            # Avoid double subscriptions if startup runs multiple times
            if getattr(self, "_tool_blocker_subscriptions", None):
                return

            def _force_tools_off(*_args):
                try:
                    settings.set(current_tool_path, "none")
                    settings.set(modal_tool_active_path, False)
                except Exception:
                    pass

            # Apply immediately
            _force_tools_off()

            # Subscribe so any tool changes get reset to "none"
            self._tool_blocker_subscriptions = [
                settings.subscribe_to_node_change_events(current_tool_path, _force_tools_off),
                settings.subscribe_to_node_change_events(modal_tool_active_path, _force_tools_off),
            ]
            print("Tool blocker installed (currentTool forced to none)")
        except Exception as e:
            print(f"Error setting up tool blocker: {e}")

    def _setup_selection_clearer(self):
        """
        Set up a handler to immediately clear any selection changes.
        This prevents the gizmo from appearing even if something gets selected.
        """
        try:
            import omni.usd
            import carb.eventdispatcher
            
            def _on_selection_changed(event):
                """Immediately clear any selection to prevent gizmo from appearing"""
                try:
                    # Check if this is a selection changed event
                    if hasattr(event, 'type') and event.type == int(omni.usd.StageEventType.SELECTION_CHANGED):
                        ctx = omni.usd.get_context()
                        if ctx:
                            selection = ctx.get_selection()
                            if selection:
                                selected_paths = selection.get_selected_prim_paths()
                                if selected_paths:
                                    # Clear the selection immediately
                                    selection.clear_selected_prim_paths()
                                    print(f"Cleared selection to prevent gizmo - removed {len(selected_paths)} selected prims")
                except Exception:
                    pass  # Silently ignore errors
            
            # Subscribe to selection changed events (Events 2.0 only)
            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                self._selection_clearer_subscription = ed.observe_event(
                    observer_name="younite.usd_viewer_messaging_extension/selection_clearer",
                    event_name="omni.usd@stage_event",
                    on_event=_on_selection_changed,
                    order=999,  # High order to run after other handlers
                )
                print("Selection clearer installed (Events 2.0)")
            except Exception:
                print("Could not install selection clearer (Events 2.0)")
                    
        except Exception as e:
            print(f"Error setting up selection clearer: {e}")
    
    def _setup_stage_watcher(self):
        """Set up stage change watcher to detect when stage is loaded"""
        try:
            # Clean up existing subscriptions if any (prevents duplicates if extension is restarted)
            if hasattr(self, '_stage_subscription') and self._stage_subscription:
                try:
                    self._stage_subscription = None
                except Exception:
                    pass
            if hasattr(self, '_update_subscription') and self._update_subscription:
                try:
                    self._update_subscription = None
                except Exception:
                    pass
            
            # Set up stage change callback
            # Note: Using get_stage_event_stream() until Events 2.0 equivalent is available
            import omni.usd
            usd_context = omni.usd.get_context()
            self._stage_subscription = usd_context.get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event, name="Stage Event Watcher"
            )
            
            # Set up update loop for movement controller (frame-by-frame updates required)
            # Note: Using get_update_event_stream() until Events 2.0 equivalent is available
            import omni.kit.app
            app = omni.kit.app.get_app()
            self._update_subscription = app.get_update_event_stream().create_subscription_to_pop(
                self._on_update, name="Movement Controller Update"
            )
            
            # Check if stage is already open (might have loaded before we subscribed)
            stage = usd_context.get_stage()
            if stage:
                self._stage_opened = True
            else:
                # Schedule a check after a few frames in case stage opens very quickly
                import asyncio
                self._track_task(asyncio.ensure_future(self._check_stage_after_delay()))
            
        except Exception as e:
            print(f"Error setting up stage watcher: {e}")
            import traceback
            traceback.print_exc()
    
    async def _check_stage_after_delay(self):
        """Check if stage opened after a few frames (handles race condition where stage opens right after subscription)"""
        try:
            # Wait a few frames for stage to potentially open
            for _ in range(10):
                await kit_app.get_app().next_update_async()
                import omni.usd
                stage = omni.usd.get_context().get_stage()
                if stage and not self._stage_opened:
                    print("✓ Stage opened after watcher setup (caught by delayed check)")
                    self._stage_opened = True
                    # Don't force-load - let Kit load payloads naturally to avoid disrupting instancer initialization
                    # Wait for ASSETS_LOADED event - don't assume assets are loaded yet
                    print("⏳ Waiting for ASSETS_LOADED event before initializing...")
                    break
        except Exception as e:
            print(f"Error in _check_stage_after_delay: {e}")
    
    def _on_stage_event(self, event):
        """Handle Kit's native stage events - wait for OPENED and ASSETS_LOADED before starting timeline"""
        try:
            import omni.usd
            # Event type is directly accessible (works with both old and Events 2.0)
            event_type = event.type if hasattr(event, 'type') else None
            
            if event_type is None:
                return
            
            # Only log important stage events (OPENED, ASSETS_LOADED, CLOSED)
            if event_type == int(omni.usd.StageEventType.OPENED):
                print("[STAGE] ✓ Stage OPENED event")
                self._stage_opened = True
                try:
                    stage_readiness.mark_opened()
                except Exception:
                    pass
                # Don't force-load - let Kit load payloads naturally to avoid disrupting instancer initialization
                # ASSETS_LOADED event will fire when all payloads are ready
                # Wait for ASSETS_LOADED event - don't start initialization yet
            elif event_type == int(omni.usd.StageEventType.ASSETS_LOADED):
                # Guard against duplicate ASSETS_LOADED events
                if self._assets_loaded and self._initialization_complete:
                    # Proactively notify UI that scene is still loaded to guard against stale overlays
                    try:
                        import omni.usd as _omni_usd
                        import carb.eventdispatcher as _ed
                        ed = _ed.get_eventdispatcher()
                        stage = _omni_usd.get_context().get_stage()
                        scene_path = ""
                        if stage:
                            root = stage.GetRootLayer()
                            scene_path = getattr(root, "identifier", "") or ""
                        # Dispatch Events 2.0 - omni.kit.livestream.messaging will forward to web client
                        ed.dispatch_event("scene.loaded", {"scene": scene_path, "success": True})
                    except Exception:
                        pass
                    return
                self._assets_loaded = True
                try:
                    stage_readiness.mark_assets_loaded()
                except Exception:
                    pass
                # Wait a bit for Hydra to start processing instancers before initializing
                # This helps prevent instanced materials from being scattered
                import asyncio
                self._track_task(asyncio.ensure_future(self._wait_then_initialize()))
            elif event_type == int(omni.usd.StageEventType.CLOSED):
                self._stage_initialized = False
                self._physx_initialized = False
                self._stage_opened = False
                self._assets_loaded = False
                self._timeline_started = False
                self._initialization_in_progress = False
                self._initialization_complete = False  # Reset completion flag when stage closes
                try:
                    stage_readiness.mark_closed()
                except Exception:
                    pass
        except Exception:
            pass
    
    async def _wait_then_initialize(self):
        """Wait a bit after ASSETS_LOADED for Hydra to start processing instancers, then initialize"""
        try:
            # Wait 60 frames (~1 second at 60fps) for Hydra to start processing instancers
            # Instancers (like Black_Oak branch instancers) need time to populate after payloads load
            # This helps prevent instanced materials from being scattered when timeline starts
            print("⏳ Waiting for Hydra to start processing instancers (60 frames)...")
            for _ in range(60):
                await kit_app.get_app().next_update_async()
            print("✓ Hydra should have started processing instancers")
            # Now check if we can start initialization
            self._check_and_start_initialization()
        except Exception as e:
            print(f"Error in _wait_then_initialize: {e}")
            # Fallback: try to initialize anyway
            self._check_and_start_initialization()
    
    def _check_and_start_initialization(self):
        """Check if both OPENED and ASSETS_LOADED events received, then start initialization"""
        # Prevent duplicate initialization if already completed
        if self._initialization_complete:
            print("⚠️ Initialization already completed - skipping duplicate initialization")
            return
        
        if self._initialization_in_progress:
            print("⚠️ Initialization already in progress, skipping")
            return
        
        print(f"Checking initialization readiness: stage_opened={self._stage_opened}, assets_loaded={self._assets_loaded}")
        
        if self._stage_opened and self._assets_loaded:
            # Both events received - start initialization
            print("✓ Both conditions met - starting initialization...")
            import asyncio
            self._track_task(asyncio.ensure_future(self._initialize_after_loading()))
        else:
            if not self._stage_opened:
                print("⏳ Waiting for OPENED event...")
            if not self._assets_loaded:
                print("⏳ Waiting for ASSETS_LOADED event...")

    def _force_load_all_payloads(self):
        """Force-load all payloads so city/ground assets are present."""
        try:
            from pxr import Usd, Sdf
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            stage.Load(Sdf.Path.absoluteRootPath)
            rules = Usd.StageLoadRules()
            rules.LoadWithDescendants(Sdf.Path.absoluteRootPath)
            stage.SetLoadRules(rules)
            print("✓ Force-loaded all payloads")
        except Exception as e:
            print(f"Error force-loading payloads: {e}")
    
    def _ensure_terrain_payloads_loaded(self):
        """Ensure terrain payloads are loaded so they can be raycast."""
        try:
            import omni.usd
            from pxr import Sdf
            
            stage = omni.usd.get_context().get_stage()
            if not stage:
                print("⚠️ No stage available for loading terrain payloads")
                return
            
            # Check and load terrain payloads for all city tiles
            terrain_paths = [
                "/main_scene/World/City_tile_01/Root/_0071_CU_DT_8km2_Terrain_Generation",
                "/World/City_tile_01/Root/_0071_CU_DT_8km2_Terrain_Generation",
            ]
            
            loaded_count = 0
            for path in terrain_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    if prim.HasPayload() and not prim.IsLoaded():
                        try:
                            prim.Load()
                            print(f"✓ Loaded terrain payload at {path}")
                            loaded_count += 1
                        except Exception as e:
                            print(f"⚠️ Failed to load terrain payload at {path}: {e}")
                    elif prim.IsLoaded():
                        print(f"✓ Terrain payload already loaded at {path}")
                        loaded_count += 1
                    break
            
            if loaded_count == 0:
                print("⚠️ Could not find terrain to load payloads")
        except Exception as e:
            print(f"⚠️ Error ensuring terrain payloads loaded: {e}")


    def _verify_stage_ready(self):
        """Simple check that main_scene exists - scene is ready when OPENED and ASSETS_LOADED events are received"""
        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return False
            
            # Check that main_scene exists (try both old and new variant structure paths)
            main_scene = stage.GetPrimAtPath("/main_scene") or stage.GetPrimAtPath("/World/main_scene")
            if not main_scene or not main_scene.IsValid():
                return False
            
            print("✓ /main_scene found")
            
            # Check for PlayerCharacter (for backward compatibility) or PlayerSpawnPoint
            player_paths = ["/PlayerCharacter", "/World/PlayerCharacter", "/main_scene/PlayerCharacter", "/World/main_scene/PlayerCharacter"]
            for path in player_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    self._player_character_path = path
                    print(f"✓ PlayerCharacter found at {path} (existing, not from spawn point)")
                    break
            
            # If no PlayerCharacter found, check for spawn points (will be created at runtime)
            if not hasattr(self, '_player_character_path') or not self._player_character_path:
                spawn_prim, spawn_path = self._find_player_spawn_point()
                if spawn_prim:
                    print(f"✓ Spawn point found at {spawn_path} (PlayerCharacter will be created at runtime)")
                else:
                    print("⚠️ No PlayerCharacter or spawn point found - will use default")
            
            return True
            
        except Exception as e:
            print(f"Error verifying stage ready: {e}")
            return False

    async def _initialize_after_loading(self):
        """Initialize timeline and physics after stage and assets are fully loaded (OPENED + ASSETS_LOADED events received)"""
        try:
            # Prevent multiple initializations
            if self._initialization_in_progress:
                return
            
            self._initialization_in_progress = True
            
            print("=" * 60)
            print("🚀 Starting initialization - stage is ready (OPENED + ASSETS_LOADED events received)")
            print("=" * 60)
            
            # Verify stage structure is ready
            if not self._verify_stage_ready():
                print("⚠️ Stage structure not ready yet - waiting...")
                # Wait a few frames for prims to be available
                for _ in range(30):
                    await kit_app.get_app().next_update_async()
                    if self._verify_stage_ready():
                        break
            
            # Step 1: Set simulation settings
            try:
                settings = self._settings if self._settings else carb.settings.get_settings()
                settings.set("/app/runLoops/mainLoop/simulationEnabled", True)
                print("✓ Simulation enabled")
            except Exception as e:
                print(f"⚠️ Could not set simulation settings: {e}")
            
            # Step 1.5: Ensure terrain payloads are loaded for raycasting
            print("⏳ Ensuring terrain payloads are loaded for raycasting...")
            self._ensure_terrain_payloads_loaded()
            
            # Step 1.6: Wait for instanced geometry to fully initialize
            # Instancers (like Black_Oak branches) need time after ASSETS_LOADED for Hydra to populate them
            # This prevents instanced materials from being scattered/floating
            # Increased delay since we removed force-loading - instancers need natural loading sequence
            print("⏳ Waiting for instanced geometry to initialize (Hydra needs time to populate instancers - 120 frames)...")
            for i in range(120):  # Wait 120 frames (~2 seconds at 60fps) for instancers to fully populate
                await kit_app.get_app().next_update_async()
            print("✓ Instanced geometry should be ready")
            
            # Step 2: Start timeline (this is the key - only start after scene is loaded)
            import omni.timeline
            timeline = omni.timeline.get_timeline_interface()
            
            if not timeline:
                print("❌ Timeline interface not available")
                self._initialization_in_progress = False
                return
            
            if timeline.is_playing():
                print(f"✓ Timeline already playing at {timeline.get_current_time()}s")
                self._timeline_started = True
            else:
                timeline.play()
                print("✓ Timeline started")
                
                # Wait a frame for timeline to initialize
                await kit_app.get_app().next_update_async()
                
                if timeline.is_playing():
                    print(f"✓ Timeline is playing at {timeline.get_current_time()}s")
                    self._timeline_started = True
                else:
                    print("⚠️ Timeline didn't start - retrying...")
                    timeline.play()
                    await kit_app.get_app().next_update_async()
                    self._timeline_started = timeline.is_playing()
            
            if not self._timeline_started:
                print("❌ Timeline failed to start")
                self._initialization_in_progress = False
                return
            
            # Step 3: Wait one frame for physics to initialize
            await kit_app.get_app().next_update_async()
            
            # Step 4: Set up player character controller
            print("Setting up player character controller...")
            self._setup_physx_character_controller()
            
            print("=" * 60)
            print("✅ Initialization complete - player ready!")
            print("=" * 60)
            
            # Load geo-referenced POI data
            try:
                if hasattr(self, '_geo_data_service') and self._geo_data_service:
                    import os
                    from pathlib import Path
                    
                    # Find source/data directory by ascending directory tree
                    def find_source_data_dir():
                        """Find source/data directory by ascending from current file location."""
                        probe = Path(__file__).resolve()
                        for _ in range(10):  # Try up to 10 levels up
                            # Check if we're in a 'source' directory
                            if probe.name == "source" and (probe / "data").exists():
                                return probe / "data"
                            # Also check if 'data' exists at current level
                            data_dir = probe / "data"
                            if data_dir.exists() and (data_dir / "geo_layer").exists():
                                return data_dir
                            # Check if we're in kit-app-template-main
                            if probe.name == "kit-app-template-main" and (probe / "source" / "data").exists():
                                return probe / "source" / "data"
                            parent = probe.parent
                            if parent == probe:  # Reached root
                                break
                            probe = parent
                        return None
                    
                    data_dir = find_source_data_dir()
                    if data_dir:
                        geo_json_path = data_dir / "geo_layer" / "example_geo_data.json"
                        if geo_json_path.exists():
                            print(f"[GEO_DATA] Loading POI data from {geo_json_path}")
                            self._geo_data_service.load_and_create_pois(str(geo_json_path), plane_height=50.0)
                        else:
                            print(f"[GEO_DATA] ⚠️ Geo data file not found: {geo_json_path}")
                    else:
                        print(f"[GEO_DATA] ⚠️ Could not find source/data directory")
            except Exception as e:
                print(f"[GEO_DATA] ⚠️ Error loading geo data: {e}")
                import traceback
                traceback.print_exc()
            
            self._initialization_in_progress = False
            self._initialization_complete = True  # Mark initialization as complete
            try:
                # Mark timeline started and initialized on the central readiness service
                if not self._timeline_started:
                    # In case it wasn't set above for any reason
                    self._timeline_started = True
                stage_readiness.mark_timeline_started()
                stage_readiness.mark_initialized()
            except Exception:
                pass

            # Notify web UI that scene finished loading (timeline started, CCT setup done)
            try:
                import omni.usd as _omni_usd
                import carb.eventdispatcher as _ed
                import asyncio as _asyncio
                ed = _ed.get_eventdispatcher()
                stage = _omni_usd.get_context().get_stage()
                scene_path = ""
                if stage:
                    root = stage.GetRootLayer()
                    scene_path = getattr(root, "identifier", "") or ""
                # Dispatch Events 2.0 - omni.kit.livestream.messaging will forward to web client
                ed.dispatch_event("scene.loaded", {"scene": scene_path, "success": True})
            except Exception:
                pass
            
        except Exception as e:
            print(f"❌ Error in _initialize_after_loading: {e}")
            import traceback
            traceback.print_exc()
            self._initialization_in_progress = False

    def _track_task(self, task):
        """Track background tasks so we can cancel them on shutdown."""
        try:
            if hasattr(self, "_tasks") and self._tasks is not None:
                self._tasks.append(task)
        except Exception:
            pass
        return task

    def on_shutdown(self):
        """Clean up extension resources"""
        # Clean up selection blocker subscription
        if hasattr(self, '_selection_blocker_subscription') and self._selection_blocker_subscription:
            try:
                self._selection_blocker_subscription = None
            except Exception:
                pass
        """This is called every time the extension is deactivated. It is used to
        clean up the extension state."""
        # Stop incoming message bridge
        try:
            if hasattr(self, "_incoming_bridge") and self._incoming_bridge:
                self._incoming_bridge.stop()
        except Exception:
            pass

        # Cancel any background tasks we started
        try:
            for t in getattr(self, "_tasks", []) or []:
                try:
                    if hasattr(t, "cancel"):
                        t.cancel()
                except Exception:
                    pass
            self._tasks = []
        except Exception:
            pass

        # Resetting the state.
        if self._loading_manager:
            self._loading_manager.on_shutdown()
            self._loading_manager = None
        if self._stage_manager:
            self._stage_manager.on_shutdown()
            self._stage_manager = None
        if hasattr(self, '_movement_controller') and self._movement_controller:
            self._movement_controller.on_shutdown()
            self._movement_controller = None
        # No custom PhysX controller used
        if hasattr(self, '_update_subscription') and self._update_subscription:
            self._update_subscription = None
        if hasattr(self, '_stage_subscription') and self._stage_subscription:
            self._stage_subscription = None
        # Clean up selection clearer subscription
        if hasattr(self, '_selection_clearer_subscription') and self._selection_clearer_subscription:
            try:
                self._selection_clearer_subscription = None
            except Exception:
                pass
        # Clean up tool blocker subscriptions
        if hasattr(self, "_tool_blocker_subscriptions") and self._tool_blocker_subscriptions:
            try:
                self._tool_blocker_subscriptions = None
            except Exception:
                pass
        if self._lod_manager:
            self._lod_manager = None
        # Router cleanup
        if hasattr(self, '_router') and self._router:
            try:
                self._router.on_shutdown()
            except Exception:
                pass
        # NavMesh route service cleanup
        if hasattr(self, '_navmesh_route_service') and self._navmesh_route_service:
            try:
                self._navmesh_route_service.stop_route_calculation()
            except Exception:
                pass
        # Web viewer handles scene switching UI; no local menu items to remove
    
        # Quiet

    
    def get_movement_controller(self):
        """Get the modern movement controller instance"""
        return self._movement_controller
    
    def _setup_basic_camera_movement(self):
        """Set up basic camera movement with PhysX character controller"""
        try:
            # Set up camera movement using the PlayerCharacter
            import omni.kit.viewport.utility as vp_utils
            
            # Try to find the PlayerCharacter
            stage = omni.usd.get_context().get_stage()
            if stage:
                # Try to find PlayerCharacter in different possible paths
                possible_paths = [
                    "/PlayerCharacter",  # Now in mastah.usda
                    "/World/PlayerCharacter",  # Direct path
                    "/main_scene/World/PlayerCharacter",  # Through main_scene reference
                    "/main_scene/PlayerCharacter",  # Alternative path
                    "/World/main_scene/PlayerCharacter",  # Variant structure path
                    "/World/main_scene/World/PlayerCharacter"  # Variant structure with nested World
                ]
                
                player_character = None
                for path in possible_paths:
                    player_character = stage.GetPrimAtPath(path)
                    if player_character:
                        # Quiet
                        # Store the correct path for later use
                        self._player_character_path = path
                        break
                
                if player_character:
                    # Store the correct path for later use
                    self._player_character_path = path
                    
                    # Set up PhysX character controller FIRST
                    # The PhysX controller will handle camera positioning internally
                    self._setup_physx_character_controller()
                    
                    # Set up camera movement
                    self._camera_movement_enabled = True
                    # Quiet
                else:
                    # Quiet
                    self._camera_movement_enabled = False
            else:
                # Quiet
                self._camera_movement_enabled = False
                
        except Exception as e:
            # Quiet
            self._camera_movement_enabled = False
    
    def _setup_camera_positioning(self, player_character_prim):
        """Set up camera positioning at PlayerCharacter location"""
        try:
            import omni.kit.viewport.utility as vp_utils
            from pxr import UsdGeom
            import omni.kit.commands
            
            # Get stage
            stage = omni.usd.get_context().get_stage()
            if not stage:
                carb.log_debug("No stage available for camera positioning")
                return False
            
            # Get the active viewport
            viewport = vp_utils.get_active_viewport()
            if not viewport:
                carb.log_debug("No viewport found, using default perspective camera")
                return False
            
            # Get camera path
            camera_path_obj = viewport.camera_path
            camera_path = str(camera_path_obj) if camera_path_obj else "/OmniverseKit_Persp"
            
            carb.log_debug(f"Positioning camera at PlayerCharacter location, camera: {camera_path}")
            
            # Get PlayerCharacter position
            player_transform = UsdGeom.Xformable(player_character_prim)
            player_position = player_transform.GetTranslateOp().Get()
            
            # Position camera at eye level (1.0m above capsule center)
            eye_level_offset = 100  # 1.0m
            camera_position = [
                player_position[0],
                player_position[1] + eye_level_offset,
                player_position[2]
            ]
            
            carb.log_debug(f"Positioning camera at: {camera_position} (PlayerCharacter at {player_position})")
            
            # Set camera position using USD commands
            try:
                omni.kit.commands.execute(
                    "TransformPrimSRT",
                    path=camera_path,
                    new_translation=camera_position,
                    new_rotation_euler=(0, 0, 0),
                    new_scale=(1, 1, 1)
                )
                carb.log_debug(f"Camera positioned successfully at {camera_position}")
            except Exception as e:
                carb.log_debug(f"Could not position camera via commands: {e}")
                # Try alternative method - set viewport camera directly
                try:
                    camera_prim = stage.GetPrimAtPath(camera_path)
                    if camera_prim:
                        camera_xform = UsdGeom.Xformable(camera_prim)
                        translate_op = camera_xform.GetTranslateOp()
                        if translate_op:
                            translate_op.Set(tuple(camera_position))
                        else:
                            translate_op = camera_xform.CreateTranslateOp()
                            translate_op.Set(tuple(camera_position))
                        carb.log_debug(f"Camera position set directly via USD prim at {camera_position}")
                except Exception as e2:
                    carb.log_debug(f"Alternative camera positioning also failed: {e2}")
            
            # Ensure viewport is using this camera
            try:
                viewport.camera_path = camera_path
                carb.log_debug(f"Viewport camera set to: {camera_path}")
            except Exception as e:
                carb.log_debug(f"Could not set viewport camera path: {e}")
            
            return True
                
        except Exception as e:
            carb.log_debug(f"Error setting up camera positioning: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _find_player_spawn_point(self, preferred_spawn_point: str = "PlayerSpawnPoint_01"):
        """
        Find a PlayerSpawnPoint prim in the stage.
        
        Args:
            preferred_spawn_point: Preferred spawn point name (e.g., "PlayerSpawnPoint_01")
        
        Returns:
            tuple: (spawn_point_prim, spawn_point_path) or (None, None) if not found
        """
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return None, None
            
            # Search paths in order of preference
            search_paths = []
            
            # If preferred spawn point specified, try it first
            if preferred_spawn_point:
                search_paths.extend([
                    f"/{preferred_spawn_point}",
                    f"/main_scene/{preferred_spawn_point}",
                    f"/World/{preferred_spawn_point}",
                    f"/World/main_scene/{preferred_spawn_point}",
                    f"/World/main_scene/World/{preferred_spawn_point}"
                ])
            
            # Then try default spawn points
            default_spawn_names = ["PlayerSpawnPoint_01", "PlayerSpawnPoint", "PlayerSpawn"]
            for spawn_name in default_spawn_names:
                if spawn_name not in [preferred_spawn_point]:
                    search_paths.extend([
                        f"/{spawn_name}",
                        f"/main_scene/{spawn_name}",
                        f"/World/{spawn_name}",
                        f"/World/main_scene/{spawn_name}",
                        f"/World/main_scene/World/{spawn_name}"
                    ])
            
            # Search for spawn point by explicit paths
            for path in search_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    # Check if it's an Xform (spawn point should be Xform)
                    if prim.IsA(UsdGeom.Xform):
                        print(f"✓ Found spawn point at {path}")
                        return prim, path

            # Fallback: traverse the stage to find any Xform with matching display name
            try:
                from pxr import Usd
                target_names = [preferred_spawn_point] if preferred_spawn_point else []
                for name in ["PlayerSpawnPoint_01", "PlayerSpawnPoint", "PlayerSpawn"]:
                    if name not in target_names:
                        target_names.append(name)

                for prim in stage.Traverse():
                    try:
                        if prim and prim.IsValid() and prim.IsA(UsdGeom.Xform):
                            dn = prim.GetDisplayName()
                            if dn and dn in target_names:
                                print(f"✓ Found spawn point by displayName at {prim.GetPath()} ({dn})")
                                return prim, str(prim.GetPath())
                    except Exception:
                        # Defensive: continue traversal on any prim-level error
                        continue
            except Exception:
                pass
            
            print("⚠️ No PlayerSpawnPoint found")
            return None, None
            
        except Exception as e:
            print(f"Error finding spawn point: {e}")
            return None, None
    
    def _create_player_character_from_reference(self, spawn_point_prim, spawn_point_path: str):
        """
        Create PlayerCharacter by referencing player_character.usda into the spawn point.
        
        Args:
            spawn_point_prim: The spawn point prim (Xform)
            spawn_point_path: Path to the spawn point
        
        Returns:
            str: Path to created/referenced PlayerCharacter prim, or None if failed
        """
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf
            import os
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                print("❌ No stage available for creating player character")
                return None
            
            # Decide preferred placement path: under /World if it exists, else at root
            preferred_path = "/PlayerCharacter"
            world_prim = stage.GetPrimAtPath("/World")
            if world_prim and world_prim.IsValid():
                preferred_path = "/World/PlayerCharacter"

            # Check if PlayerCharacter already exists at common paths
            for candidate in (preferred_path, "/World/PlayerCharacter", "/PlayerCharacter"):
                existing_prim = stage.GetPrimAtPath(candidate)
                if existing_prim and existing_prim.IsValid():
                    print(f"✓ PlayerCharacter already exists at {candidate}")
                    self._player_character_path = candidate
                    return candidate

            # Use the preferred creation path
            player_path = preferred_path
            
            # Get the path to player_character.usda relative to mastah.usda
            # mastah.usda is in source/data/, player_character.usda is in source/data/Player/
            # So relative path is: Player/player_character.usda
            # USD reference format: @path@</primPath> or @path@ if defaultPrim exists
            player_character_usda_path = "Player/player_character.usda"
            
            # Get the stage root layer path to construct absolute path
            root_layer = stage.GetRootLayer()
            root_layer_path = root_layer.identifier
            if root_layer_path:
                # Extract directory from root layer path
                root_dir = os.path.dirname(root_layer_path)

                # Candidate 1: same directory level (works when root is data/)
                cand_same = os.path.join(root_dir, player_character_usda_path)

                # Candidate 2: one level up (works when root is data/scenes/)
                cand_up_one = os.path.join(root_dir, "..", "Player", "player_character.usda")

                # Candidate 3: detect 'data' folder above and use it
                cand_from_data = None
                try:
                    probe = root_dir
                    for _ in range(6):
                        base = os.path.basename(probe)
                        if base == "data":
                            cand_from_data = os.path.join(probe, "Player", "player_character.usda")
                            break
                        new_probe = os.path.dirname(probe)
                        if new_probe == probe:
                            break
                        probe = new_probe
                except Exception:
                    cand_from_data = None

                # Normalize and pick the first existing candidate
                def _norm(p):
                    return os.path.normpath(p).replace("\\", "/") if p else None

                candidates = [_norm(cand_same), _norm(cand_up_one), _norm(cand_from_data)]
                chosen_abs = None
                for c in candidates:
                    if c and os.path.exists(c):
                        chosen_abs = c
                        break

                if chosen_abs:
                    # Prefer a relative path from the root layer dir for portability
                    try:
                        rel = os.path.relpath(chosen_abs, start=root_dir).replace("\\", "/")
                        ref_path = rel
                    except Exception:
                        ref_path = chosen_abs
                else:
                    # Fallback to the original relative path; USD may still resolve it via search paths
                    ref_path = player_character_usda_path
            else:
                ref_path = player_character_usda_path
            
            # Create PlayerCharacter prim
            player_prim = stage.DefinePrim(player_path)
            if not player_prim:
                print(f"❌ Failed to create prim at {player_path}")
                return None
            
            # Add reference to player_character.usda
            # The referenced file defines /PlayerCharacter as a Capsule with defaultPrim, so referencing it
            # will bring in the Capsule definition
            references = player_prim.GetReferences()
            # Reference the file - since player_character.usda has defaultPrim = "PlayerCharacter",
            # we can reference without specifying primPath (USD will use defaultPrim)
            references.AddReference(assetPath=ref_path)
            print(f"✓ Added reference to {ref_path} for PlayerCharacter")

            # Re-fetch the PlayerCharacter prim after adding reference (no reload to avoid losing authored prims)
            player_prim = stage.GetPrimAtPath(player_path)
            if not player_prim or not player_prim.IsValid():
                print(f"⚠️ PlayerCharacter prim not immediately valid after reference add at {player_path}")
                # Return the intended path; subsequent initialization will try to use it
                self._player_character_path = player_path
                return player_path
            
            # Get transform from spawn point
            spawn_translate = Gf.Vec3d(0, 0, 0)
            spawn_rotate = Gf.Vec3d(0, 0, 0)
            
            if spawn_point_prim:
                spawn_transform = UsdGeom.Xformable(spawn_point_prim)
                
                # Read translate op
                translate_op = spawn_transform.GetTranslateOp()
                if translate_op:
                    spawn_translate = translate_op.Get()
                
                # Read rotate op (try different rotation op types)
                rotate_op = spawn_transform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    spawn_rotate = rotate_op.Get()
                    # Apply spawn point rotation directly (will be re-applied after CCT init via async callback)
            
            # Apply transform to PlayerCharacter (capsule rotation - camera will inherit it)
            if not player_prim or not player_prim.IsValid():
                print("⚠️ PlayerCharacter prim invalid when applying transform - skipping transform application")
                self._player_character_path = player_path
                return player_path

            player_xform = UsdGeom.Xformable(player_prim)
            
            # Check which xformOps already exist (from the referenced file)
            # player_character.usda already has xformOp:scale, so we need to check and reuse it
            existing_translate_op = player_xform.GetTranslateOp()
            existing_rotate_op = player_xform.GetRotateXYZOp()
            if not existing_rotate_op:
                existing_rotate_op = player_xform.GetRotateYXZOp()
            existing_scale_op = player_xform.GetScaleOp()
            
            # Get or create translate op
            if existing_translate_op:
                translate_op = existing_translate_op
            else:
                translate_op = player_xform.AddTranslateOp()
            translate_op.Set(spawn_translate)
            
            # Get or create rotate op (this rotates the capsule, camera inherits it)
            if existing_rotate_op:
                rotate_op = existing_rotate_op
            else:
                rotate_op = player_xform.AddRotateXYZOp()
            rotate_op.Set(spawn_rotate)
            
            # Get or create scale op (player_character.usda already has this)
            if existing_scale_op:
                scale_op = existing_scale_op
            else:
                scale_op = player_xform.AddScaleOp()
            scale_op.Set(Gf.Vec3d(1.0, 1.0, 1.0))
            
            # Set xform op order: translate first, then rotate (capsule rotation), then scale
            # This ensures the capsule is rotated correctly, and the camera (as a child) inherits the rotation
            player_xform.SetXformOpOrder([translate_op, rotate_op, scale_op])
            
            # Verify the rotation was applied correctly
            final_rotate = rotate_op.Get()
            
            print(f"✓ Created PlayerCharacter at {player_path} from reference")
            print(f"  Position: ({spawn_translate[0]:.2f}, {spawn_translate[1]:.2f}, {spawn_translate[2]:.2f})")
            print(f"  Rotation applied to capsule: ({final_rotate[0]:.2f}, {final_rotate[1]:.2f}, {final_rotate[2]:.2f})")
            print(f"  Note: Camera (child of capsule) will inherit this rotation")
            
            self._player_character_path = player_path
            return player_path
            
        except Exception as e:
            print(f"❌ Error creating player character from reference: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _apply_spawn_point_rotation_to_capsule(self, player_path: str, spawn_point_prim):
        """
        Apply spawn point rotation to the PlayerCharacter capsule after CCT setup.
        This ensures the capsule faces the correct direction even if CCT resets rotation.
        
        Args:
            player_path: Path to PlayerCharacter prim
            spawn_point_prim: The spawn point prim to read rotation from
        """
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return
            
            player_prim = stage.GetPrimAtPath(player_path)
            if not player_prim or not player_prim.IsValid():
                return
            
            # Read rotation from spawn point
            spawn_rotate = Gf.Vec3d(0, 0, 0)
            if spawn_point_prim:
                spawn_transform = UsdGeom.Xformable(spawn_point_prim)
                rotate_op = spawn_transform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    spawn_rotate = rotate_op.Get()
                    # Apply spawn point rotation directly (CCT will be forced to use this via async callback)
            
            # Apply rotation to PlayerCharacter capsule
            player_xform = UsdGeom.Xformable(player_prim)
            
            # Get or create rotate op
            rotate_op = player_xform.GetRotateXYZOp()
            if not rotate_op:
                # Check if there's a different rotation op type
                existing_rotate = player_xform.GetRotateYXZOp()
                if existing_rotate:
                    rotate_op = existing_rotate
                else:
                    rotate_op = player_xform.AddRotateXYZOp()
            
            # Set the rotation (capsule rotation - camera inherits it)
            rotate_op.Set(spawn_rotate)
            
            # Ensure xformOpOrder includes rotate (translate, rotate, scale order)
            # Get existing ops
            translate_op = player_xform.GetTranslateOp()
            scale_op = player_xform.GetScaleOp()
            # Build order: translate, rotate, scale (this ensures rotation is applied correctly)
            new_order = []
            if translate_op:
                new_order.append(translate_op)
            if rotate_op:
                new_order.append(rotate_op)
            if scale_op:
                new_order.append(scale_op)
            if new_order:
                player_xform.SetXformOpOrder(new_order)
            
            final_rotate = rotate_op.Get()
            print(f"✓ Applied spawn point rotation to capsule: ({final_rotate[0]:.2f}, {final_rotate[1]:.2f}, {final_rotate[2]:.2f})")
            
        except Exception as e:
            print(f"⚠️ Could not apply spawn point rotation: {e}")
    
    async def _apply_rotation_after_cct_init(self, player_path: str, spawn_point_prim):
        """
        Apply spawn point rotation to the PlayerCharacter capsule after CCT initialization.
        This is called asynchronously after enable_first_person to ensure CCT has finished initializing.
        
        Args:
            player_path: Path to PlayerCharacter prim
            spawn_point_prim: The spawn point prim to read rotation from
        """
        try:
            import omni.kit.app as kit_app
            # Wait a few frames to ensure CCT is fully initialized
            for _ in range(3):
                await kit_app.get_app().next_update_async()
            
            # Re-apply the rotation after CCT initialization (CCT resets it during init)
            self._apply_spawn_point_rotation_to_capsule(player_path, spawn_point_prim)
            print(f"✓ Re-applied spawn point rotation after CCT initialization")
            
        except Exception as e:
            print(f"⚠️ Error in async rotation application: {e}")
            import traceback
            traceback.print_exc()
    
    async def _retry_bind_viewport_camera(self, cam_path: str, max_frames: int = 120):
        """
        Retry switching the active viewport to the given camera path until the camera prim exists.
        This avoids races where the reference hasn't resolved yet at the first attempt.
        """
        try:
            import omni.kit.app as kit_app
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            import omni.kit.viewport.utility as vp_utils

            app = kit_app.get_app()
            for _ in range(int(max_frames)):
                stage = _omni_usd.get_context().get_stage()
                cam_ok = False
                if stage:
                    cam_prim = stage.GetPrimAtPath(cam_path)
                    if cam_prim and cam_prim.IsValid() and cam_prim.IsA(UsdGeom.Camera):
                        cam_ok = True
                vp = vp_utils.get_active_viewport()
                if cam_ok and vp:
                    try:
                        vp.set_active_camera(cam_path)
                    except Exception:
                        try:
                            vp.camera_path = cam_path
                        except Exception:
                            pass
                    print(f"✓ Viewport bound to first-person camera (deferred): {cam_path}")
                    return
                await app.next_update_async()
            print(f"⚠️ Camera remained unresolved; could not bind viewport to {cam_path} within timeout")
        except Exception as e:
            print(f"⚠️ Deferred camera bind failed: {e}")

    async def _sync_cct_position_async(self, cct, cct_path: str, frames_wait: int = 3):
        """Defer syncing CCT position to PlayerCharacter after physics and references settle."""
        try:
            import omni.kit.app as kit_app
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf

            app = kit_app.get_app()
            for _ in range(int(frames_wait)):
                await app.next_update_async()

            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return
            player_prim = stage.GetPrimAtPath(cct_path)
            if not player_prim or not player_prim.IsValid():
                return
            xform = UsdGeom.Xformable(player_prim)
            tr_op = xform.GetTranslateOp() or xform.AddTranslateOp()
            pos = tr_op.Get() if tr_op.Get() else Gf.Vec3d(0, 0, 0)

            for method in ("teleport", "set_position", "warp"):
                if hasattr(cct, method):
                    try:
                        getattr(cct, method)(str(cct_path), float(pos[0]), float(pos[1]), float(pos[2]))
                        print(f"✓ CCT synced to PlayerCharacter after init: ({pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f})")
                        break
                    except Exception:
                        pass
        except Exception as e:
            print(f"⚠️ Deferred CCT position sync failed: {e}")

    def _setup_physx_character_controller(self):
        """Set up PhysX character controller using NVIDIA's built-in utils.setup_controls()"""
        try:
            # Step 1: Find spawn point or use existing PlayerCharacter
            spawn_point_prim = None
            spawn_point_path = None
            player_path = getattr(self, '_player_character_path', None)
            
            # Check if PlayerCharacter already exists (backward compatibility)
            if player_path:
                import omni.usd as _omni_usd
                stage = _omni_usd.get_context().get_stage()
                if stage:
                    existing_prim = stage.GetPrimAtPath(player_path)
                    if existing_prim and existing_prim.IsValid():
                        print(f"✓ Using existing PlayerCharacter at {player_path}")
                        cct_path = player_path
                    else:
                        # PlayerCharacter path set but doesn't exist - need to create from spawn point
                        player_path = None
            
            # If no existing PlayerCharacter, create from spawn point
            if not player_path:
                # Find spawn point
                spawn_point_prim, spawn_point_path = self._find_player_spawn_point(preferred_spawn_point="PlayerSpawnPoint_01")
                
                if spawn_point_prim and spawn_point_path:
                    # Create PlayerCharacter by referencing player_character.usda
                    player_path = self._create_player_character_from_reference(spawn_point_prim, spawn_point_path)
                    if not player_path:
                        print("❌ Failed to create PlayerCharacter from reference")
                        return
                    cct_path = player_path
                else:
                    # No spawn point found - use default
                    print("⚠️ No spawn point found - using default PlayerCharacter path")
                    cct_path = "/PlayerCharacter"
            else:
                cct_path = player_path
            
            # Step 2: Now set up PhysX CCT with the created/existing PlayerCharacter
            # Try to use NVIDIA's built-in controls first
            # Store spawn point info for async rotation re-application after CCT init
            # (CCT resets rotation during initialization, so we need to re-apply it)
            if spawn_point_prim and spawn_point_path:
                self._pending_spawn_rotation = (spawn_point_prim, cct_path)
            else:
                self._pending_spawn_rotation = None
                
            if self._try_setup_nvidia_controls(cct_path):
                # Quiet: single ready message will be printed by CCT setup
                self._physx_initialized = True
                self._nvidia_controls_active = True
                # Reaffirm default input bindings explicitly (some builds don't auto-bind)
                # Store CharacterController instance for jump functionality (Composer's way)
                try:
                    from omni.physxcct.scripts import utils as nv_utils
                    CC = getattr(nv_utils, "CharacterController", None)
                    bound = False
                    if CC:
                        try:
                            ctrl = CC(cct_path)
                            # Store CharacterController instance for jump calls
                            self._nv_character_controller = ctrl
                            # Initialize control_state by calling setup_controls (required for jump to work)
                            if hasattr(ctrl, 'setup_controls'):
                                try:
                                    # setup_controls() requires a speed parameter (cm/s)
                                    ctrl.setup_controls(500.0)  # Default movement speed in cm/s
                                    print("✓ CharacterController setup_controls() called - control_state initialized")
                                except Exception as e:
                                    print(f"⚠️ setup_controls() failed: {e}")
                            for attr in ("register_inputs", "registerInputs", "bind_inputs"):
                                if hasattr(ctrl, attr):
                                    getattr(ctrl, attr)()
                                    print("✓ Reaffirmed NVIDIA CCT default input bindings")
                                    bound = True
                                    break
                        except Exception as e:
                            print(f"CharacterController input bind failed: {e}")
                    if not bound:
                        im = getattr(nv_utils, "get_input_manager", None)
                        if callable(im):
                            try:
                                mgr = im()
                                if mgr and hasattr(mgr, "register_default_bindings"):
                                    mgr.register_default_bindings()
                                    print("✓ NVIDIA input manager default bindings registered (fallback)")
                                    bound = True
                            except Exception as e:
                                print(f"Input manager fallback failed: {e}")
                    self._nvidia_input_bound = bool(bound)
                except Exception as e:
                    print(f"Post-init input bind attempt failed: {e}")
                return
            
            print("⚠️ NVIDIA CCT controls not available - movement disabled (no fallback)")
            self._physx_initialized = False
                
        except Exception as e:
            print(f"Error setting up PhysX character controller: {e}")
            import traceback
            traceback.print_exc()
            self._physx_initialized = False
    
    def _try_setup_nvidia_controls(self, cct_path: str, speed_m_per_s: float = 5.0) -> bool:
        """
        Use NVIDIA's shipped omni.physxcct.scripts.utils to set up CCT + default input,
        adapting to the API actually present in the user's build.
        """
        try:
            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()
            try:
                ext_mgr.set_extension_enabled_immediate("omni.physx.cct", True)
                # Quiet
            except Exception as e:
                print(f"Could not enable omni.physx.cct: {e}")

            # ---- import the shipped utils module ----
            try:
                from omni.physxcct.scripts import utils as nv_utils
            except Exception as e:
                print(f"ImportError: could not import omni.physxcct.scripts.utils: {e}")
                return False

            # Quiet: do not dump utils members

            # ---- get the PhysX CCT interface from NVIDIA utils ----
            try:
                cct = nv_utils.get_physx_cct_interface()
                if not cct:
                    print("CCT interface is None")
                    return False
            except Exception as e:
                print(f"Could not obtain CCT interface: {e}")
                return False

            cam_path = f"{cct_path}/first_person_camera"

            # ---- activate controller ----
            def _call(method_name, *args):
                """call cct.method_name with graceful fallback to camelCase variants"""
                alts = [
                    method_name,
                    method_name.replace("_", ""),
                    "".join([p.capitalize() for p in method_name.split("_")]),
                ]
                for m in alts:
                    if hasattr(cct, m):
                        return getattr(cct, m)(*args)
                raise AttributeError(f"CCT has no method like '{method_name}' (checked {alts})")

            try:
                _call("activate_cct", cct_path)
            except Exception as e:
                print(f"Failed to activate CCT: {e}")
                return False

            # ---- first-person, local-space, gravity ----
            try:
                _call("enable_first_person", cct_path, cam_path)
            except Exception as e:
                print(f"First-person enable failed (continuing): {e}")
            
            # Apply spawn point rotation after enable_first_person (CCT resets rotation during init)
            # Use async callback to ensure it happens after CCT is fully initialized
            if hasattr(self, '_pending_spawn_rotation') and self._pending_spawn_rotation:
                spawn_point_prim, player_path = self._pending_spawn_rotation
                import asyncio
                self._track_task(asyncio.ensure_future(self._apply_rotation_after_cct_init(player_path, spawn_point_prim)))
                # Clear the pending rotation
                self._pending_spawn_rotation = None

            # Ensure the active viewport actually uses our first-person camera and jumps into PlayerCharacter
            try:
                import omni.kit.viewport.utility as vp_utils
                from pxr import UsdGeom, Gf
                import omni.usd as _omni_usd
                import asyncio
                
                # First verify camera exists before switching
                stage = _omni_usd.get_context().get_stage()
                camera_prim = None
                if stage:
                    camera_prim = stage.GetPrimAtPath(cam_path)
                    if not camera_prim or not camera_prim.IsValid():
                        print(f"⚠️ Camera not found at {cam_path} - reference may not be resolved yet")
                        print(f"⚠️ Attempting to switch anyway - camera should resolve shortly")
                        # Schedule a deferred bind once the camera resolves
                        self._track_task(asyncio.ensure_future(self._retry_bind_viewport_camera(cam_path, max_frames=180)))
                    else:
                        # Verify it's actually a camera
                        if not camera_prim.IsA(UsdGeom.Camera):
                            print(f"⚠️ Prim at {cam_path} is not a Camera - it's a {camera_prim.GetTypeName()}")
                        else:
                            print(f"✓ Camera verified at {cam_path}")
                
                vp = vp_utils.get_active_viewport()
                if vp:
                    # Switch viewport to first-person camera using set_active_camera (more reliable than camera_path)
                    try:
                        vp.set_active_camera(cam_path)
                        print(f"✓ Viewport switched to first-person camera: {cam_path}")
                    except Exception as e:
                        # Fallback to camera_path if set_active_camera fails
                        try:
                            vp.camera_path = cam_path
                            print(f"✓ Viewport camera_path set to: {cam_path}")
                        except Exception as e2:
                            print(f"⚠️ Failed to set viewport camera: {e}, {e2}")
                            print(f"⚠️ Camera may not be resolved yet - will retry later")
                    
                    # Force viewport refresh
                    try:
                        vp.update()
                    except:
                        pass
                    
                    # Verify camera exists and get PlayerCharacter position for confirmation
                    try:
                        if stage:
                            player_prim = stage.GetPrimAtPath(cct_path)
                            if player_prim and player_prim.IsValid():
                                player_transform = UsdGeom.Xformable(player_prim)
                                player_pos = player_transform.GetTranslateOp().Get() if player_transform.GetTranslateOp() else Gf.Vec3d(0, 0, 0)
                                print(f"✓ Jumped into PlayerCharacter at position: ({player_pos[0]:.2f}, {player_pos[1]:.2f}, {player_pos[2]:.2f})")
                    except Exception as e:
                        print(f"Could not verify camera positioning: {e}")
                    
                    # Expose camera path to our movement controller so Q/E yaw works without pointer lock
                    try:
                        self._camera_path = cam_path
                        if hasattr(self, '_movement_controller') and self._movement_controller:
                            # Minimal shim with camera_path and jump() delegating to extension
                            pc = type('PlayerControllerShim', (), {})()
                            setattr(pc, 'camera_path', cam_path)
                            setattr(pc, 'jump', lambda: self.jump())
                            self._movement_controller.set_player_controller(pc)
                    except Exception as _e0:
                        print(f"Could not link movement controller camera: {_e0}")

                    # Normalize camera local xform so we don't look at sky
                    try:
                        import omni.usd as _omni_usd
                        stage = _omni_usd.get_context().get_stage()
                        cam_prim = stage.GetPrimAtPath(cam_path) if stage else None
                        if cam_prim and cam_prim.IsValid():
                            xform = UsdGeom.Xformable(cam_prim)
                            # Ensure rotate op exists and set to (0,0,0)
                            rot_op = xform.GetRotateXYZOp()
                            if not rot_op:
                                rot_op = xform.AddRotateXYZOp()
                            rot_op.Set(Gf.Vec3d(0.0, 0.0, 0.0))
                            # Ensure translate op exists and set modest eye offset (keeps horizon)
                            tr_op = xform.GetTranslateOp()
                            if not tr_op:
                                tr_op = xform.AddTranslateOp()
                            # Keep existing X/Z, set Y=50cm
                            cur = tr_op.Get()
                            y = 50.0
                            new_t = Gf.Vec3d(cur[0] if cur else 0.0, y, cur[2] if cur else 0.0)
                            tr_op.Set(new_t)
                    except Exception as _e:
                        print(f"Camera xform normalize skipped: {_e}")
                    # Ensure the viewport owns focus and captures input (important for streaming)
                    try:
                        # In streaming there may be no UI window; enable input directly on viewport
                        if hasattr(vp, "set_keyboard_input_enabled"):
                            vp.set_keyboard_input_enabled(True)
                        if hasattr(vp, "set_mouse_input_enabled"):
                            vp.set_mouse_input_enabled(True)
                        if hasattr(vp, "set_mouse_capture"):
                            vp.set_mouse_capture(True)
                    except Exception as _e2:
                        print(f"Viewport capture setup skipped: {_e2}")
            except Exception as e:
                print(f"Could not set viewport camera: {e}")

            try:
                _call("enable_worldspace_move", cct_path, False)
            except Exception as e:
                print(f"World/local space setup failed (continuing): {e}")

            # CRITICAL: Enable gravity explicitly - multiple methods to ensure it works
            gravity_enabled = False
            try:
                _call("enable_gravity", cct_path)
                gravity_enabled = True
                print(f"✓ Gravity enabled for CCT at {cct_path}")
            except Exception as e:
                print(f"⚠️ Gravity enable failed (trying alternate methods): {e}")
            
            # Try alternative gravity enabling methods if first attempt failed
            if not gravity_enabled:
                try:
                    if hasattr(cct, 'set_gravity_enabled'):
                        cct.set_gravity_enabled(cct_path, True)
                        gravity_enabled = True
                        print(f"✓ Gravity enabled via set_gravity_enabled for CCT")
                except Exception as e:
                    print(f"⚠️ Alternative gravity enable failed: {e}")
            
            if not gravity_enabled:
                print("❌ WARNING: Could not enable gravity for CCT - character may float!")

            # Ensure CCT syncs with PlayerCharacter's position after activation
            # The CCT should automatically use the PlayerCharacter prim's position, but we'll
            # explicitly sync it after a short delay to ensure collision geometry is loaded
            try:
                import asyncio as _asyncio
                # Use an async frame wait instead of deprecated update event stream
                self._track_task(_asyncio.ensure_future(self._sync_cct_position_async(cct, cct_path, frames_wait=3)))
            except Exception as e:
                print(f"Could not schedule CCT position sync: {e}")

            # Cache interface for fallback driving
            try:
                self._nv_cct_interface = cct
                self._player_character_path = cct_path
            except Exception:
                pass

            # ---- Optional: use NVIDIA input manager if available ----
            try:
                im = getattr(nv_utils, "get_input_manager", None)
                reg = getattr(nv_utils, "register_stage_update_node", None)

                if callable(im):
                    input_mgr = im()
                    if input_mgr:
                        CC = getattr(nv_utils, "CharacterController", None)
                        controller = CC(cct_path) if CC else None

                        # Store CharacterController instance for jump functionality (Composer's way)
                        if controller:
                            self._nv_character_controller = controller
                            # Initialize control_state by calling setup_controls (required for jump to work)
                            if hasattr(controller, 'setup_controls'):
                                try:
                                    # setup_controls() requires a speed parameter (cm/s)
                                    controller.setup_controls(500.0)  # Default movement speed in cm/s
                                    print("✓ CharacterController setup_controls() called - control_state initialized")
                                except Exception as e:
                                    print(f"⚠️ setup_controls() failed: {e}")

                        bound = False
                        if controller:
                            for attr in ("register_inputs", "registerInputs", "bind_inputs"):
                                if hasattr(controller, attr):
                                    try:
                                        getattr(controller, attr)()
                                        bound = True
                                        print("✓ NVIDIA CharacterController input registered")
                                        break
                                    except Exception as e:
                                        print(f"CharacterController.{attr} failed: {e}")
                        if not bound and hasattr(input_mgr, "register_default_bindings"):
                            try:
                                input_mgr.register_default_bindings()
                                bound = True
                                print("✓ NVIDIA input manager default bindings registered")
                            except Exception as e:
                                print(f"Input manager default bindings failed: {e}")

                        # Record whether NVIDIA inputs are bound
                        self._nvidia_input_bound = bool(bound)

                        if callable(reg):
                            try:
                                # Some builds require a display_name argument
                                reg("CCT Controls")
                            except TypeError:
                                try:
                                    reg()
                                    print("✓ NVIDIA stage-update node registered (no name)")
                                except Exception as e:
                                    print(f"Stage-update registration failed: {e}")
                else:
                    print("No NVIDIA input manager API exposed in this build (controls will still work via CCT).")
            except Exception as e:
                print(f"NVIDIA input manager wiring failed (continuing): {e}")

            print("✅ NVIDIA default CCT initialized (inputs will be driven by our controller).")
            # Do NOT rely on NVIDIA input bindings; we drive movement ourselves
            self._nvidia_controls_active = False
            return True

        except Exception as e:
            print(f"Error in NVIDIA controls setup: {e}")
            return False
    
    def _on_update(self, event):
        """Keep the timeline running; stage init happens via stage watcher."""
        import omni.timeline
        # Reset jump input on next frame if flag is set (prevents continuous jumping)
        if hasattr(self, '_reset_jump_next_frame') and self._reset_jump_next_frame:
            try:
                control_state = getattr(self, '_jump_control_state', None)
                if control_state:
                    from omni.physxcct.scripts.utils import ControlAction
                    if hasattr(control_state, 'inputs') and isinstance(control_state.inputs, (list, dict)):
                        control_action_up = ControlAction.UP
                        if isinstance(control_state.inputs, list) and len(control_state.inputs) > control_action_up:
                            control_state.inputs[control_action_up] = 0.0
                        elif isinstance(control_state.inputs, dict):
                            control_state.inputs[control_action_up] = 0.0
                self._reset_jump_next_frame = False
                self._jump_control_state = None
            except Exception as reset_error:
                # Non-critical - just prevent the flag from staying set
                self._reset_jump_next_frame = False
                self._jump_control_state = None
        
        # Drive our custom movement controller every frame
        try:
            dt = 0.0
            if hasattr(event, 'dt'):
                dt = float(getattr(event, 'dt', 0.0))
            if dt == 0.0:
                dt = 1.0 / 60.0
            if hasattr(self, '_movement_controller') and self._movement_controller:
                self._movement_controller.update(dt)
        except Exception:
            pass
        
        # Handle timeline start retry (only if not already started via proper initialization)
        if hasattr(self, '_retry_timeline_start') and self._retry_timeline_start and not self._timeline_started:
            try:
                # Only retry if initialization is not in progress
                if not getattr(self, '_initialization_in_progress', False):
                    timeline = omni.timeline.get_timeline_interface()
                    if timeline and not timeline.is_playing():
                        timeline.play()
                        print(f"✓ Timeline.play() called in update loop retry")
                        self._verify_timeline_retry = 3  # Verify after a few frames
                self._retry_timeline_start = False
            except Exception:
                pass
        
        # Verify timeline actually started (after a delay since play() is async)
        if hasattr(self, '_verify_timeline_retry') and self._verify_timeline_retry > 0:
            try:
                timeline = omni.timeline.get_timeline_interface()
                if timeline:
                    if timeline.is_playing():
                        # Success! Timeline is actually playing now
                        current_time = timeline.get_current_time()
                        print(f"✓✓✓ Timeline verified playing at {current_time:.3f}s - physics simulation ACTIVE")
                        
                        # Also verify physics simulation is enabled
                        try:
                            settings = self._settings if self._settings else carb.settings.get_settings()
                            sim_enabled = settings.get("/app/runLoops/mainLoop/simulationEnabled")
                            if sim_enabled:
                                print(f"✓✓✓ Physics simulation fully verified and running")
                            else:
                                print("⚠️ Timeline playing but simulation not enabled - enabling now...")
                                settings.set("/app/runLoops/mainLoop/simulationEnabled", True)
                                print("✓ Simulation enabled in settings")
                        except Exception as e:
                            print(f"Could not verify simulation settings: {e}")
                        
                        self._verify_timeline_retry = 0  # Stop checking
                    else:
                        self._verify_timeline_retry -= 1
                        if self._verify_timeline_retry == 0:
                            # Final check failed - timeline didn't start
                            print("❌ CRITICAL: Timeline.play() was called but timeline is still not playing!")
                            print("   Attempting to start again...")
                            timeline.play()
                            self._verify_timeline_retry = 5  # Give it more time
            except Exception as e:
                print(f"Error verifying timeline: {e}")
                self._verify_timeline_retry = 0

        # Ensure viewport is bound to first_person_camera and movement controller knows the camera
        try:
            import omni.kit.viewport.utility as vp_utils
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            cam_path = getattr(self, '_camera_path', None) or (
                f"{getattr(self, '_player_character_path', '/PlayerCharacter')}/first_person_camera"
            )
            vp = vp_utils.get_active_viewport()
            if vp and cam_path:
                # If the camera prim isn't valid yet, keep trying to set it until it is.
                stage = _omni_usd.get_context().get_stage()
                cam_prim = stage.GetPrimAtPath(cam_path) if stage else None
                if not cam_prim or not cam_prim.IsValid() or not cam_prim.IsA(UsdGeom.Camera):
                    try:
                        vp.camera_path = cam_path
                    except Exception:
                        pass
                else:
                    actual = str(vp.camera_path) if vp.camera_path else ""
                    if actual != cam_path:
                        vp.camera_path = cam_path
                        # Quiet: avoid spamming every time this reasserts
                # Link movement controller to camera if not yet linked
                if hasattr(self, '_movement_controller') and self._movement_controller and not hasattr(self._movement_controller, '_player_controller'):
                    pc = type('PlayerControllerShim', (), {})()
                    setattr(pc, 'camera_path', cam_path)
                    setattr(pc, 'jump', lambda: self.jump())
                    self._movement_controller.set_player_controller(pc)
        except Exception:
            pass

        # Late-bind safety: if NVIDIA not active yet but PlayerCharacter exists, try once per 30 frames
        try:
            if not getattr(self, '_nvidia_controls_active', False):
                self._nv_try_counter = getattr(self, '_nv_try_counter', 0) + 1
                if self._nv_try_counter % 30 == 0:
                    import omni.usd as _omni_usd
                    stage = _omni_usd.get_context().get_stage()
                    if stage:
                        for path in ["/PlayerCharacter", "/World/PlayerCharacter", "/main_scene/PlayerCharacter", "/main_scene/World/PlayerCharacter", "/World/main_scene/PlayerCharacter", "/World/main_scene/World/PlayerCharacter"]:
                            prim = stage.GetPrimAtPath(path)
                            if prim and prim.IsValid():
                                self._player_character_path = path
                                self._setup_physx_character_controller()
                                break
        except Exception:
            pass
    
    def _on_movement_update(self, dt: float, movement_state: dict):
        """Handle movement updates - prefer NVIDIA controls; fallback to direct CCT move if not bound"""
        # Prefer driving the CCT directly using our custom inputs
        cct = getattr(self, '_nv_cct_interface', None)
        if cct is not None:
            self._drive_cct_move_with_local_input(dt, movement_state)
            return

        # No fallback: movement disabled when NVIDIA CCT interface is unavailable
        active_keys = [k for k, v in movement_state.items() if v]
        if active_keys:
            print("Movement disabled - NVIDIA CCT interface not available")
    
    # PhysX movement fallback removed; only NVIDIA CCT path is supported
    
    def get_lod_manager(self):
        """Get the LOD manager instance if available"""
        return self._lod_manager
    
    def set_movement_speed(self, speed_multiplier: float):
        """
        Set movement speed multiplier (1.0 = normal speed, 2.0 = double speed, etc.)
        IMPORTANT: This only affects horizontal movement (WASD), NOT jump velocity.
        Jump is independent and uses the CCT's configured jump velocity.
        """
        try:
            self._movement_speed_multiplier = max(0.1, min(10.0, float(speed_multiplier)))  # Clamp between 0.1x and 10x
            print(f"[SPEED] ✓ Movement speed multiplier set to: {self._movement_speed_multiplier}x (affects WASD only, jump unchanged)")

            # Update CharacterController speed if available (Composer method)
            # NOTE: setup_controls(speed) only affects movement/walk speed, NOT jump velocity.
            # Jump velocity is configured separately on the CCT primitive and is independent.
            character_controller = getattr(self, '_nv_character_controller', None)
            if character_controller and hasattr(character_controller, 'setup_controls'):
                try:
                    # Base speed is 500 cm/s, apply multiplier
                    # This only sets movement speed, jump velocity remains unchanged
                    scaled_speed = 500.0 * self._movement_speed_multiplier
                    character_controller.setup_controls(scaled_speed)
                    print(f"[SPEED] ✓ CharacterController movement speed updated to {scaled_speed} cm/s (jump unaffected)")
                except Exception as e:
                    print(f"[SPEED] ⚠️ Could not update CharacterController speed: {e}")

            # Best-effort: try to inform NVIDIA CCT about speed change, if an API is exposed
            # NOTE: Only call movement speed methods, NOT jump-related methods.
            # Not required for our fallback driver (which already uses the multiplier),
            # but helps when NVIDIA input is active in some builds.
            try:
                cct = getattr(self, '_nv_cct_interface', None)
                cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
                if cct is not None:
                    # Derive a reasonable absolute speed if API requires it (cm/s)
                    # Our fallback uses 500 cm/s as base speed.
                    scaled_speed = 500.0 * self._movement_speed_multiplier

                    # Attempt several likely APIs with graceful fallbacks
                    # IMPORTANT: Only try movement speed methods, NOT jump methods
                    def _try_call(method_name, *args):
                        alts = [
                            method_name,
                            method_name.replace('_', ''),
                            "".join([p.capitalize() for p in method_name.split("_")]),
                        ]
                        for m in alts:
                            if hasattr(cct, m):
                                try:
                                    getattr(cct, m)(str(cct_path), *args)
                                    return True
                                except Exception:
                                    pass
                        return False

                    # Try common naming patterns for MOVEMENT speed only
                    # Do NOT call jump-related methods (set_jump_velocity, etc.)
                    # 1) Direct speed value (movement/walk/run only)
                    if not _try_call('set_move_speed', scaled_speed):
                        if not _try_call('set_walk_speed', scaled_speed):
                            if not _try_call('set_run_speed', scaled_speed):
                                # 2) Multiplier-only APIs (movement speed multiplier only)
                                _try_call('set_speed_multiplier', float(self._movement_speed_multiplier))
            except Exception:
                # Quietly ignore - fallback path already handles multiplier
                pass

            return True
        except Exception as e:
            carb.log_error(f"Error setting movement speed: {e}")
            return False

    # Provide jump() so ModernMovementController can call it even when NVIDIA controls are active
    def jump(self):
        """
        Trigger jump action using the same method as Composer.
        Uses CharacterController's control_state to set the "up" input action.
        This is the ONLY method - no fallbacks, as this is how Composer does it.
        """
        character_controller = getattr(self, '_nv_character_controller', None)
        if not character_controller:
            print("[JUMP] ❌ CharacterController instance not available")
            return False
        
        # Ensure gravity is enabled (required for jump to work)
        cct = getattr(self, '_nv_cct_interface', None)
        cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
        if cct:
            try:
                if hasattr(cct, 'enable_gravity'):
                    cct.enable_gravity(str(cct_path))
            except Exception as e:
                print(f"[JUMP] ⚠️ Could not enable gravity: {e}")
        
        # Use control_state - this is how Composer handles jump (space bar -> "up" action)
        try:
            # Try to get control_state - it might need setup_controls() to be called first
            control_state = getattr(character_controller, 'control_state', None)
            
            # If control_state is None, try calling setup_controls() to initialize it
            if control_state is None:
                print("[JUMP] ⚠️ control_state is None, attempting to initialize via setup_controls()...")
                if hasattr(character_controller, 'setup_controls'):
                    try:
                        # setup_controls() requires a speed parameter (cm/s)
                        character_controller.setup_controls(500.0)  # Default movement speed in cm/s
                        # Try getting control_state again after setup
                        control_state = getattr(character_controller, 'control_state', None)
                        if control_state is None:
                            print("[JUMP] ❌ control_state still None after setup_controls()")
                            return False
                        print("[JUMP] ✓ control_state initialized via setup_controls()")
                    except Exception as e:
                        print(f"[JUMP] ❌ setup_controls() failed: {e}")
                        return False
                else:
                    print("[JUMP] ❌ CharacterController has no setup_controls() method")
                    return False
            
            # Set the "up" action to True - this triggers jump in Composer
            # The action_callbacks dict has 'CctMoveUp' which is the callback for jump
            # Call it directly - this is how Composer does it
            if hasattr(control_state, 'action_callbacks'):
                action_callbacks = control_state.action_callbacks
                
                # Call the 'CctMoveUp' callback directly (this is how Composer does it)
                # The callback is a partial that needs an 'evt' parameter (keyboard event)
                if isinstance(action_callbacks, dict) and 'CctMoveUp' in action_callbacks:
                    try:
                        callback = action_callbacks['CctMoveUp']
                        if callable(callback):
                            # Create a dummy keyboard event for the callback
                            # The callback expects an event similar to carb.input.KeyboardEvent
                            # It checks evt.flags & BUTTON_FLAG_PRESSED or evt.flags & BUTTON_FLAG_DOWN
                            import carb.input as ci
                            class DummyKeyboardEvent:
                                def __init__(self):
                                    # Set type to KEY_PRESS to simulate a key press
                                    self.type = ci.KeyboardEventType.KEY_PRESS
                                    self.input = ci.KeyboardInput.SPACE
                                    # Set flags to indicate the button is pressed
                                    self.flags = ci.BUTTON_FLAG_PRESSED
                                    # Set value to 1.0 for button press (0.0 for release)
                                    self.value = 1.0
                            
                            evt = DummyKeyboardEvent()
                            callback(evt)  # Call with dummy event - the partial already has ControlAction.UP and value 1
                            
                            # Schedule reset on next frame to prevent continuous jumping
                            # We need to reset the input value after the physics system processes the jump
                            # Store a flag to reset on next update
                            if not hasattr(self, '_reset_jump_next_frame'):
                                self._reset_jump_next_frame = False
                            
                            self._reset_jump_next_frame = True
                            self._jump_control_state = control_state  # Store reference for reset
                            
                            return True
                    except Exception as e:
                        print(f"[JUMP] ❌ action_callbacks['CctMoveUp'](evt) failed: {e}")
                        import traceback
                        traceback.print_exc()
                        return False
            
            print(f"[JUMP] ❌ Could not find 'CctMoveUp' in action_callbacks")
            if hasattr(control_state, 'action_callbacks'):
                print(f"[JUMP] 💡 Available action_callbacks keys: {list(control_state.action_callbacks.keys()) if isinstance(control_state.action_callbacks, dict) else 'N/A'}")
            return False
                
        except Exception as e:
            print(f"[JUMP] ❌ Error setting control_state.up: {e}")
            import traceback
            traceback.print_exc()
            return False


    def _drive_cct_move_with_local_input(self, dt: float, movement_state: dict):
        """Drive CCT movement using control_state.inputs (Composer method) when CharacterController is active.
        Falls back to set_move if CharacterController is not available.
        Note: Jump is handled separately via jump() method when space bar is pressed."""
        character_controller = getattr(self, '_nv_character_controller', None)

        # City-builder style: handle bird-eye movement first (planar WASD + height lock)
        try:
            is_bird_eye = False
            if hasattr(self, '_camera_service') and self._camera_service:
                view_type = getattr(self._camera_service, "_current_view_type", "firstPerson")
                is_bird_eye = (view_type == "birdEye")

            if is_bird_eye:
                import omni.usd
                from pxr import UsdGeom, Usd, Gf
                stage = omni.usd.get_context().get_stage()
                if stage:
                    player_path = getattr(self, '_player_character_path', "/PlayerCharacter")
                    prim = stage.GetPrimAtPath(player_path)
                    if prim and prim.IsValid():
                        xform = UsdGeom.Xformable(prim)
                        m = xform.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
                        pos = m.ExtractTranslation() if hasattr(m, "ExtractTranslation") else Gf.Vec3d(m[3][0], m[3][1], m[3][2])
                        if self._bird_eye_locked_height is None:
                            self._bird_eye_locked_height = float(pos[1])

                        move_forward = 1.0 if movement_state.get('W', False) else 0.0
                        move_backward = 1.0 if movement_state.get('S', False) else 0.0
                        move_right = 1.0 if movement_state.get('D', False) else 0.0
                        move_left = 1.0 if movement_state.get('A', False) else 0.0
                        f = move_forward - move_backward
                        r = move_right - move_left

                        # Determine yaw (ignore pitch)
                        yaw_deg = 0.0
                        try:
                            cam_path = getattr(self, "_camera_path", None)
                            if cam_path:
                                cam_prim = stage.GetPrimAtPath(cam_path)
                                if cam_prim and cam_prim.IsValid():
                                    cam_xf = UsdGeom.Xformable(cam_prim)
                                    rot_op = cam_xf.GetRotateXYZOp()
                                    if rot_op:
                                        rot = rot_op.Get()
                                        yaw_deg = float(rot[1])
                        except Exception:
                            pass
                        if yaw_deg == 0.0 and hasattr(self, "_movement_controller") and hasattr(self._movement_controller, "_yaw"):
                            try:
                                yaw_deg = float(self._movement_controller._yaw)
                            except Exception:
                                pass

                        yaw_rad = math.radians(yaw_deg)
                        # Basis so W = forward (world +Z at yaw 0), D = right (+X)
                        forward_dir = Gf.Vec3d(-math.sin(yaw_rad), 0.0, math.cos(yaw_rad))
                        right_dir = Gf.Vec3d(-math.cos(yaw_rad), 0.0, -math.sin(yaw_rad))

                        if f != 0.0 or r != 0.0:
                            mag = (f * f + r * r) ** 0.5
                            if mag > 0.0:
                                f /= mag
                                r /= mag
                            base_speed = 10000.0  # cm/s base speed for bird-eye
                            move_speed = base_speed * getattr(self, '_movement_speed_multiplier', 1.0)
                            delta = (forward_dir * (f * move_speed * dt)) + (right_dir * (r * move_speed * dt))

                            tr_op = xform.GetTranslateOp()
                            if not tr_op:
                                tr_op = xform.AddTranslateOp()
                            cur_local = tr_op.Get() if tr_op.Get() else Gf.Vec3d(0.0, 0.0, 0.0)
                            new_pos = Gf.Vec3d(float(cur_local[0] + delta[0]), float(self._bird_eye_locked_height), float(cur_local[2] + delta[2]))
                            tr_op.Set(new_pos)
                        else:
                            # No movement keys: still enforce height lock if drifted
                            tr_op = xform.GetTranslateOp()
                            if tr_op:
                                cur_local = tr_op.Get()
                                if cur_local and abs(float(cur_local[1]) - float(self._bird_eye_locked_height)) > 1e-4:
                                    tr_op.Set(Gf.Vec3d(float(cur_local[0]), float(self._bird_eye_locked_height), float(cur_local[2])))

                # Bird-eye handled completely; do not drive CCT this frame
                return
        except Exception:
            # On any error, fall through to regular movement
            pass
        
        # If CharacterController is available, use control_state.inputs (Composer method)
        if character_controller:
            try:
                control_state = getattr(character_controller, 'control_state', None)
                if control_state and hasattr(control_state, 'inputs'):
                    from omni.physxcct.scripts.utils import ControlAction
                    
                    # Set movement inputs using ControlAction enum values
                    # Use separate actions: BACKWARD = 2, FORWARD = 1, LEFT = 4, RIGHT = 3
                    if isinstance(control_state.inputs, (list, dict)):
                        # Helper function to set input value
                        def set_input(action, value):
                            if isinstance(control_state.inputs, list):
                                # Ensure list is long enough (list is 0-indexed, so need length > action)
                                while len(control_state.inputs) <= action:
                                    control_state.inputs.append(0.0)
                                control_state.inputs[action] = value
                            elif isinstance(control_state.inputs, dict):
                                control_state.inputs[action] = value
                        
                        # Forward/Backward - use FORWARD with positive/negative values
                        # W = FORWARD = 1.0, S = FORWARD = -1.0 (backward)
                        forward_value = 0.0
                        if movement_state.get('W', False):
                            forward_value = 1.0
                        elif movement_state.get('S', False):
                            forward_value = -1.0  # Negative FORWARD = backward
                        
                        set_input(ControlAction.FORWARD, forward_value)
                        # Reset BACKWARD to 0 (use only FORWARD with negative for backward)
                        set_input(ControlAction.BACKWARD, 0.0)
                        
                        # Left/Right (strafe) - use RIGHT with positive/negative values
                        # D = RIGHT = 1.0, A = RIGHT = -1.0 (left)
                        right_value = 0.0
                        if movement_state.get('D', False):
                            right_value = 1.0
                        elif movement_state.get('A', False):
                            right_value = -1.0  # Negative RIGHT = left
                        
                        set_input(ControlAction.RIGHT, right_value)
                        # Reset LEFT to 0 (use only RIGHT with negative for left)
                        set_input(ControlAction.LEFT, 0.0)
                    
                    return  # Successfully set control_state inputs
            except Exception as e:
                # If control_state fails, fall back to set_move
                print(f"[MOVEMENT] ⚠️ control_state.inputs failed, falling back to set_move: {e}")
        
        # Fallback: use direct set_move if CharacterController is not available
        cct = getattr(self, '_nv_cct_interface', None)
        cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
        if not cct:
            return
        
        # Local-space move: X forward/back, Y strafe, Z=0
        move_local = [0.0, 0.0, 0.0]
        base_move_speed = 4000.0  # cm/s base speed (faster fallback navigation)
        move_speed = base_move_speed * getattr(self, '_movement_speed_multiplier', 1.0)  # Apply speed multiplier
        if movement_state.get('W', False):
            move_local[0] += 1.0
        if movement_state.get('S', False):
            move_local[0] -= 1.0
        if movement_state.get('A', False):
            move_local[1] -= 1.0
        if movement_state.get('D', False):
            move_local[1] += 1.0
        if any(move_local):
            mag = (move_local[0]**2 + move_local[1]**2 + move_local[2]**2) ** 0.5
            move_local[0] = (move_local[0] / mag) * move_speed * dt
            move_local[1] = (move_local[1] / mag) * move_speed * dt
            move_local[2] = 0.0
        else:
            move_local = [0.0, 0.0, 0.0]
        try:
            try:
                import carb._carb as carb_carb
                move_vec = carb_carb.Float3(move_local[0], move_local[1], move_local[2])
            except Exception:
                move_vec = (move_local[0], move_local[1], move_local[2])
            if hasattr(cct, 'set_move'):
                cct.set_move(str(cct_path), move_vec)
        except Exception:
            pass
