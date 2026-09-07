"""
One-shot script: fetch Gothenburg road + railway network from OSM and produce:
  1. gothenburg_roads.usda  — visual BasisCurves (colour-coded by road / rail type)
  2. gothenburg_graph.json  — pathfinding graph (nodes + bidirectional adjacency)

Highway ways: ``highway=*`` (motorway … cycleway) as before.

Railway ways: ``railway=tram|light_rail|rail|subway|…`` in the same-radius
Overpass query (union). Edge ``class`` in the graph JSON is ``tram``,
``light_rail``, or ``rail_heavy`` — consumed by ``OsmGraphService.MODE_COSTS``
modes ``tram`` / ``train`` / ``car`` / etc.

Ferries are not fetched (separate data model). Delete ``osm_cache.json`` and
re-run, or use ``--force`` / ``set OSM_FORCE_REFETCH=1`` to refetch after
 changing filters.

Coordinate conversion is the same ENU math as ``GeoCoordinateService``
(Cesium georeference origin + ``metersPerUnit``) plus the CBO city-tile XZ
offset from ``city_tile_georef.json`` when ``/Cesium_World_Terrain`` has no
tileset translate. That puts roads on the composed city (~4200, 2100) instead
of Cesium origin (0, 0). **Y is a stadium-ground placeholder here** — run
``bake_roads.bat`` (Kit ``bake_terrain_roads.py``) for terrain-following Y.

Requires: stdlib only (no pxr).
"""

import json
import math
import os
import re
import urllib.parse
import urllib.request

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

LAT_REF = 57.6993
LON_REF = 11.9877
RADIUS_M = 3000

MAIN_SCENE = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "scenes", "main_scene.usda",
))

# WGS-84 ellipsoid
_WGS84_A = 6_378_137.0
_WGS84_B = 6_356_752.314245
_WGS84_E2 = 1.0 - (_WGS84_B ** 2) / (_WGS84_A ** 2)

HIGHWAY_FILTER = (
    "motorway|trunk|primary|secondary|tertiary|"
    "residential|unclassified|living_street|"
    "footway|pedestrian|path|cycleway|steps"
)

# ``railway=*`` values to pull from Overpass (excludes disused / abandoned —
# not useful for live routing; add there if you need disused for visuals).
RAILWAY_FILTER = (
    "tram|light_rail|rail|subway|narrow_gauge|preserved|monorail|construction"
)

ROAD_STYLES = {
    "motorway":    {"color": (0.90, 0.15, 0.15), "width": 14.0, "y_offset": 0},
    "trunk":       {"color": (0.95, 0.45, 0.10), "width": 10.0, "y_offset": 0.20},
    "primary":     {"color": (0.95, 0.80, 0.15), "width": 7.0,  "y_offset": 0.40},
    "secondary":   {"color": (0.35, 0.65, 0.90), "width": 6.0,  "y_offset": 0.60},
    "tertiary":    {"color": (0.35, 0.80, 0.35), "width": 5.0,  "y_offset": 0.80},
    "residential": {"color": (0.72, 0.72, 0.72), "width": 4.0,  "y_offset": 1.00},
    "pedestrian":  {"color": (0.85, 0.65, 0.90), "width": 2.50, "y_offset": 1.20},
    "steps":       {"color": (0.60, 0.40, 0.25), "width": 1.50, "y_offset": 1.30},
    # Railway (distinct palette; narrow widths read as "tracks" at city scale)
    "rail_tram":       {"color": (0.95, 0.75, 0.10), "width": 1.20, "y_offset": 0.05},
    "rail_light_rail": {"color": (0.20, 0.90, 0.85), "width": 1.30, "y_offset": 0.05},
    "rail_subway":     {"color": (0.55, 0.20, 0.85), "width": 2.00, "y_offset": 0},
    "rail_main":       {"color": (0.45, 0.35, 0.28), "width": 2.20, "y_offset": 0},
}

# Coarser class used for mode-aware routing (see osm_graph_service.MODE_COSTS).
# Every *visual* category below maps to exactly one routing class string
# stored on each graph edge: road-style five-way + ``tram`` / ``light_rail`` /
# ``rail_heavy``.
CLASS_OF_CATEGORY = {
    "motorway":    "highway",
    "trunk":       "highway",
    "primary":     "arterial",
    "secondary":   "arterial",
    "tertiary":    "residential",
    "residential": "residential",
    "pedestrian":  "pedestrian",
    "steps":       "steps",
    "rail_tram":       "tram",
    "rail_light_rail": "light_rail",
    "rail_subway":     "rail_heavy",
    "rail_main":       "rail_heavy",
}

