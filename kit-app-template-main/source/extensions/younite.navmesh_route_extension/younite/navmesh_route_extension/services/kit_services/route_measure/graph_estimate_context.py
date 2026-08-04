"""Session context for bulk corridor-graph distance estimates."""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..waypoint_router.ring_navmesh import nearest_index

from .constants import DEFAULT_WALK_SPEED_M_PER_S
from .corridor_graph_constants import Point
from .corridor_map_loader import load_corridor_map


class GraphEstimateContext:
    """Session bundle for bulk POI list graph estimates."""

    __slots__ = (
        "player_pos",
        "player_ring_idx",
        "ring",
        "all_wps",
        "pois",
        "sections",
        "speed_m_per_s",
    )

    def __init__(
        self,
        *,
        player_pos: Point,
        player_ring_idx: int,
        ring: list,
        all_wps: Dict[str, Point],
        pois: Dict[str, Any],
        sections: Dict[str, Any],
        speed_m_per_s: float,
    ) -> None:
        self.player_pos = player_pos
        self.player_ring_idx = player_ring_idx
        self.ring = ring
        self.all_wps = all_wps
        self.pois = pois
        self.sections = sections
        self.speed_m_per_s = speed_m_per_s


def prepare_graph_context(
    stage,
    player_pos: Point,
    *,
    speed_m_per_s: float = DEFAULT_WALK_SPEED_M_PER_S,
    data_dir: Optional[str] = None,
) -> Optional[GraphEstimateContext]:
    if stage is None:
        return None
    from ..waypoint_router.cache import build_caches, get_all_waypoints, get_ring

    build_caches(stage)
    ring = get_ring()
    all_wps = get_all_waypoints() or {}
    if not ring or len(ring) < 2:
        return None

    cmap = load_corridor_map(data_dir)
    graph = cmap.get("graph") if isinstance(cmap.get("graph"), dict) else {}
    ring_meta = graph.get("ring") if isinstance(graph.get("ring"), dict) else {}
    sections = ring_meta.get("sections") if isinstance(ring_meta.get("sections"), dict) else {}
    pois = cmap.get("pois") if isinstance(cmap.get("pois"), dict) else {}

    return GraphEstimateContext(
        player_pos=player_pos,
        player_ring_idx=nearest_index(ring, player_pos),
        ring=ring,
        all_wps=all_wps,
        pois=pois,
        sections=sections,
        speed_m_per_s=float(speed_m_per_s),
    )
