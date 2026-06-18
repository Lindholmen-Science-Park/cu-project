"""CRS conversion + API fetch + USD visualization for external wayfinding."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .api_client import WayfindingAPIError, fetch_coordinate_route
from .crs_to_wgs84 import geo_block_to_api_point
from .visualizer import clear_debug_visuals, draw_waypoint_markers

_LOG_TAG = "[external_wayfind]"

# World Y (cm) above which we treat the player as stadium-interior (Cesium RH2000 formula).
_STADIUM_INTERIOR_Y_CM = 3000.0
_CITY_TILE_BRIDGE_FALLBACK_Y_CM = 1699.86
_WALKABLE_Y_MIN_CM = 600.0
_MULTIFLOOR_SNAP_MAX_DROP_CM = 200.0
_NAVMESH_FLOOR_HALF_HEIGHT_CM = 250.0


def _player_walkable_y_cm(x: float, y_raw: float, z: float) -> Tuple[float, str]:
    """
    Walkable Y at the player's XZ without jumping to a basement / other-floor island.

    Full ``snap_geo_scene_position_to_ground`` searches a very tall Y extent and often
    lands on the wrong NavMesh deck inside the stadium (foyer Y ~2370 → basement ~1997).
    """
    from younite.usd_viewer_stage_core_extension.services.core_services.geo_teleport_transform import (
        _navmesh_ground_y_near_height,
        snap_geo_scene_position_to_ground,
    )

    y_nav = _navmesh_ground_y_near_height(
        x, y_raw, z, _NAVMESH_FLOOR_HALF_HEIGHT_CM
    )
    if y_nav is not None and y_nav >= _WALKABLE_Y_MIN_CM:
        return float(y_nav), "navmesh@floor"

    _, y_snap, _ = snap_geo_scene_position_to_ground(x, y_raw, z, quiet=True)
    if y_raw - y_snap > _MULTIFLOOR_SNAP_MAX_DROP_CM:
        return float(y_raw), "raw_y(multifloor)"
    return float(y_snap), "ground_snap"


def _camera_view_type() -> str:
    try:
        import carb

        vt = carb.settings.get_settings().get("/younite/camera/viewType")
        return str(vt or "firstPerson")
    except Exception:
        return "firstPerson"


def _read_city_tile_bridge_y_cm() -> float:
    """Composed-world Y (cm) where city-tile local RH2000=0 meets the scene bridge."""
    try:
        from younite.usd_viewer_stage_core_extension.services.core_services.crs_coordinate_service import (
            ensure_goteverse_geo_importable,
        )

        if not ensure_goteverse_geo_importable():
            return _CITY_TILE_BRIDGE_FALLBACK_Y_CM
        from goteverse_geo.config import load_georef_config

        prim_path = (load_georef_config().get("sceneComposition") or {}).get(
            "cityTilesPrimPath", "/World/CU_DT_8km2_Project_Scene"
        )
        import omni.usd
        from pxr import Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return _CITY_TILE_BRIDGE_FALLBACK_Y_CM
        prim = stage.GetPrimAtPath(str(prim_path))
        if not prim or not prim.IsValid():
            return _CITY_TILE_BRIDGE_FALLBACK_Y_CM
        t = (
            UsdGeom.Xformable(prim)
            .ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            .ExtractTranslation()
        )
        return float(t[1])
    except Exception:
        return _CITY_TILE_BRIDGE_FALLBACK_Y_CM


def _rh2000_from_cbo_inverse(
    x: float,
    y_cm: float,
    z: float,
    *,
    origin_height_m: float,
    city_tile_bridge_y_cm: float,
) -> Tuple[float, str]:
    """
    Prefer pipeline A inverse (composed USD → tile-local RH2000).

    Stadium-interior points are not under CU_DT; accept CBO inverse only when
    plausible, else fall back to the legacy bridge heuristic.
    """
    try:
        from younite.usd_viewer_stage_core_extension.services.core_services.cbo_composed_world import (
            composed_world_usd_to_gate_rh2000,
        )

        rh_cbo = composed_world_usd_to_gate_rh2000(x, y_cm, z)
    except Exception:
        rh_cbo = None

    if rh_cbo is not None:
        rh = float(rh_cbo)
        if y_cm < _STADIUM_INTERIOR_Y_CM and 0.0 <= rh <= 25.0:
            return rh, "cbo_inverse(exterior)"
        if y_cm >= _STADIUM_INTERIOR_Y_CM and 35.0 <= rh <= 95.0:
            return rh, "cbo_inverse(interior)"

    rh_heur = _scene_y_cm_to_gate_rh2000(
        y_cm,
        origin_height_m=origin_height_m,
        city_tile_bridge_y_cm=city_tile_bridge_y_cm,
    )
    return rh_heur, "heuristic_bridge"


def _scene_y_cm_to_gate_rh2000(
    y_cm: float,
    *,
    origin_height_m: float,
    city_tile_bridge_y_cm: float,
) -> float:
    """
    Map composed-world walkable Y to Gate's RH2000 ``z``.

    City tiles sit on a Cesium-calibrated bridge but were lifted above glitchy globe
    terrain; exterior RH2000 ≈ (world_y − city_tile_bridge) / 100. Stadium interior
    uses the same Cesium offset formula as EPSG:5845 seat placement.
    """
    y = float(y_cm)
    if y >= _STADIUM_INTERIOR_Y_CM:
        return y / 100.0 + float(origin_height_m)
    return max(0.0, (y - float(city_tile_bridge_y_cm)) / 100.0)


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

    y_walk, y_mode = _player_walkable_y_cm(x, y_raw, z)
    bridge_y = _read_city_tile_bridge_y_cm()
    origin_h = float(geo_svc.origin[2])
    rh2000, rh_mode = _rh2000_from_cbo_inverse(
        x,
        y_walk,
        z,
        origin_height_m=origin_h,
        city_tile_bridge_y_cm=bridge_y,
    )

    print(
        f"{_LOG_TAG} player start: USD ({x:.1f}, {y_raw:.1f}, {z:.1f}) "
        f"walk_y={y_walk:.1f} ({y_mode}) bridge_y={bridge_y:.1f} "
        f"ellipsoid_h={h_ellipsoid:.1f} → RH2000={rh2000:.2f} m ({rh_mode}) "
        f"WGS84 lat={lat:.8f} lon={lon:.8f}"
    )
    return {"x": float(lon), "y": float(lat), "z": round(float(rh2000), 2)}


def _api_waypoints_to_usd(waypoints: List[Dict[str, Any]]) -> List[Tuple[float, float, float]]:
    """
    Gate API waypoints: x=lon, y=lat, z=RH2000 height (m).

    **Cesium XZ** + **CBO RH2000 Y** (``gate_api_point_to_usd_hybrid``). pyproj
    full pipeline A is wrong horizontally for Gate lat/lon near the stadium.
    """
    from younite.usd_viewer_stage_core_extension.services.core_services.cbo_composed_world import (
        gate_api_point_to_usd_hybrid,
        log_cbo_vs_cesium_usd,
    )
    from younite.usd_viewer_stage_core_extension.services.core_services.geo_coordinate_service import (
        get_geo_coordinate_service,
    )
    from younite.usd_viewer_stage_core_extension.services.core_services.geo_teleport_transform import (
        snap_geo_scene_position_to_ground,
    )

    geo_svc = get_geo_coordinate_service()
    if not geo_svc or not geo_svc.ready:
        raise RuntimeError("GeoCoordinateService not ready")

    _reasonable_y_min_cm = 600.0

    out: List[Tuple[float, float, float]] = []
    for i, wp in enumerate(waypoints):
        if not isinstance(wp, dict):
            continue
        try:
            lon = float(wp["x"])
            lat = float(wp["y"])
            rh2000_m = float(wp.get("z") or 0.0)
            node_id = wp.get("nodeId") or wp.get("node_id") or ""
        except (KeyError, TypeError, ValueError):
            print(f"{_LOG_TAG} skip waypoint {i}: invalid coords")
            continue
        try:
            hybrid = gate_api_point_to_usd_hybrid(lon, lat, rh2000_m, geo_svc)
            if hybrid:
                x, y, z = hybrid
                y_mode = "cesium_xz+cbo_y"
                if y < _reasonable_y_min_cm:
                    _, y, _ = snap_geo_scene_position_to_ground(
                        float(x), float(y), float(z), quiet=True
                    )
                    y_mode = "cesium_xz+cbo_y+snap@xz"
                cesium_ref = geo_svc.latlon_to_usd(lat, lon, rh2000_m)
                if cesium_ref:
                    log_cbo_vs_cesium_usd(
                        f"waypoint {i} {node_id!r}",
                        lon,
                        lat,
                        rh2000_m,
                        cesium_xyz=cesium_ref,
                        hybrid_xyz=hybrid,
                    )
            else:
                horizontal = geo_svc.latlon_to_usd(lat, lon, 0.0)
                if not horizontal:
                    raise RuntimeError("latlon_to_usd returned None")
                x, _, z = horizontal
                full = geo_svc.latlon_to_usd(lat, lon, rh2000_m)
                y_ellipsoid = float(full[1]) if full else rh2000_m * 100.0
                if y_ellipsoid < _reasonable_y_min_cm:
                    _, y, _ = snap_geo_scene_position_to_ground(
                        float(x), y_ellipsoid, float(z), quiet=True
                    )
                    y_mode = "cesium_fallback+snap@xz"
                else:
                    y = y_ellipsoid
                    y_mode = "cesium_fallback"
        except Exception as exc:
            print(f"{_LOG_TAG} skip waypoint {i} ({node_id!r}): scene convert failed: {exc}")
            continue
        print(
            f"{_LOG_TAG} waypoint {i} {node_id!r}: WGS84 lon={lon:.8f} lat={lat:.8f} "
            f"RH2000={rh2000_m:.2f} m → USD ({x:.1f}, {y:.1f}, {z:.1f}) [{y_mode}]"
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
        "distanceMeters": float(api_data.get("distanceMeters") or 0.0),
        "estimatedDurationSeconds": int(api_data.get("estimatedDurationSeconds") or 0),
        "waypointCount": len(waypoints),
        "drawnCount": drawn,
        "apiWaypointCount": len(waypoints),
    }


def clear_route_visuals() -> None:
    clear_debug_visuals()
