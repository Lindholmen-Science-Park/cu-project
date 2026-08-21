#!/usr/bin/env python3
"""
Build corridor_map.json — single navigation lookup for the main corridor graph.

Generated from nav_waypoints_layer.usda, nav_shortcuts_layer.usda, and
shortcuts.json. Elevator POIs use NavShortcuts floor positions; runtime CMS
gating filters which lifts are routable (see cms-elevators.mdc).

Run from repo root:
    python scripts/generate_corridor_map.py
"""

from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "kit-app-template-main" / "source" / "data"
SUBLAYERS = DATA_DIR / "scenes" / "sublayers"
OUTPUT_PATH = DATA_DIR / "corridor_map.json"

ENTRANCE_PREFIX = "nav_waypoint_entrance_"

UPPER_SECTION_BRANCH: Dict[str, List[str]] = {
    "E": ["nav_waypoint_DEF", "nav_waypoint_DEF_2", "nav_waypoint_DE_1", "nav_waypoint_E"],
    "F": ["nav_waypoint_DEF", "nav_waypoint_DEF_2", "nav_waypoint_DF_1", "nav_waypoint_F"],
    "H": ["nav_waypoint_GH", "nav_waypoint_GH_2", "nav_waypoint_GH_3", "nav_waypoint_H"],
    "P": ["nav_waypoint_OP", "nav_waypoint_OP_2", "nav_waypoint_OP_3", "nav_waypoint_P"],
    "S": ["nav_waypoint_RS", "nav_waypoint_RS_2", "nav_waypoint_RS_3", "nav_waypoint_S"],
}
BRANCH_OFF_RING: set[str] = set()
for _chain in UPPER_SECTION_BRANCH.values():
    BRANCH_OFF_RING.update(_chain)

MAIN_RING_SECTIONS = frozenset("ABCDEFGJKLMNORTU")

XFORM_RE = re.compile(
    r'def Xform "([^"]+)"[\s\S]*?double3 xformOp:translate = \(([^)]+)\)',
    re.MULTILINE,
)
SECTION_ANCHOR_RE = re.compile(r"^nav_waypoint_([A-U])$")


def parse_usda_xforms(path: Path) -> Dict[str, Tuple[float, float, float]]:
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    out: Dict[str, Tuple[float, float, float]] = {}
    for name, coords in XFORM_RE.findall(text):
        parts = [p.strip() for p in coords.split(",")]
        if len(parts) != 3:
            continue
        try:
            out[name] = (float(parts[0]), float(parts[1]), float(parts[2]))
        except ValueError:
            continue
    return out


