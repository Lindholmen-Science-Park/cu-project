"""
Sensor Depth Capture Extension.

Listens for ``sensorDepthCaptureRequest`` (bridged by messaging_core_extension).
Payload:
    { "action": "capture" }          -- render depth and create/update the point cloud
    { "action": "clear" }            -- remove the point cloud prim

Responds with ``sensorDepthCaptureStatus``:
    { "status": "capturing" | "done" | "cleared" | "error", "pointCount": int, "error": str }
"""

import asyncio

import omni.ext
import omni.kit.app

CAMERA_PRIM_PATH = "/World/sensor_camera_01"
POINTS_PRIM_PATH = "/World/SensorPointCloud"


class SensorDepthCaptureExtension(omni.ext.IExt):

    def on_startup(self, ext_id: str):
        print("[sensor_depth_capture] on_startup")
        self._ext_id = ext_id
        self._subs = []
        self._capturing = False
        self._capture_task = None

        try:
            import carb.eventdispatcher
            import carb.events
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("sensorDepthCaptureRequest"),
                    "sensorDepthCaptureRequest",
                )
            except Exception:
                pass

            def _on_request(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                action = (payload.get("action") or "").strip().lower()
                print(f"[sensor_depth_capture] request: action={action}")
                if action == "capture":
                    self._do_capture()
                elif action == "clear":
                    self._do_clear()

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.sensor_depth_capture_extension/sensorDepthCaptureRequest",
                    event_name="sensorDepthCaptureRequest",
                    on_event=_on_request,
                    order=0,
                )
            )
            print("[sensor_depth_capture] subscribed to sensorDepthCaptureRequest")
        except Exception as e:
            print(f"[sensor_depth_capture] subscribe failed: {e}")

    def on_shutdown(self):
        if self._capture_task and not self._capture_task.done():
            self._capture_task.cancel()
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []

    def _dispatch_status(self, status: str, point_count: int = 0, error: str = ""):
        from younite.messaging_core_extension.message_utils import dispatch_to_events2
        dispatch_to_events2("sensorDepthCaptureStatus", {
            "status": status,
            "pointCount": point_count,
            "error": error,
        })

    def _do_capture(self):
        if self._capturing:
            return
        self._capturing = True
        self._dispatch_status("capturing")

        async def _run():
            try:
                from .depth_capture import capture_depth_pointcloud
                count = await capture_depth_pointcloud(CAMERA_PRIM_PATH, POINTS_PRIM_PATH)
                print(f"[sensor_depth_capture] created {count} points at {POINTS_PRIM_PATH}")
                self._dispatch_status("done", point_count=count)
            except Exception as e:
                print(f"[sensor_depth_capture] capture failed: {e}")
                import traceback
                traceback.print_exc()
                self._dispatch_status("error", error=str(e))
            finally:
                self._capturing = False

        self._capture_task = asyncio.ensure_future(_run())

    def _do_clear(self):
        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            prim = stage.GetPrimAtPath(POINTS_PRIM_PATH)
            if prim and prim.IsValid():
                stage.RemovePrim(POINTS_PRIM_PATH)
                print(f"[sensor_depth_capture] cleared {POINTS_PRIM_PATH}")
            self._dispatch_status("cleared")
        except Exception as e:
            print(f"[sensor_depth_capture] clear failed: {e}")
            self._dispatch_status("error", error=str(e))
