"""XZ polyline walker for people agents. No AnimGraph."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .constants import (
    ARRIVE_THRESHOLD_CM,
    SFM_LOOKAHEAD_CM,
    SFM_YAW_FROM_VELOCITY_CM_S,
    TURN_RATE_DEG_S,
    WALK_SPEED_CM_S,
)


Vec3 = Tuple[float, float, float]


class WalkMover:
    """Slide along NavMesh waypoints. Returns (translate, yaw_deg) or None when idle."""

    def __init__(self) -> None:
        self._waypoints: List[Vec3] = []
        self._wp_idx = 0
        self._active = False
        self._initialized = False
        self._lock_ground = False
        self._pos_x = 0.0
        self._pos_z = 0.0
        self._height_offset = 0.0
        self._yaw = 0.0

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def yaw(self) -> float:
        return self._yaw

    def set_waypoints(self, waypoints: List[Vec3], yaw: float, *, lock_ground: bool = False) -> None:
        if len(waypoints) < 2:
            self._active = False
            return
        self._waypoints = list(waypoints)
        self._wp_idx = 0
        self._initialized = False
        self._lock_ground = bool(lock_ground)
        self._active = True
        self._yaw = yaw

    def stop(self) -> None:
        self._active = False
        self._waypoints = []
        self._initialized = False
        self._lock_ground = False

    def ensure_initialized(self, current: Vec3) -> None:
        if not self._active or not self._waypoints or self._initialized:
            return
        self._pos_x = current[0]
        self._pos_z = current[2]
        if self._lock_ground:
            self._height_offset = 0.0
            self._pos_x = self._waypoints[0][0]
            self._pos_z = self._waypoints[0][2]
        else:
            self._height_offset = current[1] - self._waypoints[0][1]
        self._initialized = True

    def consume_arrived(self) -> None:
        """Advance past vertices the agent has gone by, even when offset from the polyline."""
        if not self._active or not self._waypoints:
            return
        px, pz = self._pos_x, self._pos_z
        while self._wp_idx < len(self._waypoints) - 1:
            a = self._waypoints[self._wp_idx]
            b = self._waypoints[self._wp_idx + 1]
            abx = b[0] - a[0]
            abz = b[2] - a[2]
            ab2 = abx * abx + abz * abz
            if ab2 < 1e-8:
                self._wp_idx += 1
                continue
            t = ((px - a[0]) * abx + (pz - a[2]) * abz) / ab2
            if t >= 1.0 or self._dist_xz((px, 0.0, pz), a) <= ARRIVE_THRESHOLD_CM:
                self._wp_idx += 1
                continue
            break
        last = self._waypoints[-1]
        if self._wp_idx >= len(self._waypoints) - 1 and self._dist_xz((px, 0.0, pz), last) <= ARRIVE_THRESHOLD_CM:
            self._wp_idx = len(self._waypoints)
            self._active = False

    def _path_foot(self) -> Optional[Tuple[int, float, float]]:
        """Current segment index and the closest point on that segment."""
        if not self._active or not self._waypoints:
            return None
        idx = min(self._wp_idx, len(self._waypoints) - 1)
        if idx >= len(self._waypoints) - 1:
            wp = self._waypoints[idx]
            return idx, float(wp[0]), float(wp[2])
        a = self._waypoints[idx]
        b = self._waypoints[idx + 1]
        abx = b[0] - a[0]
        abz = b[2] - a[2]
        ab2 = abx * abx + abz * abz
        if ab2 < 1e-8:
            return idx, float(a[0]), float(a[2])
        t = ((self._pos_x - a[0]) * abx + (self._pos_z - a[2]) * abz) / ab2
        t = max(0.0, min(1.0, t))
        return idx, float(a[0] + t * abx), float(a[2] + t * abz)

    def peek_goal_xz(self) -> Optional[Tuple[float, float]]:
        """Next polyline target without consuming waypoints (SFM desired velocity)."""
        if not self._active or not self._waypoints:
            return None
        look = self.peek_lookahead_xz(ARRIVE_THRESHOLD_CM)
        if look is not None:
            return look
        wp = self._waypoints[min(self._wp_idx, len(self._waypoints) - 1)]
        return float(wp[0]), float(wp[2])

    def peek_lookahead_xz(self, min_cm: float) -> Optional[Tuple[float, float]]:
        """A point at least min_cm along the remaining polyline from the on-path foot."""
        foot = self._path_foot()
        if foot is None:
            return None
        idx, px, pz = foot
        acc = 0.0
        last_x, last_z = px, pz
        for i in range(idx + 1, len(self._waypoints)):
            wp = self._waypoints[i]
            acc += self._dist_xz((px, 0.0, pz), wp)
            px, pz = wp[0], wp[2]
            last_x, last_z = px, pz
            if acc >= min_cm:
                break
        if acc < 1e-4:
            wp = self._waypoints[min(idx, len(self._waypoints) - 1)]
            return float(wp[0]), float(wp[2])
        return float(last_x), float(last_z)

    def peek_tangent_xz(self, min_cm: float) -> Optional[Tuple[float, float]]:
        """Corridor heading along the polyline (not the vector from an off-path pose to a vertex)."""
        foot = self._path_foot()
        look = self.peek_lookahead_xz(min_cm)
        if foot is None or look is None:
            return None
        dx = look[0] - foot[1]
        dz = look[1] - foot[2]
        if abs(dx) <= 1e-4 and abs(dz) <= 1e-4:
            return None
        return float(dx), float(dz)

    def remaining_cm(self) -> float:
        foot = self._path_foot()
        if foot is None:
            return 0.0
        idx, px, pz = foot
        acc = 0.0
        for i in range(idx + 1, len(self._waypoints)):
            wp = self._waypoints[i]
            acc += self._dist_xz((px, 0.0, pz), wp)
            px, pz = wp[0], wp[2]
        return acc

    def path_offset_cm(self) -> float:
        foot = self._path_foot()
        if foot is None:
            return 0.0
        return math.hypot(self._pos_x - foot[1], self._pos_z - foot[2])

    def destination(self) -> Optional[Vec3]:
        if not self._waypoints:
            return None
        return self._waypoints[-1]

    @property
    def wp_idx(self) -> int:
        return self._wp_idx

    @property
    def waypoint_count(self) -> int:
        return len(self._waypoints)

    def next_goal_xz(self) -> Optional[Tuple[float, float]]:
        self.consume_arrived()
        if not self._active or not self._waypoints:
            return None
        wp = self._waypoints[min(self._wp_idx, len(self._waypoints) - 1)]
        return float(wp[0]), float(wp[2])

    def finish_pose(self) -> Optional[Tuple[Vec3, float]]:
        if not self._waypoints:
            return None
        last = self._waypoints[-1]
        return (last[0], last[1] + self._height_offset, last[2]), self._yaw

    def sync_xz(self, x: float, z: float) -> None:
        self._pos_x = float(x)
        self._pos_z = float(z)

    def _apply_yaw(self, dt: float, look_x: float, look_z: float) -> None:
        if abs(look_x) <= 1e-4 and abs(look_z) <= 1e-4:
            return
        # Isaac people face local +Z after the -90° X up-axis op.
        target_yaw = math.degrees(math.atan2(look_x, look_z))
        delta = (target_yaw - self._yaw + 180.0) % 360.0 - 180.0
        max_step = TURN_RATE_DEG_S * dt
        if abs(delta) > max_step:
            delta = max_step if delta > 0.0 else -max_step
        self._yaw += delta

    def _posed(self, pos_x: float, pos_z: float) -> Tuple[Vec3, float]:
        h_idx = min(self._wp_idx, len(self._waypoints) - 1)
        new_y = self._waypoints[h_idx][1] + self._height_offset
        return (pos_x, new_y, pos_z), self._yaw

    def update_steered(
        self, dt: float, current: Vec3, vel_x: float, vel_z: float
    ) -> Optional[Tuple[Vec3, float]]:
        """Advance by a steered XZ velocity. Progresses the polyline without snapping onto it."""
        if not self._active or not self._waypoints:
            return None
        self.ensure_initialized(current)
        self.consume_arrived()
        if not self._active:
            return self.finish_pose()

        pos_x = self._pos_x + vel_x * dt
        pos_z = self._pos_z + vel_z * dt
        self._pos_x = pos_x
        self._pos_z = pos_z
        self.consume_arrived()
        if not self._active:
            return self.finish_pose()

        tangent = self.peek_tangent_xz(max(SFM_LOOKAHEAD_CM, ARRIVE_THRESHOLD_CM))
        speed = math.hypot(vel_x, vel_z)
        if tangent is not None:
            tx, tz = tangent
            if speed >= SFM_YAW_FROM_VELOCITY_CM_S:
                tlen = math.hypot(tx, tz)
                if tlen > 1e-6 and (vel_x * tx + vel_z * tz) / (speed * tlen) >= 0.45:
                    self._apply_yaw(dt, vel_x, vel_z)
                else:
                    self._apply_yaw(dt, tx, tz)
            else:
                self._apply_yaw(dt, tx, tz)
        else:
            look = self._waypoints[min(self._wp_idx, len(self._waypoints) - 1)]
            self._apply_yaw(dt, look[0] - pos_x, look[2] - pos_z)
        return self._posed(pos_x, pos_z)

    @staticmethod
    def _dist_xz(a: Vec3, b: Vec3) -> float:
        dx = a[0] - b[0]
        dz = a[2] - b[2]
        return math.sqrt(dx * dx + dz * dz)

    def update(self, dt: float, current: Vec3) -> Optional[Tuple[Vec3, float]]:
        if not self._active or not self._waypoints:
            return None

        if not self._initialized:
            self._pos_x = current[0]
            self._pos_z = current[2]
            if self._lock_ground:
                self._height_offset = 0.0
                self._pos_x = self._waypoints[0][0]
                self._pos_z = self._waypoints[0][2]
            else:
                self._height_offset = current[1] - self._waypoints[0][1]
            self._initialized = True

        idx = self._wp_idx
        pos_x = self._pos_x
        pos_z = self._pos_z

        if idx < len(self._waypoints) and self._dist_xz(
            (pos_x, 0.0, pos_z), self._waypoints[idx]
        ) <= ARRIVE_THRESHOLD_CM:
            pos_x = self._waypoints[idx][0]
            pos_z = self._waypoints[idx][2]
            idx += 1

        if idx >= len(self._waypoints):
            self._active = False
            last = self._waypoints[-1]
            return (last[0], last[1] + self._height_offset, last[2]), self._yaw

        budget = WALK_SPEED_CM_S * dt
        while budget > 1e-6 and idx < len(self._waypoints):
            tgt = self._waypoints[idx]
            seg_dx = tgt[0] - pos_x
            seg_dz = tgt[2] - pos_z
            seg_len = math.sqrt(seg_dx * seg_dx + seg_dz * seg_dz)
            if seg_len < 1e-6:
                idx += 1
                continue
            if budget >= seg_len:
                pos_x = tgt[0]
                pos_z = tgt[2]
                budget -= seg_len
                idx += 1
            else:
                t = budget / seg_len
                pos_x += seg_dx * t
                pos_z += seg_dz * t
                budget = 0.0

        self._wp_idx = idx
        self._pos_x = pos_x
        self._pos_z = pos_z

        h_idx = min(idx, len(self._waypoints) - 1)
        new_y = self._waypoints[h_idx][1] + self._height_offset

        look = self._waypoints[min(idx, len(self._waypoints) - 1)]
        la_x = look[0] - pos_x
        la_z = look[2] - pos_z
        if abs(la_x) > 1e-4 or abs(la_z) > 1e-4:
            # Isaac people face local +Z after the -90° X up-axis op.
            target_yaw = math.degrees(math.atan2(la_x, la_z))
            delta = (target_yaw - self._yaw + 180.0) % 360.0 - 180.0
            max_step = TURN_RATE_DEG_S * dt
            if abs(delta) > max_step:
                delta = max_step if delta > 0.0 else -max_step
            self._yaw += delta

        if idx >= len(self._waypoints):
            self._active = False

        return (pos_x, new_y, pos_z), self._yaw
