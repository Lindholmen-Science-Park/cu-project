"""Per-compose options bundle threaded through route case handlers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from .types import Vec3


@dataclass
class ComposeContext:
    """Per-call options bundle threaded through the case handlers.

    Created at the top of :meth:`RouteComposer.compose` so a single
    compose call's options propagate cleanly to every leg helper
    without polluting the public method signature with five kwargs
    each. Stays per-call (never stored on the composer) so concurrent
    composes from different threads/routes do not stomp on each
    other's state.
    """

    camera_area_costs: Optional[Dict[str, float]] = None
    sound_area_costs: Optional[Dict[str, float]] = None
    via_points: Optional[List[Vec3]] = None
    enable_corridor_routing: bool = False
    # Seat section letter for nodemap graph routing on guided routes.
    corridor_section: Optional[str] = None
    enable_shortcuts: bool = False
    # When True, the shortcut router returns the cheapest **valid** hop
    # regardless of direct walk length (prefer_shortcut semantics).
    # Vertical filters still gate validity. Only meaningful when
    # ``enable_shortcuts`` is also True.
    prefer_shortcuts: bool = False
    # When True (POI-list cache with shortcuts), always run the shortcut
    # router even when |ΔY| is below the same-tier cut and direct walking
    # succeeds — otherwise upstairs POIs never get compared to the lift.
    shortcut_eval_always: bool = False
    apply_navmesh_validated_straighten: bool = True
    is_stale: Optional[Callable[[], bool]] = None
    debug_log: bool = False
    # When False, :meth:`RouteComposer.compose` only plans pure NavMesh
    # routes on a single island — no ``NavMesh↔OSM`` hybrid legs, no
    # cross-island graph hops, and no lazy OSM graph load. Used for FP
    # ``player`` point-and-click unless bird-eye or the dev OSM overlay
    # is active.
    allow_osm_bridge: bool = True
    corridor_graph_end: Optional[Vec3] = None

    @property
    def merged_costs(self) -> Optional[Dict[str, float]]:
        """Camera + sound costs combined into one dict, or ``None``.

        ``calculate_path_points`` accepts a single ``camera_area_costs``
        kwarg; sound and crowd costs both end up in the same area-cost
        dictionary. Returning ``None`` (rather than an empty dict)
        lets the underlying call skip the cost-table build entirely.
        """
        if not self.camera_area_costs and not self.sound_area_costs:
            return None
        merged: Dict[str, float] = {}
        if self.camera_area_costs:
            merged.update(self.camera_area_costs)
        if self.sound_area_costs:
            merged.update(self.sound_area_costs)
        return merged or None

    def stale(self) -> bool:
        if self.is_stale is None:
            return False
        try:
            return bool(self.is_stale())
        except Exception:
            return False


__all__ = ["ComposeContext"]
