import carb
from pxr import Usd, UsdGeom, Gf

from ..core_services.world_conventions import (
    PLAYER_CHARACTER_PATH,
    PLAYER_FIRST_PERSON_CAMERA_NAME,
    player_camera_path,
)


class CameraService:
    """Camera view switching and reset."""

    def __init__(self, stage_manager, movement_controller_reset_callback=None, teleport_service=None):
        self._stage_manager = stage_manager
        self._cct_interface = None
        # Canonical convention in this app: PlayerCharacter is under /World.
        self._player_character_path = PLAYER_CHARACTER_PATH
        self._movement_controller_reset_callback = movement_controller_reset_callback
        self._teleport_service = teleport_service
        self._current_view_type = "firstPerson"
        self._VIEW_TYPE_SETTING = "/younite/camera/viewType"

    def _get_cct_interface(self):
        if self._cct_interface is None:
            try:
                from omni.physxcct.scripts import utils as nv_utils
                self._cct_interface = nv_utils.get_physx_cct_interface()
            except Exception as e:
                print(f"Could not get CCT interface: {e}")
        return self._cct_interface

    def _set_player_gravity(self, enabled: bool) -> bool:
        try:
            cct = self._get_cct_interface()
            if not cct:
                print("CCT interface not available for gravity control")
                return False

            cct_path = str(self._player_character_path)
            try:
                if enabled:
                    cct.enable_gravity(cct_path)
                else:
                    cct.disable_gravity(cct_path)
                return True
            except Exception as e:
                print(f"Error setting player gravity: {e}")
                return False
        except Exception as e:
            print(f"Error accessing CCT interface: {e}")
            return False

    def move_player_to_spawnpoint(self, spawn_point_name: str, apply_gravity: "bool | None" = None) -> bool:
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
        if self._teleport_service:
            return self._teleport_service.teleport_to_spawn_point(spawn_point_name)
        print("TeleportService not available; cannot teleport to spawn point")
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
                print("No USD stage found")
                return False

            resolved_player_path = str(self._player_character_path or PLAYER_CHARACTER_PATH)
            prim = stage.GetPrimAtPath(resolved_player_path)
            if not (prim and prim.IsValid()):
                print(f"PlayerCharacter not found at {resolved_player_path}")
                return False
            self._player_character_path = resolved_player_path

            if view_type == "firstPerson":
                # Gravity is managed by CCT activate/deactivate, not camera switches.
                self.move_player_to_spawnpoint("PlayerSpawnPoint_01", apply_gravity=None)
                camera_path = player_camera_path(player_path=resolved_player_path, camera_name=PLAYER_FIRST_PERSON_CAMERA_NAME)
            elif view_type == "birdEye":
                self.move_player_to_spawnpoint("PlayerSpawnPoint_02", apply_gravity=None)
                camera_path = player_camera_path(player_path=resolved_player_path, camera_name=PLAYER_FIRST_PERSON_CAMERA_NAME)
            else:
                print(f"Unknown view type: {view_type}")
                return False

            self._current_view_type = view_type
            try:
                carb.settings.get_settings().set(self._VIEW_TYPE_SETTING, str(view_type))
            except Exception:
                pass
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                ed.dispatch_event("younite.camera.viewTypeChanged", {"viewType": str(view_type)})
            except Exception:
                pass

            camera_prim = stage.GetPrimAtPath(camera_path)
            if not camera_prim:
                print(f"Camera not found at {camera_path}")
                return False

            viewport = get_active_viewport()
            if not viewport:
                print("No active viewport found")
                return False

            viewport.set_active_camera(camera_path)

            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                ed.dispatch_event("cameraViewSwitchResponse", {"result": "success", "error": ""})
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

