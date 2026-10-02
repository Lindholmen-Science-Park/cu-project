"""CRS conversion + API fetch + USD visualization for external wayfinding."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .api_client import fetch_coordinate_route
from .crs_to_wgs84 import geo_block_to_api_point
from .gate_frame import wgs84_rh_to_usd
from .visualizer import clear_debug_visuals, draw_waypoint_markers

_LOG_TAG = "[external_wayfind]"

_WALKABLE_Y_MIN_M = 3.0
_MULTIFLOOR_SNAP_MAX_DROP_M = 2.0
_NAVMESH_FLOOR_HALF_HEIGHT_M = 2.50


def _player_walkable_y_m(x: float, y_raw: float, z: float) -> Tuple[float, str]:
    """
    Walkable Y at the player's XZ without jumping to a basement / other-floor island.

    Full ``snap_geo_scene_position_to_ground`` searches a very tall Y extent and often
    lands on the wrong NavMesh deck inside the stadium (foyer Y ~6.7 m → basement).
    """
    from younite.usd_viewer_stage_core_extension.services.core_services.geo_teleport_transform import (
        _navmesh_ground_y_near_height,
        snap_geo_scene_position_to_ground,
    )

    y_nav = _navmesh_ground_y_near_height(
        x, y_raw, z, _NAVMESH_FLOOR_HALF_HEIGHT_M
    )
    if y_nav is not None and y_nav >= _WALKABLE_Y_MIN_M:
        return float(y_nav), "navmesh@floor"

    _, y_snap, _ = snap_geo_scene_position_to_ground(x, y_raw, z, quiet=True)
    if y_raw - y_snap > _MULTIFLOOR_SNAP_MAX_DROP_M:
        return float(y_raw), "raw_y(multifloor)"
    return float(y_snap), "ground_snap"


def _camera_view_type() -> str:
    try:
        import carb

        vt = carb.settings.get_settings().get("/younite/camera/viewType")
        return str(vt or "firstPerson")
    except Exception:
        return "firstPerson"


def _player_start_api_point() -> Dict[str, float]:
    if _camera_view_type() == "birdEye":
        raise RuntimeError(
            "Player start is only available in first-person — switch out of bird's-eye "
            "view and stand on the walkable mesh near the venue"
        )

    try:
        from younite.usd_viewer_player_core_extension import extension as _pc

        _inst = getattr(_pc, "_instance", None)
        pls = _inst.get_player_location_service() if _inst else None
    except Exception:
        pls = None
    if not pls:
        raise RuntimeError("PlayerLocationService unavailable")

    pos = pls.get_player_world_position()
    if not pos:
        raise RuntimeError("Player world position unavailable (is the player spawned?)")

    from younite.usd_viewer_stage_core_extension.services.core_services.geo_coordinate_service import (
        get_geo_coordinate_service,
    )

    geo_svc = get_geo_coordinate_service()
    if not geo_svc or not geo_svc.ready:
        raise RuntimeError("GeoCoordinateService not ready")

    x, y_raw, z = (float(pos[0]), float(pos[1]), float(pos[2]))
    latlon = geo_svc.usd_to_latlon(x, y_raw, z)
    if not latlon:
        raise RuntimeError("Could not convert player position to WGS84")
    lat, lon, h_ellipsoid = latlon

    y_walk, y_mode = _player_walkable_y_m(x, y_raw, z)
    # Stage Y is RH2000 now that the model shares Gate's false origin.
    rh2000 = float(y_walk)

    print(
        f"{_LOG_TAG} player start: USD ({x:.1f}, {y_raw:.1f}, {z:.1f}) "
        f"walk_y={y_walk:.1f} ({y_mode}) "
        f"ellipsoid_h={h_ellipsoid:.1f} → RH2000={rh2000:.2f} m (world_y) "
        f"WGS84 lat={lat:.8f} lon={lon:.8f}"
    )
    return {"x": float(lon), "y": float(lat), "z": round(rh2000, 2)}


def _api_waypoints_to_usd(
    waypoints: List[Dict[str, Any]],
) -> List[Tuple[float, float, float]]:
    """Gate API waypoints: x=lon, y=lat, z=RH2000 (m), placed as returned."""
    out: List[Tuple[float, float, float]] = []
    for i, wp in enumerate(waypoints):
        if not isinstance(wp, dict):
            continue
        try:
            lon = float(wp["x"])
            lat = float(wp["y"])
            rh2000_m = float(wp.get("z") or 0.0)
            x, y, z = wgs84_rh_to_usd(lon, lat, rh2000_m)
        except (KeyError, TypeError, ValueError) as exc:
            print(f"{_LOG_TAG} skip waypoint {i}: {exc}")
            continue
        print(
            f"{_LOG_TAG} waypoint {i}: WGS84 lon={lon:.8f} lat={lat:.8f} "
            f"RH2000={rh2000_m:.2f} m → USD ({x:.1f}, {y:.1f}, {z:.1f})"
        )
        out.append((float(x), float(y), float(z)))
    return out


def fetch_and_visualize_route(
    *,
    start_geo: Optional[Dict[str, Any]],
    destination_geo: Dict[str, Any],
    use_player_start: bool = False,
    accessible_route: bool = False,
    prefer_elevator: bool = False,
    model: str = "enriched",
) -> Dict[str, Any]:
    """
    Call Gate API, convert waypoints to USD, draw debug markers.

    Returns a summary dict suitable for ``externalWayfindResult``.
    """
    if use_player_start:
        start_api = _player_start_api_point()
    elif start_geo:
        start_api = geo_block_to_api_point(start_geo)
    else:
        raise ValueError("start coordinates required (or usePlayerStart)")

    if not destination_geo:
        raise ValueError("destination coordinates required")

    dest_api = geo_block_to_api_point(destination_geo)

    print(
        f"{_LOG_TAG} resolved API endpoints — "
        f"start={start_api}, destination={dest_api}"
    )

    api_data = fetch_coordinate_route(
        start_api,
        dest_api,
        accessible_route=accessible_route,
        prefer_elevator=prefer_elevator,
        model=model,
    )

    waypoints = api_data.get("waypoints") or []
    usd_points = _api_waypoints_to_usd(waypoints)
    if not usd_points:
        raise RuntimeError("API returned waypoints but none converted to USD")

    drawn = draw_waypoint_markers(usd_points)

    return {
        "success": True,
        "kind": "route",
        "distanceMeters": float(api_data.get("distanceMeters") or 0.0),
        "estimatedDurationSeconds": int(api_data.get("estimatedDurationSeconds") or 0),
        "waypointCount": len(waypoints),
        "drawnCount": drawn,
        "apiWaypointCount": len(waypoints),
    }


def clear_route_visuals() -> None:
    clear_debug_visuals()
