import carb
from pxr import Usd, UsdGeom, Gf


class CameraService:
    """Camera view switching and reset."""

    def __init__(self, stage_manager, movement_controller_reset_callback=None, teleport_service=None):
        self._stage_manager = stage_manager
        self._cct_interface = None
        self._player_character_path = "/PlayerCharacter"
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
                resolved_player_path = "/PlayerCharacter"
            self._player_character_path = resolved_player_path

            if view_type == "firstPerson":
                self.move_player_to_spawnpoint("PlayerSpawnPoint_01", apply_gravity=True)
                camera_path = f"{resolved_player_path}/first_person_camera"
            elif view_type == "birdEye":
                self.move_player_to_spawnpoint("PlayerSpawnPoint_02", apply_gravity=False)
                camera_path = f"{resolved_player_path}/first_person_camera"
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

