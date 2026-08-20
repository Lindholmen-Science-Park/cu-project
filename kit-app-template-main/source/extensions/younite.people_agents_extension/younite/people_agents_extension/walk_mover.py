"""XZ polyline walker for people agents. No AnimGraph."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .constants import ARRIVE_THRESHOLD_CM, TURN_RATE_DEG_S, WALK_SPEED_CM_S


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