# Map OSM ``railway=*`` value → visual key in ROAD_STYLES
RAILWAY_VALUE_TO_VISUAL: dict[str, str] = {
    "tram":         "rail_tram",
    "light_rail":   "rail_light_rail",
    "subway":       "rail_subway",
    "rail":         "rail_main",
    "narrow_gauge": "rail_main",
    "preserved":    "rail_main",
    "monorail":     "rail_main",
    "construction": "rail_main",
}

# OSM wheelchair=* values we recognise. Anything else → None.
_WHEELCHAIR_VALUES = ("yes", "no", "limited")


# ---------------------------------------------------------------------------
# Coordinate conversion — Cesium ENU + CBO city XZ (same as GeoCoordinateService)
# ---------------------------------------------------------------------------

_GEOREF_JSON = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "geo", "city_tile_georef.json",
))
_TILESET_UNSET_XZ_M = 50.0

_conv = None  # set by init_latlon_converter()


class _LatLonToCity:
    """Local tangent ENU at the Cesium origin, optional tileset / CBO XZ offset."""

    def __init__(self, origin_lat, origin_lon, origin_height, scale, ox, oy, oz):
        self.origin_lat = float(origin_lat)
        self.origin_lon = float(origin_lon)
        self.origin_height = float(origin_height)
        self.scale = float(scale)
        self.ox = float(ox)
        self.oy = float(oy)
        self.oz = float(oz)
        self.placeholder_y = 0.0
        sin_lat = math.sin(math.radians(self.origin_lat))
        cos_lat = math.cos(math.radians(self.origin_lat))
        n_prime = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * sin_lat * sin_lat)
        self.m_per_deg_lat = math.radians(1.0) * (
            _WGS84_A * (1.0 - _WGS84_E2)
            / ((1.0 - _WGS84_E2 * sin_lat * sin_lat) ** 1.5)
        )
        self.m_per_deg_lon = math.radians(1.0) * n_prime * cos_lat

    def convert(self, lat, lon, height=0.0):
        d_lat = lat - self.origin_lat
        d_lon = lon - self.origin_lon
        d_h = height - self.origin_height
        east_m = d_lon * self.m_per_deg_lon
        north_m = d_lat * self.m_per_deg_lat
        x = east_m * self.scale + self.ox
        y = d_h * self.scale + self.oy
        z = -north_m * self.scale + self.oz
        return (x, y, z)


