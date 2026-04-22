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
        # Optional secondary polyline (currently used by BirdEyePinService
        # for the OSM bridge: entrance waypoint → pinned outside location).
        # Projected alongside ``_waypoints`` every frame and shipped as a
        # separate ``osmPoints`` array so the web overlay can render it
        # with a distinct style. Cleared independently.
        self._osm_segment: List[Vec3] = []
        # Optional single-point pin marker (used by BirdEyePinService to
        # show a flag on the bird-eye overview where the user tapped,
        # BEFORE they commit to directions). Projected each frame and
        # shipped as a ``pinMarker`` field alongside the polylines so
        # ``BirdEyeRouteOverlay`` can render a solo bubble without any
        # route line.
        self._pin_marker_world: Optional[Vec3] = None
        # Optional overall start / end world positions for the composed
        # route. The navmesh/OSM split stored above cannot reliably
        # identify which end of the polyline is the user's start for
        # cross-kind routes: an OSM→NavMesh route has the true start at
        # the first OSM node, but ``_waypoints[0]`` is the bridge vertex
        # (shared between OSM and NavMesh legs). Shipping these
        # explicitly lets the overlay place the "start" and "destination"
        # bubbles at the correct anchors regardless of leg ordering.
        self._start_world: Optional[Vec3] = None
        self._end_world: Optional[Vec3] = None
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
        self._osm_segment = []
        self._pin_marker_world = None
        self._start_world = None
        self._end_world = None

    def set_pin_marker(self, world: Optional[Vec3]) -> None:
        """Store a single bird-eye pin marker to project alongside the polylines.

        Pass ``None`` to disable. The world position is projected every
        frame just like the route waypoints, so the bubble tracks the
        clicked location as the user pans/zooms the bird-eye view.
        """
        if world is None:
            self._pin_marker_world = None
        else:
            self._pin_marker_world = (float(world[0]), float(world[1]), float(world[2]))
        self._last_sent_ms = 0

    def clear_pin_marker(self) -> None:
        self._pin_marker_world = None
        self._last_sent_ms = 0
        self._dispatch_if_empty()

    def set_route_endpoints(
        self,
        start_world: Optional[Vec3],
        end_world: Optional[Vec3],
    ) -> None:
        """Store overall route start / end positions for bubble anchors.

        Called alongside ``on_route_computed`` + ``set_osm_segment`` so
        the web overlay can place the flag / map-pin bubbles at the
        composed polyline's actual first and last vertices, not at the
        bridge handover point between legs. ``None`` on either side
        clears that anchor (fall-back behaviour in the overlay).
        """
        self._start_world = (
            (float(start_world[0]), float(start_world[1]), float(start_world[2]))
            if start_world is not None
            else None
        )
        self._end_world = (
            (float(end_world[0]), float(end_world[1]), float(end_world[2]))
            if end_world is not None
            else None
        )
        self._last_sent_ms = 0

    def clear_route_endpoints(self) -> None:
        self._start_world = None
        self._end_world = None
        self._last_sent_ms = 0
        self._dispatch_if_empty()

    def _dispatch_if_empty(self) -> None:
        """Emit one empty overlay if every channel is now empty.

        ``_on_update`` early-returns as soon as all channels are empty,
        which means the web overlay would otherwise retain the last
        non-empty dispatch. This method guarantees the client sees the
        cleared state immediately.
        """
        if (
            not self._waypoints
            and not self._osm_segment
            and self._pin_marker_world is None
            and self._start_world is None
            and self._end_world is None
        ):
            self._dispatch_overlay([], [], None, None, None)

    def set_osm_segment(self, points_3d: List[Vec3]) -> None:
        """Store an auxiliary polyline (OSM bridge) to project alongside the main route.

        The points are NOT RDP-simplified — OSM node spacing is already
        sparse (5-20 m), and dropping nodes would visibly flatten bends
        on the bird-eye map. Caller is responsible for appending the
        final click location when anchoring the visible tail.
        """
        if not points_3d:
            self._osm_segment = []
            return
        self._osm_segment = list(points_3d)
        self._last_sent_ms = 0

    def clear_osm_segment(self) -> None:
        self._osm_segment = []
        self._last_sent_ms = 0
        self._dispatch_if_empty()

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

            self._waypoints = points_3d
            self._last_sent_ms = 0
        except Exception as e:
            print(f"[bird_eye_route] on_route_computed error: {e}")
            self._waypoints = []

    def clear_route(self):
        self._waypoints = []
        self._last_sent_ms = 0
        # Do NOT wipe `_osm_segment` / `_pin_marker_world` / route endpoints
        # here — they have independent lifetimes (the pin sheet may still
        # be open after a navmesh route was cancelled). Cleared explicitly
        # via ``clear_osm_segment`` / ``clear_pin_marker`` /
        # ``clear_route_endpoints``.
        self._dispatch_overlay([], [], None, None, None)

    def _on_update(self, _event):
        if (
            not self._waypoints
            and not self._osm_segment
            and self._pin_marker_world is None
            and self._start_world is None
            and self._end_world is None
        ):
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

        def _project_single(world: Optional[Vec3]) -> Optional[dict]:
            if world is None:
                return None
            proj = self._project_waypoints([world])
            return proj[0] if proj else None

        try:
            main_proj = self._project_waypoints(self._waypoints) if self._waypoints else []
            osm_proj = self._project_waypoints(self._osm_segment) if self._osm_segment else []
            pin_proj = _project_single(self._pin_marker_world)
            start_proj = _project_single(self._start_world)
            end_proj = _project_single(self._end_world)
            self._dispatch_overlay(
                main_proj or [],
                osm_proj or [],
                pin_proj,
                start_proj,
                end_proj,
            )
        except Exception:
            pass

    def _project_waypoints(self, source: Optional[List[Vec3]] = None) -> Optional[list]:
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

        points = source if source is not None else self._waypoints

        result = []
        for wp in points:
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
    def _dispatch_overlay(
        points: list,
        osm_points: Optional[list] = None,
        pin_marker: Optional[dict] = None,
        start_marker: Optional[dict] = None,
        end_marker: Optional[dict] = None,
    ):
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2
            res = BirdEyeRouteProjector._get_resolution()
            viewport = {"width": res[0], "height": res[1]} if res else None
            payload = {
                "points": points,
                "viewport": viewport,
            }
            if osm_points:
                payload["osmPoints"] = osm_points
            if pin_marker is not None:
                payload["pinMarker"] = pin_marker
            if start_marker is not None:
                payload["startMarker"] = start_marker
            if end_marker is not None:
                payload["endMarker"] = end_marker
            dispatch_to_events2("birdEyeRouteOverlay", payload)
        except Exception:
            pass
