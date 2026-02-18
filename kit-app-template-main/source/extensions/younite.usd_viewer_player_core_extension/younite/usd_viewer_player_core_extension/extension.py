import omni.ext

from .inputs import PlayerInputController
from .inputs.mobile import WebInputWiring, WebJoystickInput
from .inputs.point_click import NavigationOrchestratorService, PointClickAutoMover, TouchLookHandler
from .movement_modes import ManualMovementRouter
from .player_core import JumpController, PhysxBootstrap, MovementSpeedTuner
from .runtime.update_loop import PlayerUpdateLoop
from .services import PlayerLocationService
from .wiring.settings_watchers import SettingsWatchers
from .wiring.stage_events import StageEventWiring


class PlayerCoreExtension(omni.ext.IExt):
    """
    Player core extension (movement loop + lazy CCT).

    On startup, creates PlayerCharacter and binds camera (lightweight, no PhysX CCT).
    Point-and-click is the default mode (direct USD translate, navmesh waypoints).
    PhysX CCT is only activated on-demand when user selects WASD/joystick mode.
    """

    READY_FOR_PLAYER_SETTING = "/younite/player/readyForPlayer"
    PLAYER_READY_SETTING = "/younite/player/ready"
    MOVEMENT_SPEED_SETTING = "/younite/player/movementSpeedMultiplier"
    CAMERA_VIEW_TYPE_SETTING = "/younite/camera/viewType"

    def get_player_location_service(self):
        """Return the PlayerLocationService for use by other extensions (e.g. interactions range gating)."""
        return getattr(self, "_player_location_service", None)

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id

        try:
            import carb.settings as carb_settings
            self._settings = carb_settings.get_settings()
        except Exception:
            self._settings = None

        self._tasks = []

        # PhysX/CCT bootstrapping (now supports lightweight + on-demand CCT)
        self._physx_bootstrap = PhysxBootstrap(self)
        self._speed_tuner = MovementSpeedTuner(self)
        self._jump_controller = JumpController(self)

        # Movement / player state
        self._nvidia_controls_active = False
        self._nvidia_input_bound = False
        self._movement_speed_multiplier = 1.0
        self._camera_view_type = "firstPerson"

        self._manual_input_enabled = True

        self._player_character_path = None
        self._camera_path = None
        self._nv_cct_interface = None
        self._nv_character_controller = None
        self._physx_initialized = False
        self._player_initialized = False

        # Input controller (aggregates desktop + mobile joystick + touch look)
        try:
            self._web_joystick = WebJoystickInput()
            self._touch_look_handler = TouchLookHandler()
            self._movement_controller = PlayerInputController(
                movement_callback=self._on_movement_update,
                jump_callback=self.jump,
                get_camera_path=lambda: getattr(self, "_camera_path", None)
                or f"{getattr(self, '_player_character_path', '/World/PlayerCharacter')}/first_person_camera",
                get_view_type=lambda: getattr(self, "_camera_view_type", "firstPerson"),
                mobile_joystick=self._web_joystick,
                touch_look=self._touch_look_handler,
            )
        except Exception as e:
            self._movement_controller = None
            self._touch_look_handler = None
            print(f"[player_core] Could not create PlayerInputController: {e}")

        # Point&click auto-move (player only)
        self._point_click_mover = PointClickAutoMover(
            route_id="player",
            arrive_threshold=50.0,
            turn_rate_deg_per_s=140.0,
            get_stage=lambda: __import__("omni.usd").usd.get_context().get_stage(),
            get_player_path=lambda: getattr(self, "_player_character_path", None) or "/World/PlayerCharacter",
            get_camera_path=lambda: getattr(self, "_camera_path", None) or f"{getattr(self, '_player_character_path', '/World/PlayerCharacter')}/first_person_camera",
            get_speed_multiplier=lambda: float(getattr(self, "_movement_speed_multiplier", 1.0)),
            get_movement_controller=lambda: getattr(self, "_movement_controller", None),
            get_touch_look=lambda: getattr(self, "_touch_look_handler", None),
            on_complete=self._on_auto_move_complete,
        )
        try:
            self._point_click_mover.start()
        except Exception:
            pass

        self._manual_movement = ManualMovementRouter(self)

        # Navigation/mode orchestrator with mode-change callback for lazy CCT
        self._nav_orchestrator = None
        try:
            self._nav_orchestrator = NavigationOrchestratorService(
                movement_controller=getattr(self, "_movement_controller", None),
                auto_mover=getattr(self, "_point_click_mover", None),
                mode_change_callback=self._on_movement_mode_changed,
            )
            self._nav_orchestrator.start()
        except Exception as e:
            self._nav_orchestrator = None
            print(f"[player_core] nav orchestrator init failed: {e}")

        # Player world-space location tracker
        try:
            self._player_location_service = PlayerLocationService(
                get_player_path=lambda: getattr(self, "_player_character_path", None) or "/World/PlayerCharacter",
                min_distance=1.0,
                min_print_interval_s=0.10,
                print_on_change=True,
            )
        except Exception as e:
            self._player_location_service = None
            print(f"[player_core] location service init failed: {e}")

        # Wiring modules
        self._settings_watchers = SettingsWatchers(self)
        self._settings_watchers.start()

        self._web_input = WebInputWiring(joystick=getattr(self, "_web_joystick", WebJoystickInput()))
        self._web_input.start()

        if getattr(self, "_touch_look_handler", None):
            self._touch_look_handler.start()

        self._stage_events = StageEventWiring(self)
        self._stage_events.start()

        self._update_loop = PlayerUpdateLoop(self)
        self._update_loop.start()

        # Expose instance for dependent extensions
        import sys
        _mod = sys.modules.get(__name__)
        if _mod is not None:
            _mod._instance = self

        print("[player_core] started")

    def _track_task(self, task):
        try:
            if hasattr(self, "_tasks") and self._tasks is not None:
                self._tasks.append(task)
        except Exception:
            pass
        return task

    def _maybe_init_player(self):
        """
        Run lightweight player setup once StageCore says the stage/timeline are ready.
        Creates PlayerCharacter and binds camera but does NOT activate CCT.
        Point-and-click is the default mode.
        """
        try:
            if getattr(self, "_player_initialized", False):
                return
            print("[player_core] readyForPlayer received -> setting up player character (lightweight)...")
            self._physx_bootstrap.setup_player_character()
            if getattr(self, "_player_initialized", False):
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
                # Set default navigation state to point-and-click
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2("navigationStateSet", {
                        "movementMode": "pointClick",
                        "navigationEnabled": True,
                        "drawPath": True,
                        "autoMove": True,
                        "routeId": "player",
                    })
                    print("[player_core] ✓ Default mode set to point-and-click")
                except Exception as e:
                    print(f"[player_core] Could not dispatch default navigation state: {e}")
                print("[player_core] ✓ playerReady (point-and-click default, no CCT)")
        except Exception as e:
            print(f"[player_core] player init failed: {e}")

    def _on_movement_mode_changed(self, new_mode: str):
        """
        Callback from NavigationOrchestratorService when movement mode changes.
        Activates/deactivates PhysX CCT on demand.
        """
        try:
            if new_mode in ("wasd", "mobileJoystick"):
                if not getattr(self, "_physx_initialized", False):
                    print(f"[player_core] Mode changed to '{new_mode}' -> activating PhysX CCT...")
                    self._physx_bootstrap.activate_cct()
            elif new_mode == "pointClick":
                if getattr(self, "_physx_initialized", False):
                    print(f"[player_core] Mode changed to '{new_mode}' -> deactivating PhysX CCT...")
                    self._physx_bootstrap.deactivate_cct()
        except Exception as e:
            print(f"[player_core] mode change CCT toggle failed: {e}")

    def _on_auto_move_complete(self, route_id: str, reason: str):
        """Notify web UI when auto-move stops (arrival or cancellation)."""
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2
            dispatch_to_events2("autoMoveStatus", {
                "routeId": route_id,
                "active": False,
                "reason": reason,
            })
        except Exception as e:
            print(f"[player_core] autoMoveStatus dispatch failed: {e}")

    def _on_movement_update(self, dt: float, movement_state: dict):
        """Handle WASD/joystick movement updates via ManualMovementRouter."""
        is_analog = False
        try:
            manual_active = False
            if isinstance(movement_state, dict):
                if "forward" in movement_state and "right" in movement_state:
                    is_analog = True
                    try:
                        manual_active = (abs(float(movement_state.get("forward", 0.0))) > 1e-3) or (
                            abs(float(movement_state.get("right", 0.0))) > 1e-3
                        )
                    except Exception:
                        manual_active = False
                else:
                    manual_active = bool(
                        movement_state.get("W", False)
                        or movement_state.get("A", False)
                        or movement_state.get("S", False)
                        or movement_state.get("D", False)
                    )
            self._manual_move_active = bool(manual_active)
        except Exception:
            self._manual_move_active = False

        # Auto-activate CCT when manual input arrives but CCT isn't active.
        # Covers mobile joystick (sends joystickInput events without a prior
        # navigationStateSet mode change) and acts as a safety net for WASD.
        # Bird-eye touch drag uses direct USD translate (no CCT needed).
        bird_eye_touch = bool(movement_state.get("_bird_eye_touch_drag", False))
        if manual_active and not bird_eye_touch and not getattr(self, "_physx_initialized", False):
            try:
                new_mode = "mobileJoystick" if is_analog else "wasd"
                print(f"[player_core] Auto-activating CCT for detected {new_mode} input")
                self._on_movement_mode_changed(new_mode)
                nav = getattr(self, "_nav_orchestrator", None)
                if nav and hasattr(nav, "_state"):
                    nav._state.movement_mode = new_mode
                    nav._state.auto_move = False
            except Exception:
                pass

        # Route through ManualMovementRouter — dispatches to
        # BirdEyeUsdTranslateMover or FirstPersonCctMover based on view type.
        self._drive_manual_movement(dt, movement_state)

    def set_movement_speed(self, speed_multiplier: float):
        return bool(self._speed_tuner.set_movement_speed(speed_multiplier))

    def jump(self):
        try:
            return bool(self._jump_controller.jump())
        except Exception:
            return False

    def _drive_manual_movement(self, dt: float, movement_state: dict):
        """Forward manual input to the ManualMovementRouter."""
        try:
            if getattr(self, "_manual_movement", None):
                self._manual_movement.drive(dt, movement_state)
        except Exception:
            pass

    def _set_manual_input_enabled(self, enabled: bool) -> None:
        """Toggle manual input only on state change (avoid per-frame spam/reset)."""
        try:
            enabled = bool(enabled)
            if enabled == bool(getattr(self, "_manual_input_enabled", True)):
                return
            self._manual_input_enabled = enabled
            mc = getattr(self, "_movement_controller", None)
            if mc and hasattr(mc, "set_input_enabled"):
                mc.set_input_enabled(enabled)
        except Exception:
            pass

    def on_shutdown(self):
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

        try:
            if getattr(self, "_update_loop", None):
                self._update_loop.stop()
        except Exception:
            pass
        self._update_loop = None

        try:
            if getattr(self, "_stage_events", None):
                self._stage_events.stop()
        except Exception:
            pass
        self._stage_events = None

        try:
            if getattr(self, "_settings_watchers", None):
                self._settings_watchers.stop()
        except Exception:
            pass
        self._settings_watchers = None

        try:
            if getattr(self, "_web_input", None):
                self._web_input.stop()
        except Exception:
            pass
        self._web_input = None

        try:
            if getattr(self, "_touch_look_handler", None):
                self._touch_look_handler.stop()
        except Exception:
            pass
        self._touch_look_handler = None

        try:
            if getattr(self, "_point_click_mover", None):
                self._point_click_mover.shutdown()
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

        try:
            if getattr(self, "_player_location_service", None):
                self._player_location_service.stop()
        except Exception:
            pass
        self._player_location_service = None

        import sys
        _mod = sys.modules.get(__name__)
        if _mod is not None and getattr(_mod, "_instance", None) is self:
            setattr(_mod, "_instance", None)

        self._point_click_mover = None
