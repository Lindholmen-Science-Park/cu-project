"""
Bird's-eye route overlay service.

Calculates a NavMesh route between two world positions, simplifies it via
Douglas-Peucker, and projects the waypoints to screen coordinates each frame
for the web overlay to draw as a dotted polyline.
"""
from __future__ import annotations

import time
from typing import List, Optional, Tuple

Vec3 = Tuple[float, float, float]

RDP_EPSILON_CM = 200.0
UPDATE_INTERVAL_MS = 100


class BirdEyeRouteService:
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

    def request_route(self, start_ref, end_ref, *, via_points: Optional[List[Vec3]] = None) -> bool:
        """Calculate a NavMesh route, simplify with RDP, and store waypoints.

        When *via_points* are provided the route is computed as multiple
        NavMesh legs (start→wp1, wp1→wp2, …, wpN→end) and concatenated,
        matching how the walking route service handles corridor waypoints.
        """
        try:
            from ...scripts.navmesh_shortest_path import calculate_path_points
            from .navigation_guide import douglas_peucker_indices

            if via_points:
                points = self._compute_multi_segment(start_ref, end_ref, via_points)
                if not points:
                    self._waypoints = []
                    return False
            else:
                ok, points_gf, err = calculate_path_points(
                    start_ref, end_ref,
                    start_use_ground=True,
                    apply_navmesh_validated_straighten=True,
                )
                if not ok or not points_gf:
                    print(f"[bird_eye_route] route failed: {err}")
                    self._waypoints = []
                    return False
                points = [(float(p[0]), float(p[1]), float(p[2])) for p in points_gf]

            if len(points) > 2:
                keep = douglas_peucker_indices(points, RDP_EPSILON_CM)
                points = [points[i] for i in keep]

            print(f"[bird_eye_route] {len(points)} waypoints after RDP (via={len(via_points or [])})")
            self._waypoints = points
            self._last_sent_ms = 0
            return True
        except Exception as e:
            print(f"[bird_eye_route] request_route error: {e}")
            self._waypoints = []
            return False

    @staticmethod
    def _compute_multi_segment(start_ref, end_ref, via_points: List[Vec3]) -> List[Vec3]:
        """Compute NavMesh legs through via-points and concatenate."""
        from ...scripts.navmesh_shortest_path import calculate_path_points

        legs: list = []
        legs.append((start_ref, via_points[0], True))
        for i in range(len(via_points) - 1):
            legs.append((via_points[i], via_points[i + 1], False))
        legs.append((via_points[-1], end_ref, False))

        all_points: List[Vec3] = []
        for i, (s, e, use_ground) in enumerate(legs):
            ok, pts_gf, err = calculate_path_points(
                s, e,
                start_use_ground=use_ground,
                apply_navmesh_validated_straighten=False,
            )
            if not ok or not pts_gf:
                print(f"[bird_eye_route] leg {i} failed: {err}")
                continue
            leg_pts = [(float(p[0]), float(p[1]), float(p[2])) for p in pts_gf]
            if all_points and leg_pts:
                leg_pts = leg_pts[1:]
            all_points.extend(leg_pts)

        if len(all_points) < 2:
            print("[bird_eye_route] multi-segment path too short")
            return []
        return all_points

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
            res = BirdEyeRouteService._get_resolution()
            viewport = {"width": res[0], "height": res[1]} if res else None
            dispatch_to_events2("birdEyeRouteOverlay", {
                "points": points,
                "viewport": viewport,
            })
        except Exception:
            pass
