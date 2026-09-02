"""Build bowl_connectivity.json — stair / row / aisle graph from seat lookup.

Stair nodes are placed on **radial aisle columns** (constant azimuth from bowl
center), not on straight chords between seat blocks — that fixes upper-tier
diagonal lines through seats.  Aisles are detected from **physical gaps**
between seat blocks along each row (consecutive seat numbers with ~167 cm span
count as aisles); wheelchair / section-break spans are excluded.  Each section
typically yields ~2 intra-section stair columns in the upper tier.  Upper
vomitory meshes (``SC_Linoleum_Arena_Stairs*`` / ``Edges*``) are snapped when
nearby.

Reads ``seats_lookup.json`` + ``main_scene.usda`` (stair mesh centroids).
Re-run after ``create_lookup.py`` when seat world positions change.

Requires: pxr (OpenUSD)
"""

from __future__ import annotations

import json
import math
import os
import re
import statistics
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEATS_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
DATA_DIR = os.path.join(SEATS_DIR, "Data")
SEATS_JSON = os.path.join(DATA_DIR, "extracted_seats_with_rows.json")
MAIN_SCENE = os.path.normpath(os.path.join(SEATS_DIR, "..", "..", "scenes", "main_scene.usda"))
LOOKUP_JSON = os.path.join(
    SEATS_DIR, "..", "..", "..", "extensions",
    "younite.navmesh_route_extension", "config", "seats_lookup.json",
)
OUTPUT = os.path.join(
    SEATS_DIR, "..", "..", "..", "extensions",
    "younite.navmesh_route_extension", "config", "bowl_connectivity.json",
)

SECTION_ORDER = list("ABCDEFGHJKLMNOPRSTU")
LOWER_ROW_MAX = 5
UPPER_ROW_MIN = 9
TRANSITION_ROW_MIN = 6
# Side upper aisle vs tele centre aisle — below this they are the same column.
AISLE_ANGLE_SEPARATION_DEG = 6.0
MIN_PITCH_CM = 35.0
MIN_SEAT_NUMBER_GAP = 2
MIN_ROWS_FOR_AISLE = 4
MIN_GAP_DIST_MULT = 2.2
MAX_AISLE_GAP_CM = 420.0
MAX_AISLE_GAP_MULT = 7.0
AISLE_ANGLE_CLUSTER_DEG = 2.5
SNAP_MESH_XZ_CM = 750.0
SNAP_ROW_MESH_XZ_CM = 130.0
SNAP_MESH_ANGLE_DEG = 2.5
SNAP_MESH_Y_CM = 120.0
MAX_ROW_END_BRANCH_CM = 650.0
# Same-row branch reach — aisle stairs connect to both flanking row ends.
MAX_STAIR_ROW_BRANCH_CM = 180.0
# Navigation nodes sit in the footwell — radial step toward bowl center (pitch).
SEAT_NAV_INWARD_CM = 40.0
# Section-boundary stairs sit outside the seat line, in the aisle tread.
STAIR_EDGE_OUTWARD_CM = 80.0
# Vomitory wing tread step toward entrance gap (corridor centre, not on row ends).
VOMITORY_AISLE_STEP_CM = 120.0
# Left vomitory wing — shorter step so tread stays beside seats, not in stair centre.
VOMITORY_LEFT_AISLE_STEP_CM = 60.0
# Inner row-split aisle (e.g. D 10|11) — tread step from each block toward the gap.
INNER_SPLIT_AISLE_STEP_CM = 75.0
# Refuse riser shortcuts that leap horizontally (entrances / wrong column).
MAX_RISER_XZ_CM = 200.0
MAX_RISER_DY_PER_ROW_CM = 65.0
# Min horizontal separation between stair nodes on the same row.
MIN_STAIR_SEP_XZ_CM = 95.0
# Stair tread must sit in the aisle, not on the row-end marker.
MIN_STAIR_ROW_END_SEP_CM = 110.0
# Real vomitory landings — ignore ~250 cm section-boundary numbering gaps.
MIN_VOMITORY_STAIR_GAP_CM = 400.0
# Centre-aisle vomitory with real stairs — wider gaps are section-boundary voids (no stairs).
MAX_CENTER_VOMITORY_GAP_CM = MAX_AISLE_GAP_CM
# Cross-section row-end bridge at the inner bowl gap (e.g. L ↔ M).
MAX_SECTION_ROW_BRIDGE_CM = 450.0
MACRO_STAIR_RE = re.compile(
    r"(SC_Linoleum_Arena_Stairs|SC_Linoleum_Arena_Edges|Trappa_nedre_parkett)",
    re.I,
)
# Per-row tread snap only — Edges* landings sit ~1–2 m above row treads and skew Y.
ROW_STAIR_MESH_RE = re.compile(r"(SC_Linoleum_Arena_Stairs|Trappa_nedre_parkett)", re.I)


def _parse_id(seat_id: str) -> Optional[Tuple[str, int, int]]:
    parts = str(seat_id).strip().upper().split("-")
    if len(parts) != 3:
        return None
    section, row_s, seat_s = parts[0], parts[1], parts[2]
    if section == "PARKETT" or row_s == "COMP":
        return None
    try:
        return section, int(row_s), int(seat_s)
    except ValueError:
        return None


def _xz_dist(a: List[float], b: List[float]) -> float:
    dx = float(a[0]) - float(b[0])
    dz = float(a[2]) - float(b[2])
    return math.hypot(dx, dz)


def _bowl_center_xz(lookup: Dict[str, list]) -> Tuple[float, float]:
    xs: List[float] = []
    zs: List[float] = []
    for pos in lookup.values():
        if isinstance(pos, (list, tuple)) and len(pos) >= 3:
            xs.append(float(pos[0]))
            zs.append(float(pos[2]))
    if not xs:
        return 0.0, 0.0
    return (min(xs) + max(xs)) * 0.5, (min(zs) + max(zs)) * 0.5


def _angle_xz(x: float, z: float, cx: float, cz: float) -> float:
    return math.atan2(float(x) - cx, float(z) - cz)


def _circular_mean(angles: List[float]) -> float:
    if not angles:
        return 0.0
    sx = sum(math.sin(a) for a in angles)
    cz = sum(math.cos(a) for a in angles)
    return math.atan2(sx, cz)


def _radial_point(cx: float, cz: float, angle: float, radius: float, y: float) -> List[float]:
    return [
        round(cx + radius * math.sin(angle), 1),
        round(float(y), 1),
        round(cz + radius * math.cos(angle), 1),
    ]


def _radius_xz(x: float, z: float, cx: float, cz: float) -> float:
    return math.hypot(float(x) - cx, float(z) - cz)


def _radial_inward_offset(
    pos: List[float], cx: float, cz: float, cm: float
) -> List[float]:
    """Move toward bowl center (pitch / footwell), not along seat backrest."""
    x, z = float(pos[0]), float(pos[2])
    dx, dz = cx - x, cz - z
    d = math.hypot(dx, dz)
    if d < 1.0:
        return [round(x, 1), round(float(pos[1]), 1), round(z, 1)]
    s = cm / d
    return [round(x + dx * s, 1), round(float(pos[1]), 1), round(z + dz * s, 1)]


def _radial_outward_offset(
    pos: List[float], cx: float, cz: float, cm: float
) -> List[float]:
    """Move away from bowl center — section-edge aisle treads."""
    x, z = float(pos[0]), float(pos[2])
    dx, dz = x - cx, z - cz
    d = math.hypot(dx, dz)
    if d < 1.0:
        return [round(x, 1), round(float(pos[1]), 1), round(z, 1)]
    s = cm / d
    return [round(x + dx * s, 1), round(float(pos[1]), 1), round(z + dz * s, 1)]


def _seat_azimuth_range(
    seats: List[Tuple[str, int, List[float]]], cx: float, cz: float
) -> Tuple[float, float]:
    angs = [_angle_xz(s[2][0], s[2][2], cx, cz) for s in seats]
    return min(angs), max(angs)


def _aisle_outside_seat_arc(
    aisle_angle: float,
    seats: List[Tuple[str, int, List[float]]],
    cx: float,
    cz: float,
    tol_deg: float = 1.0,
) -> bool:
    """True when a radial column lands past the row's seat arc (section-boundary side)."""
    lo, hi = _seat_azimuth_range(seats, cx, cz)
    tol = math.radians(tol_deg)
    return aisle_angle < lo - tol or aisle_angle > hi + tol


def _offset_xz_toward(
    from_pos: List[float], to_pos: List[float], cm: float
) -> List[float]:
    """Step from *from_pos* toward *to_pos* by *cm* in XZ (aisle tread beside row end)."""
    fx, fy, fz = float(from_pos[0]), float(from_pos[1]), float(from_pos[2])
    tx, tz = float(to_pos[0]), float(to_pos[2])
    dx, dz = tx - fx, tz - fz
    d = math.hypot(dx, dz)
    if d < 1.0:
        return [round(fx, 1), round(fy, 1), round(fz, 1)]
    s = cm / d
    return [round(fx + dx * s, 1), round(fy, 1), round(fz + dz * s, 1)]


def _vomitory_wing_tread_pos(
    right_pos: List[float],
    left_pos: List[float],
    wing_side: str,
    inset_cm: float = SEAT_NAV_INWARD_CM,
) -> List[float]:
    """Tread in the vomitory void beside a wing — not on the section perimeter."""
    rx, ry, rz = float(right_pos[0]), float(right_pos[1]), float(right_pos[2])
    lx, _, lz = float(left_pos[0]), float(left_pos[1]), float(left_pos[2])
    mx, mz = (rx + lx) * 0.5, (rz + lz) * 0.5
    if wing_side == "R":
        dx, dz = rx - mx, rz - mz
    else:
        dx, dz = lx - mx, lz - mz
    d = math.hypot(dx, dz)
    if d < 1.0:
        return [round(mx, 1), round(ry, 1), round(mz, 1)]
    s = inset_cm / d
    return [round(mx + dx * s, 1), round(ry, 1), round(mz + dz * s, 1)]


def _is_transition_row(row: int) -> bool:
    """Vomitory landing band (rows 6–8) — graph tier boundary, not nav offset skip."""
    return TRANSITION_ROW_MIN <= row < UPPER_ROW_MIN


def _angles_close(a: float, b: float, deg: float = AISLE_ANGLE_SEPARATION_DEG) -> bool:
    tol = math.radians(deg)
    da = abs(math.atan2(math.sin(a - b), math.cos(a - b)))
    return da <= tol


def _stair_nid(section: str, row: int, band: str, ci: int, *, vomitory: bool = False) -> str:
    if vomitory:
        return f"stair:{section}-{row}-v{ci}"
    band_tag = "t" if band == "tele" else "u"
    return f"stair:{section}-{row}-{band_tag}{ci}"


def _parse_stair_ci(nid: str) -> Optional[int]:
    parts = nid.split(":")
    if len(parts) != 2:
        return None
    sec_row = parts[1].split("-")
    if len(sec_row) < 3:
        return None
    tag = sec_row[2]
    if tag.startswith(("u", "t")) and tag[1:].isdigit():
        return int(tag[1:])
    return None


def _row_band(row: int) -> Optional[str]:
    if row <= LOWER_ROW_MAX:
        return "tele"
    if row >= UPPER_ROW_MIN:
        return "upper"
    return None


def _lerp_angle(a0: float, a1: float, t: float) -> float:
    da = math.atan2(math.sin(a1 - a0), math.cos(a1 - a0))
    return a0 + da * t


def _interp_on_column(records: List[Dict[str, Any]], row: int, key: str) -> float:
    """Linear (circular for angle) interpolate a spine field between gap rows."""
    ordered = sorted(records, key=lambda r: r["row"])
    if not ordered:
        return 0.0
    if row <= ordered[0]["row"]:
        return float(ordered[0][key])
    if row >= ordered[-1]["row"]:
        return float(ordered[-1][key])
    for i in range(len(ordered) - 1):
        lo, hi = ordered[i], ordered[i + 1]
        if lo["row"] <= row <= hi["row"]:
            span = max(1, hi["row"] - lo["row"])
            t = (row - lo["row"]) / span
            if key == "angle":
                return _lerp_angle(float(lo["angle"]), float(hi["angle"]), t)
            return float(lo[key]) + t * (float(hi[key]) - float(lo[key]))
    return float(ordered[-1][key])


