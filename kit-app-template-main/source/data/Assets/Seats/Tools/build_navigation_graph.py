"""One-time bake: bowl_connectivity + nav waypoints → navigation_graph.json.

Flat node list with embedded symmetric connections. Corridor and bowl are
not cross-linked (add portal connections in Node Planner).
"""

from __future__ import annotations

import json
import math
import os
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.normpath(
    os.path.join(SCRIPT_DIR, "..", "..", "..", "..", "extensions", "younite.navmesh_route_extension")
)
BOWL_GRAPH = os.path.join(PKG_ROOT, "config", "bowl_connectivity.json")
NAV_WAYPOINTS_USDA = os.path.normpath(
    os.path.join(SCRIPT_DIR, "..", "..", "..", "scenes", "sublayers", "nav_waypoints_layer.usda")
)
NAV_SHORTCUTS_USDA = os.path.normpath(
    os.path.join(SCRIPT_DIR, "..", "..", "..", "scenes", "sublayers", "nav_shortcuts_layer.usda")
)
SHORTCUTS_JSON = os.path.normpath(
    os.path.join(SCRIPT_DIR, "..", "..", "..", "shortcuts.json")
)
OUTPUT = os.path.join(PKG_ROOT, "config", "navigation_graph.json")

DEFAULT_WALK_CM_PER_SEC = 130.0
TRANSFER_CONNECT_CM = 1500.0

ENTRANCE_PREFIX = "nav_waypoint_entrance_"
UPPER_SECTION_BRANCH: Dict[str, List[str]] = {
    "E": ["nav_waypoint_DEF", "nav_waypoint_DEF_2", "nav_waypoint_DE_1", "nav_waypoint_E"],
    "F": ["nav_waypoint_DEF", "nav_waypoint_DEF_2", "nav_waypoint_DF_1", "nav_waypoint_F"],
    "H": ["nav_waypoint_GH", "nav_waypoint_GH_2", "nav_waypoint_GH_3", "nav_waypoint_H"],
    "P": ["nav_waypoint_OP", "nav_waypoint_OP_2", "nav_waypoint_OP_3", "nav_waypoint_P"],
    "S": ["nav_waypoint_RS", "nav_waypoint_RS_2", "nav_waypoint_RS_3", "nav_waypoint_S"],
}
BRANCH_OFF_RING: Set[str] = set()
for _chain in UPPER_SECTION_BRANCH.values():
    BRANCH_OFF_RING.update(_chain)

BOWL_WALK_COST = 1.5
CORRIDOR_WALK_COST = 1.0
_SINGLE_SECTION_RE = re.compile(r"^nav_waypoint_([A-U])$")


def _bowl_node_id(old_id: str, node: Dict[str, Any]) -> str:
    if old_id.startswith("stair:"):
        return old_id
    if old_id.startswith("seat:"):
        body = old_id[5:]
        return "bowl_" + body.replace("-", "_")
    if old_id.startswith("row_end:"):
        body = old_id[8:]
        return "bowl_" + body.replace("-", "_")
    safe = old_id.replace(":", "_")
    return f"bowl_{safe}"


def _infer_section(node: Dict[str, Any], nid: str) -> Optional[str]:
    sec = node.get("section")
    if sec:
        return str(sec).upper()
    if nid.startswith("seat:") or nid.startswith("row_end:") or nid.startswith("stair:"):
        parts = nid.split(":")
        if len(parts) == 2:
            bits = parts[1].split("-")
            if bits:
                return bits[0].upper()
    return None


def _edge_to_connection(edge_type: str, *, bowl: bool) -> Tuple[str, float, bool]:
    if edge_type == "stair_riser":
        return "stair", 1.0, False
    cost = BOWL_WALK_COST if bowl else CORRIDOR_WALK_COST
    return "walk", cost, True


