#!/usr/bin/env python3
"""
Offline verifier for ``goteverse_geo`` CRS conversion.

Uses ``city_tile_georef.json`` (CBO worked example) plus a small inline smoke set.
See ``city-tile-georeferencing.mdc`` for JSON shapes and axis orders.

  pip install pyproj
  python kit-app-template-main/source/data/geo/verify_crs_convert.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_GEO_DIR = Path(__file__).resolve().parent
if str(_GEO_DIR) not in sys.path:
    sys.path.insert(0, str(_GEO_DIR))

from goteverse_geo import convert_geo_block, load_georef_config, parse_geo_block  # noqa: E402


def _examples_from_georef(cfg: dict) -> list[dict]:
    examples: list[dict] = []
    cbo = cfg.get("cboWorkedExample") or {}
    sw = cbo.get("mellificaSweref991200") or {}
    if sw.get("northingM") is not None and sw.get("eastingM") is not None:
        examples.append(
            {
                "id": "cbo-mellifica",
                "description": "CBO mellifica SWEREF -> offset (northEastUp)",
                "geo": {
                    "crs": "EPSG:5845",
                    "coordinates": [sw["northingM"], sw["eastingM"], 0],
                    "axisOrder": sw.get("axisOrder", "northEastUp"),
                },
                "expectedTileLocalM": cbo.get("afterOffsetM"),
                "expectedOmniverseM": {
                    "x": (cbo.get("omniverseTileLocalM") or {}).get("x"),
                    "z": (cbo.get("omniverseTileLocalM") or {}).get("z"),
                },
            }
        )
    examples.extend(
        [
            {
                "id": "wgs84-google-order",
                "description": "WGS84 lat/lon (Google axisOrder) -> runtime wgs84 round-trip",
                "geo": {
                    "crs": "google",
                    "coordinates": [57.699244, 11.987667, 35.0],
                    "axisOrder": "latLonHeight",
                },
            },
        ]
    )
    return examples


def main() -> int:
    print("=== city_tile_georef.json ===")
    cfg = load_georef_config()
    print(json.dumps(cfg.get("falseOriginOffsetM"), indent=2))

    failed = 0
    for ex in _examples_from_georef(cfg):
        eid = ex.get("id", "?")
        geo = ex.get("geo") or {}
        print(f"\n--- {eid}: {ex.get('description', '')} ---")
        try:
            point = parse_geo_block(geo)
            tile = convert_geo_block(point, target="tile_local")
            wgs = convert_geo_block(point, target="wgs84")
            print("  tileLocalM:", tile.get("tileLocalM"))
            print("  usdTileUnits:", tile.get("usdTileUnits"))
            print("  wgs84:", wgs.get("wgs84"))
            exp = ex.get("expectedTileLocalM")
            if exp:
                tl = tile.get("tileLocalM") or {}
                for k in ("east", "north"):
                    if k in exp and abs(float(tl.get(k, 0)) - float(exp[k])) > 0.1:
                        raise ValueError(f"tileLocalM.{k} expected {exp[k]}, got {tl.get(k)}")
                om = ex.get("expectedOmniverseM") or {}
                usd = tile.get("usdTileUnits") or {}
                if om.get("x") is not None and abs(float(usd.get("x", 0)) - float(om["x"])) > 0.5:
                    raise ValueError(f"omniverse x expected {om['x']}, got {usd.get('x')}")
                if om.get("z") is not None and abs(float(usd.get("z", 0)) - float(om["z"])) > 0.5:
                    raise ValueError(f"omniverse z expected {om['z']}, got {usd.get('z')}")
        except Exception as e:
            print(f"  FAILED: {e}")
            failed += 1

    if failed:
        print(f"\n{failed} example(s) failed (install pyproj if CRS transform errors).")
        return 1
    print("\nAll examples OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
