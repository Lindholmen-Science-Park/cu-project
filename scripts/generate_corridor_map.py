#!/usr/bin/env python3
"""
Build corridor_map.json — single navigation lookup for the main corridor graph.

Generated from nav_waypoints_layer.usda, POI/coin/shortcut sublayers, and
in_use rows in *_data.json (xform ids only — no business fields copied).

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

POI_SOURCES: List[Dict[str, Any]] = [
    {"type": "restroom", "layer": "restroom_layer.usda", "data_file": "restroom_data.json"},
    {"type": "quiet_zone", "layer": "quiet_zone_layer.usda", "data_file": "quiet_zone_data.json"},
    {"type": "exit", "layer": "exit_points_layer.usda", "data_file": "exit_data.json"},
    {"type": "kiosk", "layer": None, "data_file": "kiosk_data.json", "coin_only": True},
    {"type": "ticket_office", "layer": None, "data_file": "ticket_office_data.json", "coin_only": True},
    {"type": "elevator", "layer": None, "data_file": "elevator_data.json", "nav_shortcuts": True},
]

NAV_FIELDS_TO_STRIP = ("section", "corridor_section")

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


def load_in_use_xform_ids(filename: str) -> List[str]:
    path = DATA_DIR / filename
    if not path.is_file():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw if isinstance(raw, list) else raw.get("entries") or []
    out: List[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if not row.get("in_use", True):
            continue
        xid = str(row.get("xform_id") or "").strip()
        if xid:
            out.append(xid)
    return out


def strip_nav_fields_from_data_files() -> int:
    """Remove section / corridor_section from POI content JSON (nav lives in corridor_map)."""
    removed = 0
    for src in POI_SOURCES:
        path = DATA_DIR / src["data_file"]
        if not path.is_file():
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        rows = raw if isinstance(raw, list) else raw.get("entries") or []
        changed = False
        for row in rows:
            if not isinstance(row, dict):
                continue
            for key in NAV_FIELDS_TO_STRIP:
                if key in row:
                    del row[key]
                    removed += 1
                    changed = True
        if changed:
            if src["data_file"] == "restroom_data.json":
                text = json.dumps(rows, indent="\t", ensure_ascii=False) + "\n"
            else:
                text = json.dumps(rows, indent=4, ensure_ascii=False) + "\n"
            path.write_text(text, encoding="utf-8")
    return removed


def parse_coin_links(coins: Dict[str, Tuple[float, float, float]]) -> Dict[str, List[str]]:
    links: Dict[str, List[str]] = {}
    for coin_name in sorted(coins.keys()):
        poi_id = coin_to_poi_xform_id(coin_name)
        if poi_id:
            links.setdefault(poi_id, []).append(coin_name)
    return links


def coin_to_poi_xform_id(coin_name: str) -> Optional[str]:
    if not coin_name.startswith("coin_"):
        return None
    body = coin_name[len("coin_") :]
    if body.startswith("exit_point_") or body.startswith("kiosk_") or body.startswith("ticket_office_"):
        return body
    m = re.match(r"^elevator_(\d+)_floor(\d+)_elevator$", body)
    if m:
        return f"elevator_{m.group(1)}_floor{m.group(2)}"
    m = re.match(r"^elevator_(\d+)$", body)
    if m:
        return f"elevator_{int(m.group(1)):02d}"
    m = re.match(r"^restroom_(\d+)_(.+)$", body)
    if m:
        return f"restroom_{m.group(1)}"
    return None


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


def resolve_poi_position(
    xform_id: str,
    cfg: Dict[str, Any],
    layer_xforms: Dict[str, Tuple[float, float, float]],
    coins: Dict[str, Tuple[float, float, float]],
    coin_links: Dict[str, List[str]],
    elevator_positions: Dict[str, Tuple[float, float, float]],
) -> Optional[Tuple[float, float, float]]:
    if cfg.get("nav_shortcuts"):
        return elevator_positions.get(xform_id)
    pos = layer_xforms.get(xform_id)
    if pos is not None:
        return pos
    for coin_name in coin_links.get(xform_id) or []:
        pos = coins.get(coin_name)
        if pos is not None:
            return pos
    coin_name = f"coin_{xform_id}"
    return coins.get(coin_name)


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
    coins = parse_usda_xforms(SUBLAYERS / "coins_layer.usda")
    coin_links = parse_coin_links(coins)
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

    elevator_positions: Dict[str, Tuple[float, float, float]] = {}
    elev_lookup = {
        str(r.get("xform_id") or ""): r
        for r in json.loads((DATA_DIR / "elevator_data.json").read_text(encoding="utf-8"))
        if isinstance(r, dict)
    }
    for xform_id, row in elev_lookup.items():
        gid = str(row.get("shortcut_group_id") or "")
        leaf = str(row.get("shortcut_node_id") or "")
        pos = (nav_shortcuts.get(gid) or {}).get(leaf)
        if pos is None:
            for coin_name in coin_links.get(xform_id) or []:
                pos = coins.get(coin_name)
                if pos is not None:
                    break
            if pos is None:
                pos = coins.get(f"coin_{xform_id}")
        if pos is not None:
            elevator_positions[xform_id] = pos

    pois: Dict[str, Dict[str, Any]] = {}
    by_section: Dict[str, Dict[str, List[str]]] = {}
    missing: List[str] = []

    for cfg in POI_SOURCES:
        poi_type = cfg["type"]
        layer_xforms: Dict[str, Tuple[float, float, float]] = {}
        if cfg.get("layer"):
            layer_xforms = parse_usda_xforms(SUBLAYERS / cfg["layer"])

        for xform_id in load_in_use_xform_ids(cfg["data_file"]):
            pos = resolve_poi_position(
                xform_id, cfg, layer_xforms, coins, coin_links, elevator_positions,
            )
            if pos is None:
                missing.append(xform_id)
                continue
            attach = ring_attach(ring, ring_names, pos, section_anchors)
            zone = infer_zone(pos[1], ring_y_median)
            pois[xform_id] = {"type": poi_type, "zone": zone, **attach}
            sec = attach["section"] or "?"
            by_section.setdefault(sec, {})
            by_section[sec].setdefault(poi_type, []).append(xform_id)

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
    stripped = strip_nav_fields_from_data_files()
    if stripped:
        print(f"Stripped {stripped} nav field(s) from POI data files")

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
