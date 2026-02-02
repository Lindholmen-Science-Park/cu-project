from __future__ import annotations

import math
import time
from typing import Any, Callable, Dict, List, Tuple


class PointClickAutoMover:
    """
    Point&click waypoint follower (player only).

    - Consumes normalized `navigationStateSet` + `navmeshRouteWaypoints` payloads from the orchestrator.
    - On update(dt), smoothly turns camera yaw toward the next waypoint and moves via CCT.set_move().
    """

    def __init__(
        self,
        *,
        route_id: str = "player",
        arrive_threshold: float = 120.0,
        turn_rate_deg_per_s: float = 140.0,
        get_stage: Callable[[], Any],
        get_player_path: Callable[[], str],
        get_camera_path: Callable[[], str],
        get_cct: Callable[[], Any],
        get_speed_multiplier: Callable[[], float],
        get_movement_controller: Callable[[], Any],
        set_manual_input_enabled: Callable[[bool], None],
        drive_set_move: Callable[..., bool],
    ):
        self._enabled = False  # pointClick mode
        self._auto_move = False
        self._active = False
        self._route_id = route_id
        self._arrive_threshold = float(arrive_threshold)
        self._turn_rate = float(turn_rate_deg_per_s)

        self._get_stage = get_stage
        self._get_player_path = get_player_path
        self._get_camera_path = get_camera_path
        self._get_cct = get_cct
        self._get_speed_multiplier = get_speed_multiplier
        self._get_movement_controller = get_movement_controller
        self._set_manual_input_enabled = set_manual_input_enabled
        self._drive_set_move = drive_set_move

        self._waypoints: List[Tuple[float, float, float]] = []
        self._wp_idx = 0
        self._last_updated_ms = int(time.time() * 1000)

    def start(self) -> None:
        # Subscription ownership is in NavigationOrchestratorService.
        return

    def stop(self) -> None:
        self._active = False
        self._waypoints = []
        self._wp_idx = 0
        # Do NOT force-enable manual input here; that is controlled by navigation state / UI.

    def shutdown(self) -> None:
        self.stop()

    def on_navigation_state(self, payload: Dict[str, Any]) -> None:
        """
        Consume normalized `navigationStateSet` payload from orchestrator.
        Keys used: movementMode, autoMove, routeId.
        """
        try:
            if "movementMode" in payload:
                self._enabled = (str(payload.get("movementMode") or "") == "pointClick")
                if not self._enabled:
                    self.stop()
            if "autoMove" in payload:
                self._auto_move = bool(payload.get("autoMove"))
                if not self._auto_move:
                    self.stop()
            if "routeId" in payload:
                rid = str(payload.get("routeId") or "").strip()
                if rid:
                    self._route_id = rid
            self._last_updated_ms = int(time.time() * 1000)
        except Exception:
            pass

    def on_route_waypoints(self, payload: Dict[str, Any]) -> None:
        """
        Consume normalized `navmeshRouteWaypoints` payload from orchestrator.
        Expected payload: { routeId, success, points } where points is list of vec3.
        """
        try:
            rid = str(payload.get("routeId") or "")
            if rid != str(self._route_id):
                return
            if not bool(payload.get("success", False)):
                return
            pts = payload.get("points")
            if not isinstance(pts, list) or len(pts) < 2:
                return
            waypoints: List[Tuple[float, float, float]] = []
            for p in pts:
                if isinstance(p, (list, tuple)) and len(p) >= 3:
                    waypoints.append((float(p[0]), float(p[1]), float(p[2])))
            if len(waypoints) < 2:
                return
            self._waypoints = waypoints
            self._wp_idx = 0
            if self._enabled and self._auto_move:
                self._active = True
                # Do NOT disable manual input; point&click auto-move should coexist with WASD.
        except Exception:
            pass

    def is_active(self) -> bool:
        return bool(self._active)

    def should_block_manual_input(self) -> bool:
        """Block only while an auto-move path is actively running (non-idle)."""
        try:
            return bool(self._active and self._waypoints and (int(self._wp_idx) < len(self._waypoints)))
        except Exception:
            return bool(self._active)

    def update(self, dt: float) -> bool:
        if not self._active or not self._waypoints:
            return False
        try:
            stage = self._get_stage()
            if not stage:
                return True

            from pxr import UsdGeom, Gf, Usd

            player_path = self._get_player_path() or "/World/PlayerCharacter"
            player_prim = stage.GetPrimAtPath(str(player_path))
            if not (player_prim and player_prim.IsValid()):
                return True

            xf = UsdGeom.Xformable(player_prim)
            m = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            pos = m.ExtractTranslation() if hasattr(m, "ExtractTranslation") else Gf.Vec3d(m[3][0], m[3][1], m[3][2])
            cur = (float(pos[0]), float(pos[1]), float(pos[2]))

            def dist_xz(a, b):
                dx = a[0] - b[0]
                dz = a[2] - b[2]
                return (dx * dx + dz * dz) ** 0.5

            idx = int(self._wp_idx)
            while idx < len(self._waypoints) and dist_xz(cur, self._waypoints[idx]) <= float(self._arrive_threshold):
                idx += 1
            self._wp_idx = idx

            if idx >= len(self._waypoints):
                self.stop()
                return True

            tgt = self._waypoints[idx]
            dx = float(tgt[0] - cur[0])
            dz = float(tgt[2] - cur[2])
            mag = (dx * dx + dz * dz) ** 0.5
            if mag < 1e-6:
                return True
            dir_x = dx / mag
            dir_z = dz / mag

            desired_yaw = math.degrees(math.atan2(-dir_x, dir_z))

            # Read current yaw/pitch from movement controller, fallback to camera prim
            cur_yaw = 0.0
            cur_pitch = 0.0
            mc = self._get_movement_controller()
            try:
                if mc is not None:
                    if hasattr(mc, "get_view_angles"):
                        cur_yaw, cur_pitch = mc.get_view_angles()
                        cur_yaw = float(cur_yaw)
                        cur_pitch = float(cur_pitch)
                    elif hasattr(mc, "_yaw"):
                        cur_yaw = float(getattr(mc, "_yaw", 0.0))
                        cur_pitch = float(getattr(mc, "_pitch", 0.0)) if hasattr(mc, "_pitch") else 0.0
            except Exception:
                pass

            cam_path = self._get_camera_path() or f"{player_path}/first_person_camera"
            cam_prim = stage.GetPrimAtPath(str(cam_path))
            if cam_prim and cam_prim.IsValid():
                try:
                    cam_xf = UsdGeom.Xformable(cam_prim)
                    rot_op = cam_xf.GetRotateXYZOp()
                    if rot_op:
                        rot = rot_op.Get()
                        cur_pitch = float(rot[0])
                        if abs(cur_yaw) < 1e-6:
                            cur_yaw = float(rot[1])
                except Exception:
                    pass

            def wrap_deg(a):
                while a > 180.0:
                    a -= 360.0
                while a < -180.0:
                    a += 360.0
                return a

            yaw_err = wrap_deg(desired_yaw - cur_yaw)
            max_step = float(self._turn_rate) * float(dt)
            step = max(-max_step, min(max_step, yaw_err))
            new_yaw = cur_yaw + step

            # Apply yaw to camera and keep movement controller state aligned
            try:
                if mc is not None:
                    try:
                        if hasattr(mc, "set_view_angles"):
                            mc.set_view_angles(float(new_yaw), None)
                        else:
                            setattr(mc, "_yaw", float(new_yaw))
                    except Exception:
                        pass
            except Exception:
                pass

            try:
                if cam_prim and cam_prim.IsValid():
                    cam_xf = UsdGeom.Xformable(cam_prim)
                    rot_op = cam_xf.GetRotateXYZOp()
                    if not rot_op:
                        rot_op = cam_xf.AddRotateXYZOp()
                    rot_op.Set(Gf.Vec3d(float(cur_pitch), float(new_yaw), 0.0))
            except Exception:
                pass

            # Basis from yaw (same mapping as bird-eye)
            yaw_rad = math.radians(new_yaw)
            forward_dir = (-math.sin(yaw_rad), 0.0, math.cos(yaw_rad))
            right_dir = (-math.cos(yaw_rad), 0.0, -math.sin(yaw_rad))
            f = (dir_x * forward_dir[0]) + (dir_z * forward_dir[2])
            r = (dir_x * right_dir[0]) + (dir_z * right_dir[2])
            f = max(-1.0, min(1.0, float(f)))
            r = max(-1.0, min(1.0, float(r)))

            cct = self._get_cct()
            if not cct:
                return True

            self._drive_set_move(
                cct=cct,
                cct_path=str(player_path),
                dt=float(dt),
                forward=float(f),
                right=float(r),
                speed_multiplier=float(self._get_speed_multiplier() or 1.0),
            )
            return True
        except Exception:
            return True

