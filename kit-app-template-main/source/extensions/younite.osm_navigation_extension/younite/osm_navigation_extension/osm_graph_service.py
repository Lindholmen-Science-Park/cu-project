"""Graph-based shortest-path service over the OSM road network."""

import heapq
import json
import math
from collections import deque
from pathlib import Path
from typing import Optional


class OsmGraphService:
    """Load the pre-built OSM graph and run Dijkstra queries on it."""

    DEFAULT_WALK_SPEED_M_PER_S = 1.3

    def __init__(self):
        self._nodes: dict[str, list[float]] = {}      # id -> [x, y, z]
        self._adj: dict[str, list[list]] = {}          # id -> [[neighbour, dist_cm], ...]
        # Connected-component bookkeeping. The source OSM data has
        # small isolated sub-graphs (a lone footpath inside a park,
        # an unlinked parking aisle, etc.) that break routing when
        # ``nearest_node`` happens to pick one. We label every node
        # with a component id and expose ``main_component_id`` so
        # callers can restrict ``nearest_node`` lookups to the
        # largest connected component as a fallback.
        self._components: dict[str, int] = {}
        self._main_component_id: Optional[int] = None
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
        self._label_components()
        main_size = sum(1 for c in self._components.values()
                        if c == self._main_component_id)
        total_components = (
            max(self._components.values()) + 1 if self._components else 0
        )
        print(f"[OSM Graph] Loaded {len(self._nodes)} nodes, "
              f"{sum(len(v) for v in self._adj.values()) // 2} edges, "
              f"{total_components} components (main={main_size} nodes)")
        return True

    def _label_components(self) -> None:
        """BFS-flood-fill every node with a connected-component id.

        After labelling, ``_main_component_id`` is the id of the
        largest component — used as the routing fallback when the
        literal nearest node sits on an isolated sub-graph.
        """
        self._components = {}
        comp_sizes: list[int] = []
        current_id = 0
        for start in self._nodes.keys():
            if start in self._components:
                continue
            # BFS from start
            size = 0
            queue = deque([start])
            self._components[start] = current_id
            while queue:
                u = queue.popleft()
                size += 1
                for nb, _ in self._adj.get(u, []):
                    if nb not in self._components and nb in self._nodes:
                        self._components[nb] = current_id
                        queue.append(nb)
            comp_sizes.append(size)
            current_id += 1
        if comp_sizes:
            self._main_component_id = max(
                range(len(comp_sizes)), key=lambda i: comp_sizes[i]
            )
        else:
            self._main_component_id = None

    @property
    def main_component_id(self) -> Optional[int]:
        return self._main_component_id

    def component_of(self, nid: str) -> Optional[int]:
        return self._components.get(nid)

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def nearest_node(
        self,
        x: float,
        z: float,
        *,
        component: Optional[int] = None,
    ) -> Optional[str]:
        """Return the graph node id closest to scene coords *(x, z)*.

        When ``component`` is given, only nodes belonging to that
        connected component are considered — use
        ``self.main_component_id`` as a disconnection-safe fallback.
        """
        if not self._loaded:
            return None
        best_id = None
        best_d2 = float("inf")
        for nid, coords in self._nodes.items():
            if component is not None and self._components.get(nid) != component:
                continue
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
