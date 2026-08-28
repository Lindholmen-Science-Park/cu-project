"""Load bowl_connectivity.json and build routing indices."""

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional, Set, Tuple

Point = Tuple[float, float, float]

_GRAPH: Optional["BowlGraph"] = None


def config_dir() -> str:
    try:
        from ....bowl_connectivity_overrides import config_dir as _cfg_dir

        return _cfg_dir()
    except Exception:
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
    return os.path.join(config_dir(), "bowl_connectivity.json")


class BowlGraph:
    """Runtime index over the offline bowl connectivity graph."""

    NAV_NODE_TYPES = frozenset({"stair", "row_end", "seat", "vomitory_join", "macro_stair"})

    def __init__(self, raw: Dict[str, Any]):
        self.version = int(raw.get("version") or 0)
        center = raw.get("bowl_center_xz") or [0.0, 0.0]
        self.bowl_cx = float(center[0])
        self.bowl_cz = float(center[1])

        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.adj: Dict[str, List[Tuple[str, str]]] = {}
        self.stairs_by_section_row: Dict[Tuple[str, int], List[str]] = {}
        self.stairs_by_aisle: Dict[str, List[Tuple[int, str]]] = {}
        self.nav_spatial: List[Tuple[str, Point, Dict[str, Any]]] = []

        for node in raw.get("nodes") or []:
            nid = str(node.get("id") or "")
            if not nid:
                continue
            pos = node.get("pos")
            if not isinstance(pos, (list, tuple)) or len(pos) < 3:
                continue
            pt = (float(pos[0]), float(pos[1]), float(pos[2]))
            self.nodes[nid] = node
            if node.get("type") == "stair":
                sec = str(node.get("section") or "")
                row = node.get("row")
                aisle_id = str(node.get("aisle_id") or "")
                if sec and row is not None:
                    self.stairs_by_section_row.setdefault((sec, int(row)), []).append(nid)
                    if aisle_id:
                        key = f"{sec.upper()}:{aisle_id}"
                        self.stairs_by_aisle.setdefault(key, []).append((int(row), nid))
            if node.get("type") in self.NAV_NODE_TYPES:
                self.nav_spatial.append((nid, pt, node))

        for edge in raw.get("edges") or []:
            a = str(edge.get("from") or "")
            b = str(edge.get("to") or "")
            et = str(edge.get("type") or "")
            if not a or not b or not et:
                continue
            self.adj.setdefault(a, []).append((b, et))
            self.adj.setdefault(b, []).append((a, et))

        for key in self.stairs_by_aisle:
            self.stairs_by_aisle[key].sort(key=lambda x: x[0])

    def node_pos(self, nid: str) -> Optional[Point]:
        node = self.nodes.get(nid)
        if not node:
            return None
        pos = node.get("pos")
        if not isinstance(pos, (list, tuple)) or len(pos) < 3:
            return None
        return (float(pos[0]), float(pos[1]), float(pos[2]))

    def angle_to_dest(self, pos: Point) -> float:
        return math.atan2(pos[0] - self.bowl_cx, pos[2] - self.bowl_cz)

    def stairs_on_row(self, section: str, row: int) -> List[str]:
        return list(self.stairs_by_section_row.get((section.upper(), int(row)), []))


def load_bowl_graph(*, force_reload: bool = False) -> Optional[BowlGraph]:
    global _GRAPH
    if _GRAPH is not None and not force_reload:
        return _GRAPH
    path = graph_json_path()
    if not os.path.isfile(path):
        print(f"[bowl_route] graph not found: {path}")
        return None
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return None
        try:
            from ....bowl_connectivity_overrides import apply_overrides

            apply_overrides(raw)
        except Exception as exc:
            print(f"[bowl_route] overrides skipped: {exc}")
        _GRAPH = BowlGraph(raw)
        print(
            f"[bowl_route] loaded graph v{_GRAPH.version} "
            f"({len(_GRAPH.nodes)} nodes, {sum(len(v) for v in _GRAPH.adj.values()) // 2} edges)"
        )
        return _GRAPH
    except Exception as exc:
        print(f"[bowl_route] failed to load graph: {exc}")
        return None


def invalidate_bowl_graph_cache() -> None:
    global _GRAPH
    _GRAPH = None
