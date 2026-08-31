"""Crowd-sim path sampling: walk past the player on the same NavMesh floor."""
from __future__ import annotations

import math
import random
from typing import List, Optional, Tuple

from .constants import (
    SIM_ALONG_MAX_M,
    SIM_ALONG_MIN_M,
    SIM_CLEARANCE_MAX_M,
    SIM_CLEARANCE_MIN_M,
    SIM_FLOOR_Y_MAX_M,
    SIM_MIN_PATH_M,
    SIM_SNAP_TRIES,
    SIM_SNAP_XZ_MAX_M,
)
from .spawn_service import shortest_navmesh, snap_navmesh
from .walk_mover import Vec3


def floor_snap_limits(scale: float) -> Tuple[float, float]:
    """Return (max_dy, max_xz) in stage units for same-floor snaps."""
    return SIM_FLOOR_Y_MAX_M * scale, SIM_SNAP_XZ_MAX_M * scale


def path_clearance_xz(path: List[Vec3], origin: Vec3) -> float:
    """Closest XZ distance from origin to any segment of the polyline."""
    px, pz = float(origin[0]), float(origin[2])
    best = 1e9
    for i in range(len(path) - 1):
        ax, az = path[i][0], path[i][2]
        bx, bz = path[i + 1][0], path[i + 1][2]
        abx, abz = bx - ax, bz - az
        ab2 = abx * abx + abz * abz
        if ab2 < 1e-8:
            dx, dz = px - ax, pz - az
            dist = math.sqrt(dx * dx + dz * dz)
        else:
            t = max(0.0, min(1.0, ((px - ax) * abx + (pz - az) * abz) / ab2))
            qx, qz = ax + abx * t, az + abz * t
            dx, dz = px - qx, pz - qz
            dist = math.sqrt(dx * dx + dz * dz)
        if dist < best:
            best = dist
    return best


def sample_near_player_path(
    origin: Vec3,
    forward_xz: Tuple[float, float],
    scale: float,
    mesh,
) -> Optional[List[Vec3]]:
    """NavMesh lane past the player (beside or in front). SFM owns the last metre."""
    import carb

    max_dy, max_xz = floor_snap_limits(scale)
    min_path_sq = (SIM_MIN_PATH_M * scale) ** 2
    clearance_min = SIM_CLEARANCE_MIN_M * scale
    floor = snap_navmesh(
        mesh,
        carb.Float3(float(origin[0]), float(origin[1]), float(origin[2])),
        max_dy=max_dy,
        max_xz=max_xz,
    )
    if floor is None:
        return None
    fx, fz = forward_xz
    rx, rz = fz, -fx
    floor_y = float(floor.y)
    ox, oz = float(floor.x), float(floor.z)
    for _ in range(SIM_SNAP_TRIES):
        along_a = random.uniform(SIM_ALONG_MIN_M, SIM_ALONG_MAX_M) * scale
        along_b = random.uniform(SIM_ALONG_MIN_M, SIM_ALONG_MAX_M) * scale
        miss = random.uniform(SIM_CLEARANCE_MIN_M, SIM_CLEARANCE_MAX_M) * scale
        if random.random() < 0.5:
            hx, hz, px, pz = fx, fz, rx, rz
        else:
            hx, hz, px, pz = rx, rz, fx, fz
        if random.random() < 0.5:
            px, pz = -px, -pz
        if random.random() < 0.5:
            hx, hz = -hx, -hz
        start = snap_navmesh(
            mesh,
            carb.Float3(ox + px * miss - hx * along_a, floor_y, oz + pz * miss - hz * along_a),
            floor_y=floor_y,
            max_dy=max_dy,
            max_xz=max_xz,
        )
        end = snap_navmesh(
            mesh,
            carb.Float3(ox + px * miss + hx * along_b, floor_y, oz + pz * miss + hz * along_b),
            floor_y=floor_y,
            max_dy=max_dy,
            max_xz=max_xz,
        )
        if start is None or end is None:
            continue
        path = shortest_navmesh(mesh, start, end)
        if not path:
            continue
        dx = path[-1][0] - path[0][0]
        dz = path[-1][2] - path[0][2]
        if (dx * dx + dz * dz) < min_path_sq:
            continue
        if any(abs(pt[1] - floor_y) > max_dy for pt in path):
            continue
        if path_clearance_xz(path, (ox, floor_y, oz)) < clearance_min:
            continue
        return path
    return None
