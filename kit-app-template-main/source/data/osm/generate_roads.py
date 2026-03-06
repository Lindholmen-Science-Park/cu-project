"""
One-shot script: fetch Gothenburg road network from OSM and produce:
  1. gothenburg_roads.usda  — visual BasisCurves (colour-coded by road type)
  2. gothenburg_graph.json  — pathfinding graph (nodes + bidirectional adjacency)

Coordinate system matches geo_utils.py:
  Reference = Skandinavium (57.6993, 11.9877) = scene origin
  +X = East, +Z = South, +Y = Up, 1 unit = 1 cm
"""

import json
import math
import os
import urllib.parse
import urllib.request

# ---------------------------------------------------------------------------
# Configuration — aligned with geo_utils.py
# ---------------------------------------------------------------------------

LAT_REF = 57.6993
LON_REF = 11.9877
EARTH_RADIUS_M = 6_378_137.0
RADIUS_M = 3000
GROUND_Y = 0.0

_LAT_REF_RAD = math.radians(LAT_REF)
_COS_LAT_REF = math.cos(_LAT_REF_RAD)

HIGHWAY_FILTER = (
    "motorway|trunk|primary|secondary|tertiary|"
    "residential|unclassified|living_street|"
    "footway|pedestrian|path|cycleway"
)

ROAD_STYLES = {
    "motorway":    {"color": (0.90, 0.15, 0.15), "width": 1400, "y_offset": 0},
    "trunk":       {"color": (0.95, 0.45, 0.10), "width": 1000, "y_offset": 20},
    "primary":     {"color": (0.95, 0.80, 0.15), "width": 700,  "y_offset": 40},
    "secondary":   {"color": (0.35, 0.65, 0.90), "width": 600,  "y_offset": 60},
    "tertiary":    {"color": (0.35, 0.80, 0.35), "width": 500,  "y_offset": 80},
    "residential": {"color": (0.72, 0.72, 0.72), "width": 400,  "y_offset": 100},
    "pedestrian":  {"color": (0.85, 0.65, 0.90), "width": 250,  "y_offset": 120},
}


# ---------------------------------------------------------------------------
# Coordinate conversion (matches geo_utils.lat_lon_to_scene_coords exactly)
# ---------------------------------------------------------------------------

def latlon_to_scene(lat, lon):
    """Return (x_cm, z_cm) in scene coordinates."""
    delta_lat_rad = math.radians(lat - LAT_REF)
    delta_lon_rad = math.radians(lon - LON_REF)
    east_cm = delta_lon_rad * EARTH_RADIUS_M * _COS_LAT_REF * 100.0
    north_cm = delta_lat_rad * EARTH_RADIUS_M * 100.0
    return east_cm, -north_cm


def categorise(tag):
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
    return "residential"


# ---------------------------------------------------------------------------
# Overpass API
# ---------------------------------------------------------------------------

CACHE_FILE = os.path.join(os.path.dirname(__file__), "osm_cache.json")


def fetch():
    if os.path.exists(CACHE_FILE):
        print(f"Using cached OSM data from {CACHE_FILE}")
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        print(f"  {len(data['elements'])} elements from cache")
        return data

    query = (
        f"[out:json][timeout:90];"
        f'way["highway"~"^({HIGHWAY_FILTER})$"]'
        f"(around:{RADIUS_M},{LAT_REF},{LON_REF});"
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

def _distance_cm(ax, az, bx, bz):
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
    adjacency = {}    # node_id -> [[neighbour_id, dist_cm], ...]
    buckets = {}      # category -> [[(x,y,z), ...], ...]

    for way in ways:
        cat = categorise(way.get("tags", {}).get("highway", "residential"))
        road_coords = []
        resolved_ids = []

        for nid in way.get("nodes", []):
            n = raw_nodes.get(nid)
            if not n:
                continue
            if nid not in node_coords:
                x, z = latlon_to_scene(*n)
                node_coords[nid] = (x, GROUND_Y, z)
            road_coords.append(node_coords[nid])
            resolved_ids.append(nid)

        if len(resolved_ids) < 2:
            continue

        buckets.setdefault(cat, []).append(road_coords)

        for i in range(len(resolved_ids) - 1):
            a, b = resolved_ids[i], resolved_ids[i + 1]
            ax, _, az = node_coords[a]
            bx, _, bz = node_coords[b]
            dist = _distance_cm(ax, az, bx, bz)
            adjacency.setdefault(a, []).append([b, dist])
            adjacency.setdefault(b, []).append([a, dist])

    # --- build USDA text -----------------------------------------------------
    usda_lines = [
        '#usda 1.0',
        '(',
        '    metersPerUnit = 0.01',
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
    serialisable_adj = {str(k): [[str(nb), round(d, 1)] for nb, d in neighbours]
                        for k, neighbours in adjacency.items()}

    graph = {
        "meta": {
            "lat_ref": LAT_REF,
            "lon_ref": LON_REF,
            "radius_m": RADIUS_M,
            "ground_y": GROUND_Y,
            "coord_system": "+X=East, +Z=South, +Y=Up, 1unit=1cm",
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
    out_dir = os.path.dirname(os.path.abspath(__file__))

    data = fetch()
    usda_text, graph_data = build_outputs(data)

    usda_path = os.path.join(out_dir, "gothenburg_roads.usda")
    with open(usda_path, "w", encoding="utf-8") as f:
        f.write(usda_text)
    print(f"Saved: {usda_path}")

    graph_path = os.path.join(out_dir, "gothenburg_graph.json")
    with open(graph_path, "w", encoding="utf-8") as f:
        json.dump(graph_data, f)
    print(f"Saved: {graph_path}")
