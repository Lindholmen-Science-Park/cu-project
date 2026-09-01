"""Session context for bulk navigation-graph distance estimates."""

from __future__ import annotations

from typing import Optional

from .constants import DEFAULT_WALK_SPEED_M_PER_S
from .corridor_graph_constants import Point


class GraphEstimateContext:
    """Session bundle for bulk POI list graph estimates."""

    __slots__ = (
        "player_pos",
        "speed_m_per_s",
    )

    def __init__(
        self,
        *,
        player_pos: Point,
        speed_m_per_s: float,
    ) -> None:
        self.player_pos = player_pos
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
    return GraphEstimateContext(
        player_pos=player_pos,
        speed_m_per_s=float(speed_m_per_s),
    )
