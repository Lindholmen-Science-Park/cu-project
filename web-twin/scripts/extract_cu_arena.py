"""Extract CU Skandinavium arena shell meshes for the Web Twin bowl.

Reads Nucleus USD payloads read-only (usdcat). Does not modify CU / streaming kits.
Run from repo: python3 web-twin/scripts/extract_cu_arena.py
Floor grid only (existing arena_shell.bin): python3 web-twin/scripts/extract_cu_arena.py --heights-only
"""

from __future__ import annotations

import math
import re
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKAND = REPO / "kit-app-template-main/source/data/nucleus/skandinavium/Skandinavium.usda"
ASSETS = REPO / "kit-app-template-main/source/data/nucleus/skandinavium/Assets"
STAIRS_USDC = REPO / "kit-app-template-main/source/data/Assets/Arena stairs/ArenaStairs.usdc"
META_DIR = REPO / "web-twin/src/features/venue/seats/data"
BIN_OUT = REPO / "web-twin/public/venue/arena_shell.bin"
HEIGHTS_OUT = REPO / "web-twin/public/venue/floor_heights.bin"
JSON_OUT = META_DIR / "arena_shell.json"

CM_TO_M = 0.01
# /World/Skandinavium in main_scene.usda
SKAND_TX, SKAND_TY, SKAND_TZ = (227.10403880764898, 711.8000106064842, 664.6782980643238)
SKAND_YAW = math.radians(-82.43871)
USDCAT = "usdcat"

# Indoor walkable envelope + corridors (foyer / extension / mezz / basement).
WALK_KEYS = (
    "Floor",
    "Flooring",
    "Stair",
    "Wall",
    "Railing",
    "Linoleum",
    "Carpet",
    "Bleacher",
    "Slab",
    "Threshold",
    "Porcelain",
    "Entrance",
    "Beam",
    "Ceiling",
    "Facade",
    "Mat",
    "Door",
    "Pillar",
    "Edge",
)
APPROACH_PREFIXES = ("LS_Granite_Stairs",)
SKIP_SUBSTR = (
    "Chair",
    "Trappa",
    "Handles",
    "Hinges",
    "Controlroom",
    "ControlRoom",
    "Booth",
    "Tables",
    "Sofa",
    "Mixer",
    "Screen",
    "Regi",
    "Raster",
    "Various",
    "Extras",
    "Details",
    "Tabs",
    "Poster",
    "Window",
    "Glass",
    "Espresso",
    "Stool",
    "Popcorn",
    "Concession",
    "Glasses",
    "Emissive",
    "Light",
    "People",
    "Pinus",
    "Gothia",
    "Context",
    "Ground_Scand",
    "Landscape",
)

IDENTITY = (
    (1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.0, 0.0, 1.0),
)

_FLOATS = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")
_INTS = re.compile(r"[-+]?\d+")
_DEF = re.compile(r'\bdef(?:\s+Xform)?\s+"([^"]+)"')
_REF = re.compile(r"@Assets/([^@]+)\.usda@")
_MATRIX = re.compile(
    r"matrix4d\s+xformOp:transform\s*=\s*\(\s*"
    r"\(\s*([^)]+)\)\s*,\s*"
    r"\(\s*([^)]+)\)\s*,\s*"
    r"\(\s*([^)]+)\)\s*,\s*"
    r"\(\s*([^)]+)\)\s*\)"
)
_TRS = re.compile(
    r"(?:float|double)3\s+xformOp:(rotateXYZ|translate|scale)\s*=\s*\(\s*([^)]+)\)"
)

WALK_GIDS_HEIGHT = ("linoleum", "corridor", "floor", "carpet", "mat", "concrete")
FLOOR_CELL_M = 0.5
FLOOR_Y_Q_M = 0.06

# Ice oval (metres) — clip misaligned linoleum ramps/edges that sit on the rink.
# Parkett stairs are re-added afterwards from ArenaStairs.usdc.
ICE_CLIP_CX, ICE_CLIP_CZ = 2.3, 6.7
ICE_CLIP_RX, ICE_CLIP_RZ = 27.0, 40.0
ICE_CLIP_Y0, ICE_CLIP_Y1 = 21.35, 25.8

