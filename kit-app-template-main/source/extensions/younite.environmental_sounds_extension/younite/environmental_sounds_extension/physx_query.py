"""PhysX scene queries for environmental sound line-of-sight checks."""

from __future__ import annotations

import math
from typing import Optional, Tuple

Vec3 = Tuple[float, float, float]
LOS_CLEAR_MARGIN_M = 0.25
# Rays longer than this that hit nothing are treated as blocked (open stadium void).
LOS_MISS_CLEAR_MAX_M = 20.0
_LOS_LATERAL_OFFSET_M = 0.30
DEFAULT_LATERAL_SKIP_DIST_M = 20.0


def get_physx_scene_query():
    try:
        import omni.physx

        return omni.physx.get_physx_scene_query_interface()
    except Exception:
        return None


def _parse_vec3(raw) -> Optional[Vec3]:
    if raw is None:
        return None
    try:
        if isinstance(raw, (list, tuple)) and len(raw) >= 3:
            return float(raw[0]), float(raw[1]), float(raw[2])
        if hasattr(raw, "__getitem__"):
            return float(raw[0]), float(raw[1]), float(raw[2])
    except Exception:
        pass
    return None


def raycast_closest(sqi, origin: Vec3, direction: Vec3, max_dist: float) -> Optional[Vec3]:
    """Return hit world position or None if the ray misses."""
    import carb._carb as _carb_c

    o = _carb_c.Float3(float(origin[0]), float(origin[1]), float(origin[2]))
    d = _carb_c.Float3(float(direction[0]), float(direction[1]), float(direction[2]))
    result = sqi.raycast_closest(o, d, float(max_dist), True)
    if not result or not result.get("hit", False):
        return None
    return _parse_vec3(result.get("position"))


def _segment_clear(
    sqi,
    origin: Vec3,
    target: Vec3,
    *,
    margin_m: float,
    miss_clear_max_m: float,
) -> bool:
    dx = float(target[0]) - float(origin[0])
    dy = float(target[1]) - float(origin[1])
    dz = float(target[2]) - float(origin[2])
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if dist < 1.0:
        return True

    inv = 1.0 / dist
    direction = (dx * inv, dy * inv, dz * inv)
    hit = raycast_closest(sqi, origin, direction, dist)
    if hit is None:
        return dist <= float(miss_clear_max_m)

    hx = hit[0] - origin[0]
    hy = hit[1] - origin[1]
    hz = hit[2] - origin[2]
    hit_dist = math.sqrt(hx * hx + hy * hy + hz * hz)
    return hit_dist >= dist - float(margin_m)


def _perpendicular_xz(a: Vec3, b: Vec3) -> Tuple[float, float]:
    dx = float(b[0]) - float(a[0])
    dz = float(b[2]) - float(a[2])
    length = math.sqrt(dx * dx + dz * dz)
    if length < 1.0:
        return 1.0, 0.0
    return -dz / length, dx / length


def _segment_dist(a: Vec3, b: Vec3) -> float:
    dx = float(b[0]) - float(a[0])
    dy = float(b[1]) - float(a[1])
    dz = float(b[2]) - float(a[2])
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def has_line_of_sight(
    sqi,
    origin: Vec3,
    target: Vec3,
    *,
    margin_m: float = LOS_CLEAR_MARGIN_M,
    miss_clear_max_m: float = LOS_MISS_CLEAR_MAX_M,
    lateral_skip_dist_m: float = DEFAULT_LATERAL_SKIP_DIST_M,
) -> bool:
    """True when anchor and listener are connected without geometry blocking the path."""
    if not sqi:
        return False

    segment_len = _segment_dist(origin, target)

    if not _segment_clear(
        sqi, origin, target, margin_m=margin_m, miss_clear_max_m=miss_clear_max_m
    ):
        return False
    if not _segment_clear(
        sqi, target, origin, margin_m=margin_m, miss_clear_max_m=miss_clear_max_m
    ):
        return False

    if segment_len <= float(lateral_skip_dist_m):
        return True

    px, pz = _perpendicular_xz(origin, target)
    offset = float(_LOS_LATERAL_OFFSET_M)
    for sign in (-1.0, 1.0):
        ox = px * offset * sign
        oz = pz * offset * sign
        o2 = (origin[0] + ox, origin[1], origin[2] + oz)
        t2 = (target[0] + ox, target[1], target[2] + oz)
        if not _segment_clear(
            sqi, o2, t2, margin_m=margin_m, miss_clear_max_m=miss_clear_max_m
        ):
            return False

    return True
