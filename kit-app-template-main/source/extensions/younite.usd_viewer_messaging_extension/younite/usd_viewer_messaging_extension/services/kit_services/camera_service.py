import carb
from pxr import Usd, UsdGeom, Gf


class CameraService:
    """Camera view switching and reset.

    Wraps StageManager for camera-attribute snapshot while isolating message handling.
    """

    def __init__(self, stage_manager, movement_controller_reset_callback=None, teleport_service=None):
        self._stage_manager = stage_manager
        self._cct_interface = None
        self._player_character_path = "/PlayerCharacter"
        self._movement_controller_reset_callback = movement_controller_reset_callback
        self._teleport_service = teleport_service
        # Track current view type so movement logic can adapt (e.g., bird-eye planar)
        self._current_view_type = "firstPerson"
    
    def _get_cct_interface(self):
        """Get the PhysX Character Controller interface."""
        if self._cct_interface is None:
            try:
                from omni.physxcct.scripts import utils as nv_utils
                self._cct_interface = nv_utils.get_physx_cct_interface()
            except Exception as e:
                carb.log_warn(f"Could not get CCT interface: {e}")
        return self._cct_interface
    
    def _set_player_gravity(self, enabled: bool) -> bool:
        """
        Enable or disable gravity for the player character.
        
        Uses the standard PhysX CCT API methods: enable_gravity() and disable_gravity().
        
        Args:
            enabled: True to enable gravity, False to disable it.
        
        Returns:
            True if successful, False otherwise.
        """
        try:
            cct = self._get_cct_interface()
            if not cct:
                carb.log_warn("CCT interface not available for gravity control")
                return False
            
            cct_path = str(self._player_character_path)
            
            try:
                if enabled:
                    cct.enable_gravity(cct_path)
                    carb.log_info("✓ Gravity enabled for player character")
                else:
                    cct.disable_gravity(cct_path)
                    carb.log_info("✓ Gravity disabled for player character")
                return True
            except AttributeError:
                carb.log_error(f"CCT interface missing enable_gravity/disable_gravity methods")
                return False
            except Exception as e:
                carb.log_error(f"Error setting player gravity: {e}")
                return False
        except Exception as e:
            carb.log_error(f"Error accessing CCT interface: {e}")
            return False
    
    def move_player_to_spawnpoint(self, spawn_point_name: str, apply_gravity: "bool | None" = None) -> bool:
        """
        Public API: Move player character to a spawn point and optionally set gravity.
        
        Args:
            spawn_point_name: Name of the spawn point to move to.
            apply_gravity: If True/False, explicitly enable/disable gravity after move.
                           If None, gravity state is left unchanged.
        
        Returns:
            True if teleport succeeded, False otherwise.
        """
        ok = self._teleport_player_to_spawn_point(spawn_point_name)
        if not ok:
            return False
        if apply_gravity is not None:
            try:
                self._set_player_gravity(bool(apply_gravity))
            except Exception:
                pass
        return True
    
    def _teleport_player_to_spawn_point(self, spawn_point_name: str) -> bool:
        """
        Teleport the player character to a spawn point by applying its transform.
        
        Delegates to TeleportService if available, otherwise returns False.
        
        Args:
            spawn_point_name: Name of the spawn point (e.g., "PlayerSpawnPoint_02")
        
        Returns:
            True if successful, False otherwise
        """
        if self._teleport_service:
            return self._teleport_service.teleport_to_spawn_point(spawn_point_name)
        else:
            carb.log_warn("TeleportService not available; cannot teleport to spawn point")
            return False

    def reset_camera(self):
        try:
            import omni.usd
            from omni.kit.viewport.utility import get_active_viewport_camera_string
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if not stage:
                raise RuntimeError("No stage available for camera reset")

            camera_prim = stage.GetPrimAtPath(get_active_viewport_camera_string())
            if not camera_prim:
                raise RuntimeError("Active camera prim not found")

            edit_context = Usd.EditContext(stage, Usd.EditTarget(stage.GetSessionLayer()))
            with edit_context:
                for name, value in self._stage_manager._camera_attrs.items():
                    attr = camera_prim.GetAttribute(name)
                    attr.Set(value)

            # Optional response event
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                ed.dispatch_event("resetStageResponse", {"result": "success", "error": ""})
            except Exception:
                pass
        except Exception as e:
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                ed.dispatch_event("resetStageResponse", {"result": "error", "error": str(e)})
            except Exception:
                pass

    def switch_camera_view(self, view_type: str) -> bool:
        try:
            from omni.kit.viewport.utility import get_active_viewport
            import omni.usd

            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage()
            if not stage:
                carb.log_warn("No USD stage found")
                return False

            # Resolve PlayerCharacter path robustly (root may be /World)
            player_path_candidates = [
                str(self._player_character_path or "/PlayerCharacter"),
                "/World/PlayerCharacter",
                "/PlayerCharacter",
                "/main_scene/PlayerCharacter",
                "/World/main_scene/PlayerCharacter",
                "/World/main_scene/World/PlayerCharacter",
            ]
            resolved_player_path = None
            for cand in player_path_candidates:
                prim = stage.GetPrimAtPath(cand)
                if prim and prim.IsValid():
                    resolved_player_path = cand
                    break
            if not resolved_player_path:
                resolved_player_path = "/PlayerCharacter"  # best-effort fallback
            # Cache resolved player path
            self._player_character_path = resolved_player_path

            if view_type == "firstPerson":
                # Teleport to a default spawn and enable gravity via reusable API
                self.move_player_to_spawnpoint("PlayerSpawnPoint_01", apply_gravity=True)
                camera_path = f"{resolved_player_path}/first_person_camera"
            elif view_type == "birdEye":
                # Teleport to a high spawn and disable gravity via reusable API
                self.move_player_to_spawnpoint("PlayerSpawnPoint_02", apply_gravity=False)
                camera_path = f"{resolved_player_path}/first_person_camera"
            else:
                carb.log_warn(f"Unknown view type: {view_type}")
                return False

            # Expose view type for movement logic
            self._current_view_type = view_type

            camera_prim = stage.GetPrimAtPath(camera_path)
            if not camera_prim:
                # Try alternative paths for first-person camera
                alternative_paths = [
                    f"{resolved_player_path}/first_person_camera",
                    "/World/PlayerCharacter/first_person_camera",
                    "/main_scene/Player/first_person_camera",
                    "/Player/first_person_camera",
                ]
                for alt_path in alternative_paths:
                    alt_prim = stage.GetPrimAtPath(alt_path)
                    if alt_prim:
                        camera_path = alt_path
                        camera_prim = alt_prim
                        break
                
                if not camera_prim:
                    carb.log_warn(f"Camera not found at {camera_path}")
                    return False

            viewport = get_active_viewport()
            if not viewport:
                carb.log_warn("No active viewport found")
                return False

            viewport.set_active_camera(camera_path)

            # Optional response event
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                payload = {"result": "success", "error": ""}
                ed.dispatch_event("cameraViewSwitchResponse", payload)
            except Exception:
                pass

            return True
        except Exception as e:
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                ed.dispatch_event("cameraViewSwitchResponse", {"result": "error", "error": str(e)})
            except Exception:
                pass
            return False