def _add_conn(
    nodes: Dict[str, Dict[str, Any]],
    src: str,
    dst: str,
    *,
    cost: float,
    conn_type: str,
    wheelchair: bool,
) -> None:
    if src not in nodes or dst not in nodes or src == dst:
        return
    conns = nodes[src]["connections"]
    for c in conns:
        if c["id"] == dst:
            c["cost"] = cost
            c["type"] = conn_type
            c["wheelchair_accessible"] = wheelchair
            return
    conns.append(
        {
            "id": dst,
            "cost": round(float(cost), 3),
            "type": conn_type,
            "wheelchair_accessible": wheelchair,
        }
    )


def _load_bowl_graph() -> Dict[str, Any]:
    with open(BOWL_GRAPH, encoding="utf-8") as f:
        data = json.load(f)
    try:
        from bowl_overrides_loader import overrides_module

        overrides_module().apply_overrides(data)
    except Exception as exc:
        print(f"[navigation_graph] bowl overrides skipped: {exc}")
    return data


def _import_bowl(nodes: Dict[str, Dict[str, Any]], id_map: Dict[str, str]) -> None:
    data = _load_bowl_graph()
    old_nodes = {n["id"]: n for n in data.get("nodes", [])}
    for old_id, node in old_nodes.items():
        new_id = _bowl_node_id(old_id, node)
        id_map[old_id] = new_id
        kind = "stair" if node.get("type") == "stair" else "bowl"
        entry: Dict[str, Any] = {
            "id": new_id,
            "kind": kind,
            "pos": [round(float(x), 1) for x in node["pos"]],
            "enabled": True,
            "connections": [],
        }
        sec = _infer_section(node, old_id)
        if sec:
            entry["section"] = sec
        nodes[new_id] = entry

    for edge in data.get("edges", []):
        a = id_map.get(edge["from"])
        b = id_map.get(edge["to"])
        if not a or not b:
            continue
        ctype, cost, wc = _edge_to_connection(str(edge.get("type") or "row"), bowl=True)
        _add_conn(nodes, a, b, cost=cost, conn_type=ctype, wheelchair=wc)
        _add_conn(nodes, b, a, cost=cost, conn_type=ctype, wheelchair=wc)


def _scan_waypoints_usda() -> Dict[str, Tuple[float, float, float]]:
    """Parse waypoint positions from nav_waypoints_layer.usda (xform ops)."""
    out: Dict[str, Tuple[float, float, float]] = {}
    if not os.path.isfile(NAV_WAYPOINTS_USDA):
        print(f"[navigation_graph] Missing {NAV_WAYPOINTS_USDA}")
        return out

    def _parse_text() -> Dict[str, Tuple[float, float, float]]:
        parsed: Dict[str, Tuple[float, float, float]] = {}
        with open(NAV_WAYPOINTS_USDA, encoding="utf-8") as f:
            text = f.read()
        for m in re.finditer(
            r'def Xform "(nav_waypoint_[^"]+)"[^}]*double3 xformOp:translate = \(([^)]+)\)',
            text,
            re.DOTALL,
        ):
            name = m.group(1)
            parts = [float(x.strip()) for x in m.group(2).split(",")]
            if len(parts) >= 3:
                parsed[name] = (round(parts[0], 1), round(parts[1], 1), round(parts[2], 1))
        return parsed

    try:
        from pxr import Usd, UsdGeom

        stage = Usd.Stage.Open(NAV_WAYPOINTS_USDA)
        world = stage.GetPrimAtPath("/World")
        if world:
            for child in world.GetChildren():
                name = child.GetName()
                if not name.startswith("nav_waypoint_"):
                    continue
                xf = UsdGeom.Xformable(child)
                if not xf:
                    continue
                t = xf.ComputeLocalToWorldTransform(0).ExtractTranslation()
                out[name] = (round(float(t[0]), 1), round(float(t[1]), 1), round(float(t[2]), 1))
    except Exception as exc:
        print(f"[navigation_graph] USD scan failed ({exc}), using text parse")
        return _parse_text()

    if not out:
        out = _parse_text()
    return out


