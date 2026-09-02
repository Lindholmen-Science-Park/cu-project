"""Fast player→POI distance/time from navigation_graph.json.

Public API facade — import from this module to preserve existing call sites.
"""

from __future__ import annotations

from .corridor_graph_constants import (
    COMPARE_LOG_PREFIX,
    POI_LIST_TYPES,
    POI_NAV_ROUTE_IDS,
    Point,
)
from .corridor_via_utils import (
    corridor_anchor_ys_from_vias,
    corridor_branch_anchor_ys,
    corridor_branch_join_dest,
    corridor_lift_join_dest,
    corridor_ring_anchor_ys,
    estimate_ring_join_baseline_cm,
    split_corridor_vias_ring_branch,
)
from .graph_compare_logging import (
    log_graph_vs_navmesh_comparison,
    log_seat_shortcut_comparison,
)
from .graph_estimate_context import GraphEstimateContext, prepare_graph_context
from .graph_estimators import (
    apply_graph_estimate_to_entry,
    estimate_graph_corridor_chain_cm,
    estimate_graph_for_positions,
    estimate_graph_to_poi,
    estimate_graph_to_seat,
    estimate_graph_walk_leg_cm,
    make_graph_walk_len_fn,
    prim_xform_id,
)
from .graph_navmesh_probe import (
    active_navmesh_mode,
    active_navmesh_override,
    composer_same_tier_skip,
    is_wheelchair_mode,
    navmesh_walk_len_cm,
    probe_shortcut_evaluation,
)
from .shortcuts_hop_cost import min_shortcut_hop_walk_cm

# Backward-compatible private aliases used by sibling modules.
_active_navmesh_override = active_navmesh_override
_active_navmesh_mode = active_navmesh_mode
_navmesh_walk_len_cm = navmesh_walk_len_cm
_min_shortcut_hop_walk_cm = min_shortcut_hop_walk_cm

__all__ = [
    "COMPARE_LOG_PREFIX",
    "GraphEstimateContext",
    "POI_LIST_TYPES",
    "POI_NAV_ROUTE_IDS",
    "Point",
    "apply_graph_estimate_to_entry",
    "corridor_anchor_ys_from_vias",
    "corridor_branch_anchor_ys",
    "corridor_branch_join_dest",
    "corridor_lift_join_dest",
    "corridor_ring_anchor_ys",
    "estimate_graph_corridor_chain_cm",
    "estimate_graph_for_positions",
    "estimate_graph_to_poi",
    "estimate_graph_to_seat",
    "estimate_graph_walk_leg_cm",
    "estimate_ring_join_baseline_cm",
    "is_wheelchair_mode",
    "log_graph_vs_navmesh_comparison",
    "log_seat_shortcut_comparison",
    "make_graph_walk_len_fn",
    "min_shortcut_hop_walk_cm",
    "prepare_graph_context",
    "prim_xform_id",
    "probe_shortcut_evaluation",
    "split_corridor_vias_ring_branch",
    # Private aliases kept for internal imports.
    "_active_navmesh_mode",
    "_active_navmesh_override",
    "_min_shortcut_hop_walk_cm",
    "_navmesh_walk_len_cm",
]
