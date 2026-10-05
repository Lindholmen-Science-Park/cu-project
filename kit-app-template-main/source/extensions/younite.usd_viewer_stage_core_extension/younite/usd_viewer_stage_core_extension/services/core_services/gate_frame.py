"""Gate USDA local metres → composed stage metres.

The live stage origin is the same CBO false origin Gate authors in
(SWEREF 99 12 00 E−145000, N−6400000, RH2000 up). Stage axes are
+X east, +Y up, −Z north. Gate stores (east, north, RH2000).

Web Twin still applies a seat Helmert because its extracted chairs predate
this centering. Do not add that offset here.

Lives in stage core so production copy-location can emit WGS84 without
loading the dev-only wayfinding extension. Cesium ``usd_to_latlon`` is a
different map.
"""

from __future__ import annotations

import math
from typing import Tuple

FALSE_EASTING = 145_000.0
FALSE_NORTHING = 6_400_000.0
# mellifica / CBO worked example — not pyproj EPSG:3006.
REF_LON = 11.987654067238672
REF_LAT = 57.699230432136844
REF_E = 149263.838
REF_N = 6397784.53

_WGS84_A = 6_378_137.0
_WGS84_F = 1.0 / 298.257223563
_WGS84_E2 = 2.0 * _WGS84_F - _WGS84_F * _WGS84_F


def _meters_per_degree(lat_deg: float) -> Tuple[float, float]:
    lat_rad = math.radians(lat_deg)
    sin_lat = math.sin(lat_rad)
    n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * sin_lat * sin_lat)
    m_lat = math.radians(1.0) * (
        _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * sin_lat * sin_lat) ** 1.5)
    )
    m_lon = math.radians(1.0) * n * math.cos(lat_rad)
    return m_lat, m_lon


def gate_local_to_usd(east_m: float, north_m: float, rh2000_m: float) -> Tuple[float, float, float]:
    """Gate local (east, north, RH2000) → stage (X, Y, Z) metres."""
    return (float(east_m), float(rh2000_m), -float(north_m))


def wgs84_to_gate_local(lon: float, lat: float) -> Tuple[float, float]:
    """Inverse of the mellifica linear map used by Gate's USDA `/to-wgs84`."""
    m_lat, m_lon = _meters_per_degree(REF_LAT)
    easting = REF_E + (float(lon) - REF_LON) * m_lon
    northing = REF_N + (float(lat) - REF_LAT) * m_lat
    return easting - FALSE_EASTING, northing - FALSE_NORTHING


def wgs84_rh_to_usd(lon: float, lat: float, rh2000_m: float) -> Tuple[float, float, float]:
    east, north = wgs84_to_gate_local(lon, lat)
    return gate_local_to_usd(east, north, rh2000_m)


def usd_to_wgs84_rh(x: float, y: float, z: float) -> Tuple[float, float, float]:
    """Stage (X east, Y up, Z) → (lon, lat, height). Height is stage Y."""
    m_lat, m_lon = _meters_per_degree(REF_LAT)
    easting = float(x) + FALSE_EASTING
    northing = -float(z) + FALSE_NORTHING
    lon = REF_LON + (easting - REF_E) / m_lon
    lat = REF_LAT + (northing - REF_N) / m_lat
    return float(lon), float(lat), float(y)
