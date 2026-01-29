"""
Camera Data Visualization Extension.

Listens to cameraDataVisualizationRequest (same pattern as navmesh_route_extension).
Messages from UI are bridged by younite.messaging_core_extension.
Payload: { action: "start" | "stop", cameraIds: ["cctv_1", ...] }
"""

from pathlib import Path
from typing import Dict, List, Optional

import omni.ext
import omni.kit.app


class CameraDataVisualizationExtension(omni.ext.IExt):
    """Camera data visualization feature extension."""

    def on_startup(self, ext_id: str):
        print("[camera_data_viz] on_startup called")
        self._ext_id = ext_id
        self._subs = []
        self._active_cameras: Dict[str, bool] = {}
        self._data_path: Optional[Path] = None

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("cameraDataVisualizationRequest"),
                    "cameraDataVisualizationRequest",
                )
            except Exception:
                pass

            def _on_request(evt):
                print("[camera_data_viz] request received for cameraDataVisualizationRequest")
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                action = (payload.get("action") or "").strip().lower()
                camera_ids = payload.get("cameraIds") or []
                if not isinstance(camera_ids, list):
                    camera_ids = [camera_ids] if camera_ids else []
                if not camera_ids:
                    return
                if action == "start":
                    self._start_cameras(camera_ids)
                elif action == "stop":
                    self._stop_cameras(camera_ids)

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.camera_data_visualization_extension/cameraDataVisualizationRequest",
                    event_name="cameraDataVisualizationRequest",
                    on_event=_on_request,
                    order=0,
                )
            )
            print("[camera_data_viz] subscribed to cameraDataVisualizationRequest")
        except Exception as e:
            print(f"[camera_data_viz] subscribe failed: {e}")

    def on_shutdown(self):
        try:
            active = [c for c, on in getattr(self, "_active_cameras", {}).items() if on]
            if active:
                self._stop_cameras(active)
        except Exception:
            pass
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []
        self._active_cameras = {}

    def _get_extension_data_path(self) -> Path:
        if self._data_path is not None and self._data_path.exists():
            return self._data_path
        try:
            app = omni.kit.app.get_app()
            ext_mgr = app.get_extension_manager()
            if hasattr(ext_mgr, "get_extension_path"):
                ext_path = ext_mgr.get_extension_path(self._ext_id)
                if ext_path:
                    p = Path(ext_path) / "data"
                    if p.exists():
                        self._data_path = p
                        return self._data_path
        except Exception:
            pass
        fallback = Path(__file__).resolve().parent.parent.parent / "data"
        self._data_path = fallback
        return self._data_path

    def _start_cameras(self, camera_ids: List[str]):
        active = [c for c, on in self._active_cameras.items() if on]
        if active:
            self._stop_cameras(active)
        for camera_id in camera_ids:
            if not camera_id or not isinstance(camera_id, str):
                continue
            try:
                from .playback_runner import main as playback_main
                from .heatmap_runner import main as heatmap_main
                from younite.messaging_core_extension.message_utils import dispatch_to_events2
                data_dir = self._get_extension_data_path()
                default_json = data_dir / "mqtt_messages.json"
                playback_main(camera_id=camera_id, data_source=None, default_data_path=default_json)
                heatmap_main(camera_id=camera_id, data_source=None, default_data_path=default_json, texture_dir=data_dir)
                self._active_cameras[camera_id] = True
                print(f"[camera_data_viz] started sphere + heatmap visualization for camera '{camera_id}'")
                # Send status update to web UI
                dispatch_to_events2("cameraDataVisualizationStatus", {"active": True})
                break
            except Exception as e:
                print(f"[camera_data_viz] failed to start '{camera_id}': {e}")

    def _stop_cameras(self, camera_ids: List[str]):
        from .playback_runner import stop_playback
        from .heatmap_runner import stop_heatmap
        from younite.messaging_core_extension.message_utils import dispatch_to_events2
        for camera_id in camera_ids:
            if not camera_id or not isinstance(camera_id, str):
                continue
            self._active_cameras[camera_id] = False
        stop_playback()
        stop_heatmap()
        print("[camera_data_viz] stopped playback and heatmap")
        # Send status update to web UI
        dispatch_to_events2("cameraDataVisualizationStatus", {"active": False})
