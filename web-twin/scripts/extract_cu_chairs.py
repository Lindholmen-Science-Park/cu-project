"""Extract CU ArenaSeatV2 Down prototypes + yaw for Web Twin InstancedMesh.

Reads Kit seat assets read-only. Does not modify CU / streaming kits.
Run from repo: python3 web-twin/scripts/extract_cu_chairs.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SEATS = REPO / "kit-app-template-main/source/data/Assets/Seats"
USDA = SEATS / "seats_instanced.usda"
EXTRACTED = SEATS / "Data/extracted_seats_with_rows.json"
EVENT = SEATS / "Data/extracted_event_seats.json"
VENUE_DATA = REPO / "web-twin/src/features/venue/data"
OUT_DIR = REPO / "web-twin/src/features/venue/seats/data"
MESH_OUT = OUT_DIR / "chair_down.json"
ORIENT_OUT = OUT_DIR / "seat_orient.json"
LOOKUP = VENUE_DATA / "seats_lookup.json"

LOWER_TIERS = {"lower", "lower2", "extra_lower", "parkett"}
# Mesh is authored in cm, Z-up. Instancer PROTO_SCALE=10 then payload scale 0.1
# → cm in the composed cm stage; Web Twin metres = * 0.01.
CM_TO_M = 0.01
ORANGE = (0.44956774, 0.20138972, 0.111420244)
WHITE = (0.2651297, 0.26512703, 0.26512703)
FRAME = (0.011527244, 0.0115273595, 0.011527244)


def _bracket_array(chunk: str, assign_name: str) -> str:
    needle = f"{assign_name} = ["
    key = chunk.find(needle)
    if key < 0:
        raise RuntimeError(f"missing {needle!r}")
    start = key + len(needle) - 1
    depth = 0
    for i in range(start, len(chunk)):
        if chunk[i] == "[":
            depth += 1
        elif chunk[i] == "]":
            depth -= 1
            if depth == 0:
                return chunk[start + 1 : i]
    raise RuntimeError(f"unclosed array after {assign_name!r}")


def _floats(blob: str) -> list[float]:
    return [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", blob)]


def _ints(blob: str) -> list[int]:
    return [int(x) for x in re.findall(r"[-+]?\d+", blob)]


def _xform_chunk(text: str, name: str, nxt: str) -> str:
    a = text.find(f'def Xform "{name}"')
    b = text.find(f'def Xform "{nxt}"')
    if a < 0 or b < 0 or b <= a:
        raise RuntimeError(f"prototype {name} not found")
    return text[a:b]


def _rx_neg90(x: float, y: float, z: float) -> tuple[float, float, float]:
    # Rx(-90): (x, y, z) → (x, z, -y)  — Z-up chair stands in Y-up Three.js
    return (x, z, -y)


def extract_down_mesh(chunk: str, plastic: tuple[float, float, float]) -> dict:
    points = _floats(_bracket_array(chunk, "points"))
    counts = _ints(_bracket_array(chunk, "faceVertexCounts"))
    indices = _ints(_bracket_array(chunk, "faceVertexIndices"))
    normals = _floats(_bracket_array(chunk, "normals"))
    if len(points) % 3:
        raise RuntimeError("points not xyz")
    nverts = len(points) // 3
    if any(c != 3 for c in counts):
        raise RuntimeError("expected triangles")
    nfaces = len(counts)
    if len(indices) != nfaces * 3:
        raise RuntimeError("index count mismatch")
    nrm_count = len(normals) // 3
    if nrm_count != nfaces * 3:
        raise RuntimeError(f"expected face-varying normals, got {nrm_count}")

    subsets = list(re.finditer(r'def GeomSubset "([^"]+)"', chunk))
    if len(subsets) < 2:
        raise RuntimeError("expected two GeomSubsets")
    plastic_name = subsets[0].group(1)
    frame_name = subsets[1].group(1)
    plastic_blob_start = subsets[0].start()
    frame_blob_start = subsets[1].start()
    plastic_idx = set(_ints(_bracket_array(chunk[plastic_blob_start:frame_blob_start], "indices")))
    frame_idx = set(_ints(_bracket_array(chunk[frame_blob_start:], "indices")))
    del frame_idx  # unused; non-plastic faces get FRAME colour

    pos: list[float] = []
    nrm: list[float] = []
    col: list[float] = []
    for face, (i0, i1, i2) in enumerate(zip(indices[0::3], indices[1::3], indices[2::3], strict=True)):
        rgb = plastic if face in plastic_idx else FRAME
        for corner, vi in enumerate((i0, i1, i2)):
            if vi < 0 or vi >= nverts:
                raise RuntimeError("vertex oob")
            px, py, pz = points[vi * 3], points[vi * 3 + 1], points[vi * 3 + 2]
            bx, by, bz = _rx_neg90(px, py, pz)
            ni = (face * 3 + corner) * 3
            nx, ny, nz = _rx_neg90(normals[ni], normals[ni + 1], normals[ni + 2])
            pos.extend((bx * CM_TO_M, by * CM_TO_M, bz * CM_TO_M))
            nrm.extend((nx, ny, nz))
            col.extend(rgb)

    return {
        "plasticSubset": plastic_name,
        "frameSubset": frame_name,
        "triangleCount": nfaces,
        "positions": [round(v, 6) for v in pos],
        "normals": [round(v, 6) for v in nrm],
        "colors": [round(v, 6) for v in col],
    }


def write_orient() -> None:
    seats = json.loads(EXTRACTED.read_text(encoding="utf-8"))
    if EVENT.is_file():
        existing = {s["id"] for s in seats}
        extra = json.loads(EVENT.read_text(encoding="utf-8"))
        for row in extra:
            if row["id"] not in existing:
                seats.append(row)
                existing.add(row["id"])
    lookup = json.loads(LOOKUP.read_text(encoding="utf-8"))
    out: dict[str, list] = {}
    for row in seats:
        sid = row["id"]
        if sid not in lookup:
            continue
        family = "white" if row.get("tier") in LOWER_TIERS else "orange"
        out[sid] = [round(float(row.get("rotation", 0.0)), 2), family]
    missing = [k for k in lookup if k not in out]
    if missing:
        raise RuntimeError(f"{len(missing)} lookup seats lack rotation, e.g. {missing[:5]}")
    ORIENT_OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {ORIENT_OUT.relative_to(REPO)} ({len(out)} seats)")


def main() -> None:
    text = USDA.read_text(encoding="utf-8")
    orange = extract_down_mesh(_xform_chunk(text, "ChairOrangeDown", "ChairWhiteDown"), ORANGE)
    white = extract_down_mesh(_xform_chunk(text, "ChairWhiteDown", "ChairHighlight"), WHITE)
    payload = {
        "source": "kit-app-template-main/source/data/Assets/Seats/seats_instanced.usda",
        "prototype": "Chair*Down",
        "frame": "Y-up metres (Rx -90 from USD Z-up cm)",
        "orange": orange,
        "white": white,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MESH_OUT.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(
        f"wrote {MESH_OUT.relative_to(REPO)} orangeTris={orange['triangleCount']} "
        f"whiteTris={white['triangleCount']}"
    )
    write_orient()


if __name__ == "__main__":
    main()
