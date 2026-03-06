"""Graph-based shortest-path service over the OSM road network."""

import heapq
import json
import math
from pathlib import Path
from typing import Optional


class OsmGraphService:
    """Load the pre-built OSM graph and run Dijkstra queries on it."""

    DEFAULT_WALK_SPEED_M_PER_S = 1.3

    def __init__(self):
        self._nodes: dict[str, list[float]] = {}      # id -> [x, y, z]
        self._adj: dict[str, list[list]] = {}          # id -> [[neighbour, dist_cm], ...]
        self._loaded = False

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def load(self, graph_path: str | None = None) -> bool:
        """Load *gothenburg_graph.json*. Auto-discovers it when *graph_path* is None."""
        if graph_path is None:
            graph_path = self._discover_graph_path()
        if graph_path is None:
            print("[OSM Graph] Could not locate gothenburg_graph.json")
            return False

        with open(graph_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self._nodes = data["nodes"]
        self._adj = data["adjacency"]
        self._loaded = True
        print(f"[OSM Graph] Loaded {len(self._nodes)} nodes, "
              f"{sum(len(v) for v in self._adj.values()) // 2} edges")
        return True

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def nearest_node(self, x: float, z: float) -> Optional[str]:
        """Return the graph node id closest to scene coords *(x, z)*."""
        if not self._loaded:
            return None
        best_id = None
        best_d2 = float("inf")
        for nid, coords in self._nodes.items():
            dx = coords[0] - x
            dz = coords[2] - z
            d2 = dx * dx + dz * dz
            if d2 < best_d2:
                best_d2 = d2
                best_id = nid
        return best_id

    def node_coords(self, nid: str) -> Optional[tuple[float, float, float]]:
        c = self._nodes.get(nid)
        return tuple(c) if c else None

    def shortest_path(
        self, start_id: str, end_id: str
    ) -> tuple[list[str], float]:
        """Dijkstra. Returns *(node_ids, total_distance_cm)*. Empty list on failure."""
        if not self._loaded or start_id not in self._adj or end_id not in self._adj:
            return [], 0.0

        dist: dict[str, float] = {start_id: 0.0}
        prev: dict[str, str] = {}
        pq = [(0.0, start_id)]

        while pq:
            d, u = heapq.heappop(pq)
            if u == end_id:
                break
            if d > dist.get(u, float("inf")):
                continue
            for nb, w in self._adj.get(u, []):
                nd = d + w
                if nd < dist.get(nb, float("inf")):
                    dist[nb] = nd
                    prev[nb] = u
                    heapq.heappush(pq, (nd, nb))

        if end_id not in prev and end_id != start_id:
            return [], 0.0

        path: list[str] = []
        cur = end_id
        while cur in prev:
            path.append(cur)
            cur = prev[cur]
        path.append(start_id)
        path.reverse()

        return path, dist.get(end_id, 0.0)

    def path_to_coords(self, path: list[str]) -> list[tuple[float, float, float]]:
        """Convert a list of node ids to scene coordinates."""
        return [tuple(self._nodes[nid]) for nid in path if nid in self._nodes]

    def estimate_walk_time(self, distance_cm: float) -> float:
        """Return estimated walk time in seconds."""
        distance_m = distance_cm / 100.0
        return distance_m / self.DEFAULT_WALK_SPEED_M_PER_S

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    @staticmethod
    def _discover_graph_path() -> Optional[str]:
        probe = Path(__file__).resolve()
        for _ in range(10):
            candidate = probe / "source" / "data" / "osm" / "gothenburg_graph.json"
            if candidate.is_file():
                return str(candidate)
            if probe.name == "kit-app-template-main":
                candidate = probe / "source" / "data" / "osm" / "gothenburg_graph.json"
                if candidate.is_file():
                    return str(candidate)
            parent = probe.parent
            if parent == probe:
                break
            probe = parent
        return None
