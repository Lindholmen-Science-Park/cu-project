from __future__ import annotations

import math
import time
from typing import Any, Callable, Dict, List, Optional, Tuple


class PointClickAutoMover:
    """
    Point&click waypoint follower (player only).

    - Consumes normalized `navigationStateSet` + `navmeshRouteWaypoints` payloads from the orchestrator.
    - On update(dt), walks along the navmesh polyline and smoothly rotates camera yaw via look-ahead.

    Anti-jitter features:
      1. Look-ahead direction (camera aims further along the path, not just the next point)
      2. Exponential smoothing on camera target yaw (low-pass filter)
    """

    # --- Tuning constants (class-level so they're easy to tweak) ---
    LOOK_AHEAD_DIST: float = 800.0      # How far ahead to aim the camera (stage units)
    YAW_SMOOTH_FACTOR: float = 0.08     # Exponential smoothing alpha (0 = no change, 1 = instant)

    def __init__(
        self,
        *,
        route_id: str = "player",
        arrive_threshold: float = 50.0,
        turn_rate_deg_per_s: float = 140.0,
        get_stage: Callable[[], Any],
        get_player_path: Callable[[], str],
        get_camera_path: Callable[[], str],
        get_speed_multiplier: Callable[[], float],
        get_movement_controller: Callable[[], Any],
        get_touch_look: Optional[Callable[[], Any]] = None,
        on_complete: Optional[Callable[[str, str], None]] = None,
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
        self._get_speed_multiplier = get_speed_multiplier
        self._get_movement_controller = get_movement_controller
        self._get_touch_look = get_touch_look
        self._on_complete = on_complete

        self._waypoints: List[Tuple[float, float, float]] = []
        self._wp_idx = 0
        self._last_updated_ms = int(time.time() * 1000)
        self._smoothed_yaw: float | None = None
        self._user_looking: bool = False  # True while user is swiping the camera

    def start(self) -> None:
        # Subscription ownership is in NavigationOrchestratorService.
        return

    def stop(self, *, _reason: str = "cancelled") -> None:
        was_active = self._active
        rid = self._route_id
        self._active = False
        self._waypoints = []
        self._wp_idx = 0
        self._smoothed_yaw = None
        # Do NOT force-enable manual input here; that is controlled by navigation state / UI.
        if was_active and self._on_complete:
            try:
                self._on_complete(rid, _reason)
            except Exception:
                pass

    def shutdown(self) -> None:
        self._on_complete = None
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
                err = str(payload.get("error") or "")
                # Remaining polyline distance < threshold (see navmesh route periodic measure);
                # not the same as reaching the last navmesh vertex — seat snap must still run.
                if err == "lightweight_arrival":
                    self.stop(_reason="arrived")
                else:
                    # Failed click, recalculating, manual stop ("stopped"), etc.
                    self.stop(_reason="route_failed")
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
            self._smoothed_yaw = None  # reset smoothing for new path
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

    # ------------------------------------------------------------------
    # Helpers used by update()
    # ------------------------------------------------------------------

    @staticmethod
    def _dist_xz(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
        dx = a[0] - b[0]
        dz = a[2] - b[2]
        return math.sqrt(dx * dx + dz * dz)

    def _look_ahead_direction(
        self,
        cur: Tuple[float, float, float],
        start_idx: int,
    ) -> Tuple[float, float]:
        """
        Compute a smooth look-ahead direction (XZ) by walking *LOOK_AHEAD_DIST*
        along the remaining path from the player's current position.

        Returns (dir_x, dir_z) — a unit vector on the XZ plane, or the
        direction to the immediate waypoint if the path is too short.
        """
        wps = self._waypoints
        budget = self.LOOK_AHEAD_DIST
        # Start from current position toward the first upcoming waypoint
        prev = cur
        target = wps[start_idx]
        for i in range(start_idx, len(wps)):
            seg_len = self._dist_xz(prev, wps[i])
            if seg_len <= 1e-6:
                prev = wps[i]
                continue
            if budget <= seg_len:
                # Interpolate within this segment
                t = budget / seg_len
                target = (
                    prev[0] + (wps[i][0] - prev[0]) * t,
                    prev[1] + (wps[i][1] - prev[1]) * t,
                    prev[2] + (wps[i][2] - prev[2]) * t,
                )
                break
            budget -= seg_len
            prev = wps[i]
            target = wps[i]

        dx = target[0] - cur[0]
        dz = target[2] - cur[2]
        mag = math.sqrt(dx * dx + dz * dz)
        if mag < 1e-6:
            return 0.0, -1.0
        return dx / mag, dz / mag

    # ------------------------------------------------------------------
    # Main per-frame update
    # ------------------------------------------------------------------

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

            # --- Consume movement budget across multiple waypoints ---
            # NavMesh paths can have many closely-spaced points.  Instead of
            # advancing one waypoint per frame (which caps speed at
            # waypoint_spacing * fps), we walk along the polyline consuming
            # the full distance budget for this frame.

            idx = int(self._wp_idx)
            pos_x, pos_z = cur[0], cur[2]

            # Advance past the current target if we've reached it (one at a
            # time to avoid cutting corners through walls).  Snap to the
            # reached waypoint so the budget walk starts ON the polyline
            # instead of taking a straight-line shortcut through geometry.
            if idx < len(self._waypoints) and self._dist_xz(cur, self._waypoints[idx]) <= float(self._arrive_threshold):
                pos_x = self._waypoints[idx][0]
                pos_z = self._waypoints[idx][2]
                idx += 1
            if idx >= len(self._waypoints):
                # Move prim to the reached polyline end before on_complete; otherwise we can
                # "arrive" within threshold while the player is still short (especially on
                # the final segment), and the seat snap fights stale transforms.
                if self._waypoints:
                    lw = self._waypoints[-1]
                    tr_op = xf.GetTranslateOp()
                    if not tr_op:
                        tr_op = xf.AddTranslateOp()
                    tr_op.Set(Gf.Vec3d(float(pos_x), float(lw[1]), float(pos_z)))
                self.stop(_reason="arrived")
                return True

            move_speed = 300.0 * float(self._get_speed_multiplier() or 1.0)
            budget = float(move_speed) * float(dt)

            # Walk along the polyline, consuming budget segment by segment
            while budget > 1e-6 and idx < len(self._waypoints):
                tgt = self._waypoints[idx]
                seg_dx = tgt[0] - pos_x
                seg_dz = tgt[2] - pos_z
                seg_len = math.sqrt(seg_dx * seg_dx + seg_dz * seg_dz)

                if seg_len < 1e-6:
                    # Already at this waypoint, advance
                    idx += 1
                    continue

                if budget >= seg_len:
                    # Can reach this waypoint — consume it and move on
                    pos_x = tgt[0]
                    pos_z = tgt[2]
                    budget -= seg_len
                    idx += 1
                else:
                    # Partial segment — move as far as budget allows
                    t = budget / seg_len
                    pos_x += seg_dx * t
                    pos_z += seg_dz * t
                    budget = 0.0

            self._wp_idx = idx

            if idx >= len(self._waypoints):
                # Arrived at final waypoint. Do not apply tr_op.Set below: on_complete
                # (e.g. seat_nav) snaps to lookup/teleport XYZ; polyline last point
                # differs by approach and would overwrite that snap.
                self.stop(_reason="arrived")
                return True

            # Determine the current target waypoint for height and camera
            cam_target_idx = min(idx, len(self._waypoints) - 1)
            tgt = self._waypoints[cam_target_idx]
            new_y = float(tgt[1])

            # --- Camera yaw: look-ahead + exponential smoothing ---
            # If the user is swiping (hold+drag), let them control the camera
            # freely.  When the swipe ends, smoothly transition back to the
            # path's look-ahead direction.
            touch_active = False
            try:
                tl = self._get_touch_look() if self._get_touch_look else None
                if tl and hasattr(tl, "is_active"):
                    touch_active = bool(tl.is_active())
            except Exception:
                pass

            if touch_active:
                # User is swiping — mark that we need to re-acquire the
                # heading smoothly once the swipe ends.
                self._user_looking = True
            else:
                try:
                    cam_path = self._get_camera_path()
                    cam_prim = stage.GetPrimAtPath(str(cam_path)) if cam_path else None
                    if cam_prim and cam_prim.IsValid():
                        cam_xf = UsdGeom.Xformable(cam_prim)
                        rot_op = cam_xf.GetRotateXYZOp() or cam_xf.AddRotateXYZOp()
                        cur_rot = rot_op.Get() or Gf.Vec3d(0.0, 0.0, 0.0)
                        cur_pitch = float(cur_rot[0])
                        cur_yaw = float(cur_rot[1])
                        cur_roll = float(cur_rot[2])

                        # If user just released a swipe, re-seed the smoother
                        # from wherever the camera is now so the transition is
                        # gradual, not a snap.
                        if self._user_looking:
                            self._smoothed_yaw = None
                            self._user_looking = False

                        # Resolve parent (capsule) yaw so target is in camera-local space.
                        parent_yaw = 0.0
                        try:
                            _p_rot = xf.GetRotateXYZOp()
                            if _p_rot and _p_rot.Get():
                                parent_yaw = float(_p_rot.Get()[1])
                            else:
                                _p_rot = xf.GetRotateYXZOp()
                                if _p_rot and _p_rot.Get():
                                    parent_yaw = float(_p_rot.Get()[0])
                        except Exception:
                            pass

                        # Look-ahead: aim at a point further along the path
                        new_cur = (pos_x, new_y, pos_z)
                        la_x, la_z = self._look_ahead_direction(new_cur, cam_target_idx)

                        # World-space yaw toward look-ahead point, converted to camera-local.
                        raw_target_yaw = math.degrees(math.atan2(-la_x, -la_z)) - parent_yaw

                        # Exponential smoothing (low-pass filter) on the target yaw.
                        # Seed from the look-ahead direction so the camera
                        # immediately begins turning toward the route (matches
                        # the concurrent face-direction turn on path start).
                        # Rate limiting below keeps the transition smooth.
                        if self._smoothed_yaw is None:
                            self._smoothed_yaw = raw_target_yaw
                        else:
                            sm_delta = (raw_target_yaw - self._smoothed_yaw + 180.0) % 360.0 - 180.0
                            self._smoothed_yaw += sm_delta * self.YAW_SMOOTH_FACTOR

                        target_yaw = self._smoothed_yaw

                        # Rate-limited rotation toward the smoothed target
                        delta = (target_yaw - cur_yaw + 180.0) % 360.0 - 180.0
                        max_step = float(self._turn_rate) * float(dt)
                        if abs(delta) > max_step:
                            delta = max_step if delta > 0.0 else -max_step
                        new_yaw = cur_yaw + delta
                        rot_op.Set(Gf.Vec3d(cur_pitch, float(new_yaw), cur_roll))

                        mc = self._get_movement_controller()
                        if mc and hasattr(mc, "set_view_angles"):
                            try:
                                mc.set_view_angles(float(new_yaw), cur_pitch)
                            except Exception:
                                pass
                except Exception:
                    pass

            # Apply final position
            tr_op = xf.GetTranslateOp()
            if not tr_op:
                tr_op = xf.AddTranslateOp()
            tr_op.Set(Gf.Vec3d(float(pos_x), float(new_y), float(pos_z)))
            return True
        except Exception:
            return True

