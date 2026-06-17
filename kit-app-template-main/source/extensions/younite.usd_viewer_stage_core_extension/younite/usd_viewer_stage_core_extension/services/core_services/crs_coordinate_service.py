"""
Kit integration for ``goteverse_geo`` — CRS payloads → tile-local / WGS84 / USD world.

Bootstraps ``source/data/geo`` onto ``sys.path`` so the shared package works in
extensions and offline scripts alike.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


def ensure_goteverse_geo_importable() -> bool:
    """Add ``source/data/geo`` to sys.path if ``goteverse_geo`` is not importable."""
    try:
        import goteverse_geo  # noqa: F401

        return True
    except ImportError:
        pass

    candidates: list[Path] = []
    try:
        probe = Path(__file__).resolve()
        for _ in range(16):
            geo_dir = None
            if probe.name.lower() == "source" and (probe / "data" / "geo").is_dir():
                geo_dir = probe / "data" / "geo"
            elif probe.name.lower() == "kit-app-template-main" and (
                probe / "source" / "data" / "geo"
            ).is_dir():
                geo_dir = probe / "source" / "data" / "geo"
            if geo_dir is not None:
                candidates.append(geo_dir)
            if probe.parent == probe:
                break
            probe = probe.parent
    except Exception:
        pass

    for geo_dir in candidates:
        geo_parent = str(geo_dir)
        if geo_parent not in sys.path:
            sys.path.insert(0, geo_parent)
        try:
            import importlib

            importlib.invalidate_caches()
            import goteverse_geo  # noqa: F401

            return True
        except ImportError:
            continue
    return False


def _import_geo():
    if not ensure_goteverse_geo_importable():
        raise ImportError("goteverse_geo package not found under source/data/geo")
    from goteverse_geo import (  # noqa: WPS433
        CrsConversionError,
        convert_geo_block,
        geo_point_to_runtime_usd,
        parse_geo_block,
    )

    return CrsConversionError, convert_geo_block, geo_point_to_runtime_usd, parse_geo_block


def convert_geo_payload_to_results(
    geo: Dict[str, Any],
    *,
    include_runtime_usd: bool = True,
    meters_per_unit: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Convert a ``geo`` JSON block to tile-local + optional composed-world USD.

    Returns dict with ``success``, ``tileLocalM``, ``usdTileUnits``, optional
    ``wgs84``, ``usdWorld`` (via GeoCoordinateService when ready).
    """
    CrsConversionError, convert_geo_block, geo_point_to_runtime_usd, parse_geo_block = _import_geo()

    try:
        point = parse_geo_block(geo)
        tile = convert_geo_block(point, target="tile_local", meters_per_unit=meters_per_unit)
        out: Dict[str, Any] = {
            "success": True,
            "source": tile.get("source"),
            "tileLocalM": tile.get("tileLocalM"),
            "usdTileUnits": tile.get("usdTileUnits"),
        }
        try:
            wgs = convert_geo_block(point, target="wgs84")
            out["wgs84"] = wgs.get("wgs84")
        except CrsConversionError as e:
            out["wgs84Error"] = str(e)

        if include_runtime_usd:
            try:
                from .geo_coordinate_service import get_geo_coordinate_service

                geo_svc = get_geo_coordinate_service()
                world = geo_point_to_runtime_usd(point, geo_service=geo_svc)
                if world:
                    out["usdWorld"] = {"x": world[0], "y": world[1], "z": world[2]}
                else:
                    out["usdWorldError"] = "GeoCoordinateService not ready"
            except Exception as e:
                out["usdWorldError"] = str(e)
        return out
    except Exception as e:
        return {"success": False, "error": str(e)}


def read_stage_meters_per_unit() -> float:
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage:
            mpu = stage.GetMetadata("metersPerUnit")
            if mpu:
                return float(mpu)
    except Exception:
        pass
    try:
        from goteverse_geo.config import current_meters_per_unit

        return current_meters_per_unit()
    except Exception:
        return 0.01


def _jf_geo(v: float) -> float:
    x = float(v)
    if abs(x) < 1e-9:
        return 0.0
    return x


def world_xyz_to_geo_clipboard(x: float, y: float, z: float) -> Dict[str, Any]:
    """
    Build WGS84 + SWEREF/tile-local geo blocks from composed-world USD XYZ.

    Used by USD Edit marker clipboard. WGS84 uses ``GeoCoordinateService``;
    SWEREF/tile-local uses ``goteverse_geo`` (pyproj). See ``city-tile-georeferencing.mdc``.
    """
    out: Dict[str, Any] = {
        "geoReady": False,
        "usdWorld": {"x": _jf_geo(x), "y": _jf_geo(y), "z": _jf_geo(z)},
        "notes": [],
    }

    try:
        from .geo_coordinate_service import get_geo_coordinate_service

        geo_svc = get_geo_coordinate_service()
        if geo_svc and geo_svc.ready:
            ll = geo_svc.usd_to_latlon(float(x), float(y), float(z))
            if ll:
                lat, lon, h = ll
                out["wgs84"] = {
                    "crs": "EPSG:4326",
                    "coordinates": [_jf_geo(lon), _jf_geo(lat), _jf_geo(h)],
                    "axisOrder": "lonLatHeight",
                }
                out["geoReady"] = True
        else:
            out["notes"].append("GeoCoordinateService not ready — load scene with CesiumGeoreference.")
    except Exception as exc:
        out["notes"].append(f"WGS84: {exc}")

    if out.get("wgs84"):
        try:
            if not ensure_goteverse_geo_importable():
                raise ImportError("goteverse_geo not found")
            from goteverse_geo import (  # noqa: WPS433
                geo_point_to_sweref5845,
                parse_geo_block,
                sweref5845_to_tile_local_m,
            )

            point = parse_geo_block(out["wgs84"])
            e, n, rh = geo_point_to_sweref5845(point)
            out["sweref5845"] = {
                "crs": "EPSG:5845",
                "coordinates": [_jf_geo(e), _jf_geo(n), _jf_geo(rh)],
                "axisOrder": "eastNorthUp",
            }
            local = sweref5845_to_tile_local_m(e, n, rh)
            out["cityTileLocalM"] = {
                "east": _jf_geo(local.east_m),
                "north": _jf_geo(local.north_m),
                "up": _jf_geo(local.up_m),
                "omniverseXZY": {
                    "x": _jf_geo(local.east_m),
                    "y": _jf_geo(local.up_m),
                    "z": _jf_geo(-local.north_m),
                },
            }
            out["notes"].append(
                "sweref5845 via pyproj. For CBO/mellifica city-mesh alignment, "
                "compare latlong.mellifica.se — municipal SWEREF may differ."
            )
        except Exception as exc:
            out["notes"].append(f"SWEREF/tile-local: {exc}")

    return out