def _waypoint_kind(name: str) -> Tuple[str, Optional[str]]:
    if name.startswith(ENTRANCE_PREFIX):
        return "main_entrance", None
    m = _SINGLE_SECTION_RE.match(name)
    if m and name not in BRANCH_OFF_RING:
        return "section_entrance", m.group(1).upper()
    for sec, chain in UPPER_SECTION_BRANCH.items():
        if name == chain[-1]:
            return "section_entrance", sec
    return "corridor", None


def _import_corridor(nodes: Dict[str, Dict[str, Any]], wps: Dict[str, Tuple[float, float, float]]) -> None:
    if not wps:
        return
    wp_ids: Dict[str, str] = {}
    for name, pos in wps.items():
        kind, section = _waypoint_kind(name)
        nid = f"corridor_{name.replace('nav_waypoint_', '')}"
        entry: Dict[str, Any] = {
            "id": nid,
            "kind": kind,
            "pos": list(pos),
            "enabled": True,
            "connections": [],
        }
        if section:
            entry["section"] = section
        nodes[nid] = entry
        wp_ids[name] = nid

    entrances = {n for n in wps if n.startswith(ENTRANCE_PREFIX)}
    off_ring = BRANCH_OFF_RING | entrances
    ring_names = [n for n in wps if n not in off_ring]
    if len(ring_names) >= 2:
        cx = sum(wps[n][0] for n in ring_names) / len(ring_names)
        cz = sum(wps[n][2] for n in ring_names) / len(ring_names)

        def angle(n: str) -> float:
            p = wps[n]
            return math.atan2(p[2] - cz, p[0] - cx)

        ring_names.sort(key=angle)
        for i, name in enumerate(ring_names):
            nxt = ring_names[(i + 1) % len(ring_names)]
            a, b = wp_ids[name], wp_ids[nxt]
            _add_conn(
                nodes, a, b,
                cost=CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True,
            )
            _add_conn(
                nodes, b, a,
                cost=CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True,
            )

    for _sec, chain in UPPER_SECTION_BRANCH.items():
        for i in range(len(chain) - 1):
            a = wp_ids.get(chain[i])
            b = wp_ids.get(chain[i + 1])
            if a and b:
                _add_conn(nodes, a, b, cost=CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True)
                _add_conn(nodes, b, a, cost=CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True)
        first = chain[0]
        if first in wps and first in wp_ids:
            best_ring: Optional[str] = None
            best_d = float("inf")
            for rn in ring_names:
                d = math.hypot(wps[first][0] - wps[rn][0], wps[first][2] - wps[rn][2])
                if d < best_d:
                    best_d = d
                    best_ring = rn
            if best_ring and best_d < 2500.0:
                a, b = wp_ids[first], wp_ids[best_ring]
                _add_conn(nodes, a, b, cost=CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True)
                _add_conn(nodes, b, a, cost=CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True)

    for ent_name in entrances:
        ent_nid = wp_ids.get(ent_name)
        if not ent_nid or ent_name not in wps:
            continue
        ent_pos = wps[ent_name]
        best_ring: Optional[str] = None
        best_d = float("inf")
        for rn in ring_names:
            d = math.hypot(ent_pos[0] - wps[rn][0], ent_pos[2] - wps[rn][2])
            if d < best_d:
                best_d = d
                best_ring = rn
        if best_ring and best_d < 3500.0:
            a, b = ent_nid, wp_ids[best_ring]
            _add_conn(
                nodes, a, b,
                cost=CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True,
            )
            _add_conn(
                nodes, b, a,
                cost=CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True,
            )
            print(
                f"[navigation_graph] main entrance {ent_name} <-> ring {best_ring} "
                f"({best_d:.0f} cm)"
            )


