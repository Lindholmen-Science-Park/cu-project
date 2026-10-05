"""Dev navigation: Gate route nodes as NavMesh via points.

The walk still uses our NavMesh between nodes. Gate only replaces
``navigation_graph.json`` as the via list.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

_LOG = "[gate_nav]"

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


def gate_vias_for_route(
    start: Point,
    dest: Point,
    *,
    wheelchair: bool = False,
    model: str = "enriched",
) -> Optional[List[Point]]:
    """POST Gate /route and return the waypoint list as USD vias. None on failure."""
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
    vias = _api_waypoints_to_usd(waypoints)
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