def _parse_georef_from_usda(path):
    """Read Cesium origin, metersPerUnit, and tileset translate from a USDA file."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Scene not found: {path}")
    with open(path, encoding="utf-8") as f:
        text = f.read()

    def _grab_origin(attr, default=None):
        m = re.search(
            rf"double cesium:georeferenceOrigin:{attr}\s*=\s*([^\s]+)",
            text,
        )
        if not m:
            if default is None:
                raise RuntimeError(f"cesium:georeferenceOrigin:{attr} not found in {path}")
            return float(default)
        return float(m.group(1))

    lat = _grab_origin("latitude")
    lon = _grab_origin("longitude")
    height = _grab_origin("height", 0.0)
    mpu_m = re.search(r"metersPerUnit\s*=\s*([0-9.eE+-]+)", text)
    mpu = float(mpu_m.group(1)) if mpu_m else 1.0
    scale = 1.0 / mpu if mpu else 1.0

    ox = oy = oz = 0.0
    block_m = re.search(
        r'def CesiumTilesetPrim "Cesium_World_Terrain".*?(?=\ndef |\Z)',
        text,
        re.S,
    )
    if block_m:
        tm = re.search(
            r'double3 xformOp:translate\s*=\s*\(([^)]+)\)',
            block_m.group(0),
        )
        if tm:
            parts = [float(p.strip()) for p in tm.group(1).split(",")]
            if len(parts) >= 3:
                ox, oy, oz = parts[0], parts[1], parts[2]
    return lat, lon, height, scale, (ox, oy, oz)


def _read_georef_from_stage(stage):
    """Same fields as GeoCoordinateService.load_from_stage()."""
    mpu = stage.GetMetadata("metersPerUnit") or 1.0
    scale = 1.0 / float(mpu)
    prim = stage.GetPrimAtPath("/CesiumGeoreference")
    if not prim or not prim.IsValid():
        raise RuntimeError("No /CesiumGeoreference prim on stage")
    lat = prim.GetAttribute("cesium:georeferenceOrigin:latitude").Get()
    lon = prim.GetAttribute("cesium:georeferenceOrigin:longitude").Get()
    height = prim.GetAttribute("cesium:georeferenceOrigin:height").Get()
    if lat is None or lon is None:
        raise RuntimeError("georeference origin attributes missing")
    ox = oy = oz = 0.0
    try:
        from pxr import UsdGeom
        tileset = stage.GetPrimAtPath("/Cesium_World_Terrain")
        if tileset and tileset.IsValid():
            for op in UsdGeom.Xformable(tileset).GetOrderedXformOps():
                if op.GetOpName() == "xformOp:translate":
                    val = op.Get()
                    if val is not None:
                        ox, oy, oz = float(val[0]), float(val[1]), float(val[2])
                    break
    except Exception:
        pass
    return float(lat), float(lon), float(height or 0.0), scale, (ox, oy, oz)


def _load_cbo_pin():
    with open(_GEOREF_JSON, encoding="utf-8") as f:
        cfg = json.load(f)
    ex = cfg.get("cboWorkedExample") or {}
    wgs = ex.get("wgs84") or {}
    usd = ex.get("omniverseTileLocalM") or {}
    return (
        float(wgs["lat"]),
        float(wgs["lon"]),
        float(usd["x"]),
        float(usd["y"]),
        float(usd["z"]),
    )


def _apply_cbo_city_xz(conv: _LatLonToCity):
    plat, plon, px, py, pz = _load_cbo_pin()
    conv.placeholder_y = py
    if math.hypot(conv.ox, conv.oz) >= _TILESET_UNSET_XZ_M:
        print(
            f"  Tileset XZ already set ({conv.ox:.1f}, {conv.oz:.1f}) - "
            "skipping CBO city offset"
        )
        return
    cx, _, cz = conv.convert(plat, plon, 0.0)
    conv.ox += px - cx
    conv.oz += pz - cz
    print(
        f"  Cesium tileset XZ unset - applied CBO city offset "
        f"({conv.ox:.1f}, {conv.oz:.1f}) so OSM sits on the tiles"
    )


def init_latlon_converter(*, stage=None):
    """Build the converter from a live Kit stage or from main_scene.usda."""
    global _conv
    if stage is not None:
        lat, lon, height, scale, tileset = _read_georef_from_stage(stage)
        print("  Georeference read from live stage")
    else:
        lat, lon, height, scale, tileset = _parse_georef_from_usda(MAIN_SCENE)
        print(f"  Georeference read from {MAIN_SCENE}")
    ox, oy, oz = tileset
    _conv = _LatLonToCity(lat, lon, height, scale, ox, oy, oz)
    print(
        f"  Origin ({lat:.6f}, {lon:.6f}, h={height:.1f} m), scale={scale}, "
        f"tileset=({ox:.1f}, {oy:.1f}, {oz:.1f})"
    )
    _apply_cbo_city_xz(_conv)
    sx, sy, sz = _conv.convert(LAT_REF, LON_REF, 0.0)
    print(
        f"  Overpass ref {LAT_REF}, {LON_REF} -> USD "
        f"({sx:.1f}, {_conv.placeholder_y:.1f}, {sz:.1f})"
    )
    return _conv


def latlon_to_scene(lat, lon, height=0.0):
    """Return (x, y, z) in composed city metres. Call init_latlon_converter first."""
    if _conv is None:
        raise RuntimeError("init_latlon_converter() was not called")
    return _conv.convert(lat, lon, height)


def placeholder_ground_y():
    """Stadium-ground Y for flat generate output (bake replaces with raycasts)."""
    return _conv.placeholder_y if _conv else 0.0


def city_xz_offset_m():
    """CBO / tileset XZ offset applied on top of Cesium ENU (written into graph meta)."""
    if _conv is None:
        return (0.0, 0.0)
    return (_conv.ox, _conv.oz)


def categorise_highway(tag: str) -> str:
    if tag in ("motorway",):
        return "motorway"
    if tag in ("trunk",):
        return "trunk"
    if tag in ("primary",):
        return "primary"
    if tag in ("secondary",):
        return "secondary"
    if tag in ("tertiary",):
        return "tertiary"
    if tag in ("residential", "living_street", "unclassified"):
        return "residential"
    if tag in ("footway", "pedestrian", "path", "cycleway"):
        return "pedestrian"
    if tag == "steps":
        return "steps"
    return "residential"


def categorise(tags: dict) -> str:
    """Return a visual / bucket key (``ROAD_STYLES``) for a way's tag dict."""
    rw = tags.get("railway")
    if rw is not None and str(rw).strip():
        k = str(rw).strip().lower()
        return RAILWAY_VALUE_TO_VISUAL.get(k, "rail_main")
    h = tags.get("highway", "residential")
    if h is None:
        h = "residential"
    return categorise_highway(str(h).strip() or "residential")