def dist_xz(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    dx = a[0] - b[0]
    dz = a[2] - b[2]
    return math.hypot(dx, dz)


def build_ring(
    waypoints: Dict[str, Tuple[float, float, float]],
) -> Tuple[List[Tuple[str, Tuple[float, float, float]]], Dict[str, Tuple[float, float, float]]]:
    entrances = {n: p for n, p in waypoints.items() if n.startswith(ENTRANCE_PREFIX)}
    off_ring = BRANCH_OFF_RING | set(entrances.keys())
    ring_wps = [(n, p) for n, p in waypoints.items() if n.startswith("nav_waypoint_") and n not in off_ring]
    if len(ring_wps) < 2:
        return ring_wps, entrances

    cx = sum(p[0] for _, p in ring_wps) / len(ring_wps)
    cz = sum(p[2] for _, p in ring_wps) / len(ring_wps)

    def angle(item: Tuple[str, Tuple[float, float, float]]) -> float:
        _, pos = item
        return math.atan2(pos[2] - cz, pos[0] - cx)

    return sorted(ring_wps, key=angle), entrances


def nearest_ring_index(ring: List[Tuple[str, Tuple[float, float, float]]], pos: Tuple[float, float, float]) -> int:
    best_i = 0
    best_d = float("inf")
    for i, (_, wp_pos) in enumerate(ring):
        d = dist_xz(pos, wp_pos)
        if d < best_d:
            best_d = d
            best_i = i
    return best_i


def assign_section(
    pos: Tuple[float, float, float],
    section_anchors: Dict[str, Tuple[float, float, float]],
) -> Tuple[str, str]:
    best_section = ""
    best_name = ""
    best_d = float("inf")
    for letter, anchor_pos in section_anchors.items():
        d = dist_xz(pos, anchor_pos)
        if d < best_d:
            best_d = d
            best_section = letter
            best_name = f"nav_waypoint_{letter}"
    return best_section, best_name


def ring_attach(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    ring_names: List[str],
    pos: Tuple[float, float, float],
    section_anchors: Dict[str, Tuple[float, float, float]],
) -> Dict[str, Any]:
    idx = nearest_ring_index(ring, pos)
    section, anchor_wp = assign_section(pos, section_anchors)
    return {
        "section": section,
        "ring_index": idx,
        "ring_waypoint": ring_names[idx],
        "section_waypoint": anchor_wp,
    }


def parse_nav_shortcuts_nested(path: Path) -> Dict[str, Dict[str, Tuple[float, float, float]]]:
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    group_stack: List[str] = []
    out: Dict[str, Dict[str, Tuple[float, float, float]]] = {}
    for line in text.splitlines():
        m_def = re.match(r'^(\s*)def Xform "([^"]+)"', line)
        if m_def:
            # Indent // 4 counts brace nesting including the anonymous `over "World"`
            # wrapper; subtract 1 so elevator_* groups are siblings under NavShortcuts.
            depth = max(0, len(m_def.group(1)) // 4 - 1)
            group_stack = group_stack[:depth]
            group_stack.append(m_def.group(2))
            continue
        m_t = re.search(r'(?:double3|float3) xformOp:translate = \(([^)]+)\)', line)
        if not m_t or len(group_stack) < 3 or group_stack[0] != "NavShortcuts":
            continue
        parts = [p.strip() for p in m_t.group(1).split(",")]
        if len(parts) != 3:
            continue
        try:
            pos = (float(parts[0]), float(parts[1]), float(parts[2]))
        except ValueError:
            continue
        out.setdefault(group_stack[1], {})[group_stack[2]] = pos
    return out


def corridor_elevator_xform_id(group_id: str, node_id: str, level: int) -> str:
    """Stable xformId — keep in sync with elevator_loader._corridor_elevator_xform_id."""
    match = re.match(r"^elevator_(\d+)$", str(group_id or "").strip())
    base = f"elevator_{int(match.group(1)):02d}" if match else str(group_id or "elevator")
    if node_id == "floor_1" and level == 1:
        return base
    if node_id == "floor_0":
        return f"{base}_floor0"
    if node_id.startswith("floor_"):
        suffix = node_id[len("floor_") :]
        if suffix.isdigit():
            return f"{base}_floor{suffix}"
    safe_node = re.sub(r"[^a-zA-Z0-9_]+", "_", node_id or f"level_{level}").strip("_")
    return f"{base}_{safe_node}" if safe_node else base


def build_elevator_pois(
    shortcuts_raw: Dict[str, Any],
    nav_shortcuts: Dict[str, Dict[str, Tuple[float, float, float]]],
    ring: List[Tuple[str, Tuple[float, float, float]]],
    ring_names: List[str],
    section_anchors: Dict[str, Tuple[float, float, float]],
    ring_y_median: float,
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, List[str]]], List[str]]:
    pois: Dict[str, Dict[str, Any]] = {}
    by_section: Dict[str, Dict[str, List[str]]] = {}
    missing: List[str] = []
    for group in shortcuts_raw.get("groups") or []:
        if str(group.get("type") or "").strip() != "elevator":
            continue
        gid = str(group.get("id") or "").strip()
        node_positions = nav_shortcuts.get(gid) or {}
        for node in group.get("nodes") or []:
            if not isinstance(node, dict):
                continue
            node_id = str(node.get("id") or "").strip()
            level = node.get("level")
            if not node_id or not isinstance(level, (int, float)):
                continue
            pos = node_positions.get(node_id)
            if pos is None:
                missing.append(corridor_elevator_xform_id(gid, node_id, int(level)))
                continue
            xform_id = corridor_elevator_xform_id(gid, node_id, int(level))
            attach = ring_attach(ring, ring_names, pos, section_anchors)
            zone = infer_zone(pos[1], ring_y_median)
            pois[xform_id] = {"type": "elevator", "zone": zone, **attach}
            sec = attach["section"] or "?"
            by_section.setdefault(sec, {})
            by_section[sec].setdefault("elevator", []).append(xform_id)
    return pois, by_section, missing


