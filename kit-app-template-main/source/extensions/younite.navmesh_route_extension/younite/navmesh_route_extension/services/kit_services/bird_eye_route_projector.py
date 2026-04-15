"""
Bird's-eye route overlay projector.

Receives a computed 3D route polyline (from NavMeshRouteService via the
navmeshRouteWaypoints event), simplifies it via Douglas-Peucker, and projects
the waypoints to screen coordinates each frame for the web overlay to draw
as a dotted polyline.

This module does NOT compute routes — it is purely a visualization component.
Route calculation is handled by NavMeshRouteService.set_route_for_id().
"""
from __future__ import annotations

import time
from typing import List, Optional, Tuple

Vec3 = Tuple[float, float, float]

RDP_EPSILON_CM = 200.0
UPDATE_INTERVAL_MS = 100


class BirdEyeRouteProjector:
    def __init__(self):
        self._waypoints: List[Vec3] = []
        self._last_sent_ms: float = 0
        self._update_sub = None

    def start(self):
        try:
            import omni.kit.app
            self._update_sub = omni.kit.app.get_app().get_update_event_stream().create_subscription_to_pop(
                self._on_update, name="younite.navmesh_route_extension/birdEyeRouteUpdate"
            )
        except Exception as e:
            print(f"[bird_eye_route] update subscription failed: {e}")

    def shutdown(self):
        self._update_sub = None
        self._waypoints = []

    def on_route_computed(self, points_3d: List[Vec3]) -> None:
        """Receive computed 3D waypoints from NavMeshRouteService, apply RDP, store for projection."""
        if not points_3d or len(points_3d) < 2:
            self._waypoints = []
            return

        try:
            from .navigation_guide import douglas_peucker_indices

            if len(points_3d) > 2:
                keep = douglas_peucker_indices(points_3d, RDP_EPSILON_CM)
                points_3d = [points_3d[i] for i in keep]

            print(f"[bird_eye_route] {len(points_3d)} waypoints after RDP")
            self._waypoints = points_3d
            self._last_sent_ms = 0
        except Exception as e:
            print(f"[bird_eye_route] on_route_computed error: {e}")
            self._waypoints = []

    def clear_route(self):
        self._waypoints = []
        self._last_sent_ms = 0
        self._dispatch_overlay([])

    def _on_update(self, _event):
        if not self._waypoints:
            return

        now_ms = time.monotonic() * 1000.0
        if (now_ms - self._last_sent_ms) < UPDATE_INTERVAL_MS:
            return

        try:
            import carb.settings
            vt = str(carb.settings.get_settings().get("/younite/camera/viewType") or "")
            if vt != "birdEye":
                return
        except Exception:
            return

        self._last_sent_ms = now_ms

        try:
            projected = self._project_waypoints()
            if projected is not None:
                self._dispatch_overlay(projected)
        except Exception:
            pass

    def _project_waypoints(self) -> Optional[list]:
        from omni.kit.viewport.utility import get_active_viewport
        import omni.usd
        from pxr import Gf, UsdGeom

        viewport_api = get_active_viewport()
        if not viewport_api:
            return None

        wtndc = getattr(viewport_api, "world_to_ndc", None)
        if wtndc is None or not hasattr(wtndc, "Transform"):
            return None

        res = self._get_resolution()
        if not res:
            return None
        width, height = res

        usd_context = omni.usd.get_context()
        stage = usd_context.get_stage() if usd_context else None

        camera_inv = None
        try:
            camera_path = getattr(viewport_api, "camera_path", None)
            if camera_path and stage:
                cam_prim = stage.GetPrimAtPath(camera_path)
                if cam_prim and cam_prim.IsValid():
                    camera_inv = UsdGeom.Xformable(cam_prim).ComputeLocalToWorldTransform(0).GetInverse()
        except Exception:
            pass

        result = []
        for wp in self._waypoints:
            pos = Gf.Vec3d(wp[0], wp[1], wp[2])

            if camera_inv:
                cam_pos = camera_inv.Transform(pos)
                if float(cam_pos[2]) >= 0.0:
                    continue

            v = wtndc.Transform(pos)
            ndc_x, ndc_y = float(v[0]), float(v[1])
            sx = int((ndc_x + 1.0) * 0.5 * width)
            sy = int((1.0 - ndc_y) * 0.5 * height)
            result.append({"sx": sx, "sy": sy, "wx": wp[0], "wy": wp[1], "wz": wp[2]})

        return result

    @staticmethod
    def _get_resolution() -> Optional[Tuple[int, int]]:
        try:
            import carb.settings
            s = carb.settings.get_settings()
            for k_w, k_h in [
                ("/app/renderer/resolution/width", "/app/renderer/resolution/height"),
                ("/renderer/resolution/width", "/renderer/resolution/height"),
            ]:
                w = int(s.get(k_w) or 0)
                h = int(s.get(k_h) or 0)
                if w > 0 and h > 0:
                    return (w, h)
        except Exception:
            pass
        return None

    @staticmethod
    def _dispatch_overlay(points: list):
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2
            res = BirdEyeRouteProjector._get_resolution()
            viewport = {"width": res[0], "height": res[1]} if res else None
            dispatch_to_events2("birdEyeRouteOverlay", {
                "points": points,
                "viewport": viewport,
            })
        except Exception:
            pass
