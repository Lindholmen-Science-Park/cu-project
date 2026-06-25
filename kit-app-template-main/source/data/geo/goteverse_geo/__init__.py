"""
Goteverse geospatial CRS conversion — SWEREF / city-tile offsets + WGS84 runtime path.

Config: ``source/data/geo/city_tile_georef.json``
Examples: ``city-tile-georeferencing.mdc`` and ``city_tile_georef.json`` (``cboWorkedExample``).

Offline: add ``source/data/geo`` to ``sys.path`` then ``import goteverse_geo``.
Kit: ``crs_coordinate_service`` bootstraps the same package from stage_core.
"""

from .config import find_geo_data_dir, load_georef_config
from .crs_convert import (
    CrsConversionError,
    GeoPoint,
    TileLocalPoint,
    convert_geo_block,
    geo_point_to_runtime_usd,
    geo_point_to_sweref5845,
    geo_point_to_tile_local_m,
    geo_point_to_usd_tile_units,
    geo_point_to_wgs84,
    normalize_crs,
    parse_geo_block,
    sweref5845_to_tile_local_m,
    tile_local_m_to_usd_tile_units,
)

__all__ = [
    "CrsConversionError",
    "GeoPoint",
    "TileLocalPoint",
    "convert_geo_block",
    "find_geo_data_dir",
    "geo_point_to_runtime_usd",
    "geo_point_to_sweref5845",
    "geo_point_to_tile_local_m",
    "geo_point_to_usd_tile_units",
    "geo_point_to_wgs84",
    "load_georef_config",
    "normalize_crs",
    "parse_geo_block",
    "sweref5845_to_tile_local_m",
    "tile_local_m_to_usd_tile_units",
]