def infer_zone(y: float, ring_y_median: float) -> str:
    dy = y - ring_y_median
    if dy > 400.0:
        return "upper_bowl_branch"
    if dy < -150.0:
        return "below_concourse"
    return "main_concourse"


def pick_concourse_node(
    nodes: Dict[str, Tuple[float, float, float]],
    ring_y_median: float,
) -> Optional[str]:
    if not nodes:
        return None
    if "floor_1" in nodes:
        return "floor_1"
    best_id = min(nodes.keys(), key=lambda nid: abs(nodes[nid][1] - ring_y_median))
    return best_id


def build_corridor_map() -> Dict[str, Any]:
    waypoints = parse_usda_xforms(SUBLAYERS / "nav_waypoints_layer.usda")
    nav_shortcuts = parse_nav_shortcuts_nested(SUBLAYERS / "nav_shortcuts_layer.usda")

    ring, entrances = build_ring(waypoints)
    ring_names = [n for n, _ in ring]
    ring_y_median = sorted(p[1] for _, p in ring)[len(ring) // 2] if ring else 2371.0

    section_anchors: Dict[str, Tuple[float, float, float]] = {}
    for name, pos in ring:
        m = SECTION_ANCHOR_RE.match(name)
        if m and m.group(1) in MAIN_RING_SECTIONS:
            section_anchors[m.group(1)] = pos

    ring_sections: Dict[str, Dict[str, Any]] = {}
    for letter in sorted(section_anchors.keys()):
        wp = f"nav_waypoint_{letter}"
        ring_sections[letter] = {
            "waypoint": wp,
            "ring_index": ring_names.index(wp) if wp in ring_names else None,
        }

    graph_entrances: List[Dict[str, Any]] = []
    for name, pos in sorted(entrances.items()):
        attach = ring_attach(ring, ring_names, pos, section_anchors)
        graph_entrances.append({"waypoint": name, **attach})

    graph_branches: Dict[str, Dict[str, Any]] = {}
    for section_letter, chain in sorted(UPPER_SECTION_BRANCH.items()):
        base_name = chain[0]
        base_pos = waypoints.get(base_name)
        if base_pos is None:
            continue
        attach = ring_attach(ring, ring_names, base_pos, section_anchors)
        graph_branches[section_letter] = {
            "chain": chain,
            "stair_base": base_name,
            **attach,
        }

    shortcuts_raw = json.loads((DATA_DIR / "shortcuts.json").read_text(encoding="utf-8"))
    graph_transfers: List[Dict[str, Any]] = []
    for group in shortcuts_raw.get("groups") or []:
        gid = str(group.get("id") or "")
        nodes = nav_shortcuts.get(gid) or {}
        concourse_node = pick_concourse_node(nodes, ring_y_median)
        if not concourse_node or concourse_node not in nodes:
            continue
        attach = ring_attach(ring, ring_names, nodes[concourse_node], section_anchors)
        graph_transfers.append({
            "group_id": gid,
            "type": str(group.get("type") or "shortcut"),
            "concourse_node": concourse_node,
            "nodes": sorted(nodes.keys()),
            **attach,
        })

    elevator_pois, elevator_by_section, elevator_missing = build_elevator_pois(
        shortcuts_raw,
        nav_shortcuts,
        ring,
        ring_names,
        section_anchors,
        ring_y_median,
    )

    pois: Dict[str, Dict[str, Any]] = dict(elevator_pois)
    by_section: Dict[str, Dict[str, List[str]]] = dict(elevator_by_section)
    missing: List[str] = list(elevator_missing)

    return {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "graph": {
            "ring": {
                "order": ring_names,
                "sections": ring_sections,
            },
            "entrances": graph_entrances,
            "branches": graph_branches,
            "transfers": graph_transfers,
        },
        "pois": pois,
        "by_section": by_section,
        "missing_positions": missing,
    }


def main() -> int:
    payload = build_corridor_map()
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH}")
    print(f"  POIs: {len(payload['pois'])}")
    print(f"  Entrances: {len(payload['graph']['entrances'])}")
    print(f"  Transfers: {len(payload['graph']['transfers'])}")
    print(f"  Branches: {len(payload['graph']['branches'])}")
    if payload["missing_positions"]:
        print(f"  Missing positions: {payload['missing_positions']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
