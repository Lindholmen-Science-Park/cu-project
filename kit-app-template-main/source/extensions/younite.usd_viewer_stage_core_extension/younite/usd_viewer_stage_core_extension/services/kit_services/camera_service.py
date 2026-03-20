import carb
from pxr import Usd, UsdGeom, Gf

from ..core_services.world_conventions import (
    PLAYER_CHARACTER_PATH,
    PLAYER_FIRST_PERSON_CAMERA_NAME,
    WORLD_ROOT_PATH,
    player_camera_path,
)


_CCT_UNAVAILABLE = object()


class CameraService:
    """Camera view switching and reset."""

    FIXED_CAMERA_ACTIVE_SETTING = "/younite/camera/fixedCameraActive"

    def __init__(self, stage_manager, movement_controller_reset_callback=None, teleport_service=None):
        self._stage_manager = stage_manager
        self._cct_interface = None
        self._player_character_path = PLAYER_CHARACTER_PATH
        self._movement_controller_reset_callback = movement_controller_reset_callback
        self._teleport_service = teleport_service
        self._current_view_type = "birdEye"
        self._VIEW_TYPE_SETTING = "/younite/camera/viewType"
        self._fixed_camera_active = False
        self._saved_player_camera_path = None

    def _get_cct_interface(self):
        if self._cct_interface is None:
            try:
                from omni.physxcct.scripts import utils as nv_utils
                self._cct_interface = nv_utils.get_physx_cct_interface()
            except Exception as e:
                print(f"Could not get CCT interface: {e}")
                self._cct_interface = _CCT_UNAVAILABLE
        if self._cct_interface is _CCT_UNAVAILABLE:
            return None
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

    def _apply_view_type(self, view_type: str) -> bool:
        """Set view-type state, dispatch events, and rebind the viewport camera.

        This is the single source of truth for all view-type transitions.
        It does NOT teleport — callers handle positioning separately.
        """
        try:
            from omni.kit.viewport.utility import get_active_viewport
            import omni.usd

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

            resolved_player_path = str(self._player_character_path or PLAYER_CHARACTER_PATH)
            camera_path = player_camera_path(
                player_path=resolved_player_path,
                camera_name=PLAYER_FIRST_PERSON_CAMERA_NAME,
            )

            stage = omni.usd.get_context().get_stage()
            if stage:
                cam_prim = stage.GetPrimAtPath(camera_path)
                if cam_prim and cam_prim.IsValid():
                    viewport = get_active_viewport()
                    if viewport:
                        viewport.set_active_camera(camera_path)

            return True
        except Exception as e:
            print(f"[camera_service] _apply_view_type error: {e}")
            return False

    def set_view_type(self, view_type: str):
        """Update the current view type without teleporting or switching cameras."""
        self._apply_view_type(view_type)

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

    def switch_camera_view(self, view_type: str, *, spawn_point: str = "") -> bool:
        """Switch between first-person and bird's-eye view.

        Teleports to the default spawnpoint for the view type unless
        ``spawn_point`` overrides it (e.g. "PlayerSpawnPoint_Arena").

        View type is applied before teleport so LOD and other view-type listeners
        see the correct mode before the player is moved.
        """
        try:
            if view_type == "firstPerson":
                target = spawn_point or "PlayerSpawnPoint_01"
            elif view_type == "birdEye":
                target = spawn_point or "PlayerSpawnPoint_02"
            else:
                print(f"Unknown view type: {view_type}")
                return False

            self._apply_view_type(view_type)
            self.move_player_to_spawnpoint(target, apply_gravity=None)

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

    def is_fixed_camera_active(self) -> bool:
        return bool(getattr(self, "_fixed_camera_active", False))

    def switch_to_fixed_camera(self, camera_prim_path: str) -> bool:
        """Switch viewport to a scene camera (watch-only; no movement). Saves player camera for restore."""
        try:
            from omni.kit.viewport.utility import get_active_viewport
            import omni.usd

            path = str(camera_prim_path or "").strip()
            if not path:
                return False

            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage()
            if not stage:
                print("No USD stage for fixed camera switch")
                return False

            prim = stage.GetPrimAtPath(path)
            if not (prim and prim.IsValid() and prim.IsA(UsdGeom.Camera)):
                print(f"Fixed camera not found or not a Camera: {path}")
                return False

            resolved_player_path = str(self._player_character_path or PLAYER_CHARACTER_PATH)
            player_cam = player_camera_path(player_path=resolved_player_path, camera_name=PLAYER_FIRST_PERSON_CAMERA_NAME)
            self._saved_player_camera_path = player_cam
            self._fixed_camera_active = True
            try:
                carb.settings.get_settings().set(self.FIXED_CAMERA_ACTIVE_SETTING, True)
            except Exception:
                pass

            viewport = get_active_viewport()
            if not viewport:
                print("No active viewport for fixed camera")
                return False
            viewport.set_active_camera(path)

            self._dispatch_fixed_camera_status(active=True, camera_prim_path=path)
            return True
        except Exception as e:
            self._fixed_camera_active = False
            self._saved_player_camera_path = None
            try:
                carb.settings.get_settings().set(self.FIXED_CAMERA_ACTIVE_SETTING, False)
            except Exception:
                pass
            self._dispatch_fixed_camera_status(active=False, error=str(e))
            print(f"Fixed camera switch failed: {e}")
            return False

    def exit_fixed_camera(self) -> bool:
        """Restore viewport to player camera and clear fixed-camera state."""
        try:
            from omni.kit.viewport.utility import get_active_viewport
            import omni.usd

            self._fixed_camera_active = False
            try:
                carb.settings.get_settings().set(self.FIXED_CAMERA_ACTIVE_SETTING, False)
            except Exception:
                pass

            restore_path = getattr(self, "_saved_player_camera_path", None) or player_camera_path(
                player_path=str(self._player_character_path or PLAYER_CHARACTER_PATH),
                camera_name=PLAYER_FIRST_PERSON_CAMERA_NAME,
            )
            self._saved_player_camera_path = None

            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage()
            if stage and stage.GetPrimAtPath(restore_path) and stage.GetPrimAtPath(restore_path).IsValid():
                viewport = get_active_viewport()
                if viewport:
                    viewport.set_active_camera(restore_path)

            self._dispatch_fixed_camera_status(active=False)
            return True
        except Exception as e:
            self._dispatch_fixed_camera_status(active=False, error=str(e))
            print(f"Exit fixed camera failed: {e}")
            return False

    def _dispatch_fixed_camera_status(self, active: bool, camera_prim_path: str = "", error: str = "") -> None:
        try:
            ed = carb.eventdispatcher.get_eventdispatcher()
            payload = {"active": active}
            if camera_prim_path:
                payload["cameraPrimPath"] = camera_prim_path
                payload["cameraId"] = camera_prim_path.split("/")[-1] if "/" in camera_prim_path else camera_prim_path
            if error:
                payload["error"] = error
            ed.dispatch_event("fixedCameraStatus", payload)
        except Exception:
            pass

