"""
Pipeline A: CBO / EPSG:5845 tile-local → composed world USD via live CU_DT matrix.

Reads ``ComputeLocalToWorldTransform`` on ``cityTilesPrimPath`` from
``city_tile_georef.json`` so placement stays correct when the scene bridge
(``unitsResolve``, translate) changes — do not hardcode ``main_scene.usda`` numbers.

See ``city-tile-georeferencing.mdc`` and ``external-wayfinding.mdc``.
"""
from __future__ import annotations

from typing import Optional, Tuple

_LOG_TAG = "[cbo_composed]"

# If Cesium tileset XZ is still identity, GeoCoordinateService origin sits at
# USD (0, 0) while the city mesh / stadium spawn is ~4 km away in CBO metres.
# Larger than this → treat tileset translate as already calibrated.
_TILESET_UNSET_XZ_M = 50.0


def get_city_tiles_prim_path() -> str:
    from .crs_coordinate_service import ensure_goteverse_geo_importable

    if not ensure_goteverse_geo_importable():
        return "/World/CU_DT_8km2_Project_Scene"
    from goteverse_geo.config import load_georef_config

    return str(
        (load_georef_config().get("sceneComposition") or {}).get(
            "cityTilesPrimPath", "/World/CU_DT_8km2_Project_Scene"
        )
    )


def _city_tile_mpu() -> float:
    from .crs_coordinate_service import ensure_goteverse_geo_importable

    if ensure_goteverse_geo_importable():
        from goteverse_geo.config import city_tile_meters_per_unit

        return float(city_tile_meters_per_unit())
    return 1.0


def _tile_local_m_to_payload_local_vec(east_m: float, north_m: float, up_m: float):
    from pxr import Gf

    mpu = _city_tile_mpu()
    scale = 1.0 / mpu
    return Gf.Vec3d(east_m * scale, up_m * scale, -north_m * scale)


def _get_city_tiles_local_to_world():
    import omni.usd
    from pxr import Usd, UsdGeom

    stage = omni.usd.get_context().get_stage()
    if not stage:
        return None
    path = get_city_tiles_prim_path()
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        return None
    mtx = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    return mtx


def city_tile_local_to_composed_world_usd(
    east_m: float,
    north_m: float,
    up_m: float,
) -> Optional[Tuple[float, float, float]]:
    """CBO tile-local metres (after false-origin offset) → composed world USD metres."""
    mtx = _get_city_tiles_local_to_world()
    if mtx is None:
        return None
    local = _tile_local_m_to_payload_local_vec(east_m, north_m, up_m)
    world = mtx.Transform(local)
    return float(world[0]), float(world[1]), float(world[2])


def cbo_point_to_composed_usd(
    easting: float,
    northing: float,
    rh2000_m: float,
) -> Optional[Tuple[float, float, float]]:
    """EPSG:5845 SWEREF (E, N, RH2000 m) → composed world USD metres."""
    from .crs_coordinate_service import ensure_goteverse_geo_importable

    if not ensure_goteverse_geo_importable():
        return None
    from goteverse_geo.crs_convert import sweref5845_to_tile_local_m

    local = sweref5845_to_tile_local_m(
        float(easting), float(northing), float(rh2000_m)
    )
    return city_tile_local_to_composed_world_usd(
        local.east_m, local.north_m, local.up_m
    )


def rh2000_to_composed_world_y_m(
    east_m: float,
    north_m: float,
    rh2000_m: float,
) -> Optional[float]:
    """CBO tile-local east/north + RH2000 up → composed world Y (metres)."""
    composed = city_tile_local_to_composed_world_usd(
        float(east_m), float(north_m), float(rh2000_m)
    )
    return float(composed[1]) if composed else None


def cesium_to_city_xz_offset_m(geo_service) -> Optional[Tuple[float, float]]:
    """Delta that maps Cesium ENU XZ onto composed city-tile metres.

    Uses ``cboWorkedExample.omniverseTileLocalM`` vs ``GeoCoordinateService``
    at the same WGS84 pin. Returns ``(0, 0)`` when the live tileset translate
    already lands that pin on the city (hypot < 50 m).
    """
    if not geo_service or not getattr(geo_service, "ready", False):
        return None
    from .crs_coordinate_service import ensure_goteverse_geo_importable

    if not ensure_goteverse_geo_importable():
        return None
    from goteverse_geo.config import load_georef_config

    ex = (load_georef_config().get("cboWorkedExample") or {})
    wgs = ex.get("wgs84") or {}
    usd = ex.get("omniverseTileLocalM") or {}
    try:
        pin_lat = float(wgs["lat"])
        pin_lon = float(wgs["lon"])
        city_x = float(usd["x"])
        city_z = float(usd["z"])
    except (KeyError, TypeError, ValueError):
        return None
    ces = geo_service.latlon_to_usd(pin_lat, pin_lon, 0.0)
    if not ces:
        return None
    dx = city_x - float(ces[0])
    dz = city_z - float(ces[2])
    if (dx * dx + dz * dz) ** 0.5 < _TILESET_UNSET_XZ_M:
        return (0.0, 0.0)
    return (dx, dz)


