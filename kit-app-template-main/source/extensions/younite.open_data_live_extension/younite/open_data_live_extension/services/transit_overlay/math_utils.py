"""Pure geometry / token helpers for transit overlay motion."""

from __future__ import annotations

import hashlib
import math
import re
from typing import List, Tuple


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def lerp_xyz(
    a: Tuple[float, float, float], b: Tuple[float, float, float], u: float
) -> Tuple[float, float, float]:
    return (
        a[0] + (b[0] - a[0]) * u,
        a[1] + (b[1] - a[1]) * u,
        a[2] + (b[2] - a[2]) * u,
    )


def lerp_yaw_deg(y0: float, y1: float, u: float) -> float:
    d = ((float(y1) - float(y0) + 540.0) % 360.0) - 180.0
    return float(y0) + d * float(u)


def polyline_cumulative_len(poly: List[Tuple[float, float, float]]) -> List[float]:
    cum: List[float] = [0.0]
    for i in range(1, len(poly)):
        ax, ay, az = poly[i - 1]
        bx, by, bz = poly[i]
        dx, dy, dz = bx - ax, by - ay, bz - az
        cum.append(cum[-1] + math.sqrt(dx * dx + dy * dy + dz * dz))
    return cum


def segment_at_alpha(
    cum: List[float], alpha: float, hint_idx: int = 0
) -> Tuple[int, float]:
    """Locate ``alpha`` (in [0,1] of arc length) on cumulative-length array."""
    n = len(cum) - 1
    if n <= 0:
        return 0, 0.0
    total = cum[-1]
    if total < 1e-6:
        return n - 1, 1.0
    a = 0.0 if alpha < 0.0 else (1.0 if alpha > 1.0 else float(alpha))
    target = a * total
    i = hint_idx
    if i < 0:
        i = 0
    elif i > n - 1:
        i = n - 1
    while i < n - 1 and cum[i + 1] < target:
        i += 1
    while i > 0 and cum[i] > target:
        i -= 1
    seg = cum[i + 1] - cum[i]
    if seg < 1e-9:
        return i, 0.0
    t = (target - cum[i]) / seg
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return i, t


def sanitize_token(raw: str, max_len: int = 48) -> str:
    """Build a USD-safe, stable token with collision resistance."""
    src = str(raw or "v")
    stem = re.sub(r"[^a-zA-Z0-9_]", "_", src) or "v"
    h = hashlib.blake2s(src.encode("utf-8"), digest_size=4).hexdigest()
    stem_max = max(1, max_len - 1 - len(h))
    return f"{stem[:stem_max]}_{h}"


def bbox_from_center_radius_km(clat: float, clon: float, radius_km: float) -> tuple[float, float, float, float]:
    """South-west corner, then north-east (degrees WGS84) for Västtrafik /positions."""
    dlat = radius_km / 111.0
    cos_lat = max(0.25, abs(math.cos(math.radians(clat))))
    dlon = radius_km / (111.0 * cos_lat)
    ll_lat = clat - dlat
    ll_lon = clon - dlon
    ur_lat = clat + dlat
    ur_lon = clon + dlon
    return (ll_lat, ll_lon, ur_lat, ur_lon)
