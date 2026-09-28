"""Pack GATE USDA graph nodes + edges for Web Twin shortest-path drawing and overlay.

Reads Gate's local-frame Points (`_node_number`, x/y/z metres) and BasisCurves
(`_from_node` / `_to_node` / `edge_type`) and writes a compact bin Twin can look
up without parsing 20–39 MB USDA in the browser.

  python3 web-twin/scripts/extract_gate_nodes.py

Looks for USDA under /tmp/gate-models/ then downloads from the GATE CDN.
Does not modify CU / Kit.

Twin maps USDA local XYZ onto chairs at runtime (`gateLocalToTwin.ts` seat Helmert).
This script only packs nodes + edges; it does not bake the Twin transform.
"""

from __future__ import annotations

import math
import re
import ssl
import struct
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_DIR = REPO / "web-twin/public/venue"
CACHE_DIR = Path("/tmp/gate-models")

MODELS = {
    "original": {
        "code": 0,
        "url": "https://citylab.gate-ai.eu/wayfinding/models/zones_nodes_edges_20260524.usda",
        "cache": CACHE_DIR / "original.usda",
        "out": OUT_DIR / "gate_nodes_original.bin",
    },
    "enriched": {
        "code": 1,
        "url": "https://citylab.gate-ai.eu/wayfinding/models/merged_topology_fme_enriched_20260524.usda",
        "cache": CACHE_DIR / "enriched.usda",
        "out": OUT_DIR / "gate_nodes_enriched.bin",
    },
}

MAGIC = b"GTND"
VERSION = 2
# Keep in sync with web-twin/src/services/gateGraph.ts GATE_EDGE_TYPES.
EDGE_TYPES = (
    "",
    "row",
    "stair",
    "elevator",
    "road",
    "zone_fill_link",
    "stair_gap_link",
    "zone_internal",
    "zone_row_centroid_link",
    "seat_stair_link",
    "zone_centroid_wire",
    "seat_zone_centroid_link",
    "component_bridge",
    "stair_centroid_link",
    "stair_zone_centroid_link",
    "entrance_connector",
    "evac_connector",
    "manual_link",
)
EDGE_TYPE_CODE = {name: index for index, name in enumerate(EDGE_TYPES)}
# CBO SWEREF 99 12 00 false origin — same as city_tile_georef.json / GATE USDA XY.
FALSE_EASTING = 145_000.0
FALSE_NORTHING = 6_400_000.0
# mellifica / CBO worked example (not pyproj EPSG:3006 E≈320488).
REF_LON = 11.987654067238672
REF_LAT = 57.699230432136844
REF_E = 149263.838
REF_N = 6397784.53
# GATE FOAJÉ Node_11977 / _node_number 455 → /to-wgs84
FOYER_NODE = 455
FOYER_LOCAL = (4270.525, -2270.852)
FOYER_WGS84 = (11.9877682, 57.69873315)

NODE_NUM_RE = re.compile(r"custom int _node_number = (\d+)")
POINTS_RE = re.compile(r"point3f\[\] points = \[\(([^)]+)\)\]")
Z_RE = re.compile(r"custom double _z = ([0-9eE.+-]+)")
SECTION_RE = re.compile(r'custom string section = "([^"]*)"')
ROW_RE = re.compile(r'custom string row = "([^"]*)"')
SEAT_RE = re.compile(r'custom string seat_number = "([^"]*)"')
FROM_RE = re.compile(r"_from_node = (\d+)")
TO_RE = re.compile(r"_to_node = (\d+)")
EDGE_TYPE_RE = re.compile(r'edge_type = "([^"]*)"')

_WGS84_A = 6_378_137.0
_WGS84_F = 1.0 / 298.257223563
_WGS84_E2 = 2.0 * _WGS84_F - _WGS84_F * _WGS84_F


def meters_per_degree(lat_deg: float) -> tuple[float, float]:
    lat_rad = math.radians(lat_deg)
    sin_lat = math.sin(lat_rad)
    n = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * sin_lat * sin_lat)
    m_lat = math.radians(1.0) * (
        _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * sin_lat * sin_lat) ** 1.5)
    )
    m_lon = math.radians(1.0) * n * math.cos(lat_rad)
    return m_lat, m_lon


def local_to_wgs84(x: float, y: float) -> tuple[float, float]:
    easting = x + FALSE_EASTING
    northing = y + FALSE_NORTHING
    m_lat, m_lon = meters_per_degree(REF_LAT)
    lon = REF_LON + (easting - REF_E) / m_lon
    lat = REF_LAT + (northing - REF_N) / m_lat
    return lon, lat


def ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    try:
        import certifi

        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx


def ensure_usda(spec: dict) -> Path:
    path: Path = spec["cache"]
    if path.is_file() and path.stat().st_size > 1_000_000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"download {spec['url']}")
    req = urllib.request.Request(spec["url"], headers={"Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=120, context=ssl_context()) as resp:
        path.write_bytes(resp.read())
    print(f"  wrote {path} ({path.stat().st_size} bytes)")
    return path


def parse_xyz(raw: str) -> tuple[float, float, float] | None:
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) < 3:
        return None
    try:
        return float(parts[0]), float(parts[1]), float(parts[2])
    except ValueError:
        return None


def parse_node(text: str) -> tuple[int, tuple[float, float, float], str | None] | None:
    num_m = NODE_NUM_RE.search(text)
    pt_m = POINTS_RE.search(text)
    if not num_m or not pt_m:
        return None
    xyz = parse_xyz(pt_m.group(1))
    if xyz is None:
        return None
    node = int(num_m.group(1))
    x, y, z = xyz
    z_m = Z_RE.search(text)
    if z_m:
        z = float(z_m.group(1))
    seat_id = None
    section = SECTION_RE.search(text)
    row = ROW_RE.search(text)
    seat = SEAT_RE.search(text)
    if section and row and seat:
        candidate = f"{section.group(1).strip().upper()}-{row.group(1).strip().upper()}-{seat.group(1).strip()}"
        if all(part for part in candidate.split("-")):
            seat_id = candidate
    return node, (x, y, z), seat_id


def parse_edge(text: str) -> tuple[int, int, int] | None:
    from_m = FROM_RE.search(text)
    to_m = TO_RE.search(text)
    if not from_m or not to_m:
        return None
    type_m = EDGE_TYPE_RE.search(text)
    name = type_m.group(1).strip() if type_m else ""
    return int(from_m.group(1)), int(to_m.group(1)), EDGE_TYPE_CODE.get(name, 0)


def extract(
    path: Path,
) -> tuple[dict[int, tuple[float, float, float]], dict[str, int], list[tuple[int, int, int]]]:
    nodes: dict[int, tuple[float, float, float]] = {}
    seats: dict[str, int] = {}
    edges: list[tuple[int, int, int]] = []
    capturing = False
    kind = ""
    buf: list[str] = []
    depth = 0
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if "def Points " in line:
                capturing = True
                kind = "node"
                buf = [line]
                depth = line.count("{") - line.count("}")
                continue
            if "def BasisCurves " in line:
                capturing = True
                kind = "edge"
                buf = [line]
                depth = line.count("{") - line.count("}")
                continue
            if not capturing:
                continue
            buf.append(line)
            depth += line.count("{") - line.count("}")
            if depth > 0:
                continue
            capturing = False
            text = "".join(buf)
            if kind == "node":
                parsed = parse_node(text)
                if parsed is None:
                    continue
                node, xyz, seat_id = parsed
                nodes[node] = xyz
                if seat_id:
                    seats[seat_id] = node
            else:
                parsed_edge = parse_edge(text)
                if parsed_edge is not None:
                    edges.append(parsed_edge)
    return nodes, seats, edges


def pack(
    model_code: int,
    nodes: dict[int, tuple[float, float, float]],
    seats: dict[str, int],
    edges: list[tuple[int, int, int]],
) -> bytes:
    ordered = sorted(nodes.items())
    chunks = [MAGIC, struct.pack("<BBHI", VERSION, model_code, 0, len(ordered))]
    for node, (x, y, z) in ordered:
        chunks.append(struct.pack("<Ifff", node, x, y, z))
    seat_items = sorted(seats.items())
    chunks.append(struct.pack("<I", len(seat_items)))
    for seat_id, node in seat_items:
        encoded = seat_id.encode("ascii")
        if len(encoded) > 255:
            continue
        chunks.append(struct.pack("<B", len(encoded)))
        chunks.append(encoded)
        chunks.append(struct.pack("<I", node))
    chunks.append(struct.pack("<I", len(edges)))
    for start, end, code in edges:
        chunks.append(struct.pack("<IIB3x", start, end, code))
    return b"".join(chunks)


def verify_foyer(nodes: dict[int, tuple[float, float, float]], label: str) -> None:
    xyz = nodes.get(FOYER_NODE)
    if xyz is None:
        raise SystemExit(f"{label}: missing foyer node {FOYER_NODE}")
    x, y, z = xyz
    dx = math.hypot(x - FOYER_LOCAL[0], y - FOYER_LOCAL[1])
    if dx > 0.05:
        raise SystemExit(f"{label}: foyer XY {x:.3f},{y:.3f} is {dx:.3f} m from USDA {FOYER_LOCAL}")
    lon, lat = local_to_wgs84(x, y)
    dlon_m = (lon - FOYER_WGS84[0]) * meters_per_degree(FOYER_WGS84[1])[1]
    dlat_m = (lat - FOYER_WGS84[1]) * meters_per_degree(FOYER_WGS84[1])[0]
    dist = math.hypot(dlon_m, dlat_m)
    print(f"  foyer {FOYER_NODE}: local ({x:.3f}, {y:.3f}, {z:.3f}) → {lon:.8f},{lat:.8f} ({dist:.2f} m vs /to-wgs84)")
    if dist > 1.0:
        raise SystemExit(f"{label}: foyer WGS84 is {dist:.2f} m off GATE /to-wgs84")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for label, spec in MODELS.items():
        usda = ensure_usda(spec)
        print(f"parse {label} {usda}")
        nodes, seats, edges = extract(usda)
        verify_foyer(nodes, label)
        blob = pack(int(spec["code"]), nodes, seats, edges)
        spec["out"].write_bytes(blob)
        print(
            f"  nodes {len(nodes)} seats {len(seats)} edges {len(edges)} → {spec['out']} ({len(blob)} bytes)"
        )
        sample = ", ".join(list(seats)[:4]) or "—"
        print(f"  seat sample {sample}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
