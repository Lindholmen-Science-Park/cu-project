"""Load navigation_graph.json and build routing adjacency."""

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple

Point = Tuple[float, float, float]

_GRAPH: Optional["NavGraph"] = None


def config_dir() -> str:
    return os.path.normpath(
        os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..",
            "..",
            "..",
            "..",
            "..",
            "config",
        )
    )


def graph_json_path() -> str:
    return os.path.join(config_dir(), "navigation_graph.json")


class NavGraph:
    """Runtime index over the unified navigation graph."""

    def __init__(self, raw: Dict[str, Any]):
        self.version = int(raw.get("version") or 0)
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.adj: Dict[str, List[Dict[str, Any]]] = {}
        self.spatial: List[Tuple[str, Point, Dict[str, Any]]] = []

        for node in raw.get("nodes") or []:
            nid = str(node.get("id") or "")
            if not nid:
                continue
            pos = node.get("pos")
            if not isinstance(pos, (list, tuple)) or len(pos) < 3:
                continue
            pt = (float(pos[0]), float(pos[1]), float(pos[2]))
            self.nodes[nid] = node
            self.spatial.append((nid, pt, node))

        for nid, node in self.nodes.items():
            for conn in node.get("connections") or []:
                target = str(conn.get("id") or "")
                if not target or target not in self.nodes:
                    continue
                self.adj.setdefault(nid, []).append(dict(conn))

    def node_pos(self, nid: str) -> Optional[Point]:
        node = self.nodes.get(nid)
        if not node:
            return None
        pos = node.get("pos")
        if not isinstance(pos, (list, tuple)) or len(pos) < 3:
            return None
        return (float(pos[0]), float(pos[1]), float(pos[2]))

    def is_enabled(self, nid: str) -> bool:
        node = self.nodes.get(nid)
        if not node:
            return False
        return bool(node.get("enabled", True))

    def node_kind(self, nid: str) -> str:
        node = self.nodes.get(nid)
        return str(node.get("kind") or "") if node else ""

    def node_section(self, nid: str) -> str:
        node = self.nodes.get(nid)
        if not node:
            return ""
        return str(node.get("section") or "").strip().upper()

    def to_raw(self) -> Dict[str, Any]:
        node_list = sorted(self.nodes.values(), key=lambda n: str(n.get("id") or ""))
        return {"version": self.version, "nodes": node_list}


def load_navigation_graph(*, force_reload: bool = False) -> Optional[NavGraph]:
    global _GRAPH
    if _GRAPH is not None and not force_reload:
        return _GRAPH
    path = graph_json_path()
    if not os.path.isfile(path):
        print(f"[nav_graph] graph not found: {path}")
        return None
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return None
        _GRAPH = NavGraph(raw)
        print(
            f"[nav_graph] loaded v{_GRAPH.version} "
            f"({len(_GRAPH.nodes)} nodes, "
            f"{sum(len(v) for v in _GRAPH.adj.values())} directed connections)"
        )
        return _GRAPH
    except Exception as exc:
        print(f"[nav_graph] failed to load: {exc}")
        return None


def save_navigation_graph(raw: Dict[str, Any]) -> bool:
    """Persist graph JSON and refresh the in-memory cache."""
    global _GRAPH
    path = graph_json_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(raw, f, separators=(",", ":"))
        _GRAPH = NavGraph(raw)
        return True
    except Exception as exc:
        print(f"[nav_graph] save failed: {exc}")
        return False


def invalidate_navigation_graph_cache() -> None:
    global _GRAPH
    _GRAPH = None


def dist_xz(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dz * dz)
