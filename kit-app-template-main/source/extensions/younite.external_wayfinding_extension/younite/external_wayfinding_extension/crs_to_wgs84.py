"""WGS84 extraction for Gate API — works in Kit without pyproj when possible."""

from __future__ import annotations

import math
from typing import Any, Dict, Tuple

# ``city_tile_georef.json`` calibrationCheckpoint (Skandinavium anchor).
_REF_LON = 11.987666514336354
_REF_LAT = 57.69924423840406
_REF_SWEREF_E = 320488.377
_REF_SWEREF_N = 6399217.027

_WGS84_A = 6_378_137.0
_WGS84_F = 1.0 / 298.257223563
_WGS84_E2 = 2.0 * _WGS84_F - _WGS84_F * _WGS84_F


def _meters_per_degree(lat_deg: float) -> Tuple[float, float]:
    lat_rad = math.radians(lat_deg)
    sin_lat = math.sin(lat_rad)
    cos_lat = math.cos(lat_rad)
    n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * sin_lat * sin_lat)
    m_per_deg_lat = math.radians(1.0) * (
        _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * sin_lat * sin_lat) ** 1.5)
    )
    m_per_deg_lon = math.radians(1.0) * n * cos_lat
    return m_per_deg_lat, m_per_deg_lon


def sweref5845_to_wgs84_linear(
    easting: float,
    northing: float,
    height: float,
) -> Tuple[float, float, float]:
    """
    Local linearization around the Skandinavium SWEREF/WGS84 calibration point.

    Accurate enough for stadium-scale dev routing (~sub‑10 m over a few km).
    Used when pyproj is not available in the Kit Python environment.
    """
    m_lat, m_lon = _meters_per_degree(_REF_LAT)
    lon = _REF_LON + (float(easting) - _REF_SWEREF_E) / m_lon
    lat = _REF_LAT + (float(northing) - _REF_SWEREF_N) / m_lat
    return lon, lat, float(height)


def geo_block_to_api_point(geo: Dict[str, Any]) -> Dict[str, float]:
    """
    Convert a geo JSON block or API-native point to Gate ``{x: lon, y: lat, z}``.

    EPSG:4326 needs no pyproj. EPSG:5845/3006 uses pyproj when present, else
  linear anchor fallback (Kit runtime).
    """
    if not isinstance(geo, dict):
        raise ValueError("geo block must be an object")

    # Already API-native WGS84 (lon/lat/height).
    if "x" in geo and "y" in geo and not geo.get("crs"):
        return {
            "x": float(geo["x"]),
            "y": float(geo["y"]),
            "z": float(geo.get("z") or 0.0),
        }

    from younite.usd_viewer_stage_core_extension.services.core_services.crs_coordinate_service import (
        ensure_goteverse_geo_importable,
    )

    if not ensure_goteverse_geo_importable():
        raise RuntimeError("goteverse_geo package not found under source/data/geo")

    from goteverse_geo.crs_convert import CrsConversionError, geo_point_to_wgs84, parse_geo_block

    point = parse_geo_block(geo)
    try:
        lon, lat, h = geo_point_to_wgs84(point)
    except CrsConversionError:
        if point.crs in ("EPSG:5845", "EPSG:3006"):
            lon, lat, h = sweref5845_to_wgs84_linear(
                point.coordinates[0],
                point.coordinates[1],
                point.coordinates[2],
            )
        else:
            raise

    return {"x": float(lon), "y": float(lat), "z": float(h)}