def class_of(category: str) -> str:
    """Map a visual category → routing class (``OsmGraphService`` edge class)."""
    return CLASS_OF_CATEGORY.get(category, "residential")


def wheelchair_access(tags):
    """Return 'yes' / 'no' / 'limited' / None from way.tags['wheelchair']."""
    val = tags.get("wheelchair")
    if val in _WHEELCHAIR_VALUES:
        return val
    return None


# ---------------------------------------------------------------------------
# Overpass API
# ---------------------------------------------------------------------------

CACHE_FILE = os.path.join(os.path.dirname(__file__), "osm_cache.json")


def fetch(force: bool = False) -> dict:
    force = force or os.environ.get("OSM_FORCE_REFETCH", "").strip() in (
        "1", "true", "yes", "y",
    )
    if os.path.exists(CACHE_FILE) and not force:
        print(f"Using cached OSM data from {CACHE_FILE}")
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        print(f"  {len(data['elements'])} elements from cache")
        return data
    if force and os.path.exists(CACHE_FILE):
        print("OSM_FORCE_REFETCH=1 (or --force) — refetching, ignoring cache")

    # Union: carriageways + heavy / light / tram rail (ferries omitted).
    query = (
        f"[out:json][timeout:90];"
        f"("
        f'way["highway"~"^({HIGHWAY_FILTER})$"](around:{RADIUS_M},{LAT_REF},{LON_REF});'
        f'way["railway"~"^({RAILWAY_FILTER})$"](around:{RADIUS_M},{LAT_REF},{LON_REF});'
        f");"
        f"(._;>;);out body;"
    )
    print("Fetching from Overpass API …")
    url = "https://overpass-api.de/api/interpreter"
    body = urllib.parse.urlencode({"data": query}).encode()
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "OmniKit-OSM/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode())
    print(f"  Got {len(data['elements'])} elements")

    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)
    print(f"  Cached to {CACHE_FILE}")
    return data


# ---------------------------------------------------------------------------
# Build USDA (visual) + graph JSON (pathfinding)
# ---------------------------------------------------------------------------

def _distance_m(ax, az, bx, bz):
    return math.hypot(bx - ax, bz - az)


