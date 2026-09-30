"""Dev navigation: Gate route nodes as NavMesh via points.

The walk still uses our NavMesh between nodes. Gate only replaces
``navigation_graph.json`` as the via list.
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

_LOG = "[gate_nav]"
# Keep a Gate node when it bends the polyline by more than this.
# A flat 3 m spacing cut the mezzanine corner (node 374) and the NavMesh
# chord through that gap had no walkable connection.
_BEND_EPSILON_M = 0.75
_DROP_NEAR_M = 1.5

Point = Tuple[float, float, float]

_cache_key: Optional[tuple] = None
_cache_vias: Optional[List[Point]] = None


def _usd_to_api(x: float, y: float, z: float) -> dict:
    from younite.usd_viewer_stage_core_extension.services.core_services.geo_coordinate_service import (
        get_geo_coordinate_service,
    )

    geo = get_geo_coordinate_service()
    if not geo or not geo.ready:
        raise RuntimeError("GeoCoordinateService not ready")
    latlon = geo.usd_to_latlon(float(x), float(y), float(z))
    if not latlon:
        raise RuntimeError("Could not convert scene position to WGS84")
    lat, lon, _ellipsoid = latlon
    # Stage Y is RH2000 on the shared CBO frame. Do not send ellipsoid height.
    return {"x": float(lon), "y": float(lat), "z": round(float(y), 2)}


def _point(raw: Sequence[float]) -> Point:
    return (float(raw[0]), float(raw[1]), float(raw[2]))


def _chord_offset_m(p: Point, a: Point, b: Point) -> float:
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    dz = b[2] - a[2]
    length2 = dx * dx + dy * dy + dz * dz
    if length2 < 1e-8:
        ex = p[0] - a[0]
        ey = p[1] - a[1]
        ez = p[2] - a[2]
        return (ex * ex + ey * ey + ez * ez) ** 0.5
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy + (p[2] - a[2]) * dz) / length2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    ex = p[0] - (a[0] + t * dx)
    ey = p[1] - (a[1] + t * dy)
    ez = p[2] - (a[2] + t * dz)
    return (ex * ex + ey * ey + ez * ez) ** 0.5


def _keep_bends(points: Sequence[Point], epsilon: float) -> List[Point]:
    """Douglas–Peucker. Straight runs collapse; corners stay for the NavMesh."""
    if len(points) < 3:
        return list(points)
    a = points[0]
    b = points[-1]
    max_d = -1.0
    idx = 0
    for i in range(1, len(points) - 1):
        dist = _chord_offset_m(points[i], a, b)
        if dist > max_d:
            max_d = dist
            idx = i
    if max_d > epsilon:
        left = _keep_bends(points[: idx + 1], epsilon)
        right = _keep_bends(points[idx:], epsilon)
        return left[:-1] + right
    return [a, b]


def _thin(points: Sequence[Point]) -> List[Point]:
    cleaned = [_point(p) for p in points]
    return _keep_bends(cleaned, _BEND_EPSILON_M)


def _drop_endpoints(start: Point, dest: Point, vias: List[Point]) -> List[Point]:
    def near(a: Point, b: Point) -> bool:
        dx = a[0] - b[0]
        dy = a[1] - b[1]
        dz = a[2] - b[2]
        return (dx * dx + dy * dy + dz * dz) ** 0.5 < _DROP_NEAR_M

    out = list(vias)
    if out and near(out[0], start):
        out = out[1:]
    if out and near(out[-1], dest):
        out = out[:-1]
    return out


def gate_vias_for_route(
    start: Point,
    dest: Point,
    *,
    wheelchair: bool = False,
    model: str = "enriched",
) -> Optional[List[Point]]:
    """POST Gate /route and return thinned USD via points. None on failure."""
    global _cache_key, _cache_vias

    start_t = (float(start[0]), float(start[1]), float(start[2]))
    dest_t = (float(dest[0]), float(dest[1]), float(dest[2]))
    key = (
        round(start_t[0]),
        round(start_t[1], 1),
        round(start_t[2]),
        round(dest_t[0]),
        round(dest_t[1], 1),
        round(dest_t[2]),
        bool(wheelchair),
        str(model or "enriched"),
    )
    if key == _cache_key and _cache_vias is not None:
        print(f"{_LOG} reuse {len(_cache_vias)} cached vias")
        return list(_cache_vias)

    from .api_client import fetch_coordinate_route
    from .wayfinding_service import _api_waypoints_to_usd

    start_api = _usd_to_api(*start_t)
    dest_api = _usd_to_api(*dest_t)
    print(
        f"{_LOG} request start lon={start_api['x']:.6f} lat={start_api['y']:.6f} "
        f"z={start_api['z']:.2f} → dest lon={dest_api['x']:.6f} "
        f"lat={dest_api['y']:.6f} z={dest_api['z']:.2f} "
        f"accessible={bool(wheelchair)} model={model}"
    )
    data = fetch_coordinate_route(
        start_api,
        dest_api,
        accessible_route=bool(wheelchair),
        prefer_elevator=bool(wheelchair),
        model=str(model or "enriched"),
    )
    waypoints = data.get("waypoints") or []
    usd = _api_waypoints_to_usd(waypoints, model=str(model or "enriched"))
    vias = _drop_endpoints(start_t, dest_t, _thin(usd))
    if not vias:
        print(f"{_LOG} API returned {len(waypoints)} waypoints but no stitch vias")
        return None
    print(
        f"{_LOG} {len(waypoints)} API nodes → {len(vias)} NavMesh vias "
        f"({data.get('distanceMeters')} m API)"
    )
    _cache_key = key
    _cache_vias = list(vias)
    return list(vias)
