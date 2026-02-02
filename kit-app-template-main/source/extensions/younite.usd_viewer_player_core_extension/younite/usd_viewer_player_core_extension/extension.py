import asyncio
import math
import os
from pathlib import Path

import carb
import omni.ext
import omni.kit.app as kit_app

from .movement_controller import ModernMovementController
from .services.kit_services.navigation_orchestrator_service import NavigationOrchestratorService


class PlayerCoreExtension(omni.ext.IExt):
    """
    Player core extension (CCT + movement loop).

    This is intentionally a \"copy the working code\" port of the old monolithic
    movement/CCT logic, with only the
    minimum wiring needed to integrate with StageCore via settings-backed gates.

    Diagnostics: use print() (carb logs not reliably visible).
    """

    READY_FOR_PLAYER_SETTING = "/younite/player/readyForPlayer"
    PLAYER_READY_SETTING = "/younite/player/ready"
    MOVEMENT_SPEED_SETTING = "/younite/player/movementSpeedMultiplier"
    CAMERA_VIEW_TYPE_SETTING = "/younite/camera/viewType"

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id

        # Cache settings interface
        try:
            import carb.settings as carb_settings
            self._settings = carb_settings.get_settings()
        except Exception:
            self._settings = None

        # Track tasks so we can cancel on shutdown
        self._tasks = []

        # Movement / player state (copied variable names)
        self._nvidia_controls_active = False
        self._nvidia_input_bound = False
        self._movement_speed_multiplier = 1.0
        self._bird_eye_locked_height = None
        self._camera_view_type = "firstPerson"

        self._player_character_path = None
        self._camera_path = None
        self._nv_cct_interface = None
        self._nv_character_controller = None
        self._pending_spawn_rotation = None
        self._physx_initialized = False
        self._initialization_in_progress = False

        # Create movement controller (desktop/mobile-friendly)
        try:
            self._movement_controller = ModernMovementController(self._on_movement_update)
        except Exception as e:
            self._movement_controller = None
            print(f"[player_core] Could not create ModernMovementController: {e}")

        # Navigation/mode orchestrator (readiness-gated; drives navmesh + input toggles)
        self._nav_orchestrator = None
        try:
            self._nav_orchestrator = NavigationOrchestratorService(
                movement_controller=getattr(self, "_movement_controller", None),
                settings=getattr(self, "_settings", None),
            )
            self._nav_orchestrator.start()
        except Exception as e:
            self._nav_orchestrator = None
            print(f"[player_core] nav orchestrator init failed: {e}")

        # Per-frame update loop (required)
        self._update_subscription = None
        try:
            app = kit_app.get_app()
            self._update_subscription = app.get_update_event_stream().create_subscription_to_pop(
                self._on_update, name="PlayerCore Movement Update"
            )
        except Exception as e:
            print(f"[player_core] Failed to subscribe update loop: {e}")

        # Stage events (scene switching): reset PlayerCore so it re-initializes on next stage
        self._stage_subscription = None
        try:
            import omni.usd
            usd_context = omni.usd.get_context()
            self._stage_subscription = usd_context.get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event, name="PlayerCore Stage Event Watcher"
            )
        except Exception as e:
            print(f"[player_core] Failed to subscribe stage events: {e}")

        # Settings-backed gate from StageCore -> PlayerCore
        self._ready_for_player_sub = None
        try:
            if self._settings:
                self._ready_for_player_sub = self._settings.subscribe_to_node_change_events(
                    self.READY_FOR_PLAYER_SETTING, self._on_ready_for_player_changed
                )
        except Exception:
            self._ready_for_player_sub = None

        # Camera view type (settings-backed): used to enable bird-eye locked-height movement reliably
        self._camera_view_type_sub = None
        try:
            if self._settings:
                # Initialize local cache (best-effort)
                try:
                    cur = self._settings.get(self.CAMERA_VIEW_TYPE_SETTING)
                    if cur:
                        self._camera_view_type = str(cur)
                except Exception:
                    pass

                def _on_view_type_changed(*_a, **_k):
                    try:
                        if not self._settings:
                            return
                        vt = self._settings.get(self.CAMERA_VIEW_TYPE_SETTING)
                        if vt:
                            self._camera_view_type = str(vt)
                            # Reset bird-eye locked height when entering birdEye
                            if self._camera_view_type == "birdEye":
                                self._bird_eye_locked_height = None
                    except Exception:
                        pass

                self._camera_view_type_sub = self._settings.subscribe_to_node_change_events(
                    self.CAMERA_VIEW_TYPE_SETTING, _on_view_type_changed
                )
        except Exception:
            self._camera_view_type_sub = None

        # Catch-up if StageCore already signaled readiness
        try:
            if self._settings and bool(self._settings.get(self.READY_FOR_PLAYER_SETTING)):
                self._maybe_init_player()
        except Exception:
            pass

        # Joystick input from web (mobile view) - observe joystickInput event
        self._joystick_sub = None
        try:
            import carb.eventdispatcher
            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(carb.events.type_from_string("joystickInput"), "joystickInput")
            except Exception:
                pass

            def _on_joystick_input(evt):
                try:
                    if not getattr(self, "_movement_controller", None):
                        return
                    payload = getattr(evt, "payload", None) or {}
                    forward = float(payload.get("forward", 0.0))
                    right = float(payload.get("right", 0.0))
                    self._movement_controller.set_joystick_input(forward, right)
                except Exception:
                    pass

            self._joystick_sub = ed.observe_event(
                observer_name="younite.usd_viewer_player_core_extension/joystickInput",
                event_name="joystickInput",
                on_event=_on_joystick_input,
                order=0,
            )
        except Exception as e:
            print(f"[player_core] joystickInput subscription failed: {e}")
            self._joystick_sub = None

        # Look joystick input from web (right joystick - mobile view)
        self._look_input_sub = None
        try:
            import carb.eventdispatcher
            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(carb.events.type_from_string("lookInput"), "lookInput")
            except Exception:
                pass

            def _on_look_input(evt):
                try:
                    if not getattr(self, "_movement_controller", None):
                        return
                    payload = getattr(evt, "payload", None) or {}
                    yaw = float(payload.get("yaw", 0.0))
                    pitch = float(payload.get("pitch", 0.0))
                    self._movement_controller.set_look_joystick_input(yaw, pitch)
                except Exception:
                    pass

            self._look_input_sub = ed.observe_event(
                observer_name="younite.usd_viewer_player_core_extension/lookInput",
                event_name="lookInput",
                on_event=_on_look_input,
                order=0,
            )
        except Exception as e:
            print(f"[player_core] lookInput subscription failed: {e}")
            self._look_input_sub = None

        # Movement speed is settings-backed so UI can change it anytime
        self._movement_speed_sub = None
        try:
            if self._settings:
                # Initialize setting default (best-effort)
                try:
                    cur = self._settings.get(self.MOVEMENT_SPEED_SETTING)
                    if cur is None:
                        self._settings.set(self.MOVEMENT_SPEED_SETTING, 1.0)
                except Exception:
                    pass
                self._movement_speed_sub = self._settings.subscribe_to_node_change_events(
                    self.MOVEMENT_SPEED_SETTING, self._on_movement_speed_changed
                )
                # Apply current value immediately
                try:
                    self.set_movement_speed(float(self._settings.get(self.MOVEMENT_SPEED_SETTING) or 1.0))
                except Exception:
                    pass
        except Exception:
            self._movement_speed_sub = None

        print("[player_core] started")

    def _track_task(self, task):
        try:
            if hasattr(self, "_tasks") and self._tasks is not None:
                self._tasks.append(task)
        except Exception:
            pass
        return task

    def _on_movement_speed_changed(self, *_args, **_kwargs):
        try:
            if not self._settings:
                return
            val = self._settings.get(self.MOVEMENT_SPEED_SETTING)
            if val is None:
                return
            self.set_movement_speed(float(val))
        except Exception:
            pass

    def _reset_runtime_state(self):
        """Reset runtime state so player can be re-initialized after scene switch."""
        try:
            # Mark settings-backed readiness false
            try:
                if self._settings:
                    self._settings.set(self.PLAYER_READY_SETTING, False)
            except Exception:
                pass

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
            self._bird_eye_locked_height = None
            self._camera_view_type = "firstPerson"
            try:
                if getattr(self, "_movement_controller", None):
                    self._movement_controller.reset_rotation_state()
            except Exception:
                pass

            # Jump reset flags
            try:
                self._reset_jump_next_frame = False
                self._jump_control_state = None
            except Exception:
                pass
        except Exception as e:
            print(f"[player_core] reset runtime state failed: {e}")

    def _on_stage_event(self, event):
        """Handle Kit stage events to support scene switching."""
        try:
            import omni.usd
            event_type = event.type if hasattr(event, "type") else None
            if event_type is None:
                return

            if event_type == int(omni.usd.StageEventType.CLOSED):
                # Stage closed during scene switch: reset so we can initialize next stage
                print("[player_core] [STAGE] Stage CLOSED -> resetting player state")
                self._reset_runtime_state()

            if event_type == int(omni.usd.StageEventType.OPENED):
                # New stage opened: ensure we do not keep old CCT state
                print("[player_core] [STAGE] Stage OPENED -> ensuring fresh init on readyForPlayer")
                self._reset_runtime_state()
        except Exception:
            pass

    def _on_ready_for_player_changed(self, *_args, **_kwargs):
        try:
            if self._settings and bool(self._settings.get(self.READY_FOR_PLAYER_SETTING)):
                self._maybe_init_player()
        except Exception:
            pass

    def _maybe_init_player(self):
        """Run CCT setup once StageCore says the stage/timeline are ready."""
        try:
            if getattr(self, "_physx_initialized", False):
                return
            print("[player_core] readyForPlayer received -> setting up player character controller...")
            self._setup_physx_character_controller()
            if getattr(self, "_physx_initialized", False):
                try:
                    if self._settings:
                        self._settings.set(self.PLAYER_READY_SETTING, True)
                except Exception:
                    pass
                try:
                    import carb.eventdispatcher as _ed
                    _ed.get_eventdispatcher().dispatch_event("younite.player.ready", {"success": True})
                except Exception:
                    pass
                print("[player_core] ✓ playerReady")
        except Exception as e:
            print(f"[player_core] player init failed: {e}")

    # ---- Copied functions from monolithic extension.py (movement/CCT) ----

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
                        player_path = None

            # If no existing PlayerCharacter, create from spawn point
            if not player_path:
                spawn_point_prim, spawn_point_path = self._find_player_spawn_point(preferred_spawn_point="PlayerSpawnPoint_01")

                if spawn_point_prim and spawn_point_path:
                    player_path = self._create_player_character_from_reference(spawn_point_prim, spawn_point_path)
                    if not player_path:
                        print("❌ Failed to create PlayerCharacter from reference")
                        return
                    cct_path = player_path
                else:
                    print("⚠️ No spawn point found - using default PlayerCharacter path")
                    cct_path = "/PlayerCharacter"
            else:
                cct_path = player_path

            if spawn_point_prim and spawn_point_path:
                self._pending_spawn_rotation = (spawn_point_prim, cct_path)
            else:
                self._pending_spawn_rotation = None

            if self._try_setup_nvidia_controls(cct_path):
                self._physx_initialized = True
                self._nvidia_controls_active = True
                try:
                    from omni.physxcct.scripts import utils as nv_utils
                    CC = getattr(nv_utils, "CharacterController", None)
                    bound = False
                    if CC:
                        try:
                            ctrl = CC(cct_path)
                            self._nv_character_controller = ctrl
                            if hasattr(ctrl, 'setup_controls'):
                                try:
                                    ctrl.setup_controls(500.0)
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
            except Exception as e:
                print(f"Could not enable omni.physx.cct: {e}")

            try:
                from omni.physxcct.scripts import utils as nv_utils
            except Exception as e:
                print(f"ImportError: could not import omni.physxcct.scripts.utils: {e}")
                return False

            try:
                cct = nv_utils.get_physx_cct_interface()
                if not cct:
                    print("CCT interface is None")
                    return False
            except Exception as e:
                print(f"Could not obtain CCT interface: {e}")
                return False

            cam_path = f"{cct_path}/first_person_camera"

            def _call(method_name, *args):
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

            try:
                _call("enable_first_person", cct_path, cam_path)
            except Exception as e:
                print(f"First-person enable failed (continuing): {e}")

            if hasattr(self, '_pending_spawn_rotation') and self._pending_spawn_rotation:
                spawn_point_prim, player_path = self._pending_spawn_rotation
                self._track_task(asyncio.ensure_future(self._apply_rotation_after_cct_init(player_path, spawn_point_prim)))
                self._pending_spawn_rotation = None

            try:
                import omni.kit.viewport.utility as vp_utils
                from pxr import UsdGeom, Gf
                import omni.usd as _omni_usd

                stage = _omni_usd.get_context().get_stage()
                camera_prim = None
                if stage:
                    camera_prim = stage.GetPrimAtPath(cam_path)
                    if not camera_prim or not camera_prim.IsValid():
                        print(f"⚠️ Camera not found at {cam_path} - reference may not be resolved yet")
                        self._track_task(asyncio.ensure_future(self._retry_bind_viewport_camera(cam_path, max_frames=180)))
                    else:
                        if not camera_prim.IsA(UsdGeom.Camera):
                            print(f"⚠️ Prim at {cam_path} is not a Camera - it's a {camera_prim.GetTypeName()}")
                        else:
                            print(f"✓ Camera verified at {cam_path}")

                vp = vp_utils.get_active_viewport()
                if vp:
                    try:
                        vp.set_active_camera(cam_path)
                        print(f"✓ Viewport switched to first-person camera: {cam_path}")
                    except Exception as e:
                        try:
                            vp.camera_path = cam_path
                            print(f"✓ Viewport camera_path set to: {cam_path}")
                        except Exception as e2:
                            print(f"⚠️ Failed to set viewport camera: {e}, {e2}")

                    try:
                        vp.update()
                    except Exception:
                        pass

                    try:
                        if stage:
                            player_prim = stage.GetPrimAtPath(cct_path)
                            if player_prim and player_prim.IsValid():
                                player_transform = UsdGeom.Xformable(player_prim)
                                player_pos = player_transform.GetTranslateOp().Get() if player_transform.GetTranslateOp() else Gf.Vec3d(0, 0, 0)
                                print(f"✓ Jumped into PlayerCharacter at position: ({player_pos[0]:.2f}, {player_pos[1]:.2f}, {player_pos[2]:.2f})")
                    except Exception as e:
                        print(f"Could not verify camera positioning: {e}")

                    try:
                        self._camera_path = cam_path
                        if hasattr(self, '_movement_controller') and self._movement_controller:
                            pc = type('PlayerControllerShim', (), {})()
                            setattr(pc, 'camera_path', cam_path)
                            setattr(pc, 'jump', lambda: self.jump())
                            self._movement_controller.set_player_controller(pc)
                    except Exception as _e0:
                        print(f"Could not link movement controller camera: {_e0}")

                    try:
                        stage2 = _omni_usd.get_context().get_stage()
                        cam_prim = stage2.GetPrimAtPath(cam_path) if stage2 else None
                        if cam_prim and cam_prim.IsValid():
                            xform = UsdGeom.Xformable(cam_prim)
                            rot_op = xform.GetRotateXYZOp()
                            if not rot_op:
                                rot_op = xform.AddRotateXYZOp()
                            rot_op.Set(Gf.Vec3d(0.0, 0.0, 0.0))
                            tr_op = xform.GetTranslateOp()
                            if not tr_op:
                                tr_op = xform.AddTranslateOp()
                            cur = tr_op.Get()
                            y = 50.0
                            new_t = Gf.Vec3d(cur[0] if cur else 0.0, y, cur[2] if cur else 0.0)
                            tr_op.Set(new_t)
                    except Exception as _e:
                        print(f"Camera xform normalize skipped: {_e}")

                    try:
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

            gravity_enabled = False
            try:
                _call("enable_gravity", cct_path)
                gravity_enabled = True
                print(f"✓ Gravity enabled for CCT at {cct_path}")
            except Exception as e:
                print(f"⚠️ Gravity enable failed (trying alternate methods): {e}")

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

            try:
                self._track_task(asyncio.ensure_future(self._sync_cct_position_async(cct, cct_path, frames_wait=3)))
            except Exception as e:
                print(f"Could not schedule CCT position sync: {e}")

            try:
                self._nv_cct_interface = cct
                self._player_character_path = cct_path
            except Exception:
                pass

            try:
                im = getattr(nv_utils, "get_input_manager", None)
                reg = getattr(nv_utils, "register_stage_update_node", None)

                if callable(im):
                    input_mgr = im()
                    if input_mgr:
                        CC = getattr(nv_utils, "CharacterController", None)
                        controller = CC(cct_path) if CC else None
                        if controller:
                            self._nv_character_controller = controller
                            if hasattr(controller, 'setup_controls'):
                                try:
                                    controller.setup_controls(500.0)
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

                        self._nvidia_input_bound = bool(bound)

                        if callable(reg):
                            try:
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
            self._nvidia_controls_active = False
            return True

        except Exception as e:
            print(f"Error in NVIDIA controls setup: {e}")
            return False

    async def _apply_rotation_after_cct_init(self, player_path: str, spawn_point_prim):
        try:
            for _ in range(3):
                await kit_app.get_app().next_update_async()
            self._apply_spawn_point_rotation_to_capsule(player_path, spawn_point_prim)
            print("✓ Re-applied spawn point rotation after CCT initialization")
        except Exception as e:
            print(f"⚠️ Error in async rotation application: {e}")

    async def _retry_bind_viewport_camera(self, cam_path: str, max_frames: int = 120):
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            import omni.kit.viewport.utility as vp_utils

            app = kit_app.get_app()
            for _ in range(int(max_frames)):
                stage = _omni_usd.get_context().get_stage()
                cam_ok = False
                try:
                    cam_prim = stage.GetPrimAtPath(cam_path) if stage else None
                    cam_ok = bool(cam_prim and cam_prim.IsValid() and cam_prim.IsA(UsdGeom.Camera))
                except Exception:
                    cam_ok = False
                if cam_ok:
                    vp = vp_utils.get_active_viewport()
                    if vp:
                        try:
                            vp.set_active_camera(cam_path)
                        except Exception:
                            try:
                                vp.camera_path = cam_path
                            except Exception:
                                pass
                    print(f"✓ Deferred viewport camera bind succeeded: {cam_path}")
                    return True
                await app.next_update_async()
        except Exception:
            pass
        return False

    def _find_player_spawn_point(self, preferred_spawn_point: str = "PlayerSpawnPoint_01"):
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return None, None

            search_paths = []
            if preferred_spawn_point:
                search_paths.extend([
                    f"/{preferred_spawn_point}",
                    f"/main_scene/{preferred_spawn_point}",
                    f"/World/{preferred_spawn_point}",
                    f"/World/main_scene/{preferred_spawn_point}",
                    f"/World/main_scene/World/{preferred_spawn_point}",
                ])

            default_spawn_names = ["PlayerSpawnPoint_01", "PlayerSpawnPoint", "PlayerSpawn"]
            for spawn_name in default_spawn_names:
                if spawn_name not in [preferred_spawn_point]:
                    search_paths.extend([
                        f"/{spawn_name}",
                        f"/main_scene/{spawn_name}",
                        f"/World/{spawn_name}",
                        f"/World/main_scene/{spawn_name}",
                        f"/World/main_scene/World/{spawn_name}",
                    ])

            for path in search_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    if prim.IsA(UsdGeom.Xform):
                        print(f"✓ Found spawn point at {path}")
                        return prim, path

            try:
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
                        continue
            except Exception:
                pass

            print("⚠️ No PlayerSpawnPoint found")
            return None, None
        except Exception as e:
            print(f"Error finding spawn point: {e}")
            return None, None

    def _create_player_character_from_reference(self, spawn_point_prim, spawn_point_path: str):
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                print("❌ No stage available for creating player character")
                return None

            preferred_path = "/PlayerCharacter"
            world_prim = stage.GetPrimAtPath("/World")
            if world_prim and world_prim.IsValid():
                preferred_path = "/World/PlayerCharacter"

            for candidate in (preferred_path, "/World/PlayerCharacter", "/PlayerCharacter"):
                existing_prim = stage.GetPrimAtPath(candidate)
                if existing_prim and existing_prim.IsValid():
                    print(f"✓ PlayerCharacter already exists at {candidate}")
                    self._player_character_path = candidate
                    return candidate

            player_path = preferred_path

            player_character_usda_path = "Player/player_character.usda"

            root_layer = stage.GetRootLayer()
            root_layer_path = root_layer.identifier
            if root_layer_path:
                root_dir = os.path.dirname(root_layer_path)

                cand_same = os.path.join(root_dir, player_character_usda_path)
                cand_up_one = os.path.join(root_dir, "..", "Player", "player_character.usda")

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

                def _norm(p):
                    return os.path.normpath(p).replace("\\", "/") if p else None

                candidates = [_norm(cand_same), _norm(cand_up_one), _norm(cand_from_data)]
                chosen_abs = None
                for c in candidates:
                    if c and os.path.exists(c):
                        chosen_abs = c
                        break

                if chosen_abs:
                    try:
                        rel = os.path.relpath(chosen_abs, start=root_dir).replace("\\", "/")
                        ref_path = rel
                    except Exception:
                        ref_path = chosen_abs
                else:
                    ref_path = player_character_usda_path
            else:
                ref_path = player_character_usda_path

            player_prim = stage.DefinePrim(player_path)
            if not player_prim:
                print(f"❌ Failed to create prim at {player_path}")
                return None

            references = player_prim.GetReferences()
            references.AddReference(assetPath=ref_path)
            print(f"✓ Added reference to {ref_path} for PlayerCharacter")

            player_prim = stage.GetPrimAtPath(player_path)
            if not player_prim or not player_prim.IsValid():
                print(f"⚠️ PlayerCharacter prim not immediately valid after reference add at {player_path}")
                self._player_character_path = player_path
                return player_path

            spawn_translate = Gf.Vec3d(0, 0, 0)
            spawn_rotate = Gf.Vec3d(0, 0, 0)
            if spawn_point_prim:
                spawn_transform = UsdGeom.Xformable(spawn_point_prim)
                translate_op = spawn_transform.GetTranslateOp()
                if translate_op:
                    spawn_translate = translate_op.Get()
                rotate_op = spawn_transform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    spawn_rotate = rotate_op.Get()

            player_xform = UsdGeom.Xformable(player_prim)
            existing_translate_op = player_xform.GetTranslateOp()
            existing_rotate_op = player_xform.GetRotateXYZOp()
            if not existing_rotate_op:
                existing_rotate_op = player_xform.GetRotateYXZOp()
            existing_scale_op = player_xform.GetScaleOp()

            translate_op = existing_translate_op if existing_translate_op else player_xform.AddTranslateOp()
            translate_op.Set(spawn_translate)

            rotate_op = existing_rotate_op if existing_rotate_op else player_xform.AddRotateXYZOp()
            rotate_op.Set(spawn_rotate)

            scale_op = existing_scale_op if existing_scale_op else player_xform.AddScaleOp()
            scale_op.Set(Gf.Vec3d(1.0, 1.0, 1.0))

            player_xform.SetXformOpOrder([translate_op, rotate_op, scale_op])
            final_rotate = rotate_op.Get()

            print(f"✓ Created PlayerCharacter at {player_path} from reference")
            print(f"  Position: ({spawn_translate[0]:.2f}, {spawn_translate[1]:.2f}, {spawn_translate[2]:.2f})")
            print(f"  Rotation applied to capsule: ({final_rotate[0]:.2f}, {final_rotate[1]:.2f}, {final_rotate[2]:.2f})")
            print("  Note: Camera (child of capsule) will inherit this rotation")

            self._player_character_path = player_path
            return player_path
        except Exception as e:
            print(f"❌ Error creating player character from reference: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _apply_spawn_point_rotation_to_capsule(self, player_path: str, spawn_point_prim):
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return

            player_prim = stage.GetPrimAtPath(player_path)
            if not player_prim or not player_prim.IsValid():
                return

            spawn_rotate = Gf.Vec3d(0, 0, 0)
            if spawn_point_prim:
                spawn_transform = UsdGeom.Xformable(spawn_point_prim)
                rotate_op = spawn_transform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    spawn_rotate = rotate_op.Get()

            player_xform = UsdGeom.Xformable(player_prim)
            rotate_op = player_xform.GetRotateXYZOp()
            if not rotate_op:
                existing_rotate = player_xform.GetRotateYXZOp()
                if existing_rotate:
                    rotate_op = existing_rotate
                else:
                    rotate_op = player_xform.AddRotateXYZOp()
            rotate_op.Set(spawn_rotate)

            translate_op = player_xform.GetTranslateOp()
            scale_op = player_xform.GetScaleOp()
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

    def _on_update(self, event):
        """Per-frame movement + small safety repairs (StageCore owns timeline/simulation)."""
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
            except Exception:
                self._reset_jump_next_frame = False
                self._jump_control_state = None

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

        try:
            import omni.kit.viewport.utility as vp_utils
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            cam_path = getattr(self, '_camera_path', None) or (
                f"{getattr(self, '_player_character_path', '/PlayerCharacter')}/first_person_camera"
            )
            vp = vp_utils.get_active_viewport()
            if vp and cam_path:
                stage = _omni_usd.get_context().get_stage()
                # Do NOT override user-selected cameras (e.g. bird-eye).
                # Only repair the viewport camera if the current viewport camera is missing/invalid.
                actual = str(vp.camera_path) if getattr(vp, "camera_path", None) else ""
                actual_prim = stage.GetPrimAtPath(actual) if (stage and actual) else None
                actual_valid_camera = bool(actual_prim and actual_prim.IsValid() and actual_prim.IsA(UsdGeom.Camera))
                if not actual_valid_camera:
                    pc = type('PlayerControllerShim', (), {})()
                    setattr(pc, 'camera_path', cam_path)
                    setattr(pc, 'jump', lambda: self.jump())
                    self._movement_controller.set_player_controller(pc)
                    try:
                        vp.camera_path = cam_path
                    except Exception:
                        pass
        except Exception:
            pass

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
        cct = getattr(self, '_nv_cct_interface', None)
        if cct is not None:
            self._drive_cct_move_with_local_input(dt, movement_state)
            return

        active_keys = [k for k, v in movement_state.items() if v]
        if active_keys:
            print("Movement disabled - NVIDIA CCT interface not available")

    def set_movement_speed(self, speed_multiplier: float):
        try:
            self._movement_speed_multiplier = max(0.1, min(10.0, float(speed_multiplier)))
            print(f"[SPEED] ✓ Movement speed multiplier set to: {self._movement_speed_multiplier}x (affects WASD only, jump unchanged)")

            character_controller = getattr(self, '_nv_character_controller', None)
            if character_controller and hasattr(character_controller, 'setup_controls'):
                try:
                    scaled_speed = 500.0 * self._movement_speed_multiplier
                    character_controller.setup_controls(scaled_speed)
                    print(f"[SPEED] ✓ CharacterController movement speed updated to {scaled_speed} cm/s (jump unaffected)")
                except Exception as e:
                    print(f"[SPEED] ⚠️ Could not update CharacterController speed: {e}")

            try:
                cct = getattr(self, '_nv_cct_interface', None)
                cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
                if cct is not None:
                    scaled_speed = 500.0 * self._movement_speed_multiplier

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

                    if not _try_call('set_move_speed', scaled_speed):
                        if not _try_call('set_walk_speed', scaled_speed):
                            if not _try_call('set_run_speed', scaled_speed):
                                _try_call('set_speed_multiplier', float(self._movement_speed_multiplier))
            except Exception:
                pass

            return True
        except Exception as e:
            print(f"[SPEED] Error setting movement speed: {e}")
            return False

    def jump(self):
        character_controller = getattr(self, '_nv_character_controller', None)
        if not character_controller:
            print("[JUMP] ❌ CharacterController instance not available")
            return False

        cct = getattr(self, '_nv_cct_interface', None)
        cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
        if cct:
            try:
                if hasattr(cct, 'enable_gravity'):
                    cct.enable_gravity(str(cct_path))
            except Exception as e:
                print(f"[JUMP] ⚠️ Could not enable gravity: {e}")

        try:
            control_state = getattr(character_controller, 'control_state', None)
            if control_state is None:
                print("[JUMP] ⚠️ control_state is None, attempting to initialize via setup_controls()...")
                if hasattr(character_controller, 'setup_controls'):
                    try:
                        character_controller.setup_controls(500.0)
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

            if hasattr(control_state, 'action_callbacks'):
                action_callbacks = control_state.action_callbacks
                if isinstance(action_callbacks, dict) and 'CctMoveUp' in action_callbacks:
                    try:
                        callback = action_callbacks['CctMoveUp']
                        if callable(callback):
                            import carb.input as ci

                            class DummyKeyboardEvent:
                                def __init__(self):
                                    self.type = ci.KeyboardEventType.KEY_PRESS
                                    self.input = ci.KeyboardInput.SPACE
                                    self.flags = ci.BUTTON_FLAG_PRESSED
                                    self.value = 1.0

                            evt = DummyKeyboardEvent()
                            callback(evt)

                            if not hasattr(self, '_reset_jump_next_frame'):
                                self._reset_jump_next_frame = False
                            self._reset_jump_next_frame = True
                            self._jump_control_state = control_state
                            return True
                    except Exception as e:
                        print(f"[JUMP] ❌ action_callbacks['CctMoveUp'](evt) failed: {e}")
                        import traceback
                        traceback.print_exc()
                        return False

            print("[JUMP] ❌ Could not find 'CctMoveUp' in action_callbacks")
            if hasattr(control_state, 'action_callbacks'):
                try:
                    print(f"[JUMP] 💡 Available action_callbacks keys: {list(control_state.action_callbacks.keys()) if isinstance(control_state.action_callbacks, dict) else 'N/A'}")
                except Exception:
                    pass
            return False

        except Exception as e:
            print(f"[JUMP] ❌ Error setting control_state.up: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _drive_cct_move_with_local_input(self, dt: float, movement_state: dict):
        """Drive CCT movement using control_state.inputs (Composer method) when CharacterController is active."""
        character_controller = getattr(self, '_nv_character_controller', None)

        # Bird-eye movement (direct USD prim) - unchanged behavior
        try:
            # Prefer settings-backed viewType, with fallback to injected _camera_service if present.
            view_type = getattr(self, "_camera_view_type", "firstPerson") or "firstPerson"
            if view_type == "firstPerson" and hasattr(self, "_camera_service") and self._camera_service:
                try:
                    view_type = getattr(self._camera_service, "_current_view_type", "firstPerson") or "firstPerson"
                except Exception:
                    view_type = "firstPerson"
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

                        # Joystick analog (mobile) or WASD (desktop)
                        if "forward" in movement_state and "right" in movement_state:
                            f = float(movement_state.get("forward", 0.0))
                            r = float(movement_state.get("right", 0.0))
                        else:
                            move_forward = 1.0 if movement_state.get('W', False) else 0.0
                            move_backward = 1.0 if movement_state.get('S', False) else 0.0
                            move_right = 1.0 if movement_state.get('D', False) else 0.0
                            move_left = 1.0 if movement_state.get('A', False) else 0.0
                            f = move_forward - move_backward
                            r = move_right - move_left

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
                        forward_dir = Gf.Vec3d(-math.sin(yaw_rad), 0.0, math.cos(yaw_rad))
                        right_dir = Gf.Vec3d(-math.cos(yaw_rad), 0.0, -math.sin(yaw_rad))

                        if f != 0.0 or r != 0.0:
                            mag = (f * f + r * r) ** 0.5
                            if mag > 0.0:
                                f /= mag
                                r /= mag
                            base_speed = 10000.0
                            move_speed = base_speed * getattr(self, '_movement_speed_multiplier', 1.0)
                            delta = (forward_dir * (f * move_speed * dt)) + (right_dir * (r * move_speed * dt))

                            tr_op = xform.GetTranslateOp()
                            if not tr_op:
                                tr_op = xform.AddTranslateOp()
                            cur_local = tr_op.Get() if tr_op.Get() else Gf.Vec3d(0.0, 0.0, 0.0)
                            new_pos = Gf.Vec3d(float(cur_local[0] + delta[0]), float(self._bird_eye_locked_height), float(cur_local[2] + delta[2]))
                            tr_op.Set(new_pos)
                        else:
                            tr_op = xform.GetTranslateOp()
                            if tr_op:
                                cur_local = tr_op.Get()
                                if cur_local and abs(float(cur_local[1]) - float(self._bird_eye_locked_height)) > 1e-4:
                                    tr_op.Set(Gf.Vec3d(float(cur_local[0]), float(self._bird_eye_locked_height), float(cur_local[2])))

                return
        except Exception:
            pass

        if character_controller:
            try:
                control_state = getattr(character_controller, 'control_state', None)
                if control_state and hasattr(control_state, 'inputs'):
                    from omni.physxcct.scripts.utils import ControlAction

                    if isinstance(control_state.inputs, (list, dict)):
                        def set_input(action, value):
                            if isinstance(control_state.inputs, list):
                                while len(control_state.inputs) <= action:
                                    control_state.inputs.append(0.0)
                                control_state.inputs[action] = value
                            elif isinstance(control_state.inputs, dict):
                                control_state.inputs[action] = value

                        # Joystick analog (mobile) or WASD (desktop)
                        if "forward" in movement_state and "right" in movement_state:
                            forward_value = float(movement_state.get("forward", 0.0))
                            right_value = float(movement_state.get("right", 0.0))
                        else:
                            forward_value = 0.0
                            if movement_state.get('W', False):
                                forward_value = 1.0
                            elif movement_state.get('S', False):
                                forward_value = -1.0
                            right_value = 0.0
                            if movement_state.get('D', False):
                                right_value = 1.0
                            elif movement_state.get('A', False):
                                right_value = -1.0

                        set_input(ControlAction.FORWARD, forward_value)
                        set_input(ControlAction.BACKWARD, 0.0)
                        set_input(ControlAction.RIGHT, right_value)
                        set_input(ControlAction.LEFT, 0.0)

                    return
            except Exception as e:
                print(f"[MOVEMENT] ⚠️ control_state.inputs failed, falling back to set_move: {e}")

        cct = getattr(self, '_nv_cct_interface', None)
        cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
        if not cct:
            return

        move_local = [0.0, 0.0, 0.0]
        base_move_speed = 4000.0
        move_speed = base_move_speed * getattr(self, '_movement_speed_multiplier', 1.0)
        use_analog = "forward" in movement_state and "right" in movement_state
        if use_analog:
            move_local[0] = float(movement_state.get("forward", 0.0))
            move_local[1] = float(movement_state.get("right", 0.0))
        else:
            if movement_state.get('W', False):
                move_local[0] += 1.0
            if movement_state.get('S', False):
                move_local[0] -= 1.0
            if movement_state.get('A', False):
                move_local[1] -= 1.0
            if movement_state.get('D', False):
                move_local[1] += 1.0
        if any(move_local):
            mag = (move_local[0] ** 2 + move_local[1] ** 2 + move_local[2] ** 2) ** 0.5
            if mag > 1e-6:
                if use_analog:
                    # Preserve analog magnitude; cap diagonal to avoid overspeed
                    scale = min(1.0, 1.0 / mag) if mag > 1.0 else 1.0
                    move_local[0] = move_local[0] * scale * move_speed * dt
                    move_local[1] = move_local[1] * scale * move_speed * dt
                else:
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

    def on_shutdown(self):
        # Cancel tasks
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

        # Unsubscribe update + stage streams (avoid duplicate callbacks on reload)
        try:
            if getattr(self, "_update_subscription", None) is not None and hasattr(self._update_subscription, "unsubscribe"):
                self._update_subscription.unsubscribe()
        except Exception:
            pass
        try:
            if getattr(self, "_stage_subscription", None) is not None and hasattr(self._stage_subscription, "unsubscribe"):
                self._stage_subscription.unsubscribe()
        except Exception:
            pass

        # Unsubscribe settings watchers
        try:
            if getattr(self, "_ready_for_player_sub", None) is not None and hasattr(self._ready_for_player_sub, "unsubscribe"):
                self._ready_for_player_sub.unsubscribe()
        except Exception:
            pass
        try:
            if getattr(self, "_movement_speed_sub", None) is not None and hasattr(self._movement_speed_sub, "unsubscribe"):
                self._movement_speed_sub.unsubscribe()
        except Exception:
            pass
        try:
            if getattr(self, "_camera_view_type_sub", None) is not None and hasattr(self._camera_view_type_sub, "unsubscribe"):
                self._camera_view_type_sub.unsubscribe()
        except Exception:
            pass
        try:
            if getattr(self, "_joystick_sub", None) is not None and hasattr(self._joystick_sub, "unsubscribe"):
                self._joystick_sub.unsubscribe()
        except Exception:
            pass
        try:
            if getattr(self, "_look_input_sub", None) is not None and hasattr(self._look_input_sub, "unsubscribe"):
                self._look_input_sub.unsubscribe()
        except Exception:
            pass

        try:
            if getattr(self, "_movement_controller", None):
                self._movement_controller.on_shutdown()
        except Exception:
            pass
        self._movement_controller = None

        try:
            if getattr(self, "_nav_orchestrator", None):
                self._nav_orchestrator.stop()
        except Exception:
            pass
        self._nav_orchestrator = None

        self._update_subscription = None
        self._stage_subscription = None
        self._ready_for_player_sub = None
        self._movement_speed_sub = None
        self._camera_view_type_sub = None

