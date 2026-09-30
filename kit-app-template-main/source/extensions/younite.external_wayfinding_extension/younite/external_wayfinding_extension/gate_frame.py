"""Gate USDA local metres → composed stage metres.

The live stage origin is the same CBO false origin Gate authors in
(SWEREF 99 12 00 E−145000, N−6400000, RH2000 up). Stage axes are
+X east, +Y up, −Z north. Gate stores (east, north, RH2000).

Web Twin still applies a seat Helmert because its extracted chairs predate
this centering. Do not add that offset here.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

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

_MAGIC = b"GTND"
_NODE_REC = struct.Struct("<Ifff")
_EDGE_REC = struct.Struct("<IIB3x")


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


@dataclass
class GateGraph:
    model: str
    xyz_by_id: Dict[int, Tuple[float, float, float]]
    edges: List[Tuple[int, int]] = field(default_factory=list)

    def usd_by_id(self, node_id: int) -> Optional[Tuple[float, float, float]]:
        local = self.xyz_by_id.get(int(node_id))
        if local is None:
            return None
        return gate_local_to_usd(*local)


_CACHE: Dict[str, GateGraph] = {}


def _repo_root() -> Path:
    # .../kit-app-template-main/source/extensions/<ext>/younite/<pkg>/gate_frame.py
    return Path(__file__).resolve().parents[6]


def gate_nodes_bin_path(model: str) -> Path:
    name = "original" if str(model).strip().lower() == "original" else "enriched"
    return _repo_root() / "web-twin" / "public" / "venue" / f"gate_nodes_{name}.bin"


def load_gate_graph(model: str = "enriched") -> GateGraph:
    """Read the packed graph Web Twin already uses (Gate USDA local metres)."""
    key = "original" if str(model).strip().lower() == "original" else "enriched"
    cached = _CACHE.get(key)
    if cached is not None:
        return cached

    path = gate_nodes_bin_path(key)
    if not path.is_file():
        raise FileNotFoundError(
            f"Gate node graph not found at {path}. "
            "Regenerate with web-twin/scripts/extract_gate_nodes.py."
        )

    data = path.read_bytes()
    if len(data) < 12 or data[:4] != _MAGIC:
        raise ValueError(f"Not a Gate node bin: {path}")
    version = data[4]
    if version < 1 or version > 2:
        raise ValueError(f"Unsupported Gate node bin version {version}")

    node_count = struct.unpack_from("<I", data, 8)[0]
    offset = 12
    xyz_by_id: Dict[int, Tuple[float, float, float]] = {}
    rec = _NODE_REC.size
    if offset + node_count * rec > len(data):
        raise ValueError(f"Truncated Gate node bin: {path}")
    for _ in range(node_count):
        node_id, x, y, z = _NODE_REC.unpack_from(data, offset)
        xyz_by_id[int(node_id)] = (float(x), float(y), float(z))
        offset += rec

    edges: List[Tuple[int, int]] = []
    if offset + 4 <= len(data):
        seat_count = struct.unpack_from("<I", data, offset)[0]
        offset += 4
        for _ in range(seat_count):
            if offset >= len(data):
                break
            name_len = data[offset]
            offset += 1 + name_len + 4
        if version >= 2 and offset + 4 <= len(data):
            edge_count = struct.unpack_from("<I", data, offset)[0]
            offset += 4
            rec_e = _EDGE_REC.size
            for _ in range(edge_count):
                if offset + rec_e > len(data):
                    break
                start, end, _code = _EDGE_REC.unpack_from(data, offset)[:3]
                edges.append((int(start), int(end)))
                offset += rec_e

    graph = GateGraph(model=key, xyz_by_id=xyz_by_id, edges=edges)
    _CACHE[key] = graph
    return graph