# scandinavium_asset.usda payload + per-stair overs (CAD centimetres).
STAIRS_WRAPPER_T = (-204.100003041327, 1494.200022265315, -13.600000202655792)
STAIRS_PAYLOAD_T = (184.72469805857554, -1559.4163208007826, -0.6136259173681538)
STAIRS_TRAPPA = {
    1: ((-90.0, 0.0, 0.0), (18.80000028014183, 67.90000101178885, 19.700000293552876)),
    2: ((-90.0, -34.600002, 0.0), (-309.7000046148896, 65.70000097900629, 1082.3000161275268)),
    3: ((-90.0, -67.00001, 0.0), (-1040.5000155046582, 65.1000009700656, 1706.4000254273415)),
    4: ((-90.0, -83.97, 0.0), (-699.1000104174018, 65.50000097602606, 1667.0000248402357)),
    5: ((90.0, -84.1, 180.0), (746.1000111177564, 66.4000009894371, 1668.100024856627)),
    6: ((90.5, -67.1, 180.0), (1101.500016413629, 61.200000911951065, 1712.7000255212188)),
    7: ((90.0, -34.99997, -180.0), (366.1000054553151, 63.70000094920397, 1105.2000164687634)),
    8: ((-90.0, 35.000004, 0.0), (-351.26995442589333, 64.00000095367432, -1060.8000158071518)),
    9: ((-90.0, 67.00001, 0.0), (-1040.0000154972076, 68.2000010162592, -1679.2000250220299)),
    10: ((-90.0, 83.00002, 0.0), (-630.9000094011426, 64.40000095963478, -1636.8000243902206)),
    11: ((90.0, 83.200005, 180.0), (681.7000101581216, 68.70000102370977, -1634.9000243619084)),
    12: ((90.0, 66.700005, 180.0), (1062.6000158339739, 65.00000096857548, -1670.60002489388)),
    13: ((90.0, 34.99997, -180.0), (369.40000550448895, 64.00000095367432, -1078.5000160709023)),
}


def _mat_mul(a: tuple, b: tuple) -> tuple:
    rows = []
    for i in range(4):
        rows.append(
            tuple(
                a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j] + a[i][3] * b[3][j]
                for j in range(4)
            )
        )
    return tuple(rows)


def _xform_p(m: tuple, x: float, y: float, z: float) -> tuple[float, float, float]:
    return (
        x * m[0][0] + y * m[1][0] + z * m[2][0] + m[3][0],
        x * m[0][1] + y * m[1][1] + z * m[2][1] + m[3][1],
        x * m[0][2] + y * m[1][2] + z * m[2][2] + m[3][2],
    )


def _parse_row(blob: str) -> tuple[float, float, float, float]:
    nums = [float(x) for x in _FLOATS.findall(blob)]
    if len(nums) != 4:
        raise RuntimeError(f"matrix row expected 4 floats, got {repr(nums)[:80]}")
    return (nums[0], nums[1], nums[2], nums[3])


def _world_from_cad(x: float, y: float, z: float) -> tuple[float, float, float]:
    c, s = math.cos(SKAND_YAW), math.sin(SKAND_YAW)
    xr = x * c + z * s
    zr = -x * s + z * c
    return ((xr + SKAND_TX) * CM_TO_M, (y + SKAND_TY) * CM_TO_M, (zr + SKAND_TZ) * CM_TO_M)


def _parse_vec3(blob: str) -> tuple[float, float, float]:
    nums = [float(x) for x in _FLOATS.findall(blob)]
    if len(nums) < 3:
        raise RuntimeError(f"vec3 expected 3 floats, got {repr(nums)[:80]}")
    return (nums[0], nums[1], nums[2])