def build_outputs(osm_data):
    """Return (usda_text, graph_dict)."""

    # --- index nodes and ways ------------------------------------------------
    raw_nodes = {}
    ways = []
    for elem in osm_data["elements"]:
        if elem["type"] == "node":
            raw_nodes[elem["id"]] = (elem["lat"], elem["lon"])
        elif elem["type"] == "way":
            ways.append(elem)

    # --- convert to scene coords, bucket visuals, build adjacency ------------
    node_coords = {}  # node_id -> (x, y, z)
    adjacency = {}    # node_id -> [[neighbour_id, dist_m], ...]
    buckets = {}      # category -> [[(x,y,z), ...], ...]

    for way in ways:
        tags = way.get("tags", {})
        cat = categorise(tags)
        cls = class_of(cat)
        access = wheelchair_access(tags)
        road_coords = []
        resolved_ids = []

        for nid in way.get("nodes", []):
            n = raw_nodes.get(nid)
            if not n:
                continue
            if nid not in node_coords:
                x, _, z = latlon_to_scene(*n)
                node_coords[nid] = (x, placeholder_ground_y(), z)
            road_coords.append(node_coords[nid])
            resolved_ids.append(nid)

        if len(resolved_ids) < 2:
            continue

        buckets.setdefault(cat, []).append(road_coords)

        for i in range(len(resolved_ids) - 1):
            a, b = resolved_ids[i], resolved_ids[i + 1]
            ax, _, az = node_coords[a]
            bx, _, bz = node_coords[b]
            dist = _distance_m(ax, az, bx, bz)
            adjacency.setdefault(a, []).append([b, dist, cls, access])
            adjacency.setdefault(b, []).append([a, dist, cls, access])

    # --- build USDA text -----------------------------------------------------
    usda_lines = [
        '#usda 1.0',
        '(',
        '    metersPerUnit = 1',
        '    upAxis = "Y"',
        ')',
        '',
        'def Xform "OSM_Roads"',
        '{',
    ]

    total_roads = 0
    for cat, roads in buckets.items():
        style = ROAD_STYLES.get(cat, ROAD_STYLES["residential"])
        r, g, b = style["color"]
        w = style["width"]
        y_off = style.get("y_offset", 0)

        all_points = []
        counts = []
        for road in roads:
            counts.append(len(road))
            all_points.extend(road)

        pts_str = ", ".join(f"({p[0]:.2f}, {p[1] + y_off:.2f}, {p[2]:.2f})" for p in all_points)
        counts_str = ", ".join(str(c) for c in counts)
        widths_str = ", ".join(f"{w:.1f}" for _ in all_points)

        usda_lines.append(f'    def BasisCurves "{cat}"')
        usda_lines.append( '    {')
        usda_lines.append(f'        uniform token type = "linear"')
        usda_lines.append(f'        int[] curveVertexCounts = [{counts_str}]')
        usda_lines.append(f'        point3f[] points = [{pts_str}]')
        usda_lines.append(f'        float[] widths = [{widths_str}]')
        usda_lines.append(f'        color3f[] primvars:displayColor = [({r}, {g}, {b})]')
        usda_lines.append( '    }')
        usda_lines.append( '')
        total_roads += len(roads)

    usda_lines.append('}')
    print(f"  {total_roads} road segments across {len(buckets)} categories")

    # --- build graph dict ----------------------------------------------------
    serialisable_nodes = {str(k): list(v) for k, v in node_coords.items()}
    serialisable_adj = {
        str(k): [[str(nb), round(d, 1), cls, access] for nb, d, cls, access in neighbours]
        for k, neighbours in adjacency.items()
    }

    graph = {
        "meta": {
            "lat_ref": LAT_REF,
            "lon_ref": LON_REF,
            "radius_m": RADIUS_M,
            "coord_system": (
                "composed city metres (Cesium ENU + CBO XZ when tileset unset)"
            ),
            "cbo_xz_offset_m": [round(city_xz_offset_m()[0], 3), round(city_xz_offset_m()[1], 3)],
            "schema_version": 3,
            "includes_railway": True,
            "adjacency_tuple": (
                "[neighbour_id, dist_m, class, wheelchair_access_or_null] "
                "— class is road (pedestrian|steps|residential|arterial|highway) "
                "or rail (tram|light_rail|rail_heavy)"
            ),
        },
        "nodes": serialisable_nodes,
        "adjacency": serialisable_adj,
    }
    print(f"  {len(serialisable_nodes)} graph nodes, {sum(len(v) for v in serialisable_adj.values()) // 2} edges")

    return "\n".join(usda_lines), graph


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Fetch OSM roads + railway, emit USDA + graph JSON")
    ap.add_argument(
        "--force",
        action="store_true",
        help="Ignore osm_cache.json and refetch from Overpass (same as OSM_FORCE_REFETCH=1)",
    )
    args = ap.parse_args()

    out_dir = os.path.dirname(os.path.abspath(__file__))

    print(f"Reading Cesium georeference from {MAIN_SCENE} …")
    init_latlon_converter()

    data = fetch(force=args.force)
    usda_text, graph_data = build_outputs(data)

    usda_path = os.path.join(out_dir, "gothenburg_roads.usda")
    with open(usda_path, "w", encoding="utf-8") as f:
        f.write(usda_text)
    print(f"Saved: {usda_path}")

    graph_path = os.path.join(out_dir, "gothenburg_graph.json")
    with open(graph_path, "w", encoding="utf-8") as f:
        json.dump(graph_data, f)
    print(f"Saved: {graph_path}")
    print(
        "Note: Y is a stadium-ground placeholder - curves do NOT hug terrain yet.\n"
        "      From kit-app-template-main root, run:  source\\data\\osm\\bake_roads.bat\n"
        "      (Kit + PhysX raycast bake). Run repo.bat from that root so --exec paths resolve."
    )