def _spine_value_on_column(records: List[Dict[str, Any]], row: int, key: str) -> float:
    """Interpolate or extrapolate angle / radius / Y along an aisle column."""
    ordered = sorted(records, key=lambda r: r["row"])
    if not ordered:
        return 0.0
    if len(ordered) == 1:
        return float(ordered[0][key])
    r0, r1 = ordered[0], ordered[1]
    if row <= r0["row"]:
        span = max(1, r1["row"] - r0["row"])
        t = (row - r0["row"]) / span
        if key == "angle":
            return _lerp_angle(float(r0["angle"]), float(r1["angle"]), t)
        return float(r0[key]) + t * (float(r1[key]) - float(r0[key]))
    return _interp_on_column(records, row, key)


def _median_pitch(seats_sorted: List[Tuple[str, int, List[float]]]) -> float:
    pitches: List[float] = []
    for i in range(1, len(seats_sorted)):
        if seats_sorted[i][1] - seats_sorted[i - 1][1] == 1:
            pitches.append(_xz_dist(seats_sorted[i - 1][2], seats_sorted[i][2]))
    if not pitches:
        return MIN_PITCH_CM
    return max(MIN_PITCH_CM, float(statistics.median(pitches)))


def _is_vomitory_gap(pitch: float, dist: float) -> bool:
    """Section entrance / wheelchair span — splits row graph, not a stair aisle."""
    return dist > min(MAX_AISLE_GAP_CM, pitch * MAX_AISLE_GAP_MULT)


def _is_aisle_gap(pitch: float, dist: float, seat_gap: int = 1) -> bool:
    """True for stair-aisle spans between seat blocks (not wheelchair / section breaks)."""
    min_gap = pitch * MIN_GAP_DIST_MULT
    max_gap = min(MAX_AISLE_GAP_CM, pitch * MAX_AISLE_GAP_MULT)
    if dist < min_gap or dist > max_gap:
        return False
    # Upper rows often keep consecutive seat numbers across an aisle (e.g. 10→11, ~167 cm).
    if dist >= min_gap:
        return True
    return seat_gap >= MIN_SEAT_NUMBER_GAP and dist >= pitch * 1.5


def _split_blocks(
    seats: List[Tuple[str, int, List[float]]],
    pitch: float,
    *,
    split_vomitory: bool = False,
) -> List[List[Tuple[str, int, List[float]]]]:
    """Split seat blocks at stair aisles; optionally also at section vomitories."""
    if not seats:
        return []
    blocks: List[List[Tuple[str, int, List[float]]]] = [[seats[0]]]
    for i in range(1, len(seats)):
        prev = seats[i - 1]
        cur = seats[i]
        seat_gap = cur[1] - prev[1]
        dist = _xz_dist(prev[2], cur[2])
        if _is_aisle_gap(pitch, dist, seat_gap):
            blocks.append([cur])
        elif split_vomitory and _is_vomitory_gap(pitch, dist):
            blocks.append([cur])
        else:
            blocks[-1].append(cur)
    return blocks


def _load_stair_meshes_from_usd() -> List[Dict[str, Any]]:
    if not os.path.isfile(MAIN_SCENE):
        print(f"[bowl_connectivity] main_scene not found: {MAIN_SCENE}")
        return []
    try:
        from pxr import Usd, UsdGeom
    except ImportError:
        print("[bowl_connectivity] pxr unavailable — skipping stair mesh snap")
        return []

    stage = Usd.Stage.Open(MAIN_SCENE)
    if not stage:
        return []

    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default"])
    meshes: List[Dict[str, Any]] = []
    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        name = prim.GetName()
        path = str(prim.GetPath())
        if not MACRO_STAIR_RE.search(name) and not MACRO_STAIR_RE.search(path):
            continue
        try:
            c = cache.ComputeWorldBound(prim).ComputeCentroid()
            pos = [round(float(c[0]), 1), round(float(c[1]), 1), round(float(c[2]), 1)]
        except Exception:
            continue
        if abs(pos[0]) > 20000 or abs(pos[2]) > 20000:
            continue
        tier = "lower" if "nedre" in name.lower() or "parkett" in name.lower() else "upper"
        meshes.append({"name": name, "path": path, "pos": pos, "tier": tier})
    print(f"[bowl_connectivity] Loaded {len(meshes)} stair/edge mesh centroids from USD")
    return meshes


def _snap_to_mesh_xz(
    pos: List[float],
    meshes: List[Dict[str, Any]],
    cx: float = 0.0,
    cz: float = 0.0,
    aisle_angle: Optional[float] = None,
) -> Tuple[List[float], Optional[str]]:
    """Snap stair XZ to a tread mesh on the same aisle column; keep row Y."""
    best = None
    best_d = float("inf")
    px, py, pz = float(pos[0]), float(pos[1]), float(pos[2])
    angle_tol = math.radians(SNAP_MESH_ANGLE_DEG)
    for m in meshes:
        mx, my, mz = m["pos"]
        if abs(my - py) > SNAP_MESH_Y_CM:
            continue
        if aisle_angle is not None:
            mang = math.atan2(mx - cx, mz - cz)
            da = abs(math.atan2(math.sin(mang - aisle_angle), math.cos(mang - aisle_angle)))
            if da > angle_tol:
                continue
        d = math.hypot(mx - px, mz - pz)
        if d < best_d:
            best_d = d
            best = m
    if best is not None and best_d <= SNAP_ROW_MESH_XZ_CM:
        mx, _, mz = best["pos"]
        return [round(mx, 1), round(py, 1), round(mz, 1)], best["name"]
    return pos, None


