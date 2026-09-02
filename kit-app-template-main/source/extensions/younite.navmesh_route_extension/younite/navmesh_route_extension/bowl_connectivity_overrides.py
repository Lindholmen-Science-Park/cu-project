"""Manual per-node fixes for bowl_connectivity.json (dev tuning).

Edit ``config/bowl_connectivity_overrides.json``, then either:
  - re-run ``build_bowl_connectivity.py``, or
  - toggle **Show bowl nodes** off/on (overlay applies the same file live).

Node keys use the graph id, e.g. ``stair:G-6-u0`` (short label ``G-6-u0``).

Supported actions per node:
  - ``"remove": true`` — drop the node and its edges
  - ``"pos": [x, y, z]`` — absolute world position (cm)
  - ``"pos_delta": [dx, dy, dz]`` — offset from auto-built position
"""

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple

OVERRIDES_FILENAME = "bowl_connectivity_overrides.json"


def config_dir() -> str:
    return os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config")
    )


def overrides_json_path() -> str:
    return os.path.join(config_dir(), OVERRIDES_FILENAME)


def load_overrides(path: Optional[str] = None) -> Dict[str, Any]:
    path = path or overrides_json_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        print(f"[bowl_connectivity_overrides] Failed to read {path}: {exc}")
        return {}


def normalize_node_key(key: str) -> str:
    key = str(key).strip()
    if not key:
        return key
    if ":" in key:
        return key
    return f"stair:{key}"


def short_node_id(nid: str) -> str:
    return nid.split(":", 1)[-1] if ":" in nid else nid


def apply_overrides(graph: Dict[str, Any], path: Optional[str] = None) -> int:
    """Apply overrides in place. Returns count of nodes touched."""
    data = load_overrides(path)
    entries: Dict[str, Any] = data.get("nodes") or {}
    if not entries:
        return 0

    nodes: List[Dict[str, Any]] = list(graph.get("nodes") or [])
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    edges: List[Dict[str, Any]] = list(graph.get("edges") or [])
    touched = 0
    remove_ids: set[str] = set()

    for raw_key, spec in entries.items():
        if not isinstance(spec, dict):
            continue
        if str(raw_key).startswith("_"):
            continue
        nid = normalize_node_key(str(raw_key))
        if spec.get("remove"):
            if nid in by_id:
                remove_ids.add(nid)
                touched += 1
            continue
        node = by_id.get(nid)
        if node is None:
            print(f"[bowl_connectivity_overrides] unknown node {nid!r} — skipped")
            continue
        pos = node.get("pos")
        if not isinstance(pos, list) or len(pos) < 3:
            continue
        new_pos = [float(pos[0]), float(pos[1]), float(pos[2])]
        if "pos" in spec and isinstance(spec["pos"], (list, tuple)) and len(spec["pos"]) >= 3:
            new_pos = [round(float(spec["pos"][0]), 1), round(float(spec["pos"][1]), 1), round(float(spec["pos"][2]), 1)]
        elif "pos_delta" in spec and isinstance(spec["pos_delta"], (list, tuple)) and len(spec["pos_delta"]) >= 3:
            d = spec["pos_delta"]
            new_pos = [
                round(new_pos[0] + float(d[0]), 1),
                round(new_pos[1] + float(d[1]), 1),
                round(new_pos[2] + float(d[2]), 1),
            ]
        else:
            continue
        node["pos"] = new_pos
        node["manual_override"] = True
        if spec.get("comment"):
            node["override_comment"] = str(spec["comment"])
        touched += 1

    if remove_ids:
        nodes = [n for n in nodes if str(n.get("id")) not in remove_ids]
        edges = [
            e
            for e in edges
            if str(e.get("from")) not in remove_ids and str(e.get("to")) not in remove_ids
        ]

    graph["nodes"] = nodes
    graph["edges"] = edges
    graph["node_count"] = len(nodes)
    graph["edge_count"] = len(edges)
    if touched or remove_ids:
        graph["overrides_applied"] = touched + len(remove_ids)
    return touched + len(remove_ids)


