"""Unified navigation graph routing."""

from .loader import (
    NavGraph,
    graph_json_path,
    invalidate_navigation_graph_cache,
    load_navigation_graph,
    save_navigation_graph,
)
from .graph_route import plan_route_vias, try_plan_unified_vias
from .nodemap_attach import attach_goal, attach_start
from .nodemap_route import NodemapRoute, plan_nodemap_route
from .graph_scan import iter_magnet_nodes, iter_main_entrances, iter_outside_nodes
from .via_utils import (
    VIA_POINT_REACHED_CM,
    dist_3d,
    dist_xz,
    prune_passed_via_points,
)
from .planner import (
    PlannerPreferences,
    astar,
    navigation_graph_enabled,
    plan_graph_path_ids,
    plan_graph_route,
)
from .spatial_index import nearest_nodes, seat_id_to_bowl_node_id

__all__ = [
    "NavGraph",
    "NodemapRoute",
    "PlannerPreferences",
    "VIA_POINT_REACHED_CM",
    "astar",
    "attach_goal",
    "attach_start",
    "dist_3d",
    "dist_xz",
    "graph_json_path",
    "invalidate_navigation_graph_cache",
    "iter_magnet_nodes",
    "iter_main_entrances",
    "iter_outside_nodes",
    "load_navigation_graph",
    "navigation_graph_enabled",
    "nearest_nodes",
    "plan_graph_path_ids",
    "plan_graph_route",
    "plan_nodemap_route",
    "plan_route_vias",
    "prune_passed_via_points",
    "save_navigation_graph",
    "seat_id_to_bowl_node_id",
    "try_plan_unified_vias",
]