def _usd_rotate_xyz(rxd: float, ryd: float, rzd: float) -> tuple:
    """USD rotateXYZ as a 4x4 matching `_xform_p` (row vector, p' = p * M)."""
    ax, ay, az = math.radians(rxd), math.radians(ryd), math.radians(rzd)
    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)
    cz, sz = math.cos(az), math.sin(az)
    rx = ((1.0, 0.0, 0.0), (0.0, cx, -sx), (0.0, sx, cx))
    ry = ((cy, 0.0, sy), (0.0, 1.0, 0.0), (-sy, 0.0, cy))
    rz = ((cz, -sz, 0.0), (sz, cz, 0.0), (0.0, 0.0, 1.0))

    def mm3(a: tuple, b: tuple) -> tuple:
        return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))

    # column R = Rz * Ry * Rx; store transpose so _xform_p matches p' = R * p
    r = mm3(rz, mm3(ry, rx))
    return (
        (r[0][0], r[1][0], r[2][0], 0.0),
        (r[0][1], r[1][1], r[2][1], 0.0),
        (r[0][2], r[1][2], r[2][2], 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def _usd_trs_matrix(
    translate: tuple[float, float, float],
    rotate_xyz: tuple[float, float, float],
    scale: tuple[float, float, float],
) -> tuple:
    rot = _usd_rotate_xyz(*rotate_xyz)
    scl = (
        (scale[0], 0.0, 0.0, 0.0),
        (0.0, scale[1], 0.0, 0.0),
        (0.0, 0.0, scale[2], 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )
    trn = (
        (1.0, 0.0, 0.0, 0.0),
        (0.0, 1.0, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (translate[0], translate[1], translate[2], 1.0),
    )
    return _mat_mul(rot, _mat_mul(scl, trn))


def _ice_clip_xz(x: float, z: float) -> bool:
    return ((x - ICE_CLIP_CX) / ICE_CLIP_RX) ** 2 + ((z - ICE_CLIP_CZ) / ICE_CLIP_RZ) ** 2 <= 1.0


def group_id(name: str) -> str:
    if "Linoleum" in name or "Bleacher" in name:
        return "linoleum"
    if "Carpet" in name or "Dotted_Foyer" in name:
        return "carpet"
    if "Railing" in name or name.startswith("NS_Black_Arena_Edge"):
        return "railing"
    if "Ceiling" in name:
        return "ceiling"
    if any(key in name for key in ("Wall", "Porcelain", "Door", "Frames", "VIPWall", "Pillar")):
        return "wall"
    if "Grey_Arena_Mat" in name:
        return "mat"
    if "Arena_Floor" in name:
        return "floor"
    if any(key in name for key in ("Floor", "Flooring", "Slab", "Threshold")):
        return "corridor"
    if "Stair" in name:
        return "concrete" if ("Concrete" in name or "Granite" in name) else "linoleum"
    if any(key in name for key in ("Beam", "Facade", "Concrete", "Entrance")):
        return "concrete"
    if "Metal" in name:
        return "metal"
    return "wall"


def _compose_item_world(item: dict, parent_world: tuple) -> None:
    if item.get("has_matrix"):
        item["world"] = _mat_mul(item["matrix"], parent_world)
        return
    if item.get("has_trs"):
        item["matrix"] = _usd_trs_matrix(
            item.get("translate") or (0.0, 0.0, 0.0),
            item.get("rotate") or (0.0, 0.0, 0.0),
            item.get("scale") or (1.0, 1.0, 1.0),
        )
        item["world"] = _mat_mul(item["matrix"], parent_world)
        return
    item["world"] = _mat_mul(item.get("matrix") or IDENTITY, parent_world)


def _ingest_xform_line(item: dict, line: str, parent_world: tuple) -> None:
    mx = _MATRIX.search(line)
    if mx:
        item["matrix"] = (
            _parse_row(mx.group(1)),
            _parse_row(mx.group(2)),
            _parse_row(mx.group(3)),
            _parse_row(mx.group(4)),
        )
        item["has_matrix"] = True
        item["await_matrix"] = False
        _compose_item_world(item, parent_world)
        return
    trs = _TRS.search(line)
    if not trs:
        return
    kind, blob = trs.group(1), trs.group(2)
    vec = _parse_vec3(blob)
    if kind == "rotateXYZ":
        item["rotate"] = vec
    elif kind == "translate":
        item["translate"] = vec
    else:
        item["scale"] = vec
    item["has_trs"] = True
    _compose_item_world(item, parent_world)


def include_prim(name: str) -> bool:
    if any(s in name for s in SKIP_SUBSTR):
        return False
    if name.startswith(APPROACH_PREFIXES):
        return True
    if name.startswith(("L_", "LS_", "MT_", "P_", "SM_")):
        return False
    return any(key in name for key in WALK_KEYS)


def iter_referenced_prims(text: str) -> list[tuple[str, str, tuple]]:
    """Yield (prim_name, asset_stem, local_to_root_matrix) for mesh actors."""
    stack: list[dict] = []
    pending: dict | None = None
    out: list[tuple[str, str, tuple]] = []
    depth = 0

    for raw in text.splitlines():
        line = raw.split("#", 1)[0]
        if pending is not None:
            ref = _REF.search(line)
            if ref:
                pending["ref"] = ref.group(1)
        def_m = _DEF.search(line)
        if def_m and "def Material" not in line:
            pending = {
                "name": def_m.group(1),
                "ref": None,
                "matrix": IDENTITY,
                "depth": None,
                "await_matrix": True,
            }

        opens = line.count("{")
        closes = line.count("}")
        if pending is not None and opens:
            parent_world = stack[-1]["world"] if stack else IDENTITY
            pending["depth"] = depth
            pending["world"] = _mat_mul(pending["matrix"], parent_world)
            stack.append(pending)
            pending = None
            looking = True
        else:
            looking = False

        depth += opens

        if stack and looking is False:
            parent_world = stack[-2]["world"] if len(stack) > 1 else IDENTITY
            _ingest_xform_line(stack[-1], line, parent_world)

        depth -= closes
        while stack and stack[-1]["depth"] is not None and depth <= stack[-1]["depth"]:
            done = stack.pop()
            ref = done.get("ref")
            name = done["name"]
            if ref and include_prim(name):
                out.append((name, ref, done["world"]))
            if pending is stack[-1] if stack else None:
                pass

        if stack:
            # child def means this prim's own matrix should already be set
            if def_m and "def Material" not in line and len(stack) >= 1:
                stack[-1]["await_matrix"] = False

    return out


def _brace_chunk(text: str, start: int) -> str:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise RuntimeError("unclosed mesh")


def _array_blob(chunk: str, assign: str) -> str | None:
    needle = f"{assign} = ["
    key = chunk.find(needle)
    if key < 0:
        return None
    start = key + len(needle) - 1
    depth = 0
    for i in range(start, len(chunk)):
        if chunk[i] == "[":
            depth += 1
        elif chunk[i] == "]":
            depth -= 1
            if depth == 0:
                return chunk[start + 1 : i]
    raise RuntimeError(f"unclosed {assign}")


def parse_payload_meshes(usda: str) -> list[tuple[list[float], list[int], list[int]]]:
    meshes: list[tuple[list[float], list[int], list[int]]] = []
    for m in re.finditer(r'def Mesh "([^"]+)"\s*\{', usda):
        chunk = _brace_chunk(usda, m.end() - 1)
        pts_blob = _array_blob(chunk, "points")
        counts_blob = _array_blob(chunk, "faceVertexCounts")
        idx_blob = _array_blob(chunk, "faceVertexIndices")
        if not pts_blob or not counts_blob or not idx_blob:
            continue
        points = [float(x) for x in _FLOATS.findall(pts_blob)]
        counts = [int(x) for x in _INTS.findall(counts_blob)]
        indices = [int(x) for x in _INTS.findall(idx_blob)]
        if len(points) % 3:
            raise RuntimeError("points not xyz")
        meshes.append((points, counts, indices))
    return meshes


_mesh_cache: dict[str, list[tuple[list[float], list[int], list[int]]]] = {}


def load_asset_meshes(stem: str) -> list[tuple[list[float], list[int], list[int]]]:
    if stem in _mesh_cache:
        return _mesh_cache[stem]
    payload = ASSETS / f"{stem}_payload.usdc"
    if not payload.is_file():
        _mesh_cache[stem] = []
        return []
    try:
        usda = subprocess.check_output([USDCAT, str(payload)], text=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"usdcat failed {stem}: {exc}", file=sys.stderr)
        _mesh_cache[stem] = []
        return []
    meshes = parse_payload_meshes(usda)
    _mesh_cache[stem] = meshes
    return meshes


def triangulate(counts: list[int], indices: list[int]) -> list[int]:
    tris: list[int] = []
    cursor = 0
    for count in counts:
        face = indices[cursor : cursor + count]
        cursor += count
        if count < 3:
            continue
        for i in range(1, count - 1):
            tris.extend((face[0], face[i], face[i + 1]))
    return tris


def append_transformed(
    group: dict,
    points: list[float],
    counts: list[int],
    indices: list[int],
    local_to_root: tuple,
) -> None:
    tris = triangulate(counts, indices)
    if not tris:
        return
    pos = group["pos"]
    nrm = group["nrm"]
    idx = group["idx"]
    base = len(pos) // 3
    nverts = len(points) // 3
    for i in range(nverts):
        x, y, z = points[i * 3], points[i * 3 + 1], points[i * 3 + 2]
        cx, cy, cz = _xform_p(local_to_root, x, y, z)
        wx, wy, wz = _world_from_cad(cx, cy, cz)
        pos.extend((wx, wy, wz))
        nrm.extend((0.0, 0.0, 0.0))
    for a, b, c in zip(tris[0::3], tris[1::3], tris[2::3], strict=True):
        if a >= nverts or b >= nverts or c >= nverts:
            continue
        ia, ib, ic = base + a, base + b, base + c
        ax, ay, az = pos[ia * 3], pos[ia * 3 + 1], pos[ia * 3 + 2]
        bx, by, bz = pos[ib * 3], pos[ib * 3 + 1], pos[ib * 3 + 2]
        cx, cy, cz = pos[ic * 3], pos[ic * 3 + 1], pos[ic * 3 + 2]
        e1x, e1y, e1z = bx - ax, by - ay, bz - az
        e2x, e2y, e2z = cx - ax, cy - ay, cz - az
        nx = e1y * e2z - e1z * e2y
        ny = e1z * e2x - e1x * e2z
        nz = e1x * e2y - e1y * e2x
        nrm[ia * 3] += nx
        nrm[ia * 3 + 1] += ny
        nrm[ia * 3 + 2] += nz
        nrm[ib * 3] += nx
        nrm[ib * 3 + 1] += ny
        nrm[ib * 3 + 2] += nz
        nrm[ic * 3] += nx
        nrm[ic * 3 + 1] += ny
        nrm[ic * 3 + 2] += nz
        idx.extend((ia, ib, ic))


def normalize_normals(nrm: list[float]) -> None:
    for i in range(0, len(nrm), 3):
        x, y, z = nrm[i], nrm[i + 1], nrm[i + 2]
        length = math.sqrt(x * x + y * y + z * z)
        if length < 1e-12:
            nrm[i], nrm[i + 1], nrm[i + 2] = 0.0, 1.0, 0.0
        else:
            nrm[i], nrm[i + 1], nrm[i + 2] = x / length, y / length, z / length


def load_bin(path: Path) -> dict[str, dict]:
    data = path.read_bytes()
    if data[:4] != b"ACSH":
        raise RuntimeError(f"bad magic in {path}")
    _ver, ngrp = struct.unpack_from("<HH", data, 4)
    offset = 8
    groups: dict[str, dict] = {}
    for _ in range(ngrp):
        nlen = data[offset]
        offset += 1
        name = data[offset : offset + nlen].decode("utf-8")
        offset += nlen
        nverts, nidx = struct.unpack_from("<II", data, offset)
        offset += 8
        npos = nverts * 3
        pos = list(struct.unpack_from(f"<{npos}f", data, offset))
        offset += npos * 4
        nrm = list(struct.unpack_from(f"<{npos}f", data, offset))
        offset += npos * 4
        idx = list(struct.unpack_from(f"<{nidx}I", data, offset))
        offset += nidx * 4
        groups[name] = {"pos": pos, "nrm": nrm, "idx": idx}
    return groups


def clip_ice_apron(groups: dict[str, dict], gids: tuple[str, ...] = ("linoleum",)) -> None:
    """Drop linoleum (and similar) triangles that sit on the ice oval.

    Nucleus stair/edge meshes without rotateXYZ lie on the rink; parkett stairs
    are re-inserted from ArenaStairs.usdc afterwards.
    """
    for gid in gids:
        group = groups.get(gid)
        if not group:
            continue
        pos, idx = group["pos"], group["idx"]
        keep: list[int] = []
        dropped = 0
        for i in range(0, len(idx), 3):
            a, b, c = idx[i], idx[i + 1], idx[i + 2]
            x = (pos[a * 3] + pos[b * 3] + pos[c * 3]) / 3.0
            y = (pos[a * 3 + 1] + pos[b * 3 + 1] + pos[c * 3 + 1]) / 3.0
            z = (pos[a * 3 + 2] + pos[b * 3 + 2] + pos[c * 3 + 2]) / 3.0
            if ICE_CLIP_Y0 <= y <= ICE_CLIP_Y1 and _ice_clip_xz(x, z):
                dropped += 1
                continue
            keep.extend((a, b, c))
        if not dropped:
            continue
        remap: dict[int, int] = {}
        new_pos: list[float] = []
        new_idx: list[int] = []
        for old in keep:
            nxt = remap.get(old)
            if nxt is None:
                nxt = len(remap)
                remap[old] = nxt
                new_pos.extend(pos[old * 3 : old * 3 + 3])
            new_idx.append(nxt)
        group["pos"] = new_pos
        group["nrm"] = [0.0] * len(new_pos)
        group["idx"] = new_idx
        print(f"  clipped {dropped} {gid} ice tris, {len(new_idx) // 3} remain", flush=True)


def _stairs_prototype(usda: str) -> tuple[list[float], list[int], list[int]]:
    mesh_m = re.search(r'def Mesh "Trappa_nedre_parkett001"\s*\(', usda)
    if not mesh_m:
        raise RuntimeError("ArenaStairs prototype mesh missing")
    chunk = _brace_chunk(usda, usda.find("{", mesh_m.start()))
    pts = _array_blob(chunk, "points")
    counts = _array_blob(chunk, "faceVertexCounts")
    indices = _array_blob(chunk, "faceVertexIndices")
    if not pts or not counts or not indices:
        raise RuntimeError("ArenaStairs prototype arrays missing")
    return (
        [float(x) for x in _FLOATS.findall(pts)],
        [int(x) for x in _INTS.findall(counts)],
        [int(x) for x in _INTS.findall(indices)],
    )


def append_arena_stairs(groups: dict[str, dict]) -> None:
    if not STAIRS_USDC.is_file():
        print("  skip ArenaStairs (missing usdc)", flush=True)
        return
    usda = subprocess.check_output([USDCAT, str(STAIRS_USDC)], text=True)
    points, counts, indices = _stairs_prototype(usda)
    wrap = _usd_trs_matrix(STAIRS_WRAPPER_T, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0))
    payload = _usd_trs_matrix(STAIRS_PAYLOAD_T, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0))
    parent = _mat_mul(payload, wrap)
    group = groups.setdefault("linoleum", {"pos": [], "nrm": [], "idx": []})
    for rot, trn in STAIRS_TRAPPA.values():
        local = _usd_trs_matrix(trn, rot, (1.0, 1.0, 1.0))
        world = _mat_mul(local, parent)
        append_transformed(group, points, counts, indices, world)
    print(f"  added {len(STAIRS_TRAPPA)} ArenaStairs (linoleum)", flush=True)


def write_bin(groups: dict[str, dict]) -> dict:
    payload = bytearray()
    payload.extend(b"ACSH")
    payload.extend(struct.pack("<HH", 1, len(groups)))
    meta = []
    for gid, g in groups.items():
        name = gid.encode("utf-8")
        nverts = len(g["pos"]) // 3
        nidx = len(g["idx"])
        payload.extend(struct.pack("<B", len(name)))
        payload.extend(name)
        payload.extend(struct.pack("<II", nverts, nidx))
        payload.extend(struct.pack(f"<{len(g['pos'])}f", *g["pos"]))
        payload.extend(struct.pack(f"<{len(g['nrm'])}f", *g["nrm"]))
        payload.extend(struct.pack(f"<{nidx}I", *g["idx"]))
        xs = g["pos"][0::3]
        ys = g["pos"][1::3]
        zs = g["pos"][2::3]
        meta.append(
            {
                "id": gid,
                "vertexCount": nverts,
                "triangleCount": nidx // 3,
                "bounds": {
                    "min": [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)],
                    "max": [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)],
                },
            }
        )
    BIN_OUT.write_bytes(payload)
    return {
        "source": "kit-app-template-main/source/data/nucleus/skandinavium",
        "frame": "Y-up metres (/World/Skandinavium translate + yaw)",
        "bin": "public/venue/arena_shell.bin",
        "groups": meta,
        "bounds": _overall_bounds(groups),
    }


