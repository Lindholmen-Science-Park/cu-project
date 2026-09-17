"""Authored zone rings from ``config/arena_rings.json``. Not wired to A* yet.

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
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .loader import Point, config_dir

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
