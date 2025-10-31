# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
# property and proprietary rights in and to this material, related
# documentation and any modifications thereto. Any use, reproduction,
# disclosure or distribution of this material and related documentation
# without an express license agreement from NVIDIA CORPORATION or
# its affiliates is strictly prohibited.

from .stage_loading import LoadingManager
from .stage_management import StageManager
from .movement_controller import ModernMovementController
from .messaging_router import MessagingRouter
from .services.fog_service import FogService
from .services.camera_service import CameraService
from .services.weather_service import WeatherService
import omni.ext
import carb
import omni.kit.app as kit_app


# Any class derived from `omni.ext.IExt` in top level module (defined in
# `python.modules` of `extension.toml`) will be instantiated when extension
# gets enabled and `on_startup(ext_id)` will be called. Later when extension
# gets disabled on_shutdown() is called.
class Extension(omni.ext.IExt):
    """This extension manages creating the loading and stage
    messaging managers with modern Events 2.0 system and carb.input"""
    def on_startup(self):
        """This is called every time the extension is activated."""
        print("=== MODERN MESSAGING EXTENSION STARTING UP (Events 2.0 + carb.input) ===")

        # Initialize retry flag for timeline start
        self._retry_timeline_start = False
        self._physx_import_retry_count = 0
        self._physx_import_retry_max = 60  # Retry for ~1 second at 60fps
        
        # Initialize NVIDIA controls flag
        self._nvidia_controls_active = False
        self._nvidia_input_bound = False

        # Initialize managers
        self._loading_manager: LoadingManager = LoadingManager()
        self._stage_manager: StageManager = StageManager()

        # Create our modern movement controller (desktop/mobile-friendly, no pointer lock required)
        try:
            self._movement_controller = ModernMovementController(self._on_movement_update)
        except Exception as e:
            print(f"Could not create ModernMovementController: {e}")

        # Start timeline automatically (global background service)
        self._start_timeline_globally()

        # Set up stage change watcher to detect when stage is loaded
        self._setup_stage_watcher()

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
            self._camera_service = CameraService(self._stage_manager)
            self._weather_service = WeatherService()
            self._router = MessagingRouter(
                fog_service=self._fog_service,
                camera_service=self._camera_service,
                weather_service=self._weather_service,
                stage_manager=self._stage_manager,
            )
            print("Messaging router and services initialized")
        except Exception as e:
            print(f"Failed to initialize router/services: {e}")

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

            # Quiet by default
        # Ensure default viewport RMB navigation is enabled (Composer-style) if present
        try:
            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()
            vp_ext_path = ext_mgr.get_extension_path("omni.kit.window.viewport_navigation")
            if vp_ext_path:
                ext_mgr.set_extension_enabled_immediate("omni.kit.window.viewport_navigation", True)
                # Quiet by default
            else:
                # Quiet by default
                pass
        except Exception as e:
            # Quiet by default
            pass
        
        # Ensure streaming/web viewer forwards input to Kit (keyboard/mouse)
        try:
            import carb.settings
            s = carb.settings.get_settings()
            # Route all keyboard input to the main app window
            s.set("/app/window/dockKeyboardInput", True)
            # Common WebRTC client settings
            s.set("/exts/omni.kit.streamclient.webrtc/transferKeyboardEvents", True)
            s.set("/exts/omni.kit.streamclient.webrtc/transferMouseEvents", True)
            s.set("/exts/omni.kit.streamclient.webrtc/enablePointerLock", True)
            s.set("/exts/omni.kit.streamclient.webrtc/captureKeyboard", True)
            # Extra QoL flags (safe if absent)
            s.set("/exts/omni.kit.streamclient.webrtc/consumeAltKey", True)
            s.set("/exts/omni.kit.streamclient.webrtc/relativeMouse", True)
            s.set("/exts/omni.kit.streamclient.webrtc/focusOnClick", True)
            # Apply same settings for the livestream plugin variant (commonly used)
            s.set("/exts/omni.kit.livestream.webrtc/transferKeyboardEvents", True)
            s.set("/exts/omni.kit.livestream.webrtc/transferMouseEvents", True)
            s.set("/exts/omni.kit.livestream.webrtc/captureKeyboard", True)
            s.set("/exts/omni.kit.livestream.webrtc/enablePointerLock", True)
            s.set("/exts/omni.kit.livestream.webrtc/consumeAltKey", True)
            s.set("/exts/omni.kit.livestream.webrtc/relativeMouse", True)
            s.set("/exts/omni.kit.livestream.webrtc/focusOnClick", True)
            print("Streaming/WebRTC input settings applied")
        except Exception as e:
            # Quiet by default
            pass

        # Best-effort: ensure streaming extensions are enabled if present
        try:
            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()
            for ext_name in ("omni.kit.streamclient.webrtc", "omni.kit.livestream.webrtc"):
                try:
                    if hasattr(ext_mgr, "get_extension_path") and ext_mgr.get_extension_path(ext_name):
                        ext_mgr.set_extension_enabled_immediate(ext_name, True)
                        # Quiet by default
                except Exception:
                    pass
        except Exception:
            pass
    
    def _start_timeline_globally(self):
        """Start timeline globally (runs in background for all systems) - starts automatically from beginning"""
        try:
            # Set simulation settings to ensure physics runs with timeline
            try:
                import carb.settings
                settings = carb.settings.get_settings()
                settings.set("/app/runLoops/mainLoop/simulationEnabled", True)
                print("Simulation enabled for main loop")
            except Exception as e:
                print(f"Could not set simulation settings: {e}")
            
            # Start timeline - try multiple times if needed
            import omni.timeline
            timeline = omni.timeline.get_timeline_interface()
            
            if timeline:
                # Ensure timeline is playing
                if not timeline.is_playing():
                    timeline.play()
                    print("Timeline started automatically - physics simulation running")
                else:
                    print("Timeline already running automatically")
            else:
                # Timeline interface not available yet - try again in update loop
                print("Timeline interface not immediately available - will retry")
                self._retry_timeline_start = True
                
        except Exception as e:
            print(f"Could not start timeline automatically: {e}")
            # Retry in update loop
            self._retry_timeline_start = True
    
    
    def _setup_stage_watcher(self):
        """Set up stage change watcher to detect when stage is loaded"""
        try:
            # Set up stage change callback
            import omni.usd
            self._stage_subscription = omni.usd.get_context().get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event, name="Stage Event Watcher"
            )
            
            # Also set up update loop to check for stage availability
            import omni.kit.app
            app = omni.kit.app.get_app()
            self._update_subscription = app.get_update_event_stream().create_subscription_to_pop(
                self._on_update, name="Stage Check Update"
            )
            
            print("Stage watcher setup complete - waiting for stage to load")
            
        except Exception as e:
            pass
    
    def _on_stage_event(self, event):
        """Handle stage events"""
        try:
            if event.type == __import__('omni').usd.StageEventType.OPENED:
                pass
                # Force-load all payloads so geometry is present
                self._force_load_all_payloads()
                # Retry setup for a few seconds until PlayerCharacter appears
                import omni.kit.app as _kit_app
                app = _kit_app.get_app()
                self._cct_retry_frames = 0

                def _poll_for_playerchar(e):
                    import omni.usd as _omni_usd
                    stage = _omni_usd.get_context().get_stage()
                    if not stage:
                        return

                    self._cct_retry_frames += 1
                    player = None
                    found_path = None
                    for path in ["/PlayerCharacter", "/World/PlayerCharacter", "/main_scene/PlayerCharacter", "/main_scene/World/PlayerCharacter"]:
                        prim = stage.GetPrimAtPath(path)
                        if prim and prim.IsValid():
                            player = prim
                            found_path = path
                            break

                    if player:
                        self._player_character_path = found_path
                        pass
                        self._setup_physx_character_controller()
                        return  # stop retrying once success

                    if self._cct_retry_frames < 120:  # retry up to ~2s
                        app.get_update_event_stream().create_subscription_to_pop(
                            _poll_for_playerchar, name="Retry PlayerCharacter Search"
                        )
                    else:
                        pass

                # Kick off first poll
                app.get_update_event_stream().create_subscription_to_pop(
                    _poll_for_playerchar, name="Retry PlayerCharacter Search"
                )
            elif event.type == omni.usd.StageEventType.CLOSED:
                pass
                self._stage_initialized = False
                self._physx_initialized = False
        except Exception as e:
            pass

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
            pass
        except Exception as e:
            pass

    def on_shutdown(self):
        """This is called every time the extension is deactivated. It is used to
        clean up the extension state."""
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
        if self._lod_manager:
            self._lod_manager = None
        # Router cleanup
        if hasattr(self, '_router') and self._router:
            try:
                self._router.on_shutdown()
            except Exception:
                pass
    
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
                    "/main_scene/PlayerCharacter"  # Alternative path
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
            
            # Position camera at eye level (1.6m above capsule center)
            eye_level_offset = 160  # 1.6m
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
    
    def _setup_physx_character_controller(self):
        """Set up PhysX character controller using NVIDIA's built-in utils.setup_controls()"""
        try:
            # Try to use NVIDIA's built-in controls first
            cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
            
            if self._try_setup_nvidia_controls(cct_path):
                # Quiet: single ready message will be printed by CCT setup
                self._physx_initialized = True
                self._nvidia_controls_active = True
                # Reaffirm default input bindings explicitly (some builds don't auto-bind)
                try:
                    from omni.physxcct.scripts import utils as nv_utils
                    CC = getattr(nv_utils, "CharacterController", None)
                    bound = False
                    if CC:
                        try:
                            ctrl = CC(cct_path)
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
                # No need for custom movement controller - NVIDIA handles everything
                return
            
            # No fallback: require NVIDIA CCT path for movement. Keep camera set.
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

            # Ensure the active viewport actually uses our first-person camera
            try:
                import omni.kit.viewport.utility as vp_utils
                from pxr import UsdGeom, Gf
                vp = vp_utils.get_active_viewport()
                if vp:
                    vp.camera_path = cam_path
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
                            # Keep existing X/Z, set Y=160cm if not already set
                            cur = tr_op.Get()
                            y = 160.0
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

            try:
                _call("enable_gravity", cct_path)
            except Exception as e:
                print(f"Gravity enable failed (continuing): {e}")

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
        if hasattr(self, '_retry_timeline_start') and self._retry_timeline_start:
            try:
                timeline = omni.timeline.get_timeline_interface()
                if timeline and not timeline.is_playing():
                    timeline.play()
                    print("Timeline started automatically (retry successful)")
                self._retry_timeline_start = False
            except Exception:
                pass

        # Ensure viewport is bound to first_person_camera and movement controller knows the camera
        try:
            import omni.kit.viewport.utility as vp_utils
            cam_path = getattr(self, '_camera_path', None) or (
                f"{getattr(self, '_player_character_path', '/PlayerCharacter')}/first_person_camera"
            )
            vp = vp_utils.get_active_viewport()
            if vp and cam_path:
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
                        for path in ["/PlayerCharacter", "/World/PlayerCharacter", "/main_scene/PlayerCharacter", "/main_scene/World/PlayerCharacter"]:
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

    # Provide jump() so ModernMovementController can call it even when NVIDIA controls are active
    def jump(self):
        try:
            cct = getattr(self, '_nv_cct_interface', None)
            cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
            if not cct:
                return False
            try:
                if hasattr(cct, 'enable_gravity'):
                    cct.enable_gravity(str(cct_path))
            except Exception:
                pass
            jump_speed = 300.0
            if hasattr(cct, 'jump'):
                cct.jump(str(cct_path), jump_speed)
                return True
            if hasattr(cct, 'set_jump'):
                cct.set_jump(str(cct_path), jump_speed)
                return True
        except Exception:
            pass
        return False

    def _drive_cct_move_with_local_input(self, dt: float, movement_state: dict):
        """Fallback: drive CCT set_move using our local input mapping when NVIDIA inputs aren't bound."""
        cct = getattr(self, '_nv_cct_interface', None)
        cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
        if not cct:
            return
        # Jump fallback
        try:
            if movement_state.get('Space', False) or movement_state.get('SPACE', False):
                try:
                    if hasattr(cct, 'enable_gravity'):
                        cct.enable_gravity(str(cct_path))
                except Exception:
                    pass
                jump_speed = 300.0
                if hasattr(cct, 'jump'):
                    cct.jump(str(cct_path), jump_speed)
                elif hasattr(cct, 'set_jump'):
                    cct.set_jump(str(cct_path), jump_speed)
        except Exception:
            pass
        # Local-space move: X forward/back, Y strafe, Z=0
        move_local = [0.0, 0.0, 0.0]
        move_speed = 500.0  # cm/s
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