def _overall_bounds(groups: dict[str, dict]) -> dict:
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for g in groups.values():
        xs.extend(g["pos"][0::3])
        ys.extend(g["pos"][1::3])
        zs.extend(g["pos"][2::3])
    return {
        "min": [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)],
        "max": [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)],
    }


def write_floor_heights(groups: dict[str, dict]) -> None:
    """Sparse walkable Y samples for draping GATE polylines onto the shell floors."""
    from collections import defaultdict

    xs: list[float] = []
    zs: list[float] = []
    for gid in WALK_GIDS_HEIGHT:
        g = groups.get(gid)
        if not g:
            continue
        xs.extend(g["pos"][0::3])
        zs.extend(g["pos"][2::3])
    if not xs:
        print("  skip floor_heights (no walkable verts)", flush=True)
        return
    origin_x = min(xs) - FLOOR_CELL_M
    origin_z = min(zs) - FLOOR_CELL_M
    span_x = max(xs) - origin_x + FLOOR_CELL_M
    span_z = max(zs) - origin_z + FLOOR_CELL_M
    cols = max(1, int(math.ceil(span_x / FLOOR_CELL_M)))
    rows = max(1, int(math.ceil(span_z / FLOOR_CELL_M)))
    layers: dict[int, set[int]] = defaultdict(set)

    def add_cell(ix: int, iz: int, y: float) -> None:
        if ix < 0 or iz < 0 or ix >= cols or iz >= rows:
            return
        q = int(round(y / FLOOR_Y_Q_M))
        bucket = layers[iz * cols + ix]
        if q not in bucket and len(bucket) < 6:
            bucket.add(q)

    def in_tri(px: float, pz: float, ax: float, az: float, bx: float, bz: float, cx: float, cz: float) -> bool:
        v0x, v0z = cx - ax, cz - az
        v1x, v1z = bx - ax, bz - az
        v2x, v2z = px - ax, pz - az
        dot00 = v0x * v0x + v0z * v0z
        dot01 = v0x * v1x + v0z * v1z
        dot02 = v0x * v2x + v0z * v2z
        dot11 = v1x * v1x + v1z * v1z
        dot12 = v1x * v2x + v1z * v2z
        denom = dot00 * dot11 - dot01 * dot01
        if abs(denom) < 1e-12:
            return False
        u = (dot11 * dot02 - dot01 * dot12) / denom
        v = (dot00 * dot12 - dot01 * dot02) / denom
        return u >= -0.02 and v >= -0.02 and u + v <= 1.02

    print("rasterizing walkable floors …", flush=True)
    tris = 0
    for gid in WALK_GIDS_HEIGHT:
        g = groups.get(gid)
        if not g:
            continue
        pos, idx = g["pos"], g["idx"]
        for i in range(0, len(idx), 3):
            ia, ib, ic = idx[i], idx[i + 1], idx[i + 2]
            ax, ay, az = pos[ia * 3], pos[ia * 3 + 1], pos[ia * 3 + 2]
            bx, by, bz = pos[ib * 3], pos[ib * 3 + 1], pos[ib * 3 + 2]
            cx, cy, cz = pos[ic * 3], pos[ic * 3 + 1], pos[ic * 3 + 2]
            e1x, e1y, e1z = bx - ax, by - ay, bz - az
            e2x, e2y, e2z = cx - ax, cy - ay, cz - az
            nx = e1y * e2z - e1z * e2y
            ny = e1z * e2x - e1x * e2z
            nz = e1x * e2y - e1y * e2x
            area = math.sqrt(nx * nx + ny * ny + nz * nz)
            if area < 1e-8 or abs(ny) / area < 0.35:
                continue
            minx, maxx = min(ax, bx, cx), max(ax, bx, cx)
            minz, maxz = min(az, bz, cz), max(az, bz, cz)
            ix0 = int(math.floor((minx - origin_x) / FLOOR_CELL_M))
            ix1 = int(math.floor((maxx - origin_x) / FLOOR_CELL_M))
            iz0 = int(math.floor((minz - origin_z) / FLOOR_CELL_M))
            iz1 = int(math.floor((maxz - origin_z) / FLOOR_CELL_M))
            ymid = (ay + by + cy) / 3.0
            for iz in range(iz0, iz1 + 1):
                for ix in range(ix0, ix1 + 1):
                    px = origin_x + (ix + 0.5) * FLOOR_CELL_M
                    pz = origin_z + (iz + 0.5) * FLOOR_CELL_M
                    if in_tri(px, pz, ax, az, bx, bz, cx, cz):
                        add_cell(ix, iz, ymid)
            tris += 1
            if tris % 100000 == 0:
                print(f"  … {tris} walk tris", flush=True)
    occupied = sorted(layers)
    payload = bytearray()
    payload.extend(b"ACFH")
    payload.extend(struct.pack("<H", 1))
    payload.extend(struct.pack("<fff", origin_x, origin_z, FLOOR_CELL_M))
    payload.extend(struct.pack("<HHI", cols, rows, len(occupied)))
    for cell in occupied:
        ys = sorted(int(q * FLOOR_Y_Q_M * 100) for q in layers[cell])
        ys = [max(0, min(65535, y)) for y in ys]
        payload.extend(struct.pack("<IB", cell, len(ys)))
        payload.extend(struct.pack(f"<{len(ys)}H", *ys))
    HEIGHTS_OUT.parent.mkdir(parents=True, exist_ok=True)
    HEIGHTS_OUT.write_bytes(payload)
    print(
        f"wrote {HEIGHTS_OUT.relative_to(REPO)} ({HEIGHTS_OUT.stat().st_size / 1e3:.0f} KB) "
        f"cells={len(occupied)}/{cols * rows} walkTris={tris}",
        flush=True,
    )


