"""
CRS → SWEREF 99 12 00 / tile-local / WGS84 / USD tile-unit conversion.

Requires ``pyproj`` for transforms between CRSs (``pip install pyproj`` for offline
scripts). When source and target CRS match, or source is already EPSG:5845/3006,
coordinates are used directly without PROJ.

See ``city-tile-georeferencing.mdc``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .config import (
    authoring_epsg_compound,
    city_tile_meters_per_unit,
    current_meters_per_unit,
    false_origin_offset_m,
    load_georef_config,
)
from .crs_aliases import CRS_ALIASES, DEFAULT_AXIS_ORDER

CoordinateSeq = Sequence[float]
GeoDict = Dict[str, Any]


class CrsConversionError(ValueError):
    """Invalid CRS, coordinates, or missing pyproj for a transform."""


@dataclass(frozen=True)
class GeoPoint:
    """Normalized geographic point with CRS metadata."""

    crs: str
    axis_order: str
    coordinates: Tuple[float, float, float]

    @property
    def easting(self) -> float:
        return self.coordinates[0]

    @property
    def northing(self) -> float:
        return self.coordinates[1]

    @property
    def height(self) -> float:
        return self.coordinates[2]

    def as_dict(self) -> GeoDict:
        return {
            "crs": self.crs,
            "axisOrder": self.axis_order,
            "coordinates": list(self.coordinates),
        }


@dataclass(frozen=True)
class TileLocalPoint:
    """CBO tile-local metres after false-origin offset."""

    east_m: float
    north_m: float
    up_m: float

    def as_usd_tile_units(self, meters_per_unit: Optional[float] = None) -> Tuple[float, float, float]:
        return tile_local_m_to_usd_tile_units(
            self.east_m, self.north_m, self.up_m, meters_per_unit=meters_per_unit
        )


def normalize_crs(crs: str) -> str:
    raw = str(crs or "").strip()
    if not raw:
        raise CrsConversionError("geo.crs is required")
    key = raw.lower().replace(" ", "").replace("_", "")
    if key in CRS_ALIASES:
        return CRS_ALIASES[key]
    upper = raw.upper()
    if upper.startswith("EPSG:"):
        return upper
    if raw.isdigit():
        return f"EPSG:{raw}"
    raise CrsConversionError(f"Unknown CRS: {crs!r} (add alias in crs_aliases.py or use EPSG:code)")


def _default_axis_order(epsg: str) -> str:
    return DEFAULT_AXIS_ORDER.get(epsg, "eastNorthUp")


def _coerce_triple(coords: CoordinateSeq) -> Tuple[float, float, float]:
    if coords is None or len(coords) < 2:
        raise CrsConversionError("coordinates must have at least two values")
    x = float(coords[0])
    y = float(coords[1])
    z = float(coords[2]) if len(coords) > 2 else 0.0
    return x, y, z


def _order_for_proj(
    crs: str, axis_order: str, coords: Tuple[float, float, float]
) -> Tuple[float, float, float]:
    """Return (x, y, z) in CRS-native order for pyproj ``always_xy=True``."""
    order = (axis_order or _default_axis_order(crs)).lower()
    a, b, h = coords
    if order in ("lonlatheight", "lonlat", "xy"):
        return a, b, h
    if order in ("latlonheight", "latlon", "google"):
        return b, a, h
    if order in ("eastnorthup", "enu", "en"):
        return a, b, h
    if order in ("northeastup", "ne", "mellifica", "cbo"):
        # mellifica.se / CBO paste order: northing first, easting second
        return b, a, h
    raise CrsConversionError(f"Unsupported axisOrder: {axis_order!r}")


def parse_geo_block(geo: GeoDict) -> GeoPoint:
    """Parse a ``geo`` object from JSON (CMS, engine, API payloads)."""
    if not isinstance(geo, dict):
        raise CrsConversionError("geo block must be an object")
    crs = normalize_crs(str(geo.get("crs") or ""))
    axis = str(geo.get("axisOrder") or geo.get("axis_order") or _default_axis_order(crs))
    raw = geo.get("coordinates")
    if raw is None and all(k in geo for k in ("x", "y")):
        raw = [geo["x"], geo["y"], geo.get("z", 0)]
    if raw is None:
        raise CrsConversionError("geo.coordinates (or x/y/z) required")
    coords = _coerce_triple(raw)
    ordered = _order_for_proj(crs, axis, coords)
    return GeoPoint(crs=crs, axis_order=axis, coordinates=ordered)


def _require_pyproj():
    try:
        from pyproj import Transformer  # noqa: F401
    except ImportError as e:
        raise CrsConversionError(
            "pyproj is required for CRS transforms (pip install pyproj). "
            "EPSG:5845/3006 passthrough and EPSG:4326 runtime via GeoCoordinateService "
            "still work without it when coordinates are already in the target CRS."
        ) from e


def _transform_crs(
    x: float,
    y: float,
    z: float,
    source_epsg: str,
    target_epsg: str,
) -> Tuple[float, float, float]:
    if source_epsg == target_epsg:
        return x, y, z
    _require_pyproj()
    from pyproj import Transformer

    t = Transformer.from_crs(source_epsg, target_epsg, always_xy=True)
    out = t.transform(x, y, z)
    if len(out) == 2:
        return float(out[0]), float(out[1]), float(z)
    return float(out[0]), float(out[1]), float(out[2])


def geo_point_to_sweref5845(point: GeoPoint) -> Tuple[float, float, float]:
    """Project any supported CRS to EPSG:5845 (E, N, RH2000)."""
    target = authoring_epsg_compound()
    x, y, z = point.coordinates
    if point.crs in ("EPSG:5845", "EPSG:3006"):
        if point.crs == "EPSG:3006":
            return x, y, z
        return x, y, z
    return _transform_crs(x, y, z, point.crs, target)


def sweref5845_to_tile_local_m(
    easting: float,
    northing: float,
    height: float,
    *,
    config: Optional[Dict[str, Any]] = None,
) -> TileLocalPoint:
    ox, oy, oz = false_origin_offset_m(config)
    return TileLocalPoint(
        east_m=easting + ox,
        north_m=northing + oy,
        up_m=height + oz,
    )


def geo_point_to_tile_local_m(
    point: GeoPoint,
    *,
    config: Optional[Dict[str, Any]] = None,
) -> TileLocalPoint:
    """CBO pipeline: source CRS → SWEREF 5845 → false-origin tile-local metres."""
    e, n, h = geo_point_to_sweref5845(point)
    return sweref5845_to_tile_local_m(e, n, h, config=config)


def tile_local_m_to_usd_tile_units(
    east_m: float,
    north_m: float,
    up_m: float,
    *,
    meters_per_unit: Optional[float] = None,
) -> Tuple[float, float, float]:
    """
    Tile-local metres → USD under city tile root (+X east, +Y up, −Z north).

    Defaults to ``cityTileMetersPerUnit`` (1) — CBO/OV translate values are in this space.
    Pass ``current_meters_per_unit()`` only when converting into the main scene unit system.
    """
    mpu = city_tile_meters_per_unit() if meters_per_unit is None else float(meters_per_unit)
    if mpu <= 0:
        raise CrsConversionError(f"invalid metersPerUnit: {mpu}")
    scale = 1.0 / mpu
    return (
        east_m * scale,
        up_m * scale,
        -north_m * scale,
    )


def geo_point_to_usd_tile_units(
    point: GeoPoint,
    *,
    meters_per_unit: Optional[float] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Tuple[float, float, float]:
    local = geo_point_to_tile_local_m(point, config=config)
    return local.as_usd_tile_units(meters_per_unit=meters_per_unit)


def geo_point_to_wgs84(point: GeoPoint) -> Tuple[float, float, float]:
    """Return (lon, lat, WGS84 ellipsoidal height m)."""
    x, y, z = point.coordinates
    if point.crs == "EPSG:4326":
        return x, y, z
    return _transform_crs(x, y, z, point.crs, "EPSG:4326")


def convert_geo_block(
    geo: Union[GeoDict, GeoPoint],
    *,
    target: str = "tile_local",
    meters_per_unit: Optional[float] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    High-level conversion from a geo JSON block.

    ``target``:
      - ``sweref5845`` — (easting, northing, rh2000_m)
      - ``tile_local`` — tile-local metres + USD tile units
      - ``wgs84`` — (lon, lat, height_m)
      - ``usd_tile`` — USD x,y,z under city tile root only
    """
    point = geo if isinstance(geo, GeoPoint) else parse_geo_block(geo)
    result: Dict[str, Any] = {"source": point.as_dict(), "target": target}

    if target == "sweref5845":
        e, n, h = geo_point_to_sweref5845(point)
        result["sweref5845"] = {"easting": e, "northing": n, "height": h}
        return result

    if target == "wgs84":
        lon, lat, h = geo_point_to_wgs84(point)
        result["wgs84"] = {"lon": lon, "lat": lat, "height": h}
        return result

    local = geo_point_to_tile_local_m(point, config=config)
    usd = local.as_usd_tile_units(meters_per_unit=meters_per_unit)

    if target == "tile_local":
        result["tileLocalM"] = {
            "east": local.east_m,
            "north": local.north_m,
            "up": local.up_m,
        }
        result["usdTileUnits"] = {"x": usd[0], "y": usd[1], "z": usd[2]}
        return result

    if target == "usd_tile":
        result["usdTileUnits"] = {"x": usd[0], "y": usd[1], "z": usd[2]}
        return result

    raise CrsConversionError(f"unknown target: {target!r}")


def geo_point_to_runtime_usd(
    point: GeoPoint,
    *,
    geo_service=None,
) -> Optional[Tuple[float, float, float]]:
    """
    Runtime path: any CRS → WGS84 → ``GeoCoordinateService.latlon_to_usd``.

    ``geo_service`` must be ready (or pass None to resolve from stage_core).
    """
    lon, lat, h = geo_point_to_wgs84(point)
    if geo_service is None:
        try:
            from younite.usd_viewer_stage_core_extension import get_geo_coordinate_service

            geo_service = get_geo_coordinate_service()
        except Exception:
            geo_service = None
    if not geo_service or not getattr(geo_service, "ready", False):
        return None
    return geo_service.latlon_to_usd(lat, lon, h)
