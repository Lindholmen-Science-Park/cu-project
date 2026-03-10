"""
Geo-referencing utilities for converting lat/lon coordinates to scene coordinates.

Two conversion backends:

1. **Cesium** (preferred) — Uses the ``ecefToUsdTransform`` matrix from the
   ``CesiumGeoreferencePrim`` in the stage.  Conversion is WGS-84 lat/lon →
   ECEF → USD via the same transform that Cesium for Omniverse uses internally.

2. **Legacy flat-earth** — Simple equirectangular approximation centred on a
   hardcoded reference point.  Kept as a fallback for stages without Cesium.

Coordinate system (scene):
- 1 unit = 1 cm (metersPerUnit = 0.01)
"""

import math

# ---------------------------------------------------------------------------
# WGS-84 ellipsoid constants
# ---------------------------------------------------------------------------
WGS84_A = 6_378_137.0                          # semi-major axis (m)
WGS84_B = 6_356_752.314245                      # semi-minor axis (m)
WGS84_E2 = 1.0 - (WGS84_B ** 2) / (WGS84_A ** 2)  # first eccentricity²

# ---------------------------------------------------------------------------
# Legacy flat-earth constants (fallback only)
# ---------------------------------------------------------------------------
LAT_REF = 57.6993
LON_REF = 11.9877
EARTH_RADIUS_M = WGS84_A
SCENE_ORIGIN_X = 0.0
SCENE_ORIGIN_Y = 0.0
SCENE_ORIGIN_Z = 0.0


# ===================================================================
# Cesium-based conversion (primary)
# ===================================================================

def lat_lon_to_ecef(lat: float, lon: float, height: float = 0.0):
    """Convert geodetic lat/lon/height (WGS-84) to ECEF XYZ in metres."""
    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    sin_lat = math.sin(lat_rad)
    cos_lat = math.cos(lat_rad)
    sin_lon = math.sin(lon_rad)
    cos_lon = math.cos(lon_rad)

    N = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)

    x = (N + height) * cos_lat * cos_lon
    y = (N + height) * cos_lat * sin_lon
    z = (N * (1.0 - WGS84_E2) + height) * sin_lat
    return (x, y, z)


def ecef_to_usd(ecef_xyz, ecef_to_usd_matrix):
    """Apply a 4×4 ECEF-to-USD transform (``Gf.Matrix4d``) to an ECEF point.

    The matrix is the ``cesium:ecefToUsdTransform`` attribute from
    ``CesiumGeoreferencePrim``.  USD ``Matrix4d`` uses row-vector
    convention so the multiplication is ``p' = p · M``.
    """
    from pxr import Gf

    pt = Gf.Vec3d(ecef_xyz[0], ecef_xyz[1], ecef_xyz[2])
    return ecef_to_usd_matrix.Transform(pt)


def lat_lon_to_scene_coords_cesium(lat: float, lon: float, height: float, ecef_to_usd_matrix):
    """Convert lat/lon/height to USD scene coordinates using the Cesium
    georeference transform.

    Args:
        lat:    Latitude in degrees.
        lon:    Longitude in degrees.
        height: Height above WGS-84 ellipsoid in metres.
        ecef_to_usd_matrix: ``Gf.Matrix4d`` from
            ``CesiumGeoreferencePrim.cesium:ecefToUsdTransform``.

    Returns:
        Tuple ``(x, y, z)`` in scene units (cm).
    """
    ecef = lat_lon_to_ecef(lat, lon, height)
    usd_pt = ecef_to_usd(ecef, ecef_to_usd_matrix)
    return (usd_pt[0], usd_pt[1], usd_pt[2])


# ===================================================================
# Legacy flat-earth conversion (fallback)
# ===================================================================

def dms_to_decimal(degrees: int, minutes: int, seconds: float, direction: str = "") -> float:
    """Convert Degrees-Minutes-Seconds to decimal degrees."""
    decimal = degrees + (minutes / 60.0) + (seconds / 3600.0)
    if direction.upper() in ("S", "W"):
        decimal = -decimal
    return decimal


def lat_lon_to_scene_coords(lat: float, lon: float, height: float = 0.0) -> tuple[float, float, float]:
    """Legacy flat-earth conversion (fallback when Cesium is not present)."""
    lat_ref_rad = math.radians(LAT_REF)

    delta_lat_rad = math.radians(lat - LAT_REF)
    delta_lon_rad = math.radians(lon - LON_REF)

    north_m = delta_lat_rad * EARTH_RADIUS_M
    east_m = delta_lon_rad * EARTH_RADIUS_M * math.cos(lat_ref_rad)

    north_cm = north_m * 100.0
    east_cm = east_m * 100.0
    height_cm = height * 100.0

    X = SCENE_ORIGIN_X + east_cm
    Z = SCENE_ORIGIN_Z - north_cm
    Y = SCENE_ORIGIN_Y + height_cm
    return (X, Y, Z)


def scene_coords_to_lat_lon(x: float, y: float, z: float) -> tuple[float, float]:
    """Legacy inverse: scene coordinates → lat/lon (flat-earth)."""
    east_m = (x - SCENE_ORIGIN_X) / 100.0
    north_m = -(z - SCENE_ORIGIN_Z) / 100.0

    lat_ref_rad = math.radians(LAT_REF)
    delta_lat_rad = north_m / EARTH_RADIUS_M
    delta_lon_rad = east_m / (EARTH_RADIUS_M * math.cos(lat_ref_rad))

    lat = LAT_REF + math.degrees(delta_lat_rad)
    lon = LON_REF + math.degrees(delta_lon_rad)
    return (lat, lon)