def _scan_shortcuts_usda() -> Dict[str, Tuple[float, float, float]]:
    """prim_path → world position from nav_shortcuts_layer.usda."""
    out: Dict[str, Tuple[float, float, float]] = {}
    if not os.path.isfile(NAV_SHORTCUTS_USDA):
        print(f"[navigation_graph] Missing {NAV_SHORTCUTS_USDA}")
        return out

    def _parse_text() -> Dict[str, Tuple[float, float, float]]:
        parsed: Dict[str, Tuple[float, float, float]] = {}
        with open(NAV_SHORTCUTS_USDA, encoding="utf-8") as f:
            text = f.read()
        for group_m in re.finditer(
            r'def Xform "(elevator_\d+)"\s*\{([\s\S]*?)\n\s*\}\n\s*\}',
            text,
        ):
            group = group_m.group(1)
            body = group_m.group(2)
            for floor_m in re.finditer(
                r'def Xform "(floor_\d+)"\s*\{[\s\S]*?'
                r'(?:double3|float3) xformOp:translate = \(([^)]+)\)',
                body,
            ):
                path = f"/World/NavShortcuts/{group}/{floor_m.group(1)}"
                parts = [float(x.strip()) for x in floor_m.group(2).split(",")]
                if len(parts) >= 3:
                    parsed[path] = (
                        round(parts[0], 1),
                        round(parts[1], 1),
                        round(parts[2], 1),
                    )
        return parsed

    try:
        from pxr import Usd, UsdGeom

        stage = Usd.Stage.Open(NAV_SHORTCUTS_USDA)
        root = stage.GetPrimAtPath("/World/NavShortcuts")
        if root and root.IsValid():
            for prim in Usd.PrimRange(root):
                if not prim.IsA(UsdGeom.Xformable):
                    continue
                if prim.GetChildren():
                    continue
                path = str(prim.GetPath())
                xf = UsdGeom.Xformable(prim)
                t = xf.ComputeLocalToWorldTransform(0).ExtractTranslation()
                out[path] = (
                    round(float(t[0]), 1),
                    round(float(t[1]), 1),
                    round(float(t[2]), 1),
                )
    except Exception as exc:
        print(f"[navigation_graph] shortcut USD scan failed ({exc}), using text parse")
        return _parse_text()

    if not out:
        out = _parse_text()
    return out


def _nearest_corridor_nodes(
    nodes: Dict[str, Dict[str, Any]],
    pos: Tuple[float, float, float],
    *,
    max_dist: float,
    limit: int = 2,
) -> List[str]:
    scored: List[Tuple[float, str]] = []
    for nid, entry in nodes.items():
        if entry.get("kind") not in ("corridor", "section_entrance", "main_entrance"):
            continue
        p = entry.get("pos")
        if not p or len(p) < 3:
            continue
        d = math.hypot(pos[0] - p[0], pos[2] - p[2])
        if d <= max_dist:
            scored.append((d, nid))
    scored.sort(key=lambda x: x[0])
    return [nid for _, nid in scored[:limit]]