def list_transition_stairs(
    graph: Dict[str, Any],
    *,
    sections: str = "DGORT",
    row_min: int = 6,
    row_max: int = 11,
) -> List[Dict[str, Any]]:
    """Stair nodes likely in entrance landings (for console catalog)."""
    sec_set = set(sections)
    out: List[Dict[str, Any]] = []
    for node in graph.get("nodes") or []:
        if node.get("type") != "stair":
            continue
        sec = str(node.get("section") or "")
        if sec and sec not in sec_set:
            continue
        row = node.get("row")
        if row is None or not (row_min <= int(row) <= row_max):
            continue
        out.append(node)
    out.sort(key=lambda n: (str(n.get("section", "")), int(n.get("row", 0)), str(n.get("id", ""))))
    return out


def print_transition_stair_catalog(graph: Dict[str, Any]) -> None:
    rows = list_transition_stairs(graph)
    if not rows:
        print("[BOWL_CONNECTIVITY] No transition-deck stair nodes in catalog sections.")
        return
    print(f"[BOWL_CONNECTIVITY] Transition stairs ({len(rows)}) — id | section row | pos | flags")
    for node in rows:
        nid = str(node.get("id", ""))
        short = short_node_id(nid)
        pos = node.get("pos") or [0, 0, 0]
        flags = []
        if node.get("spine_extrapolated"):
            flags.append("extrap")
        if node.get("inner_aisle"):
            flags.append("inner")
        if node.get("trunc_opposite_edge"):
            flags.append("trunc")
        if node.get("vomitory"):
            flags.append("vom")
        if node.get("manual_override"):
            flags.append("override")
        flag_s = ",".join(flags) if flags else "-"
        print(
            f"  {short:14} ({nid})  {node.get('section')}-{node.get('row')}  "
            f"pos=({pos[0]:.1f},{pos[1]:.1f},{pos[2]:.1f})  [{flag_s}]"
        )
    print(
        "[BOWL_CONNECTIVITY] Aim crosshair at a sphere and click (overlay on) — "
        "uses the view ray, not floor pick. "
        f"Overrides: {overrides_json_path()}"
    )


def nearest_drawable_node_on_ray(
    nodes: List[Tuple[str, Tuple[float, float, float], Dict[str, Any]]],
    origin: Tuple[float, float, float],
    direction: Tuple[float, float, float],
    *,
    max_perp_cm: float = 120.0,
    max_along_cm: float = 8000.0,
) -> Optional[Tuple[str, float, Dict[str, Any]]]:
    """Node closest to a camera ray (overlay spheres have no colliders)."""
    ox, oy, oz = origin
    dx, dy, dz = direction
    d_len = math.sqrt(dx * dx + dy * dy + dz * dz)
    if d_len < 1e-6:
        return None
    dx, dy, dz = dx / d_len, dy / d_len, dz / d_len
    best: Optional[Tuple[str, float, Dict[str, Any]]] = None
    for nid, (px, py, pz), node in nodes:
        vx, vy, vz = px - ox, py - oy, pz - oz
        along = vx * dx + vy * dy + vz * dz
        if along < 0.0 or along > max_along_cm:
            continue
        cx = ox + along * dx
        cy = oy + along * dy
        cz = oz + along * dz
        perp = math.sqrt((px - cx) ** 2 + (py - cy) ** 2 + (pz - cz) ** 2)
        if perp > max_perp_cm:
            continue
        if best is None or perp < best[1]:
            best = (nid, perp, node)
    return best


def nearest_drawable_node(
    nodes: List[Tuple[str, Tuple[float, float, float], Dict[str, Any]]],
    world_pos: Tuple[float, float, float],
    *,
    max_dist_cm: float = 200.0,
) -> Optional[Tuple[str, float, Dict[str, Any]]]:
    wx, wy, wz = world_pos
    best: Optional[Tuple[str, float, Dict[str, Any]]] = None
    for nid, (x, y, z), node in nodes:
        dx, dy, dz = wx - x, wy - y, wz - z
        d = (dx * dx + dy * dy + dz * dz) ** 0.5
        if d > max_dist_cm:
            continue
        if best is None or d < best[1]:
            best = (nid, d, node)
    return best
