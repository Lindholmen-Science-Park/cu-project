import carb
from pxr import Usd


class CameraService:
    """Camera view switching and reset.

    Wraps StageManager for camera-attribute snapshot while isolating message handling.
    """

    def __init__(self, stage_manager):
        self._stage_manager = stage_manager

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

            if view_type == "firstPerson":
                camera_path = "/PlayerCharacter/first_person_camera"
            elif view_type == "birdEye":
                camera_path = "/PlayerCharacter/bird_eye_camera"
            else:
                carb.log_warn(f"Unknown view type: {view_type}")
                return False

            camera_prim = stage.GetPrimAtPath(camera_path)
            if not camera_prim:
                alternative_paths = [
                    "/PlayerCharacter/first_person_camera",
                    "/PlayerCharacter/bird_eye_camera",
                    "/main_scene/Player/first_person_camera",
                    "/main_scene/Player/bird_eye_camera",
                ]
                for alt_path in alternative_paths:
                    alt_prim = stage.GetPrimAtPath(alt_path)
                    if alt_prim:
                        camera_path = alt_path
                        camera_prim = alt_prim
                        break
                if not camera_prim:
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


