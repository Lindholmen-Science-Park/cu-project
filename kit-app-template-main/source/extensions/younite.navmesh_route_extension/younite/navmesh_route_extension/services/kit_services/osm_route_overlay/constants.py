"""Tuning knobs and USD paths for the dev OSM route overlay."""

from typing import Set

from ..route_composer.types import OSM_SEGMENT_SPEED as OSM_ROUTE_WALK_SPEED

OSM_ROADS_PRIM = "/World/OSM_Roads"
OVERLAY_ROOT = "/World/OsmRouteDevOverlay"
OVERLAY_MESH_PATH = f"{OVERLAY_ROOT}/Walking"
OVERLAY_MATERIAL_PATH = f"{OVERLAY_ROOT}/Looks/RouteMaterial"
OVERLAY_SHADER_PATH = f"{OVERLAY_MATERIAL_PATH}/Shader"

VISUAL_EDGE_CLASSES: Set[str] = {
    "pedestrian",
    "steps",
    "residential",
    "arterial",
    "service",
}

OVERLAY_HOVER_M = 0.35
# Street-wide click strip. The quad is the PhysX target, so this is what
# makes a route easier to hit than the old 1.10 m ribbon.
OVERLAY_WIDTH_M = 4.0
OVERLAY_COLOR = (0.32, 0.62, 0.95)
OVERLAY_OPACITY = 0.22
OVERLAY_EMISSIVE_GAIN = 0.06
OVERLAY_ROUGHNESS = 0.18

# Kept for the dev "Force OSM snap" mental model. Click handling does not
# use it: a miss must not snap to the nearest road (arena gap rays).
SNAP_PROXIMITY_M = 0.90
AT_JUNCTION_RADIUS_M = 2.0
NEAR_ROUTE_RADIUS_M = 2.50
MAX_AUTO_ADVANCE_HOPS = 64
