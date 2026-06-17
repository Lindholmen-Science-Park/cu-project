"""Load ``city_tile_georef.json`` and locate ``source/data/geo``."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

_GEOREF_FILENAME = "city_tile_georef.json"


def find_data_dir(start: Optional[Path] = None) -> Optional[Path]:
    """Return ``kit-app-template-main/source/data`` if discoverable."""
    try:
        probe = (start or Path(__file__).resolve())
        for _ in range(16):
            if probe.name.lower() == "source" and (probe / "data").is_dir():
                return probe / "data"
            if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data").is_dir():
                return probe / "source" / "data"
            if probe.parent == probe:
                break
            probe = probe.parent
    except Exception:
        pass
    return None


def find_geo_data_dir(start: Optional[Path] = None) -> Optional[Path]:
    data = find_data_dir(start)
    if data and (data / "geo").is_dir():
        return data / "geo"
    return None


def georef_config_path(start: Optional[Path] = None) -> Optional[Path]:
    geo_dir = find_geo_data_dir(start)
    if not geo_dir:
        return None
    path = geo_dir / _GEOREF_FILENAME
    return path if path.is_file() else None


@lru_cache(maxsize=1)
def load_georef_config() -> Dict[str, Any]:
    """Load city tile georef JSON; falls back to embedded defaults if file missing."""
    path = georef_config_path()
    if path:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return _default_georef()


def _default_georef() -> Dict[str, Any]:
    return {
        "authoringCrs": {
            "epsgHorizontal": "EPSG:3006",
            "epsgCompound": "EPSG:5845",
            "axisOrder": "eastNorthUp",
        },
        "falseOriginOffsetM": {
            "easting": -145000,
            "northing": -6400000,
            "height": 0,
        },
        "stageUnitsMigration": {
            "currentMainSceneMetersPerUnit": 0.01,
            "targetMetersPerUnit": 1,
        },
        "cityTileMetersPerUnit": 1,
    }


def false_origin_offset_m(config: Optional[Dict[str, Any]] = None) -> tuple[float, float, float]:
    cfg = config or load_georef_config()
    off = cfg.get("falseOriginOffsetM") or {}
    return (
        float(off.get("easting", -145000)),
        float(off.get("northing", -6400000)),
        float(off.get("height", 0)),
    )


def authoring_epsg_compound(config: Optional[Dict[str, Any]] = None) -> str:
    cfg = config or load_georef_config()
    auth = cfg.get("authoringCrs") or {}
    return str(auth.get("epsgCompound") or "EPSG:5845")


def current_meters_per_unit(config: Optional[Dict[str, Any]] = None) -> float:
    """Main composed scene ``metersPerUnit`` (0.01 cm today → 1 m after migration)."""
    cfg = config or load_georef_config()
    mig = cfg.get("stageUnitsMigration") or {}
    try:
        return float(mig.get("currentMainSceneMetersPerUnit", 0.01))
    except (TypeError, ValueError):
        return 0.01


def city_tile_meters_per_unit(config: Optional[Dict[str, Any]] = None) -> float:
    """City tile payload uses metres (``metersPerUnit = 1``). CBO OV coords are in this space."""
    cfg = config or load_georef_config()
    try:
        return float(cfg.get("cityTileMetersPerUnit", 1))
    except (TypeError, ValueError):
        return 1.0


def resolve_georef_path_from_env() -> Optional[Path]:
    raw = os.environ.get("GOTEVERSE_GEOREF_JSON", "").strip()
    if raw and Path(raw).is_file():
        return Path(raw)
    return georef_config_path()