def latlon_to_city_aligned_usd(
    lat: float,
    lon: float,
    height: float,
    geo_service,
) -> Optional[Tuple[float, float, float]]:
    """WGS84 → composed city USD.

    ``GeoCoordinateService.load_from_stage`` already applies CBO XZ when the
    tileset is unset, so this extra delta is usually ``(0, 0)``. Kept for
    callers that ran before geo was ready, and as a no-op-safe wrapper.
    """
    if not geo_service or not getattr(geo_service, "ready", False):
        return None
    raw = geo_service.latlon_to_usd(float(lat), float(lon), float(height))
    if not raw:
        return None
    off = cesium_to_city_xz_offset_m(geo_service)
    if not off:
        return (float(raw[0]), float(raw[1]), float(raw[2]))
    return (float(raw[0]) + off[0], float(raw[1]), float(raw[2]) + off[1])


def gate_api_point_to_usd_hybrid(
    lon: float,
    lat: float,
    rh2000_m: float,
    geo_service,
) -> Optional[Tuple[float, float, float]]:
    """
    Gate API waypoint → composed USD: **Cesium XZ** + **CBO RH2000 Y**.

    pyproj SWEREF E/N does not match CBO/mellifica tile placement (see
    ``city_tile_georef.json`` ``cboWorkedExample``). Horizontal stays on the
    calibrated ``GeoCoordinateService`` ENU; vertical uses the live CU_DT matrix.
    """
    if not geo_service or not getattr(geo_service, "ready", False):
        return None

    horizontal = geo_service.latlon_to_usd(float(lat), float(lon), 0.0)
    if not horizontal:
        return None
    x, y_ref, z = (float(horizontal[0]), float(horizontal[1]), float(horizontal[2]))

    try:
        from .geo_teleport_transform import snap_geo_scene_position_to_ground

        _, y_probe, _ = snap_geo_scene_position_to_ground(x, y_ref, z, quiet=True)
        if y_probe >= 3.0:
            y_ref = float(y_probe)
    except Exception:
        pass

    local = composed_world_usd_to_city_tile_local_m(x, y_ref, z)
    if local is None:
        return None
    east_m, north_m, _ = local
    y_cbo = rh2000_to_composed_world_y_m(east_m, north_m, float(rh2000_m))
    if y_cbo is None:
        return None
    return x, y_cbo, z


def gate_api_point_to_composed_usd(
    lon: float,
    lat: float,
    rh2000_m: float,
) -> Optional[Tuple[float, float, float]]:
    """
    Full pipeline A: WGS84 → pyproj SWEREF → tile-local → composed USD.

    **Do not use for Gate API waypoints** — pyproj horizontal disagrees with CBO
  tiles (~175 km error). Use ``gate_api_point_to_usd_hybrid`` instead. Keep this
  for offline EPSG:5845 checks when coordinates are already CBO-authoritative.
    """
    from .crs_coordinate_service import ensure_goteverse_geo_importable

    if not ensure_goteverse_geo_importable():
        return None
    from goteverse_geo.crs_convert import (
        GeoPoint,
        geo_point_to_sweref5845,
        sweref5845_to_tile_local_m,
    )

    horiz = GeoPoint("EPSG:4326", "lonLatHeight", (float(lon), float(lat), 0.0))
    easting, northing, _ = geo_point_to_sweref5845(horiz)
    local = sweref5845_to_tile_local_m(easting, northing, float(rh2000_m))
    return city_tile_local_to_composed_world_usd(
        local.east_m, local.north_m, local.up_m
    )


def composed_world_usd_to_city_tile_local_m(
    x: float,
    y: float,
    z: float,
) -> Optional[Tuple[float, float, float]]:
    """Composed world USD metres → CBO tile-local east / north / up metres."""
    mtx = _get_city_tiles_local_to_world()
    if mtx is None:
        return None
    from pxr import Gf

    inv = mtx.GetInverse()
    local = inv.Transform(Gf.Vec3d(float(x), float(y), float(z)))
    mpu = _city_tile_mpu()
    east_m = float(local[0]) * mpu
    up_m = float(local[1]) * mpu
    north_m = -float(local[2]) * mpu
    return east_m, north_m, up_m


def composed_world_usd_to_gate_rh2000(x: float, y: float, z: float) -> Optional[float]:
    """Composed world USD metres → Gate API RH2000 height (inverse pipeline A)."""
    from .crs_coordinate_service import ensure_goteverse_geo_importable

    if not ensure_goteverse_geo_importable():
        return None
    from goteverse_geo.config import false_origin_offset_m

    local = composed_world_usd_to_city_tile_local_m(x, y, z)
    if local is None:
        return None
    _, _, oz = false_origin_offset_m()
    return float(local[2]) - float(oz)


def log_cbo_vs_cesium_usd(
    label: str,
    lon: float,
    lat: float,
    rh2000_m: float,
    *,
    cesium_xyz: Optional[Tuple[float, float, float]] = None,
    hybrid_xyz: Optional[Tuple[float, float, float]] = None,
) -> None:
    """Dev helper: log CBO RH2000 Y vs Cesium ellipsoid Y at the same lat/lon."""
    if hybrid_xyz is None or cesium_xyz is None:
        return
    dy = hybrid_xyz[1] - cesium_xyz[1]
    print(
        f"{_LOG_TAG} {label}: hybrid Y={hybrid_xyz[1]:.1f} cm "
        f"(Cesium ellipsoid Y={cesium_xyz[1]:.1f}, ΔY={dy:.1f}) "
        f"XZ=({hybrid_xyz[0]:.1f}, {hybrid_xyz[2]:.1f}) RH2000={rh2000_m:.2f} m"
    )
