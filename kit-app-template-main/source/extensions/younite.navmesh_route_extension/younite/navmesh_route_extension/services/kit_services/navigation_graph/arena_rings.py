"""Authored zone rings from ``config/arena_rings.json``.

Zones (``classify_pos``):
- ``outside`` — beyond arena cylinder ∪ foyer/restaurant wing
- ``corridor`` — indoor, not bowl; under the stands when Y is still concourse
- ``seating`` — XZ between ``inner_wall`` and ``bowl_high``, Y near the seat surface
- ``bowl`` — inside the concourse ``inner_wall`` (pitch / infield)
"""

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .loader import Point, config_dir
from .schema import BOWL_KINDS, CORRIDOR_KINDS, OUTSIDE_KINDS

_RINGS: Optional[Dict[str, Any]] = None

ZoneName = str  # "outside" | "corridor" | "seating" | "bowl"


def arena_rings_json_path() -> str:
    return os.path.join(config_dir(), "arena_rings.json")


def load_arena_rings(*, force_reload: bool = False) -> Optional[Dict[str, Any]]:
    global _RINGS
    if _RINGS is not None and not force_reload:
        return _RINGS
    path = arena_rings_json_path()
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict) or "rings" not in raw:
            return None
        _RINGS = raw
        return _RINGS
    except Exception as exc:
        print(f"[arena_rings] failed to load: {exc}")
        return None


def invalidate_arena_rings_cache() -> None:
    global _RINGS
    _RINGS = None


def _center_xz(data: Dict[str, Any]) -> Tuple[float, float]:
    c = data.get("center_xz") or [0.0, 0.0]
    return (float(c[0]), float(c[1]))


def _ring_pts(ring: Dict[str, Any]) -> List[Dict[str, Any]]:
    return list(ring.get("points") or [])


def _ring_xz(ring: Dict[str, Any]) -> List[Tuple[float, float]]:
    return [(float(p["x"]), float(p["z"])) for p in _ring_pts(ring)]