def _import_transfers(nodes: Dict[str, Dict[str, Any]]) -> None:
    """Elevator / shortcut groups from shortcuts.json + nav_shortcuts_layer.usda."""
    if not os.path.isfile(SHORTCUTS_JSON):
        print(f"[navigation_graph] Missing {SHORTCUTS_JSON}")
        return
    with open(SHORTCUTS_JSON, encoding="utf-8") as f:
        cfg = json.load(f)
    positions = _scan_shortcuts_usda()
    if not positions:
        print("[navigation_graph] No shortcut USD positions — transfer import skipped")
        return

    group_meta: Dict[str, Dict[str, Any]] = {}
    for grp in cfg.get("groups") or []:
        gid = str(grp.get("id") or "").strip()
        if not gid:
            continue
        trav = float(grp.get("traversalSeconds") or 0.0)
        wait = float(grp.get("waitSeconds") or 0.0)
        hop_cost = (trav + wait) * DEFAULT_WALK_CM_PER_SEC
        group_meta[gid] = {
            "type": str(grp.get("type") or "elevator"),
            "hop_cost": round(hop_cost, 1),
            "traversal_seconds": trav,
            "wait_seconds": wait,
            "edges": grp.get("edges") or "all",
            "nodes": {str(n.get("id") or ""): n for n in (grp.get("nodes") or [])},
        }

    transfer_ids: Dict[str, str] = {}
    for gid, meta in group_meta.items():
        for node_id, node in meta["nodes"].items():
            if not node_id:
                continue
            prim = str(node.get("primPath") or "").strip()
            pos = positions.get(prim)
            if pos is None:
                print(f"[navigation_graph] Missing USD position for {prim}")
                continue
            nid = f"transfer:{gid}:{node_id}"
            entry: Dict[str, Any] = {
                "id": nid,
                "kind": "transfer",
                "pos": list(pos),
                "enabled": True,
                "connections": [],
                "shortcutGroup": gid,
                "shortcutNode": node_id,
                "shortcutType": meta["type"],
                "primPath": prim,
                "level": node.get("level"),
                "labelEn": node.get("labelEn") or "",
                "i18nKey": node.get("i18nKey"),
            }
            nodes[nid] = entry
            transfer_ids[f"{gid}:{node_id}"] = nid

    for gid, meta in group_meta.items():
        node_ids = [nid for nid in meta["nodes"] if f"{gid}:{nid}" in transfer_ids]
        hop_cost = float(meta["hop_cost"])
        edges_spec = meta["edges"]
        pairs: List[Tuple[str, str]] = []
        if edges_spec == "all":
            for i in range(len(node_ids)):
                for j in range(i + 1, len(node_ids)):
                    pairs.append((node_ids[i], node_ids[j]))
        elif isinstance(edges_spec, list):
            for a, b in edges_spec:
                pairs.append((str(a), str(b)))

        for a_id, b_id in pairs:
            a = transfer_ids.get(f"{gid}:{a_id}")
            b = transfer_ids.get(f"{gid}:{b_id}")
            if not a or not b:
                continue
            _add_conn(
                nodes, a, b,
                cost=hop_cost, conn_type="transfer", wheelchair=True,
            )
            _add_conn(
                nodes, b, a,
                cost=hop_cost, conn_type="transfer", wheelchair=True,
            )

    for nid, entry in list(nodes.items()):
        if entry.get("kind") != "transfer":
            continue
        pos = tuple(entry["pos"])
        for corridor_id in _nearest_corridor_nodes(
            nodes, pos, max_dist=TRANSFER_CONNECT_CM, limit=2,
        ):
            d = max(
                math.hypot(pos[0] - nodes[corridor_id]["pos"][0], pos[2] - nodes[corridor_id]["pos"][2]),
                1.0,
            )
            _add_conn(
                nodes, nid, corridor_id,
                cost=d * CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True,
            )
            _add_conn(
                nodes, corridor_id, nid,
                cost=d * CORRIDOR_WALK_COST, conn_type="walk", wheelchair=True,
            )


def build() -> Dict[str, Any]:
    nodes: Dict[str, Dict[str, Any]] = {}
    id_map: Dict[str, str] = {}
    _import_bowl(nodes, id_map)
    wps = _scan_waypoints_usda()
    _import_corridor(nodes, wps)
    _import_transfers(nodes)
    node_list = sorted(nodes.values(), key=lambda n: n["id"])
    return {"version": 1, "nodes": node_list}


def main() -> None:
    graph = build()
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(graph, f, separators=(",", ":"))
    kinds: Dict[str, int] = defaultdict(int)
    edge_count = 0
    for n in graph["nodes"]:
        kinds[n["kind"]] += 1
        edge_count += len(n.get("connections") or [])
    print(
        f"[navigation_graph] Wrote {OUTPUT} — {len(graph['nodes'])} nodes "
        f"({dict(kinds)}), {edge_count} directed connections"
    )


if __name__ == "__main__":
    main()
