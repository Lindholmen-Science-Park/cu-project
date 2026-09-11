"""Foyer capture stations: entrance → foyer spawn, 4 yaws + one tilted look."""

from __future__ import annotations

from typing import List, NamedTuple, Tuple

# player_spawnpoints_layer.usda (USD cm, Y-up, +X east, −Z north)
ENTRANCE_CM = (-3191.699462890625, 2289.593505859375, -6583.5830078125)
FOYER_CM = (-1972.5856781970579, 2285.4629807289966, -4444.121881314821)

EYE_HEIGHT_CM = 125.0
STEP_CM = 150.0
MARGIN_CM = 800.0
YAWS_DEG = (0.0, 90.0, 180.0, 270.0)
TILT_PITCH_DEG = -12.0


class CapturePose(NamedTuple):
    x: float
    y: float
    z: float
    yaw_deg: float
    pitch_deg: float


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def path_stations(
    start: Tuple[float, float, float] = ENTRANCE_CM,
    end: Tuple[float, float, float] = FOYER_CM,
    step_cm: float = STEP_CM,
) -> List[Tuple[float, float, float]]:
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    dz = end[2] - start[2]
    dist = (dx * dx + dy * dy + dz * dz) ** 0.5
    if dist < 1.0:
        return [start]
    count = max(2, int(dist / max(step_cm, 1.0)) + 1)
    stations = []
    for i in range(count):
        t = i / (count - 1)
        stations.append((_lerp(start[0], end[0], t), _lerp(start[1], end[1], t), _lerp(start[2], end[2], t)))
    return stations


def foyer_capture_poses(
    start: Tuple[float, float, float] = ENTRANCE_CM,
    end: Tuple[float, float, float] = FOYER_CM,
) -> List[CapturePose]:
    poses: List[CapturePose] = []
    for sx, sy, sz in path_stations(start, end):
        eye_y = sy + EYE_HEIGHT_CM
        for yaw in YAWS_DEG:
            poses.append(CapturePose(sx, eye_y, sz, yaw, 0.0))
        poses.append(CapturePose(sx, eye_y, sz, 0.0, TILT_PITCH_DEG))
    return poses


def aabb_from_spawns(
    start: Tuple[float, float, float] = ENTRANCE_CM,
    end: Tuple[float, float, float] = FOYER_CM,
    margin_cm: float = MARGIN_CM,
) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    mins = (
        min(start[0], end[0]) - margin_cm,
        min(start[1], end[1]) - 50.0,
        min(start[2], end[2]) - margin_cm,
    )
    maxs = (
        max(start[0], end[0]) + margin_cm,
        max(start[1], end[1]) + EYE_HEIGHT_CM + 400.0,
        max(start[2], end[2]) + margin_cm,
    )
    return mins, maxs
