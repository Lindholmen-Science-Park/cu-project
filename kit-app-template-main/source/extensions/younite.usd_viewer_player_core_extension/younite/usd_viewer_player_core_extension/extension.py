import omni.ext

from .inputs import PlayerInputController
from .inputs.mobile import WebInputWiring, WebJoystickInput
from .inputs.point_click import NavigationOrchestratorService, PointClickAutoMover
from .movement_modes import ManualMovementRouter
from .movement_modes.cct_driver import drive_set_move
from .player_core import JumpController, PhysxBootstrap, MovementSpeedTuner
from .runtime.update_loop import PlayerUpdateLoop
from .services import PlayerLocationService
from .wiring.settings_watchers import SettingsWatchers
from .wiring.stage_events import StageEventWiring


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

    def get_player_location_service(self):
        """Return the PlayerLocationService for use by other extensions (e.g. interactions range gating)."""
        return getattr(self, "_player_location_service", None)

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

        # Heavy PhysX/CCT bootstrapping extracted for readability
        self._physx_bootstrap = PhysxBootstrap(self)
        self._speed_tuner = MovementSpeedTuner(self)
        self._jump_controller = JumpController(self)

        # Movement / player state (copied variable names)
        self._nvidia_controls_active = False
        self._nvidia_input_bound = False
        self._movement_speed_multiplier = 1.0
        self._camera_view_type = "firstPerson"

        self._manual_input_enabled = True

        self._player_character_path = None
        self._camera_path = None
        self._nv_cct_interface = None
        self._nv_character_controller = None
        self._pending_spawn_rotation = None
        self._physx_initialized = False
        self._initialization_in_progress = False

        # Input controller (aggregates desktop + mobile joystick)
        try:
            self._web_joystick = WebJoystickInput()
            self._movement_controller = PlayerInputController(
                movement_callback=self._on_movement_update,
                jump_callback=self.jump,
                get_camera_path=lambda: getattr(self, "_camera_path", None)
                or f"{getattr(self, '_player_character_path', '/World/PlayerCharacter')}/first_person_camera",
                mobile_joystick=self._web_joystick,
            )
        except Exception as e:
            self._movement_controller = None
            print(f"[player_core] Could not create PlayerInputController: {e}")

        # Point&click auto-move (player only) extracted into module for readability.
        # Event subscription ownership is in NavigationOrchestratorService to avoid duplicate parsing.
        self._point_click_mover = PointClickAutoMover(
            route_id="player",
            arrive_threshold=120.0,
            turn_rate_deg_per_s=140.0,
            get_stage=lambda: __import__("omni.usd").usd.get_context().get_stage(),
            get_player_path=lambda: getattr(self, "_player_character_path", None) or "/World/PlayerCharacter",
            get_camera_path=lambda: getattr(self, "_camera_path", None) or f"{getattr(self, '_player_character_path', '/World/PlayerCharacter')}/first_person_camera",
            get_cct=lambda: getattr(self, "_nv_cct_interface", None),
            get_speed_multiplier=lambda: float(getattr(self, "_movement_speed_multiplier", 1.0)),
            get_movement_controller=lambda: getattr(self, "_movement_controller", None),
            set_manual_input_enabled=self._set_manual_input_enabled,
            drive_set_move=drive_set_move,
        )
        try:
            self._point_click_mover.start()
        except Exception:
            pass

        self._manual_movement = ManualMovementRouter(self)

        # Navigation/mode orchestrator (readiness-gated; drives navmesh + manual input gate + auto-move feed)
        self._nav_orchestrator = None
        try:
            self._nav_orchestrator = NavigationOrchestratorService(
                movement_controller=getattr(self, "_movement_controller", None),
                auto_mover=getattr(self, "_point_click_mover", None),
            )
            self._nav_orchestrator.start()
        except Exception as e:
            self._nav_orchestrator = None
            print(f"[player_core] nav orchestrator init failed: {e}")

        # Player world-space location tracker (diagnostics; used by other features later).
        try:
            self._player_location_service = PlayerLocationService(
                # Canonical path in this app: PlayerCharacter always exists under /World.
                # (PhysxBootstrap also prefers /World/PlayerCharacter when /World exists.)
                get_player_path=lambda: getattr(self, "_player_character_path", None) or "/World/PlayerCharacter",
                # Avoid per-frame spam; prints at most ~10 Hz while moving.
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

        self._stage_events = StageEventWiring(self)
        self._stage_events.start()

        self._update_loop = PlayerUpdateLoop(self)
        self._update_loop.start()

        # Expose instance for dependent extensions (this Kit build has no app.get_extension())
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
        """Run CCT setup once StageCore says the stage/timeline are ready."""
        try:
            if getattr(self, "_physx_initialized", False):
                return
            print("[player_core] readyForPlayer received -> setting up player character controller...")
            self._physx_bootstrap.setup_physx_character_controller()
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

    def _on_movement_update(self, dt: float, movement_state: dict):
        """Handle movement updates - prefer NVIDIA controls; fallback to direct CCT move if not bound"""
        # Cache whether there is any active manual movement input this frame.
        # Used so point&click auto-move doesn't block WASD (manual input should override auto-move).
        try:
            manual_active = False
            if isinstance(movement_state, dict):
                if "forward" in movement_state and "right" in movement_state:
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

        cct = getattr(self, '_nv_cct_interface', None)
        if cct is not None:
            self._drive_cct_move_with_local_input(dt, movement_state)
            return

        active_keys = [k for k, v in movement_state.items() if v]
        if active_keys:
            print("Movement disabled - NVIDIA CCT interface not available")

    def set_movement_speed(self, speed_multiplier: float):
        return bool(self._speed_tuner.set_movement_speed(speed_multiplier))

    def jump(self):
        try:
            return bool(self._jump_controller.jump())
        except Exception:
            return False

    def _drive_cct_move_with_local_input(self, dt: float, movement_state: dict):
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

        # Stop wiring modules (avoid duplicate callbacks on reload)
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