def point_in_ring_xz(x: float, z: float, ring_xz: Sequence[Tuple[float, float]]) -> bool:
    """Even-odd point-in-polygon on XZ."""
    n = len(ring_xz)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, zi = ring_xz[i]
        xj, zj = ring_xz[j]
        if ((zi > z) != (zj > z)) and (
            x < (xj - xi) * (z - zi) / ((zj - zi) or 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


def _is_indoor(x: float, z: float, nested: Dict[str, Any]) -> Optional[bool]:
    cylinder = _ring_xz(nested.get("arena_cylinder") or {})
    foyer = _ring_xz(nested.get("foyer_wing") or {})
    if cylinder and foyer:
        return point_in_ring_xz(x, z, cylinder) or point_in_ring_xz(x, z, foyer)
    outer = _ring_xz(nested.get("outer_footprint") or {})
    if outer:
        return point_in_ring_xz(x, z, outer)
    return None


def _azimuth_samples(
    ring: Sequence[Dict[str, Any]],
    cx: float,
    cz: float,
    default_y: float,
) -> List[Tuple[float, float, float]]:
    samples: List[Tuple[float, float, float]] = []
    for p in ring:
        x = float(p["x"])
        z = float(p["z"])
        y = float(p["y"]) if p.get("y") is not None else default_y
        samples.append((math.atan2(z - cz, x - cx), math.hypot(x - cx, z - cz), y))
    samples.sort(key=lambda s: s[0])
    return samples


def _lerp_closed(
    samples: Sequence[Tuple[float, float, float]], ang: float
) -> Optional[Tuple[float, float]]:
    if not samples:
        return None
    if len(samples) == 1:
        return (samples[0][1], samples[0][2])
    n = len(samples)
    for i in range(n):
        a0, r0, y0 = samples[i]
        a1, r1, y1 = samples[(i + 1) % n]
        a1u = a1
        angu = ang
        if a1u <= a0:
            a1u += 2.0 * math.pi
            if angu < a0:
                angu += 2.0 * math.pi
        if a0 <= angu <= a1u:
            span = a1u - a0
            t = 0.0 if span < 1e-9 else (angu - a0) / span
            return (r0 + t * (r1 - r0), y0 + t * (y1 - y0))
    return (samples[0][1], samples[0][2])


def seating_surface_y(
    x: float,
    z: float,
    data: Optional[Dict[str, Any]] = None,
) -> Optional[float]:
    """Interpolated seating Y between inner_wall and bowl_high at this XZ."""
    data = data if data is not None else load_arena_rings()
    if not data:
        return None
    nested = data.get("rings") or {}
    cx, cz = _center_xz(data)
    concourse_y = float(data.get("concourse_y") or 0.0)
    inner = _ring_pts(nested.get("inner_wall") or {})
    high = _ring_pts(nested.get("bowl_high") or {})
    if not inner or not high:
        return None
    ang = math.atan2(z - cz, x - cx)
    r = math.hypot(x - cx, z - cz)
    inner_s = _lerp_closed(_azimuth_samples(inner, cx, cz, concourse_y), ang)
    high_s = _lerp_closed(_azimuth_samples(high, cx, cz, concourse_y), ang)
    if inner_s is None or high_s is None:
        return None
    r0, y0 = inner_s
    r1, y1 = high_s
    span = r1 - r0
    t = 0.0 if span < 0.05 else max(0.0, min(1.0, (r - r0) / span))
    return y0 + t * (y1 - y0)


def classify_xz(x: float, z: float, rings: Optional[Dict[str, Any]] = None) -> Optional[ZoneName]:
    """XZ-only: outside / bowl / corridor. Seating needs Y — see ``classify_pos``."""
    data = rings if rings is not None else load_arena_rings()
    if not data:
        return None
    nested = data.get("rings") or {}
    indoor = _is_indoor(x, z, nested)
    if indoor is None:
        return None
    if not indoor:
        return "outside"
    inner = _ring_xz(nested.get("inner_wall") or {})
    if inner and point_in_ring_xz(x, z, inner):
        return "bowl"
    return "corridor"


def classify_pos(pos: Point, rings: Optional[Dict[str, Any]] = None) -> Optional[ZoneName]:
    """Full zone including seating vs corridor under the stands."""
    data = rings if rings is not None else load_arena_rings()
    if not data:
        return None
    x, y, z = float(pos[0]), float(pos[1]), float(pos[2])
    zone = classify_xz(x, z, data)
    if zone != "corridor":
        return zone
    nested = data.get("rings") or {}
    high = _ring_xz(nested.get("bowl_high") or {})
    if not high or not point_in_ring_xz(x, z, high):
        return "corridor"
    y_seat = seating_surface_y(x, z, data)
    margin = float(data.get("seating_y_margin_m") or 2.0)
    if y_seat is not None and y >= y_seat - margin:
        return "seating"
    return "corridor"


def player_zone(pos: Point) -> Optional[ZoneName]:
    """Classify a world position; ``None`` if rings are missing."""
    try:
        return classify_pos(pos)
    except Exception:
        return None


def attach_kinds_for_zone(zone: Optional[ZoneName]) -> Optional[Set[str]]:
    """Node kinds that live in this zone — nearest-node must not cross walls."""
    if zone == "outside":
        return set(OUTSIDE_KINDS)
    if zone == "corridor":
        return set(CORRIDOR_KINDS)
    if zone in ("seating", "bowl"):
        return set(BOWL_KINDS)
    return None


def is_bowl_or_seating_zone(pos: Point) -> Optional[bool]:
    """``None`` if rings unavailable; else True on pitch / seating tiers."""
    zone = player_zone(pos)
    if zone is None:
        return None
    return zone in ("seating", "bowl")


_APPROACH_OFFSET_M = 4.0
_APPROACH_MAX_PTS = 10
_APPROACH_SKIP_XZ_M = 22.0


def _line_stays_outdoor(
    x0: float, z0: float, x1: float, z1: float, data: Dict[str, Any], *, samples: int = 8
) -> bool:
    for i in range(1, samples):
        t = i / float(samples)
        x = x0 + t * (x1 - x0)
        z = z0 + t * (z1 - z0)
        if classify_xz(x, z, data) != "outside":
            return False
    return True


def segment_stays_outdoor(a: Point, b: Point) -> bool:
    """XZ segment never enters the building (True when rings are missing)."""
    data = load_arena_rings()
    if not data:
        return True
    ax, az = float(a[0]), float(a[2])
    bx, bz = float(b[0]), float(b[2])
    if classify_xz(ax, az, data) != "outside" or classify_xz(bx, bz, data) != "outside":
        return False
    return _line_stays_outdoor(ax, az, bx, bz, data)


def _decimate_xz(pts: Sequence[Tuple[float, float]], max_pts: int) -> List[Tuple[float, float]]:
    if len(pts) <= max_pts:
        return list(pts)
    if max_pts <= 2:
        return [pts[0], pts[-1]]
    out: List[Tuple[float, float]] = [pts[0]]
    last = 0
    span = len(pts) - 1
    for k in range(1, max_pts - 1):
        i = int(round(k * span / float(max_pts - 1)))
        if i <= last:
            i = last + 1
        if i >= span:
            break
        out.append(pts[i])
        last = i
    out.append(pts[-1])
    return out


def outdoor_approach_vias(start: Point, end: Point) -> List[Point]:
    """Walk the outer building ring (offset outward) when a straight line goes indoors.

    Used for plaza players behind the arena: graph ``outside`` nodes only exist at
    the front doors, so NavMesh must not stitch through the bowl to reach them.
    """
    data = load_arena_rings()
    if not data:
        return []
    sx, sy, sz = float(start[0]), float(start[1]), float(start[2])
    ex, ey, ez = float(end[0]), float(end[1]), float(end[2])
    if math.hypot(ex - sx, ez - sz) < _APPROACH_SKIP_XZ_M and _line_stays_outdoor(
        sx, sz, ex, ez, data
    ):
        return []
    if _line_stays_outdoor(sx, sz, ex, ez, data):
        return []

    nested = data.get("rings") or {}
    raw = list((nested.get("outer_footprint") or {}).get("points") or [])
    if len(raw) < 4:
        return []
    cx, cz = _center_xz(data)
    hull: List[Tuple[float, float]] = []
    for p in raw:
        x, z = float(p["x"]), float(p["z"])
        dx, dz = x - cx, z - cz
        r = math.hypot(dx, dz) or 1.0
        s = (r + _APPROACH_OFFSET_M) / r
        hull.append((cx + dx * s, cz + dz * s))
    n = len(hull)

    def _nearest_i(x: float, z: float) -> int:
        return min(range(n), key=lambda i: math.hypot(hull[i][0] - x, hull[i][1] - z))

    i0 = _nearest_i(sx, sz)
    i1 = _nearest_i(ex, ez)
    if i0 == i1:
        return []

    def _arc(step: int) -> List[Tuple[float, float]]:
        out: List[Tuple[float, float]] = []
        i = i0
        for _ in range(n + 1):
            out.append(hull[i])
            if i == i1:
                return out
            i = (i + step) % n
        return out

    fwd, back = _arc(1), _arc(-1)

    def _len(arc: Sequence[Tuple[float, float]]) -> float:
        total = 0.0
        for i in range(len(arc) - 1):
            total += math.hypot(arc[i + 1][0] - arc[i][0], arc[i + 1][1] - arc[i][1])
        return total

    chosen = fwd if _len(fwd) <= _len(back) else back
    chosen = _decimate_xz(chosen, _APPROACH_MAX_PTS)
    y = sy
    return [(x, y, z) for x, z in chosen]