def _finish(groups: dict[str, dict], used: int, empty: int) -> None:
    clip_ice_apron(groups)
    append_arena_stairs(groups)
    for gid, g in list(groups.items()):
        if not g["idx"]:
            del groups[gid]
            continue
        normalize_normals(g["nrm"])
        print(f"  {gid}: {len(g['idx']) // 3} tris, {len(g['pos']) // 3} verts")
    if not groups:
        raise SystemExit("no arena meshes extracted")
    META_DIR.mkdir(parents=True, exist_ok=True)
    BIN_OUT.parent.mkdir(parents=True, exist_ok=True)
    meta = write_bin(groups)
    JSON_OUT.write_text(__import__("json").dumps(meta, indent=2), encoding="utf-8")
    print(f"wrote {BIN_OUT.relative_to(REPO)} ({BIN_OUT.stat().st_size / 1e6:.2f} MB)")
    print(f"wrote {JSON_OUT.relative_to(REPO)} used={used} empty={empty}")
    write_floor_heights(groups)


def extract_nucleus() -> tuple[dict[str, dict], int, int]:
    print(f"parsing {SKAND.relative_to(REPO)} …", flush=True)
    prims = iter_referenced_prims(SKAND.read_text(encoding="utf-8", errors="replace"))
    print(f"selected {len(prims)} arena prims", flush=True)
    stems = {stem for _, stem, _ in prims}
    print(f"usdcat {len(stems)} unique payloads …", flush=True)
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(load_asset_meshes, sorted(stems)))
    groups: dict[str, dict] = {}
    used = 0
    empty = 0
    for name, stem, world in prims:
        meshes = load_asset_meshes(stem)
        if not meshes:
            empty += 1
            continue
        gid = group_id(name)
        group = groups.setdefault(gid, {"pos": [], "nrm": [], "idx": []})
        for points, counts, indices in meshes:
            append_transformed(group, points, counts, indices, world)
        used += 1
        if used % 25 == 0:
            print(f"  … {used} meshes", flush=True)
    return groups, used, empty


def main() -> None:
    if "--heights-only" in sys.argv:
        if not BIN_OUT.is_file():
            raise SystemExit(f"missing {BIN_OUT}")
        print(f"heights from {BIN_OUT.relative_to(REPO)}", flush=True)
        write_floor_heights(load_bin(BIN_OUT))
        return
    if SKAND.is_file():
        groups, used, empty = extract_nucleus()
    elif BIN_OUT.is_file():
        print(f"nucleus missing; repairing {BIN_OUT.relative_to(REPO)}", flush=True)
        groups, used, empty = load_bin(BIN_OUT), 0, 0
    else:
        raise SystemExit(f"missing {SKAND} and {BIN_OUT}")
    _finish(groups, used, empty)


if __name__ == "__main__":
    main()