class GraphBuilder:
    def __init__(
        self,
        lookup: Dict[str, list],
        tier_by_id: Dict[str, str],
        rotation_by_id: Dict[str, float],
        stair_meshes: List[Dict[str, Any]],
    ):
        self.lookup = lookup
        self.tier_by_id = tier_by_id
        self.rotation_by_id = rotation_by_id
        self.stair_meshes = stair_meshes
        self.row_stair_meshes = [
            m for m in stair_meshes if ROW_STAIR_MESH_RE.search(m.get("name") or "")
        ]
        self.cx, self.cz = _bowl_center_xz(lookup)
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        self._edge_keys: set = set()
        self.warnings: List[str] = []

    def _is_authored_nav_seat(self, seat_id: str) -> bool:
        """Wheelchair / companion — keep authored world position (no footwell inset)."""
        tier = self.tier_by_id.get(seat_id, "").lower()
        return tier in ("wheelchair", "companion")

    def _nav_pos(self, seat_id: str, pos: List[float]) -> List[float]:
        if self._is_authored_nav_seat(seat_id):
            return [
                round(float(pos[0]), 1),
                round(float(pos[1]), 1),
                round(float(pos[2]), 1),
            ]
        return _radial_inward_offset(pos, self.cx, self.cz, SEAT_NAV_INWARD_CM)

    def _riser_limits(self, r0: int, r1: int, band: Optional[str]) -> Tuple[float, float]:
        span = max(1, r1 - r0)
        max_xz = MAX_RISER_XZ_CM
        if band == "upper" and r0 >= TRANSITION_ROW_MIN:
            max_xz = MAX_RISER_XZ_CM * span
        return max_xz, MAX_RISER_DY_PER_ROW_CM * span

    def _add_node(self, nid: str, ntype: str, pos: List[float], **extra) -> str:
        if nid not in self.nodes:
            self.nodes[nid] = {"id": nid, "type": ntype, "pos": pos, **extra}
        return nid

    def _add_edge(self, a: str, b: str, etype: str) -> None:
        key = (min(a, b), max(a, b), etype)
        if key in self._edge_keys:
            return
        self._edge_keys.add(key)
        self.edges.append({"from": a, "to": b, "type": etype})

    def build(self) -> Dict[str, Any]:
        by_section_row: Dict[Tuple[str, int], List[Tuple[str, int, List[float]]]] = defaultdict(list)
        for sid, pos in self.lookup.items():
            parsed = _parse_id(sid)
            if parsed is None:
                continue
            section, row, seat_n = parsed
            if not isinstance(pos, (list, tuple)) or len(pos) >= 3:
                by_section_row[(section, row)].append((sid, seat_n, list(pos)))

        aisle_spines: Dict[str, List[Tuple[int, str]]] = defaultdict(list)

        # Seat + row_end nodes for every row
        for (section, row), seats in sorted(by_section_row.items()):
            seats.sort(key=lambda x: x[1])
            if not seats:
                continue
            pitch = _median_pitch(seats) if len(seats) >= 2 else MIN_PITCH_CM
            blocks = _split_blocks(seats, pitch, split_vomitory=True) if len(seats) >= 2 else [seats]
            for block in blocks:
                for j, (sid, sn, pos) in enumerate(block):
                    nav = self._nav_pos(sid, pos)
                    self._add_node(f"seat:{sid}", "seat", nav, section=section, row=row, seat=sn)
                    if j > 0:
                        self._add_edge(f"seat:{block[j - 1][0]}", f"seat:{sid}", "row")
                first_sid, first_sn, first_pos = block[0]
                last_sid, last_sn, last_pos = block[-1]
                first_nav = self._nav_pos(first_sid, first_pos)
                last_nav = self._nav_pos(last_sid, last_pos)
                re_l = self._add_node(
                    f"row_end:{section}-{row}-{first_sn}-L",
                    "row_end",
                    first_nav,
                    section=section,
                    row=row,
                    seat=first_sn,
                    side="L",
                )
                re_r = self._add_node(
                    f"row_end:{section}-{row}-{last_sn}-R",
                    "row_end",
                    last_nav,
                    section=section,
                    row=row,
                    seat=last_sn,
                    side="R",
                )
                self._add_edge(re_l, f"seat:{first_sid}", "branch")
                self._add_edge(re_r, f"seat:{last_sid}", "branch")

        # Radial aisle columns per section
        for section in SECTION_ORDER:
            self._build_section_aisles(section, by_section_row, aisle_spines)
            # Sections like L have a centre vomitory on tele rows but no small
            # intra-row gap — upper aisles still exist, so the fallback below
            # never ran.  Always add tele vomitory wings when missing.
            if not self._section_has_gap_tele_stairs(section):
                self._build_section_tele_vomitory_stairs(
                    section, by_section_row, aisle_spines
                )
            if self._section_stair_count(section) == 0:
                if not self._build_section_vomitory_stairs(
                    section, by_section_row, aisle_spines
                ):
                    self._build_section_edge_stairs(
                        section, by_section_row, aisle_spines
                    )

        # Macro stair / edge meshes (vomitory landings)
        self._add_macro_stair_meshes()

        self._dedupe_stair_nodes(aisle_spines)

        self._prune_partial_landing_filled_stairs(aisle_spines)

        self._prune_transition_row_filled_splinters(aisle_spines)

        self._prune_partial_row_boundary_filled_stairs(aisle_spines)

        self._anchor_wheelchair_entrance_stair_bases(by_section_row, aisle_spines)

        self._prune_disconnected_extrapolated_stairs(aisle_spines)

        self._bridge_adjacent_section_row_ends(by_section_row)

        self._connect_spines(aisle_spines)
        self._bridge_split_aisle_columns()

        self._apply_stair_nav_inward()

        return {
            "version": 42,
            "bowl_center_xz": [round(self.cx, 1), round(self.cz, 1)],
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "nodes": list(self.nodes.values()),
            "edges": self.edges,
            "warnings": self.warnings[:200],
        }

    def _build_section_aisles(
        self,
        section: str,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> None:
        gap_records: List[Dict[str, Any]] = []
        rows = sorted(r for (s, r) in by_section_row if s == section)
        for row in rows:
            seats = sorted(by_section_row[(section, row)], key=lambda x: x[1])
            if len(seats) < 2:
                continue
            pitch = _median_pitch(seats)
            blocks = _split_blocks(seats, pitch, split_vomitory=True)
            if len(blocks) < 2:
                continue
            radii = [
                math.hypot(s[2][0] - self.cx, s[2][2] - self.cz)
                for s in seats
            ]
            row_y = float(statistics.median([s[2][1] for s in seats]))
            row_radius = float(statistics.median(radii))
            for gi in range(len(blocks) - 1):
                left = blocks[gi]
                right = blocks[gi + 1]
                _, left_sn, left_pos = left[-1]
                _, right_sn, right_pos = right[0]
                mid_x = (left_pos[0] + right_pos[0]) * 0.5
                mid_z = (left_pos[2] + right_pos[2]) * 0.5
                gap_angle = _angle_xz(mid_x, mid_z, self.cx, self.cz)
                gap_dist = _xz_dist(left_pos, right_pos)
                if not _is_aisle_gap(pitch, gap_dist, right_sn - left_sn):
                    continue
                gap_records.append({
                    "row": row,
                    "gap_i": gi,
                    "left_sn": left_sn,
                    "right_sn": right_sn,
                    "angle": gap_angle,
                    "row_y": row_y,
                    "gap_y": (float(left_pos[1]) + float(right_pos[1])) * 0.5,
                    "gap_radius": _radius_xz(mid_x, mid_z, self.cx, self.cz),
                    "row_radius": row_radius,
                    "gap_dist": gap_dist,
                })

        if not gap_records:
            return

        self._build_aisle_clusters(section, gap_records, rows, by_section_row, aisle_spines)

    def _section_stair_count(self, section: str) -> int:
        return sum(
            1
            for n in self.nodes.values()
            if n.get("type") == "stair" and n.get("section") == section
        )

    def _section_has_gap_tele_stairs(self, section: str) -> bool:
        """True when tele rows already have gap-detected centre aisles (e.g. C)."""
        for n in self.nodes.values():
            if n.get("type") != "stair" or n.get("section") != section:
                continue
            if n.get("band") != "tele" or n.get("vomitory"):
                continue
            aisle_id = str(n.get("aisle_id") or "")
            if aisle_id.endswith("_tele_aisle_0") or "_tele_aisle_" in aisle_id:
                return True
        return False

    def _build_section_tele_vomitory_stairs(
        self,
        section: str,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> bool:
        """Centre-vomitory tele rows (e.g. L, E) — wings + void landings."""
        rows = sorted(
            r for (s, r) in by_section_row if s == section and r <= LOWER_ROW_MAX
        )
        if len(rows) < MIN_ROWS_FOR_AISLE:
            return False
        vom_rows: List[int] = []
        for row in rows:
            seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
            if len(seats) < 2:
                continue
            pitch = _median_pitch(seats)
            gap_i, gap_dist = self._main_vomitory_gap_i(seats, pitch)
            if gap_i is None or gap_dist < MIN_VOMITORY_STAIR_GAP_CM:
                continue
            # Section-boundary void (e.g. L between inner/outer blocks) — no stair spheres.
            blocks = _split_blocks(seats, pitch, split_vomitory=True)
            if gap_i >= len(blocks) - 1:
                continue
            left_sn = blocks[gap_i][-1][1]
            right_sn = blocks[gap_i + 1][0][1]
            seat_gap = right_sn - left_sn
            if not _is_aisle_gap(pitch, gap_dist, seat_gap):
                continue
            vom_rows.append(row)
        if len(vom_rows) < MIN_ROWS_FOR_AISLE:
            return False
        placed = 0
        for row in vom_rows:
            if self._place_vomitory_wing_stairs(
                section, row, by_section_row, aisle_spines
            ):
                placed += 1
            self._place_vomitory_void_landing(section, row, aisle_spines)
        for row in vom_rows:
            row_next = row + 1
            if row_next not in vom_rows:
                continue
            if self._place_vomitory_horizon_corridor(
                section, row, row_next, by_section_row, aisle_spines
            ):
                placed += 1
        if vom_rows and max(vom_rows) == LOWER_ROW_MAX:
            row_next = LOWER_ROW_MAX + 1
            if by_section_row.get((section, row_next)):
                if self._place_vomitory_horizon_corridor(
                    section, LOWER_ROW_MAX, row_next, by_section_row, aisle_spines
                ):
                    placed += 1
        return placed >= MIN_ROWS_FOR_AISLE

    def _stair_band_for_row(self, row: int) -> str:
        band = _row_band(row)
        return band if band is not None else "upper"

    def _main_vomitory_gap_i(
        self, seats: List[Tuple[str, int, List[float]]], pitch: float
    ) -> Tuple[Optional[int], float]:
        blocks = _split_blocks(seats, pitch, split_vomitory=True)
        if len(blocks) < 2:
            return None, 0.0
        best_gi: Optional[int] = None
        best_d = 0.0
        for gi in range(len(blocks) - 1):
            d = _xz_dist(blocks[gi][-1][2], blocks[gi + 1][0][2])
            if d >= MIN_VOMITORY_STAIR_GAP_CM and d > best_d:
                best_d = d
                best_gi = gi
        return best_gi, best_d

    def _row_side_aisle_gap_i(
        self, seats: List[Tuple[str, int, List[float]]], pitch: float
    ) -> Optional[int]:
        blocks = _split_blocks(seats, pitch, split_vomitory=True)
        for gi in range(len(blocks) - 1):
            left_sn = blocks[gi][-1][1]
            right_sn = blocks[gi + 1][0][1]
            dist = _xz_dist(blocks[gi][-1][2], blocks[gi + 1][0][2])
            if _is_aisle_gap(pitch, dist, right_sn - left_sn):
                return gi
        return None

    def _row_matches_cluster_aisle(
        self,
        seats: List[Tuple[str, int, List[float]]],
        pitch: float,
        cluster_angle: float,
    ) -> bool:
        gi = self._row_side_aisle_gap_i(seats, pitch)
        if gi is None:
            return False
        blocks = _split_blocks(seats, pitch, split_vomitory=True)
        left_pos = blocks[gi][-1][2]
        right_pos = blocks[gi + 1][0][2]
        mid_x = (float(left_pos[0]) + float(right_pos[0])) * 0.5
        mid_z = (float(left_pos[2]) + float(right_pos[2])) * 0.5
        angle = _angle_xz(mid_x, mid_z, self.cx, self.cz)
        return _angles_close(angle, cluster_angle, AISLE_ANGLE_CLUSTER_DEG)

    def _is_truncation_boundary_cluster(
        self,
        section: str,
        cluster: List[Dict[str, Any]],
        by_section_row: Dict,
    ) -> bool:
        """Aisle at the truncated high-seat end of partial upper rows (e.g. D 10–11 gap)."""
        r0 = min(rec["row"] for rec in cluster)
        rec0 = min(cluster, key=lambda r: r["row"])
        left_sn = rec0.get("left_sn")
        if left_sn is None:
            return False
        trunc_rows: List[int] = []
        for row in range(UPPER_ROW_MIN, r0):
            seats = by_section_row.get((section, row), [])
            if seats and seats[-1][1] == left_sn:
                trunc_rows.append(row)
        if len(trunc_rows) < 2:
            return False
        cluster_angle = _circular_mean([r["angle"] for r in cluster])
        for row in trunc_rows:
            seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
            if len(seats) < 2:
                continue
            a_stair = _angle_xz(seats[0][2][0], seats[0][2][2], self.cx, self.cz)
            a_trunc = _angle_xz(seats[-1][2][0], seats[-1][2][2], self.cx, self.cz)
            da_s = abs(
                math.atan2(
                    math.sin(cluster_angle - a_stair),
                    math.cos(cluster_angle - a_stair),
                )
            )
            da_t = abs(
                math.atan2(
                    math.sin(cluster_angle - a_trunc),
                    math.cos(cluster_angle - a_trunc),
                )
            )
            if da_t < da_s:
                return True
        return False

    def _truncation_edge_stair_anchor(
        self,
        section: str,
        row: int,
        seats: List[Tuple[str, int, List[float]]],
        side: str,
    ) -> Tuple[List[float], float]:
        """Inward aisle tread from row_end — avoids overlapping seat cushions on curved rows."""
        pitch = _median_pitch(seats) if len(seats) >= 2 else MIN_PITCH_CM
        blocks = _split_blocks(seats, pitch, split_vomitory=True)
        if side == "high":
            sid, sn, _pos = blocks[-1][-1]
            re_side = "R"
        else:
            sid, sn, _pos = blocks[0][0]
            re_side = "L"
        re_nid = f"row_end:{section}-{row}-{sn}-{re_side}"
        if re_nid in self.nodes:
            base = self.nodes[re_nid]["pos"]
            stair_anchor = _radial_inward_offset(
                base, self.cx, self.cz, STAIR_EDGE_OUTWARD_CM
            )
        else:
            stair_anchor, _ = self._row_edge_stair_anchor(seats, side)
        aisle_angle = _angle_xz(stair_anchor[0], stair_anchor[2], self.cx, self.cz)
        return stair_anchor, aisle_angle

    def _truncation_anchor_seat_sn(self, cluster: List[Dict[str, Any]]) -> Optional[int]:
        """Seat number on the E-facing side of a truncation gap (e.g. D seat 10 before F)."""
        sns = [int(rec["left_sn"]) for rec in cluster if rec.get("left_sn") is not None]
        return min(sns) if sns else None

    def _truncation_edge_stair_at_seat(
        self,
        section: str,
        row: int,
        seats: List[Tuple[str, int, List[float]]],
        seat_sn: int,
    ) -> Optional[Tuple[List[float], float]]:
        """Fixed-seat aisle tread (E-facing) — same column on partial and full rows."""
        match: Optional[Tuple[str, int, List[float]]] = None
        for item in seats:
            if item[1] == seat_sn:
                match = item
                break
        if match is None:
            return None
        sid, _sn, pos = match
        nav = self._nav_pos(sid, pos)
        stair_anchor = _radial_inward_offset(
            nav, self.cx, self.cz, STAIR_EDGE_OUTWARD_CM
        )
        stair_anchor = self._push_stair_from_row_ends(
            section, row, stair_anchor, seat_sn=seat_sn
        )
        aisle_angle = _angle_xz(stair_anchor[0], stair_anchor[2], self.cx, self.cz)
        return stair_anchor, aisle_angle

    def _push_stair_from_row_ends(
        self,
        section: str,
        row: int,
        stair_pos: List[float],
        *,
        seat_sn: Optional[int] = None,
    ) -> List[float]:
        """Keep tread at least MIN_STAIR_ROW_END_SEP_CM from row-end markers."""
        best = list(stair_pos)
        sns: List[int] = []
        if seat_sn is not None:
            sns = [int(seat_sn), int(seat_sn) + 1]
        for sn in sns:
            for side in ("R", "L"):
                re_nid = f"row_end:{section}-{row}-{sn}-{side}"
                if re_nid not in self.nodes:
                    continue
                re_pos = self.nodes[re_nid]["pos"]
                if _xz_dist(best, re_pos) < MIN_STAIR_ROW_END_SEP_CM:
                    best = _radial_inward_offset(
                        re_pos, self.cx, self.cz, MIN_STAIR_ROW_END_SEP_CM
                    )
        return best

    def _inner_mid_reference_angle(
        self, section: str, aisle_spines: Dict[str, List[Tuple[int, str]]]
    ) -> Optional[float]:
        """Aisle angle from the inner-mid column (e.g. D 10|11) — reference for transition rows."""
        entries = aisle_spines.get(f"{section}_inner_mid", [])
        if not entries:
            return None
        angles: List[float] = []
        for _row, nid in sorted(entries)[:4]:
            node = self.nodes.get(nid)
            if node is None:
                continue
            angles.append(math.radians(float(node.get("aisle_angle_deg", 0.0))))
        return _circular_mean(angles) if angles else None

    def _row_seat_radius(
        self,
        seats: List[Tuple[str, int, List[float]]],
        seat_sn: int,
    ) -> Optional[float]:
        for _sid, sn, pos in seats:
            if sn == seat_sn:
                return _radius_xz(pos[0], pos[2], self.cx, self.cz)
        if not seats:
            return None
        return float(
            statistics.median(_radius_xz(s[2][0], s[2][2], self.cx, self.cz) for s in seats)
        )

    def _extrapolate_trunc_transition_on_inner_spine(
        self,
        section: str,
        ci: int,
        band: str,
        aisle_id: str,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> None:
        """Extrapolate rows 6–9 trunc stairs onto the inner-mid column line (angle + radius)."""
        inner_id = f"{section}_inner_mid"
        inner_entries = sorted(aisle_spines.get(inner_id, []), key=lambda x: x[0])
        if len(inner_entries) < 2:
            return
        records: List[Dict[str, Any]] = []
        for row, nid in inner_entries:
            node = self.nodes.get(nid)
            if node is None:
                continue
            pos = node["pos"]
            records.append(
                {
                    "row": row,
                    "angle": math.radians(float(node.get("aisle_angle_deg", 0.0))),
                    "gap_radius": _radius_xz(pos[0], pos[2], self.cx, self.cz),
                    "gap_y": float(pos[1]),
                }
            )
        if len(records) < 2:
            return
        first_inner_row = records[0]["row"]
        for row in range(TRANSITION_ROW_MIN, first_inner_row):
            stair_nid = _stair_nid(section, row, band, ci)
            node = self.nodes.get(stair_nid)
            if not node or not node.get("trunc_opposite_edge"):
                continue
            angle = _spine_value_on_column(records, row, "angle")
            radius = _spine_value_on_column(records, row, "gap_radius")
            row_y = _spine_value_on_column(records, row, "gap_y")
            stair_pos = _radial_point(self.cx, self.cz, angle, radius, row_y)
            stair_pos, snap_name = _snap_to_mesh_xz(
                stair_pos, self.row_stair_meshes, self.cx, self.cz, angle
            )
            node["pos"] = stair_pos
            node["aisle_angle_deg"] = round(math.degrees(angle), 2)
            if snap_name:
                node["snap_mesh"] = snap_name
            node["aisle_id"] = inner_id
            node["filled"] = True
            node["inner_aisle"] = True
            node.pop("trunc_opposite_edge", None)
            aisle_spines[aisle_id] = [
                (r, n) for r, n in aisle_spines.get(aisle_id, []) if n != stair_nid
            ]
            if not any(r == row for r, _n in aisle_spines[inner_id]):
                aisle_spines[inner_id].append((row, stair_nid))

    def _apply_stair_nav_inward(self) -> None:
        """Radial inward offset for stair treads toward the footwell."""
        for node in self.nodes.values():
            if node.get("type") != "stair":
                continue
            node["pos"] = _radial_inward_offset(
                node["pos"], self.cx, self.cz, SEAT_NAV_INWARD_CM
            )

    def _inner_split_wing_tread(
        self,
        section: str,
        row: int,
        wing_side: str,
        right_block: List[Tuple[str, int, List[float]]],
        left_block: List[Tuple[str, int, List[float]]],
        row_y: float,
    ) -> List[float]:
        """Tread on each side of an intra-row split (e.g. D seats 10|11)."""
        if wing_side == "R":
            _, sn, seat_pos = right_block[-1]
            gap_target = list(left_block[0][2])
            re_side = "R"
        else:
            _, sn, seat_pos = left_block[0]
            gap_target = list(right_block[-1][2])
            re_side = "L"
        re_nid = f"row_end:{section}-{row}-{sn}-{re_side}"
        anchor = (
            list(self.nodes[re_nid]["pos"])
            if re_nid in self.nodes
            else list(seat_pos)
        )
        tread = _offset_xz_toward(anchor, gap_target, INNER_SPLIT_AISLE_STEP_CM)
        tread[1] = round(float(row_y), 1)
        return tread

    def _place_inner_split_row(
        self,
        section: str,
        row: int,
        ci: int,
        band: str,
        trunc_sn: int,
        right_block: List[Tuple[str, int, List[float]]],
        left_block: List[Tuple[str, int, List[float]]],
        row_y: float,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> Optional[Dict[str, Any]]:
        """One tread in the middle of a row split (e.g. D 10|11), branching to both blocks."""
        stair_nid = _stair_nid(section, row, band, ci)
        if stair_nid in self.nodes:
            return None
        p0 = right_block[-1][2]
        p1 = left_block[0][2]
        tread = [
            round((float(p0[0]) + float(p1[0])) * 0.5, 1),
            round(float(row_y), 1),
            round((float(p0[2]) + float(p1[2])) * 0.5, 1),
        ]
        aisle_angle = _angle_xz(tread[0], tread[2], self.cx, self.cz)
        tread, snap_name = _snap_to_mesh_xz(
            tread, self.row_stair_meshes, self.cx, self.cz, aisle_angle
        )
        spine_id = f"{section}_inner_mid"
        extra: Dict[str, Any] = {
            "section": section,
            "row": row,
            "band": band,
            "aisle_id": spine_id,
            "aisle_angle_deg": round(math.degrees(aisle_angle), 2),
            "gap_dist_cm": round(_xz_dist(p0, p1), 1),
            "filled": True,
            "inner_aisle": True,
            "wing": "M",
        }
        if snap_name:
            extra["snap_mesh"] = snap_name
        self._add_node(stair_nid, "stair", tread, **extra)
        aisle_spines[spine_id].append((row, stair_nid))
        for sn, side in ((right_block[-1][1], "R"), (left_block[0][1], "L")):
            targets = [
                f"row_end:{section}-{row}-{sn}-{side}",
                f"row_end:{section}-{row}-{sn}-R",
                f"row_end:{section}-{row}-{sn}-L",
                f"seat:{section}-{row}-{sn}",
            ]
            for re_nid in targets:
                if re_nid not in self.nodes:
                    continue
                if _xz_dist(tread, self.nodes[re_nid]["pos"]) <= MAX_ROW_END_BRANCH_CM:
                    self._add_edge(stair_nid, re_nid, "branch")
                    break
        return {
            "row": row,
            "angle": aisle_angle,
            "gap_y": row_y,
            "gap_radius": _radius_xz(tread[0], tread[2], self.cx, self.cz),
            "row_y": row_y,
            "row_radius": _radius_xz(tread[0], tread[2], self.cx, self.cz),
        }

    def _vomitory_wing_tread_from_row_end(
        self,
        section: str,
        row: int,
        wing_side: str,
        right_block: List[Tuple[str, int, List[float]]],
        left_block: List[Tuple[str, int, List[float]]],
        row_y: float,
    ) -> List[float]:
        """Tread beside wing row-end, stepped toward the entrance gap (not in void center).

        Right wing: inner mouth at seat 1 (corridor stair side).
        Left wing: seat 19, step toward corridor (right-wing seat 1).
        """
        if wing_side == "L":
            _, sn, seat_pos = left_block[-1]
            gap_target = list(right_block[0][2])
            re_side = "R"
            step_cm = VOMITORY_LEFT_AISLE_STEP_CM
        else:
            _, sn, seat_pos = right_block[0]
            gap_target = list(left_block[0][2])
            re_side = "L"
            step_cm = VOMITORY_AISLE_STEP_CM
        re_nid = f"row_end:{section}-{row}-{sn}-{re_side}"
        anchor = (
            list(self.nodes[re_nid]["pos"])
            if re_nid in self.nodes
            else list(seat_pos)
        )
        tread = _offset_xz_toward(anchor, gap_target, step_cm)
        tread[1] = round(float(row_y), 1)
        return tread

    def _build_truncation_opposite_edge_column(
        self,
        section: str,
        ci: int,
        cluster: List[Dict[str, Any]],
        band: str,
        rows: List[int],
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> None:
        """Replace a truncation-boundary gap column with outer-edge stairs toward the inner bowl.

        For partial sections like D the F-side gap cluster is dropped; stairs belong on the
        E-facing seat (e.g. D-10), not the block last seat which swings toward F on full rows.
        """
        trunc_sn = self._truncation_anchor_seat_sn(cluster)
        if trunc_sn is None:
            return
        aisle_id = f"{section}_{band}_aisle_{ci}"
        fill_rows: List[int] = [
            r for r in rows if _row_band(r) == band and r >= UPPER_ROW_MIN
        ]
        if band == "upper":
            fill_rows.extend(
                r for r in rows if TRANSITION_ROW_MIN <= r < UPPER_ROW_MIN
            )
        edge_recs: List[Dict[str, Any]] = []
        ordered_rows = sorted(
            set(fill_rows), key=lambda r: (0 if r >= UPPER_ROW_MIN else 1, r)
        )
        for row in ordered_rows:
            seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
            if not seats:
                continue
            pitch = _median_pitch(seats)
            blocks = _split_blocks(seats, pitch, split_vomitory=True)
            split_gi: Optional[int] = None
            for gi in range(len(blocks) - 1):
                left_sn = blocks[gi][-1][1]
                right_sn = blocks[gi + 1][0][1]
                gap_dist = _xz_dist(blocks[gi][-1][2], blocks[gi + 1][0][2])
                if _is_aisle_gap(pitch, gap_dist, right_sn - left_sn):
                    split_gi = gi
                    break
            row_y = float(statistics.median([s[2][1] for s in seats]))
            if split_gi is not None:
                rec = self._place_inner_split_row(
                    section,
                    row,
                    ci,
                    band,
                    trunc_sn,
                    blocks[split_gi],
                    blocks[split_gi + 1],
                    row_y,
                    aisle_spines,
                )
                if rec is not None:
                    edge_recs.append(rec)
                continue
            inner_mid = aisle_spines.get(f"{section}_inner_mid", [])
            if inner_mid and blocks:
                first = blocks[0]
                split_sn = trunc_sn + 1
                right_part = [s for s in first if s[1] <= split_sn]
                left_part = [s for s in first if s[1] >= split_sn + 1]
                if (
                    right_part
                    and left_part
                    and right_part[-1][1] == split_sn
                    and left_part[0][1] == split_sn + 1
                ):
                    rec = self._place_inner_split_row(
                        section,
                        row,
                        ci,
                        band,
                        trunc_sn,
                        right_part,
                        left_part,
                        row_y,
                        aisle_spines,
                    )
                    if rec is not None:
                        edge_recs.append(rec)
                        continue
            stair_nid = _stair_nid(section, row, band, ci)
            if stair_nid in self.nodes:
                continue
            anchor = self._truncation_edge_stair_at_seat(
                section, row, seats, trunc_sn
            )
            if anchor is None:
                continue
            stair_override, aisle_angle = anchor
            rec = {
                "row": row,
                "angle": aisle_angle,
                "gap_y": row_y,
                "gap_radius": _radius_xz(
                    stair_override[0], stair_override[2], self.cx, self.cz
                ),
                "row_y": row_y,
                "row_radius": _radius_xz(
                    stair_override[0], stair_override[2], self.cx, self.cz
                ),
                "gap_dist": 0.0,
                "gap_i": None,
                "trunc_anchor_sn": trunc_sn,
            }
            self._place_stair_from_gap(
                section,
                ci,
                aisle_id,
                rec,
                by_section_row,
                aisle_spines,
                band=band,
                filled=True,
                stair_pos_override=stair_override,
                trunc_opposite_edge=True,
            )
            edge_recs.append(rec)
        if not edge_recs:
            return
        upper_recs = [rec for rec in edge_recs if rec["row"] >= UPPER_ROW_MIN]
        if not upper_recs:
            return
        lo = min(rec["row"] for rec in upper_recs)
        for row in range(TRANSITION_ROW_MIN, lo):
            stair_nid = _stair_nid(section, row, band, ci)
            if stair_nid in self.nodes:
                continue
            seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
            aisle_angle = _spine_value_on_column(edge_recs, row, "angle")
            row_y = _spine_value_on_column(edge_recs, row, "gap_y")
            row_radius = _spine_value_on_column(edge_recs, row, "row_radius")
            if seats:
                anchor = self._truncation_edge_stair_at_seat(
                    section, row, seats, trunc_sn
                )
                if anchor is None:
                    stair_override = _radial_point(
                        self.cx, self.cz, aisle_angle, row_radius, row_y
                    )
                else:
                    stair_override, aisle_angle = anchor
            else:
                stair_override = _radial_point(
                    self.cx, self.cz, aisle_angle, row_radius, row_y
                )
            rec = {
                "row": row,
                "angle": aisle_angle,
                "gap_y": row_y,
                "gap_radius": row_radius,
                "row_y": row_y,
                "row_radius": row_radius,
                "gap_dist": 0.0,
                "gap_i": None,
                "trunc_anchor_sn": trunc_sn,
            }
            self._place_stair_from_gap(
                section,
                ci,
                aisle_id,
                rec,
                by_section_row,
                aisle_spines,
                band=band,
                filled=True,
                stair_pos_override=stair_override,
                trunc_opposite_edge=True,
            )
        self._extrapolate_trunc_transition_on_inner_spine(
            section, ci, band, aisle_id, aisle_spines
        )

    def _build_section_vomitory_stairs(
        self,
        section: str,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> bool:
        """Inner-wing vomitory (e.g. F) — one tread per wing beside the entrance void."""
        rows = sorted(r for (s, r) in by_section_row if s == section)
        vom_rows: List[int] = []
        for row in rows:
            seats = sorted(by_section_row[(section, row)], key=lambda x: x[1])
            if len(seats) < 2:
                continue
            pitch = _median_pitch(seats)
            gap_i, gap_dist = self._main_vomitory_gap_i(seats, pitch)
            if gap_i is not None and gap_dist >= MIN_VOMITORY_STAIR_GAP_CM:
                vom_rows.append(row)
        if len(vom_rows) < MIN_ROWS_FOR_AISLE:
            return False
        placed = 0
        for row in vom_rows:
            if self._place_vomitory_wing_stairs(
                section, row, by_section_row, aisle_spines
            ):
                placed += 1
        for row in vom_rows:
            row_next = row + 1
            if row_next not in vom_rows:
                continue
            if self._place_vomitory_horizon_corridor(
                section, row, row_next, by_section_row, aisle_spines
            ):
                placed += 1
        lo = min(vom_rows)
        for row in rows:
            if row >= lo or row < TRANSITION_ROW_MIN:
                continue
            if self._place_vomitory_entrance_row(
                section, row, by_section_row, aisle_spines
            ):
                placed += 1
        return placed >= MIN_ROWS_FOR_AISLE

    def _place_vomitory_entrance_row(
        self,
        section: str,
        row: int,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> bool:
        """Floor landing before inner wing split opens (e.g. F-6 — right wing only)."""
        seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
        if not seats:
            return False
        pitch = _median_pitch(seats) if len(seats) >= 2 else MIN_PITCH_CM
        blocks = _split_blocks(seats, pitch, split_vomitory=True)
        if len(blocks) != 1:
            return False
        last_sn = blocks[0][-1][1]
        if last_sn != 12:
            return False
        row_y = float(statistics.median([s[2][1] for s in seats]))
        seats_next = sorted(by_section_row.get((section, row + 1), []), key=lambda x: x[1])
        pitch_next = _median_pitch(seats_next) if len(seats_next) >= 2 else pitch
        blocks_next = _split_blocks(seats_next, pitch_next, split_vomitory=True)
        gap_i, gap_dist = self._main_vomitory_gap_i(seats_next, pitch_next)
        if gap_i is None or gap_i >= len(blocks_next) - 1:
            return False
        right_block = blocks[0]
        left_block = blocks_next[gap_i + 1]
        right_pos = list(right_block[-1][2])
        left_pos = list(left_block[0][2])
        tread_r = self._vomitory_wing_tread_from_row_end(
            section, row, "R", right_block, left_block, row_y
        )
        placed_r = self._place_one_vomitory_wing(
            section,
            row,
            right_block[0][1],
            "R",
            right_pos,
            left_pos,
            0,
            f"{section}_vomitory_R",
            aisle_spines,
            gap_dist=gap_dist,
            stair_pos_override=tread_r,
        )
        return placed_r

    def _place_vomitory_entrance_left_wing(
        self,
        section: str,
        row: int,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> bool:
        """Left wing at floor row before seats exist (extrapolate from row+1 vomitory split)."""
        seats_next = sorted(by_section_row.get((section, row + 1), []), key=lambda x: x[1])
        if len(seats_next) < 2:
            return False
        pitch = _median_pitch(seats_next)
        blocks = _split_blocks(seats_next, pitch, split_vomitory=True)
        if len(blocks) < 2:
            return False
        gap_i, gap_dist = self._main_vomitory_gap_i(seats_next, pitch)
        if gap_i is None:
            return False
        right_block_next = blocks[gap_i]
        left_block_next = blocks[gap_i + 1]
        seats_row = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
        row_y = float(statistics.median([s[2][1] for s in seats_row]))
        pitch_row = _median_pitch(seats_row) if len(seats_row) >= 2 else pitch
        blocks_row = _split_blocks(seats_row, pitch_row, split_vomitory=True)
        right_block_row = blocks_row[0]
        left_sn = left_block_next[-1][1]
        tread_l = self._vomitory_wing_tread_from_row_end(
            section, row, "L", right_block_row, left_block_next, row_y
        )
        right_pos = list(right_block_next[-1][2])
        left_pos = list(left_block_next[0][2])
        return self._place_one_vomitory_wing(
            section,
            row,
            left_sn,
            "L",
            right_pos,
            left_pos,
            1,
            f"{section}_vomitory_L",
            aisle_spines,
            gap_dist=gap_dist,
            require_row_end=False,
            stair_pos_override=tread_l,
        )

    def _vomitory_left_anchor_from_next_row(
        self,
        section: str,
        row: int,
        by_section_row: Dict,
    ) -> List[float]:
        seats_next = sorted(by_section_row.get((section, row + 1), []), key=lambda x: x[1])
        if len(seats_next) < 2:
            return [0.0, 0.0, 0.0]
        pitch = _median_pitch(seats_next)
        blocks = _split_blocks(seats_next, pitch, split_vomitory=True)
        if len(blocks) < 2:
            return list(blocks[0][-1][2])
        gap_i, _ = self._main_vomitory_gap_i(seats_next, pitch)
        if gap_i is None:
            return list(blocks[0][-1][2])
        return list(blocks[gap_i + 1][0][2])

    def _place_vomitory_horizon_corridor(
        self,
        section: str,
        row: int,
        row_next: int,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> bool:
        """Landing pair in the horizontal corridor mouth between tier rows (e.g. F-11→12)."""
        seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
        seats_next = sorted(by_section_row.get((section, row_next), []), key=lambda x: x[1])
        if len(seats) < 2 or len(seats_next) < 2:
            return False
        pitch = _median_pitch(seats)
        blocks = _split_blocks(seats, pitch, split_vomitory=True)
        blocks_next = _split_blocks(seats_next, pitch, split_vomitory=True)
        gap_i, gap_dist = self._main_vomitory_gap_i(seats, pitch)
        if gap_i is None or gap_dist < MIN_VOMITORY_STAIR_GAP_CM:
            return False
        if len(blocks_next) <= len(blocks):
            return False
        if blocks_next[0][0][1] >= blocks[0][0][1]:
            return False
        y0 = float(statistics.median([s[2][1] for s in seats]))
        y1 = float(statistics.median([s[2][1] for s in seats_next]))
        y_mid = (y0 + y1) * 0.5
        right_block = blocks[gap_i]
        left_block = blocks[gap_i + 1]
        right_pos = list(right_block[-1][2])
        left_pos = list(left_block[0][2])
        placed = False
        right_sn = right_block[0][1]
        left_sn = left_block[-1][1]
        tread_defs = (
            ("R", 4, right_sn, self._vomitory_wing_tread_from_row_end(
                section, row, "R", right_block, left_block, y_mid
            )),
            ("L", 5, left_sn, self._vomitory_wing_tread_from_row_end(
                section, row, "L", right_block, left_block, y_mid
            )),
        )
        for wing_side, wing_ci, seat_n, tread_pos in tread_defs:
            if self._place_one_vomitory_wing(
                section,
                row,
                seat_n,
                wing_side,
                right_pos,
                left_pos,
                wing_ci,
                f"{section}_vomitory_horizon",
                aisle_spines,
                gap_dist=gap_dist,
                require_row_end=False,
                stair_pos_override=tread_pos,
            ):
                placed = True
        return placed

    def _place_vomitory_void_landing(
        self,
        section: str,
        row: int,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> bool:
        """Node in the thin corridor void between vomitory wings (floor landing)."""
        band = self._stair_band_for_row(row)
        v0_nid = _stair_nid(section, row, band, 0, vomitory=True)
        v1_nid = _stair_nid(section, row, band, 1, vomitory=True)
        wing_nodes = [self.nodes.get(v0_nid), self.nodes.get(v1_nid)]
        wing_nodes = [n for n in wing_nodes if n]
        if not wing_nodes:
            return False
        stair_nid = _stair_nid(section, row, band, 2, vomitory=True)
        if stair_nid in self.nodes:
            return True
        if len(wing_nodes) == 1:
            void_pos = _radial_inward_offset(
                wing_nodes[0]["pos"], self.cx, self.cz, 350.0
            )
        else:
            p0, p1 = wing_nodes[0]["pos"], wing_nodes[1]["pos"]
            void_pos = [
                round((float(p0[0]) + float(p1[0])) * 0.5, 1),
                round(float(p0[1]), 1),
                round((float(p0[2]) + float(p1[2])) * 0.5, 1),
            ]
        aisle_angle = _angle_xz(void_pos[0], void_pos[2], self.cx, self.cz)
        void_pos, snap_name = _snap_to_mesh_xz(
            void_pos, self.row_stair_meshes, self.cx, self.cz, aisle_angle
        )
        extra: Dict[str, Any] = {
            "section": section,
            "row": row,
            "band": band,
            "aisle_id": f"{section}_vomitory_void",
            "aisle_angle_deg": round(math.degrees(aisle_angle), 2),
            "gap_dist_cm": 0.0,
            "vomitory": True,
            "wing": "M",
            "corridor": True,
        }
        if snap_name:
            extra["snap_mesh"] = snap_name
        self._add_node(stair_nid, "stair", void_pos, **extra)
        aisle_spines[f"{section}_vomitory_void"].append((row, stair_nid))
        for wing in wing_nodes:
            self._add_edge(stair_nid, wing["id"], "branch")
        return True

    def _place_one_vomitory_wing(
        self,
        section: str,
        row: int,
        seat_n: int,
        wing_side: str,
        void_right_pos: List[float],
        void_left_pos: List[float],
        wing_ci: int,
        wing_aisle_id: str,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
        *,
        gap_dist: float = 0.0,
        require_row_end: bool = True,
        stair_pos_override: Optional[List[float]] = None,
    ) -> bool:
        re_suffix = wing_side
        for suffix in ("R", "L"):
            candidate = f"row_end:{section}-{row}-{seat_n}-{suffix}"
            if candidate in self.nodes:
                re_suffix = suffix
                break
        re_nid = f"row_end:{section}-{row}-{seat_n}-{re_suffix}"
        if require_row_end and re_nid not in self.nodes:
            return False
        band = self._stair_band_for_row(row)
        stair_nid = _stair_nid(section, row, band, wing_ci, vomitory=True)
        if stair_nid in self.nodes:
            return True
        if stair_pos_override is not None:
            stair_pos = list(stair_pos_override)
        else:
            stair_pos = _vomitory_wing_tread_pos(void_right_pos, void_left_pos, wing_side)
        aisle_angle = _angle_xz(stair_pos[0], stair_pos[2], self.cx, self.cz)
        stair_pos, snap_name = _snap_to_mesh_xz(
            stair_pos, self.row_stair_meshes, self.cx, self.cz, aisle_angle
        )
        if re_nid in self.nodes and stair_pos_override is None:
            re_pos = self.nodes[re_nid]["pos"]
            if _xz_dist(stair_pos, re_pos) < MIN_STAIR_ROW_END_SEP_CM:
                stair_pos = _radial_inward_offset(
                    re_pos, self.cx, self.cz, MIN_STAIR_ROW_END_SEP_CM
                )
        extra: Dict[str, Any] = {
            "section": section,
            "row": row,
            "band": band,
            "aisle_id": wing_aisle_id,
            "aisle_angle_deg": round(math.degrees(aisle_angle), 2),
            "gap_dist_cm": round(gap_dist, 1),
            "vomitory": True,
            "wing": wing_side,
        }
        if snap_name:
            extra["snap_mesh"] = snap_name
        self._add_node(stair_nid, "stair", stair_pos, **extra)
        aisle_spines[wing_aisle_id].append((row, stair_nid))
        if re_nid in self.nodes:
            self._add_edge(stair_nid, re_nid, "branch")
        return True

    def _row_edge_stair_anchor(
        self,
        seats: List[Tuple[str, int, List[float]]],
        side: str,
    ) -> Tuple[List[float], float]:
        pitch = _median_pitch(seats) if len(seats) >= 2 else MIN_PITCH_CM
        blocks = _split_blocks(seats, pitch, split_vomitory=True)
        if side == "low":
            _, _, pos = blocks[0][0]
        else:
            _, _, pos = blocks[-1][-1]
        stair_anchor = _radial_outward_offset(
            pos, self.cx, self.cz, STAIR_EDGE_OUTWARD_CM
        )
        aisle_angle = _angle_xz(stair_anchor[0], stair_anchor[2], self.cx, self.cz)
        return stair_anchor, aisle_angle

    def _place_vomitory_wing_stairs(
        self,
        section: str,
        row: int,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> bool:
        seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
        if len(seats) < 2:
            return False
        pitch = _median_pitch(seats)
        blocks = _split_blocks(seats, pitch, split_vomitory=True)
        gap_i, gap_dist = self._main_vomitory_gap_i(seats, pitch)
        if gap_i is None or gap_i < 0 or gap_i >= len(blocks) - 1:
            return False
        right_pos = list(blocks[gap_i][-1][2])
        left_pos = list(blocks[gap_i + 1][0][2])
        row_y = float(statistics.median([s[2][1] for s in seats]))
        right_block = blocks[gap_i]
        left_block = blocks[gap_i + 1]
        wing_defs = (
            (
                "R",
                right_block[0][1],
                0,
                f"{section}_vomitory_R",
                self._vomitory_wing_tread_from_row_end(
                    section, row, "R", right_block, left_block, row_y
                ),
            ),
            (
                "L",
                left_block[-1][1],
                1,
                f"{section}_vomitory_L",
                self._vomitory_wing_tread_from_row_end(
                    section, row, "L", right_block, left_block, row_y
                ),
            ),
        )
        placed_any = False
        for wing_side, seat_n, wing_ci, wing_aisle_id, tread_pos in wing_defs:
            if self._place_one_vomitory_wing(
                section,
                row,
                seat_n,
                wing_side,
                right_pos,
                left_pos,
                wing_ci,
                wing_aisle_id,
                aisle_spines,
                gap_dist=gap_dist,
                stair_pos_override=tread_pos,
            ):
                placed_any = True
        return placed_any

    def _build_section_edge_stairs(
        self,
        section: str,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> None:
        """Sections with no intra-row aisle gaps (e.g. F) — stairs at outer row ends."""
        rows = sorted(r for (s, r) in by_section_row if s == section)
        if len(rows) < MIN_ROWS_FOR_AISLE:
            return
        for ci, side in enumerate(("low", "high")):
            aisle_id = f"{section}_edge_{side}"
            placed_rows = 0
            for row in rows:
                seats = sorted(by_section_row[(section, row)], key=lambda x: x[1])
                if len(seats) < 1:
                    continue
                pitch = _median_pitch(seats) if len(seats) >= 2 else MIN_PITCH_CM
                blocks = _split_blocks(seats, pitch, split_vomitory=True)
                if side == "low":
                    sid, sn, pos = blocks[0][0]
                else:
                    sid, sn, pos = blocks[-1][-1]
                stair_anchor = _radial_outward_offset(
                    pos, self.cx, self.cz, STAIR_EDGE_OUTWARD_CM
                )
                aisle_angle = _angle_xz(stair_anchor[0], stair_anchor[2], self.cx, self.cz)
                band = self._stair_band_for_row(row)
                rec = {
                    "row": row,
                    "angle": aisle_angle,
                    "gap_y": float(stair_anchor[1]),
                    "gap_radius": _radius_xz(stair_anchor[0], stair_anchor[2], self.cx, self.cz),
                    "row_y": float(stair_anchor[1]),
                    "row_radius": _radius_xz(stair_anchor[0], stair_anchor[2], self.cx, self.cz),
                    "gap_dist": 0.0,
                    "gap_i": None,
                }
                before = len(self.nodes)
                self._place_stair_from_gap(
                    section,
                    ci,
                    aisle_id,
                    rec,
                    by_section_row,
                    aisle_spines,
                    band=band,
                    filled=True,
                    stair_pos_override=stair_anchor,
                )
                if len(self.nodes) > before:
                    placed_rows += 1
            if placed_rows < MIN_ROWS_FOR_AISLE:
                self._remove_aisle_spine(aisle_id, aisle_spines)

    def _remove_aisle_spine(
        self, aisle_id: str, aisle_spines: Dict[str, List[Tuple[int, str]]]
    ) -> None:
        for _row, nid in aisle_spines.pop(aisle_id, []):
            self.nodes.pop(nid, None)
            self.edges = [e for e in self.edges if e["from"] != nid and e["to"] != nid]
        self._edge_keys = {
            (min(e["from"], e["to"]), max(e["from"], e["to"]), e["type"])
            for e in self.edges
        }

    def _build_aisle_clusters(
        self,
        section: str,
        gap_records: List[Dict[str, Any]],
        rows: List[int],
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> None:
        for band in ("tele", "upper"):
            band_gaps = [g for g in gap_records if _row_band(g["row"]) == band]
            if not band_gaps:
                continue
            band_gaps.sort(key=lambda g: g["angle"])
            clusters: List[List[Dict[str, Any]]] = []
            cluster_angle_tol = math.radians(AISLE_ANGLE_CLUSTER_DEG)
            for rec in band_gaps:
                placed = False
                for cluster in clusters:
                    mean_a = _circular_mean([c["angle"] for c in cluster])
                    da = abs(
                        math.atan2(
                            math.sin(rec["angle"] - mean_a),
                            math.cos(rec["angle"] - mean_a),
                        )
                    )
                    if da <= cluster_angle_tol:
                        cluster.append(rec)
                        placed = True
                        break
                if not placed:
                    clusters.append([rec])

            for ci, cluster in enumerate(clusters):
                if len(cluster) < MIN_ROWS_FOR_AISLE:
                    continue
                if band == "upper" and self._is_truncation_boundary_cluster(
                    section, cluster, by_section_row
                ):
                    self._build_truncation_opposite_edge_column(
                        section,
                        ci,
                        cluster,
                        band,
                        rows,
                        by_section_row,
                        aisle_spines,
                    )
                    continue
                aisle_id = f"{section}_{band}_aisle_{ci}"
                for rec in cluster:
                    self._place_stair_from_gap(
                        section,
                        ci,
                        aisle_id,
                        rec,
                        by_section_row,
                        aisle_spines,
                        band=band,
                    )
                self._fill_aisle_spine_gaps(
                    section,
                    ci,
                    aisle_id,
                    band,
                    cluster,
                    rows,
                    by_section_row,
                    aisle_spines,
                )

    def _place_stair_from_gap(
        self,
        section: str,
        ci: int,
        aisle_id: str,
        rec: Dict[str, Any],
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
        *,
        band: str = "upper",
        filled: bool = False,
        stair_pos_override: Optional[List[float]] = None,
        trunc_opposite_edge: bool = False,
    ) -> None:
        row = rec["row"]
        aisle_angle = rec["angle"]
        seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
        if len(seats) < 1 and stair_pos_override is None:
            return
        snap_name: Optional[str] = None
        if stair_pos_override is not None:
            stair_pos = list(stair_pos_override)
            stair_pos, snap_name = _snap_to_mesh_xz(
                stair_pos, self.row_stair_meshes, self.cx, self.cz, aisle_angle
            )
            if trunc_opposite_edge:
                trunc_sn = rec.get("trunc_anchor_sn")
                if trunc_sn is not None:
                    stair_pos = self._push_stair_from_row_ends(
                        section, row, stair_pos, seat_sn=int(trunc_sn)
                    )
        else:
            row_radius = float(rec.get("gap_radius", rec.get("row_radius", 0.0)))
            if row_radius <= 0.0:
                radii = [math.hypot(s[2][0] - self.cx, s[2][2] - self.cz) for s in seats]
                row_radius = float(statistics.median(radii))
            tread_y = float(rec.get("gap_y", rec.get("row_y", seats[0][2][1])))
            stair_pos = _radial_point(self.cx, self.cz, aisle_angle, row_radius, tread_y)
            stair_pos, snap_name = _snap_to_mesh_xz(
                stair_pos, self.row_stair_meshes, self.cx, self.cz, aisle_angle
            )
        stair_nid = _stair_nid(section, row, band, ci)
        if stair_nid in self.nodes:
            return
        extra: Dict[str, Any] = {
            "section": section,
            "row": row,
            "band": band,
            "aisle_id": aisle_id,
            "aisle_angle_deg": round(math.degrees(aisle_angle), 2),
            "gap_dist_cm": round(rec.get("gap_dist", 0.0), 1),
        }
        if filled:
            extra["filled"] = True
        if rec.get("spine_extrapolated"):
            extra["spine_extrapolated"] = True
        if trunc_opposite_edge:
            extra["trunc_opposite_edge"] = True
        if snap_name:
            extra["snap_mesh"] = snap_name
        self._add_node(stair_nid, "stair", stair_pos, **extra)
        aisle_spines[aisle_id].append((row, stair_nid))
        if seats:
            self._branch_stair_to_row(section, row, stair_nid, seats, rec.get("gap_i"))
            trunc_sn = rec.get("trunc_anchor_sn")
            if trunc_opposite_edge and trunc_sn is not None:
                self._branch_trunc_anchor_stair(section, row, stair_nid, int(trunc_sn))

    def _branch_trunc_anchor_stair(
        self,
        section: str,
        row: int,
        stair_nid: str,
        trunc_sn: int,
    ) -> None:
        """Connect truncation-column stairs to the fixed E-facing seat (e.g. D-10)."""
        stair_pos = self.nodes[stair_nid]["pos"]
        for target in (
            f"row_end:{section}-{row}-{trunc_sn}-R",
            f"row_end:{section}-{row}-{trunc_sn}-L",
            f"seat:{section}-{row}-{trunc_sn}",
        ):
            if target not in self.nodes:
                continue
            if _xz_dist(stair_pos, self.nodes[target]["pos"]) <= MAX_ROW_END_BRANCH_CM:
                self._add_edge(stair_nid, target, "branch")
                return

    def _branch_stair_to_row(
        self,
        section: str,
        row: int,
        stair_nid: str,
        seats: List[Tuple[str, int, List[float]]],
        gap_i: Optional[int],
    ) -> None:
        stair_pos = self.nodes[stair_nid]["pos"]
        pitch = _median_pitch(seats) if len(seats) >= 2 else MIN_PITCH_CM
        blocks = _split_blocks(seats, pitch, split_vomitory=True) if len(seats) >= 2 else [seats]
        targets: List[str] = []
        if gap_i is not None and 0 <= gap_i < len(blocks) - 1:
            left_sn = blocks[gap_i][-1][1]
            right_sn = blocks[gap_i + 1][0][1]
            gap_dist = _xz_dist(blocks[gap_i][-1][2], blocks[gap_i + 1][0][2])
            flank: List[str] = []
            for sn, side in ((left_sn, "R"), (right_sn, "L")):
                re_nid = f"row_end:{section}-{row}-{sn}-{side}"
                if re_nid in self.nodes:
                    flank.append(re_nid)
            if gap_dist >= MIN_VOMITORY_STAIR_GAP_CM and flank:
                flank.sort(
                    key=lambda nid: _xz_dist(stair_pos, self.nodes[nid]["pos"])
                )
                targets.append(flank[0])
            else:
                targets.extend(flank)
        else:
            prefix = f"row_end:{section}-{row}-"
            for re_nid, node in self.nodes.items():
                if not re_nid.startswith(prefix):
                    continue
                if _xz_dist(stair_pos, node["pos"]) <= MAX_STAIR_ROW_BRANCH_CM:
                    targets.append(re_nid)
        for re_nid in dict.fromkeys(targets):
            if re_nid not in self.nodes:
                continue
            if _xz_dist(stair_pos, self.nodes[re_nid]["pos"]) <= MAX_ROW_END_BRANCH_CM:
                self._add_edge(stair_nid, re_nid, "branch")

    def _fill_aisle_spine_gaps(
        self,
        section: str,
        ci: int,
        aisle_id: str,
        band: str,
        cluster: List[Dict[str, Any]],
        rows: List[int],
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> None:
        """Insert stair nodes on rows inside a validated column (same tier band only)."""
        cluster_rows = {rec["row"] for rec in cluster}
        if not cluster_rows:
            return
        lo, hi = min(cluster_rows), max(cluster_rows)
        fill_rows: List[int] = [r for r in rows if _row_band(r) == band and lo <= r <= hi]
        if band == "upper":
            # Extrapolate down to the first detected gap row, but not below this
            # section's own seats (e.g. E/H/P/S start at row 26 — no risers in the void).
            section_rows = sorted(r for (s, r) in by_section_row if s == section)
            extrap_start = max(
                TRANSITION_ROW_MIN,
                section_rows[0] if section_rows else TRANSITION_ROW_MIN,
            )
            if lo > extrap_start:
                fill_rows.extend(range(extrap_start, lo))
        for row in sorted(set(fill_rows)):
            stair_nid = _stair_nid(section, row, band, ci)
            if stair_nid in self.nodes:
                continue
            seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
            is_extrapolate = row < lo
            if not seats and not is_extrapolate:
                continue
            rec_angle = _spine_value_on_column(cluster, row, "angle")
            pitch = _median_pitch(seats) if len(seats) >= 2 else MIN_PITCH_CM
            if is_extrapolate:
                # No seat row — spine interpolation through void (e.g. T rows 7–8).
                if not seats:
                    continue
            if (
                not is_extrapolate
                and seats
                and seats[0][1] > 1
                and not self._row_matches_cluster_aisle(seats, pitch, rec_angle)
                and not _aisle_outside_seat_arc(rec_angle, seats, self.cx, self.cz)
            ):
                continue
            stair_override: Optional[List[float]] = None
            if seats and _aisle_outside_seat_arc(rec_angle, seats, self.cx, self.cz):
                lo_az, _hi = _seat_azimuth_range(seats, self.cx, self.cz)
                edge_side = "low" if rec_angle < lo_az else "high"
                stair_override, rec_angle = self._row_edge_stair_anchor(seats, edge_side)
            elif is_extrapolate and stair_override is None:
                row_radius = _spine_value_on_column(cluster, row, "gap_radius")
                row_y = _spine_value_on_column(cluster, row, "gap_y")
                stair_override = _radial_point(
                    self.cx, self.cz, rec_angle, row_radius, row_y
                )
            rec = {
                "row": row,
                "angle": rec_angle,
                "gap_y": _spine_value_on_column(cluster, row, "gap_y"),
                "gap_radius": _spine_value_on_column(cluster, row, "gap_radius"),
                "row_y": _spine_value_on_column(cluster, row, "gap_y"),
                "row_radius": _spine_value_on_column(cluster, row, "gap_radius"),
                "gap_dist": 0.0,
                "gap_i": None,
                "spine_extrapolated": is_extrapolate,
            }
            self._place_stair_from_gap(
                section,
                ci,
                aisle_id,
                rec,
                by_section_row,
                aisle_spines,
                band=band,
                filled=True,
                stair_pos_override=stair_override,
            )

    def _add_macro_stair_meshes(self) -> None:
        for m in self.stair_meshes:
            name = m["name"]
            if name in self.nodes:
                continue
            nid = f"macro_stair:{name}"
            ntype = "vomitory_join" if "Edges" in name else "macro_stair"
            self._add_node(nid, ntype, m["pos"], mesh_path=m["path"], tier=m.get("tier", "upper"))

    def _section_boundary_void_rows(
        self,
        section: str,
        by_section_row: Dict,
    ) -> Dict[int, Tuple[int, int]]:
        """Rows whose main vomitory gap is a section-boundary void (no centre stairs)."""
        out: Dict[int, Tuple[int, int]] = {}
        for row in range(LOWER_ROW_MAX + 1):
            seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
            if len(seats) < 2:
                continue
            pitch = _median_pitch(seats)
            gap_i, gap_dist = self._main_vomitory_gap_i(seats, pitch)
            if gap_i is None or gap_dist <= MAX_CENTER_VOMITORY_GAP_CM:
                continue
            blocks = _split_blocks(seats, pitch, split_vomitory=True)
            if gap_i >= len(blocks) - 1:
                continue
            left_sn = blocks[gap_i][-1][1]
            right_sn = blocks[gap_i + 1][0][1]
            seat_gap = right_sn - left_sn
            if _is_aisle_gap(pitch, gap_dist, seat_gap):
                continue
            out[row] = (left_sn, right_sn)
        return out

    def _bridge_adjacent_section_row_ends(self, by_section_row: Dict) -> None:
        """Row links across inner-bowl section gaps (e.g. L-4-9-R ↔ M-4-10-L)."""
        sec_index = {s: i for i, s in enumerate(SECTION_ORDER)}
        bridged = 0
        for section in SECTION_ORDER:
            void_rows = self._section_boundary_void_rows(section, by_section_row)
            if not void_rows:
                continue
            i = sec_index.get(section, -1)
            if i < 0:
                continue
            neighbor_hi = SECTION_ORDER[i + 1] if i < len(SECTION_ORDER) - 1 else None
            neighbor_lo = SECTION_ORDER[i - 1] if i > 0 else None
            for row, (inner_sn, outer_sn) in void_rows.items():
                re_inner = f"row_end:{section}-{row}-{inner_sn}-R"
                re_outer = f"row_end:{section}-{row}-{outer_sn}-L"
                if neighbor_hi and re_inner in self.nodes:
                    bridged += self._bridge_row_end_to_neighbor_section(
                        re_inner, neighbor_hi, row,
                    )
                if neighbor_lo and re_outer in self.nodes:
                    bridged += self._bridge_row_end_to_neighbor_section(
                        re_outer, neighbor_lo, row,
                    )
        if bridged:
            print(f"[bowl_connectivity] section row-end bridges: {bridged}")

    def _bridge_row_end_to_neighbor_section(
        self,
        re_nid: str,
        neighbor_sec: str,
        row: int,
    ) -> int:
        node_a = self.nodes.get(re_nid)
        if not node_a:
            return 0
        pos_a = node_a["pos"]
        best_nid: Optional[str] = None
        best_d = float("inf")
        for nid_b, node_b in self.nodes.items():
            if node_b.get("type") != "row_end":
                continue
            if str(node_b.get("section") or "") != neighbor_sec:
                continue
            row_b = int(node_b.get("row") or -1)
            if abs(row_b - row) > 1:
                continue
            pos_b = node_b["pos"]
            dy = abs(float(pos_a[1]) - float(pos_b[1]))
            if dy > 80.0:
                continue
            d = _xz_dist(pos_a, pos_b)
            if d >= best_d:
                continue
            best_d = d
            best_nid = nid_b
        if best_nid is None or best_d > MAX_SECTION_ROW_BRIDGE_CM:
            return 0
        self._add_edge(re_nid, best_nid, "row")
        return 1

    def _connect_spines(self, aisle_spines: Dict[str, List[Tuple[int, str]]]) -> None:
        for aisle_id, entries in aisle_spines.items():
            if not entries:
                continue
            entries.sort(key=lambda x: x[0])
            for i in range(len(entries) - 1):
                r0, n0 = entries[i]
                r1, n1 = entries[i + 1]
                if r1 <= r0:
                    continue
                if r1 - r0 > 3:
                    continue
                node0 = self.nodes.get(n0)
                node1 = self.nodes.get(n1)
                if not node0 or not node1:
                    continue
                band0 = node0.get("band")
                band1 = node1.get("band")
                if band0 and band1 and band0 != band1:
                    continue
                # Tele rows (0–5) and upper rows (9+) are separate graphs; navmesh
                # bridges the vomitory / transition zone later.
                if r0 <= LOWER_ROW_MAX and r1 > LOWER_ROW_MAX:
                    continue
                p0 = node0["pos"]
                p1 = node1["pos"]
                dxz = _xz_dist(p0, p1)
                dy = abs(float(p1[1]) - float(p0[1]))
                max_xz, max_dy = self._riser_limits(r0, r1, band0)
                if dxz > max_xz:
                    continue
                if dy > max_dy:
                    continue
                self._add_edge(n0, n1, "stair_riser")

    def _bridge_split_aisle_columns(self) -> None:
        """Riser edges when gap detection split one physical column across aisle_ids."""
        by_key: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        for node in self.nodes.values():
            if node.get("type") != "stair":
                continue
            if node.get("vomitory") or node.get("inner_aisle"):
                continue
            band = node.get("band") or "upper"
            by_key[(str(node.get("section")), str(band))].append(node)

        angle_tol = math.radians(AISLE_ANGLE_CLUSTER_DEG)
        for (_section, _band), group in by_key.items():
            columns: List[List[Dict[str, Any]]] = []
            for node in sorted(group, key=lambda n: float(n.get("aisle_angle_deg") or 0.0)):
                angle = math.radians(float(node.get("aisle_angle_deg") or 0.0))
                placed = False
                for column in columns:
                    mean_a = _circular_mean(
                        [math.radians(float(n.get("aisle_angle_deg") or 0.0)) for n in column]
                    )
                    if abs(math.atan2(math.sin(angle - mean_a), math.cos(angle - mean_a))) <= angle_tol:
                        column.append(node)
                        placed = True
                        break
                if not placed:
                    columns.append([node])

            for column in columns:
                column.sort(key=lambda n: int(n["row"]))
                for i in range(len(column) - 1):
                    n0, n1 = column[i], column[i + 1]
                    r0, r1 = int(n0["row"]), int(n1["row"])
                    if r1 <= r0:
                        continue
                    span = r1 - r0
                    if span > 4:
                        continue
                    if r0 <= LOWER_ROW_MAX and r1 > LOWER_ROW_MAX:
                        continue
                    dxz = _xz_dist(n0["pos"], n1["pos"])
                    dy = abs(float(n1["pos"][1]) - float(n0["pos"][1]))
                    max_xz, max_dy = self._riser_limits(r0, r1, _band)
                    if dxz > max_xz or dy > max_dy:
                        continue
                    self._add_edge(n0["id"], n1["id"], "stair_riser")


    def _stair_keep_score(self, node: Dict[str, Any]) -> int:
        """Lower score = keep. Gap-detected beats tele beats filled extrapolation."""
        if node.get("filled"):
            return 30
        if node.get("band") == "tele":
            return 10
        if float(node.get("gap_dist_cm") or 0) > 0:
            return 0
        return 20

    def _remove_stair_node(
        self, nid: str, aisle_spines: Dict[str, List[Tuple[int, str]]]
    ) -> None:
        self.nodes.pop(nid, None)
        self.edges = [e for e in self.edges if e["from"] != nid and e["to"] != nid]
        self._edge_keys = {
            (min(e["from"], e["to"]), max(e["from"], e["to"]), e["type"])
            for e in self.edges
        }
        for aisle_id in aisle_spines:
            aisle_spines[aisle_id] = [
                (r, n) for r, n in aisle_spines[aisle_id] if n != nid
            ]

    def _dedupe_stair_nodes(
        self, aisle_spines: Dict[str, List[Tuple[int, str]]]
    ) -> None:
        """Drop filled duplicates that land on the same tread as a real stair node."""
        by_key: Dict[Tuple[str, int], List[str]] = defaultdict(list)
        for nid, node in self.nodes.items():
            if node.get("type") != "stair":
                continue
            by_key[(str(node.get("section")), int(node["row"]))].append(nid)

        for (_section, _row), nids in by_key.items():
            if len(nids) < 2:
                continue
            nids.sort(key=lambda n: self._stair_keep_score(self.nodes[n]))
            keepers: List[str] = []
            for nid in nids:
                pos = self.nodes[nid]["pos"]
                if any(
                    _xz_dist(pos, self.nodes[k]["pos"]) < MIN_STAIR_SEP_XZ_CM
                    for k in keepers
                ):
                    self._remove_stair_node(nid, aisle_spines)
                else:
                    keepers.append(nid)

    def _prune_partial_landing_filled_stairs(
        self, aisle_spines: Dict[str, List[Tuple[int, str]]]
    ) -> None:
        """Drop filled nodes on tiny seat fragments (e.g. D-6 seats 7–10 only).

        Wheelchair sections (G, …) legitimately start above seat 1 — do not prune those.
        """
        remove: List[str] = []
        for node in self.nodes.values():
            if node.get("type") != "stair" or not node.get("filled"):
                continue
            if node.get("vomitory") or node.get("trunc_opposite_edge") or node.get("inner_aisle"):
                continue
            if node.get("spine_extrapolated"):
                continue
            parts = node["id"].split(":")
            if len(parts) != 2:
                continue
            sec_row = parts[1].split("-")
            if len(sec_row) < 2:
                continue
            section, row_s = sec_row[0], sec_row[1]
            try:
                row = int(row_s)
            except ValueError:
                continue
            seat_count = 0
            min_sn: Optional[int] = None
            for nid, n in self.nodes.items():
                if n.get("type") != "seat" or not nid.startswith(f"seat:{section}-{row}-"):
                    continue
                seat_count += 1
                sn = int(n.get("seat", 0))
                min_sn = sn if min_sn is None else min(min_sn, sn)
            if min_sn is not None and min_sn > 1 and seat_count <= 5:
                remove.append(node["id"])
        for stair_nid in remove:
            self._remove_stair_node(stair_nid, aisle_spines)

    def _section_anchor_ci(self, section: str) -> set:
        """Column indices with real gap stairs on the first full upper reference row."""
        anchor_row = UPPER_ROW_MIN + 3
        cis: set = set()
        for node in self.nodes.values():
            if node.get("section") != section or node.get("type") != "stair":
                continue
            if int(node.get("row", -1)) != anchor_row:
                continue
            if node.get("filled"):
                continue
            if float(node.get("gap_dist_cm") or 0) <= 0:
                continue
            ci = _parse_stair_ci(node["id"])
            if ci is not None:
                cis.add(ci)
        return cis

    def _prune_transition_row_filled_splinters(
        self, aisle_spines: Dict[str, List[Tuple[int, str]]]
    ) -> None:
        """Drop orphan filled columns on sparse transition rows (e.g. T-6 u1/u3)."""
        by_row: Dict[Tuple[str, int], List[str]] = defaultdict(list)
        for nid, node in self.nodes.items():
            if node.get("type") != "stair" or not node.get("filled"):
                continue
            row = int(node.get("row", -1))
            if not _is_transition_row(row):
                continue
            by_row[(str(node.get("section")), row)].append(nid)

        for (section, _row), nids in by_row.items():
            if len(nids) <= 2:
                continue
            primary = self._section_anchor_ci(section)
            if not primary:
                continue
            keep = [nid for nid in nids if _parse_stair_ci(nid) in primary]
            if len(keep) < 2:
                keep = nids[:2]
            for nid in nids:
                if nid not in keep:
                    self._remove_stair_node(nid, aisle_spines)

    def _prune_partial_row_boundary_filled_stairs(
        self, aisle_spines: Dict[str, List[Tuple[int, str]]]
    ) -> None:
        """Drop filled stairs on partial rows (min seat > 1) with no intra-row aisle."""
        remove: List[str] = []
        for node in self.nodes.values():
            if node.get("type") != "stair" or not node.get("filled"):
                continue
            if node.get("vomitory") or node.get("band") == "tele":
                continue
            if node.get("trunc_opposite_edge") or node.get("inner_aisle") or node.get("spine_extrapolated"):
                continue
            section = str(node.get("section"))
            row = int(node.get("row", -1))
            seats: List[Tuple[str, int, List[float]]] = []
            for nid, n in self.nodes.items():
                if n.get("type") != "seat" or not nid.startswith(f"seat:{section}-{row}-"):
                    continue
                seats.append((nid.split(":")[1], int(n.get("seat", 0)), n["pos"]))
            if not seats:
                continue
            seats.sort(key=lambda x: x[1])
            if seats[0][1] <= 1:
                continue
            pitch = _median_pitch(seats)
            if self._row_side_aisle_gap_i(seats, pitch) is not None:
                continue
            remove.append(node["id"])
        for stair_nid in remove:
            self._remove_stair_node(stair_nid, aisle_spines)

    def _anchor_wheelchair_entrance_stair_bases(
        self,
        by_section_row: Dict,
        aisle_spines: Dict[str, List[Tuple[int, str]]],
    ) -> None:
        """Keep extrapolated row-6 wing stairs at wheelchair entrance voids (e.g. K-6-u1).

        Spine fill places the tread but normal row branching is out of reach (>180 cm).
        Reposition beside the wing row-end and branch only to that wing + wheelchair pair.
        """
        row = TRANSITION_ROW_MIN
        for section in SECTION_ORDER:
            seats = sorted(by_section_row.get((section, row), []), key=lambda x: x[1])
            if len(seats) < 2:
                continue
            pitch = _median_pitch(seats)
            blocks = _split_blocks(seats, pitch, split_vomitory=True)
            if len(blocks) < 2:
                continue
            gap_dist = _xz_dist(blocks[0][-1][2], blocks[1][0][2])
            if not _is_vomitory_gap(pitch, gap_dist):
                continue
            wing_block = blocks[-1]
            inner_sn = int(blocks[0][-1][1])
            wing_sn = int(wing_block[-1][1])
            inner_re = f"row_end:{section}-{row}-{inner_sn}-R"
            wing_re = f"row_end:{section}-{row}-{wing_sn}-R"
            if inner_re not in self.nodes or wing_re not in self.nodes:
                continue
            row_y = float(statistics.median([s[2][1] for s in seats]))
            tread = self._vomitory_wing_tread_from_row_end(
                section, row, "L", blocks[0], blocks[1], row_y,
            )
            tread, _snap = _snap_to_mesh_xz(
                tread,
                self.row_stair_meshes,
                self.cx,
                self.cz,
                _angle_xz(tread[0], tread[2], self.cx, self.cz),
            )
            wing_pos = self.nodes[wing_re]["pos"]
            inner_pos = self.nodes[inner_re]["pos"]
            for nid, node in list(self.nodes.items()):
                if node.get("type") != "stair":
                    continue
                if str(node.get("section")) != section or int(node.get("row", -1)) != row:
                    continue
                if not node.get("spine_extrapolated"):
                    continue
                if self._stair_has_row_graph_anchor(nid):
                    continue
                stair_pos = node["pos"]
                if _xz_dist(stair_pos, wing_pos) >= _xz_dist(stair_pos, inner_pos):
                    continue
                node["pos"] = tread
                node["wheelchair_entrance_base"] = True
                if _snap:
                    node["snap_mesh"] = _snap
                for target in (
                    wing_re,
                    f"row_end:{section}-{row}-{int(wing_block[0][1])}-L",
                ):
                    if target not in self.nodes:
                        continue
                    if _xz_dist(tread, self.nodes[target]["pos"]) > MAX_ROW_END_BRANCH_CM:
                        continue
                    self._add_edge(nid, target, "branch")

    def _stair_has_row_graph_anchor(self, stair_nid: str) -> bool:
        """True when a stair branches to a row_end/seat or a non-extrapolated stair."""
        for edge in self.edges:
            other = edge["to"] if edge["from"] == stair_nid else (
                edge["from"] if edge["to"] == stair_nid else None
            )
            if other is None:
                continue
            node = self.nodes.get(other)
            if node is None:
                continue
            otype = node.get("type")
            if otype in ("row_end", "seat"):
                return True
            if otype == "stair" and not node.get("spine_extrapolated"):
                return True
        return False

    def _prune_disconnected_extrapolated_stairs(
        self, aisle_spines: Dict[str, List[Tuple[int, str]]]
    ) -> None:
        """Drop spine-extrapolated phantoms that only connect to each other (e.g. T-9-u1)."""
        changed = True
        while changed:
            changed = False
            remove: List[str] = []
            for node in self.nodes.values():
                if node.get("type") != "stair" or not node.get("spine_extrapolated"):
                    continue
                if not self._stair_has_row_graph_anchor(node["id"]):
                    remove.append(node["id"])
            for stair_nid in remove:
                self._remove_stair_node(stair_nid, aisle_spines)
                changed = True


def main():
    lookup_path = os.path.normpath(LOOKUP_JSON)
    if not os.path.isfile(lookup_path):
        raise SystemExit(f"Missing {lookup_path} — run create_lookup.py first")

    with open(lookup_path, encoding="utf-8") as f:
        lookup = json.load(f)
    print(f"Loaded {len(lookup)} seats from seats_lookup.json")

    tier_by_id: Dict[str, str] = {}
    rotation_by_id: Dict[str, float] = {}
    if os.path.isfile(SEATS_JSON):
        with open(SEATS_JSON, encoding="utf-8") as f:
            for rec in json.load(f):
                tier_by_id[rec["id"]] = str(rec.get("tier") or "")
                if "rotation" in rec:
                    rotation_by_id[rec["id"]] = float(rec["rotation"])

    stair_meshes = _load_stair_meshes_from_usd()
    builder = GraphBuilder(lookup, tier_by_id, rotation_by_id, stair_meshes)
    graph = builder.build()

    try:
        from bowl_overrides_loader import overrides_module

        mod = overrides_module()
        n = mod.apply_overrides(graph)
        if n:
            print(f"  Applied {n} bowl_connectivity override(s)")
        mod.print_transition_stair_catalog(graph)
    except Exception as exc:
        print(f"  bowl_connectivity overrides skipped: {exc}")

    counts: Dict[str, int] = defaultdict(int)
    for n in graph["nodes"]:
        counts[n["type"]] += 1
    print(
        f"Graph v{graph['version']}: {graph['node_count']} nodes "
        f"({dict(counts)}), {graph['edge_count']} edges, "
        f"bowl_center_xz={graph['bowl_center_xz']}"
    )
    if builder.warnings:
        print(f"  {len(builder.warnings)} warnings")

    out_path = os.path.normpath(OUTPUT)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(graph, f, separators=(",", ":"))
    print(f"Wrote {out_path} ({os.path.getsize(out_path) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
