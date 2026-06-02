"""Tuning constants for shortcut hop cost and elevator vertical filters."""

# Travel-time budget mapped onto Dijkstra "distance" units (cm) so a
# shortcut hop competes with raw walking length on the same scale.
DEFAULT_WALK_CM_PER_SEC = 130.0

# Reject elevator exits that are clearly the wrong vertical move (e.g.
# ride section-A lift down to basement then walk back up past the start
# to a same-tier seat).  Stage units = cm.
ELEVATOR_GOAL_DY_CM = 80.0
# Wrong-way vs **start** (rode opposite to net goal vs player).
ELEVATOR_BACKTRACK_DY_CM = 450.0
# For small |start→end| vertical span: reject exits far below/above *both*
# endpoints (e.g. basement when start and seat are both concourse).
ELEVATOR_SAME_BAND_SPAN_CM = 900.0
ELEVATOR_BASEMENT_DIP_BELOW_LOW_CM = 280.0
# For non-section destinations (POIs, generic positions): "destination
# must be on this floor" threshold used in prefer mode.
ELEVATOR_EXIT_TO_DEST_MAX_CM = 100.0

# Optional margin allowing the lift to beat direct walking by this
# fraction. Default 0.0 → strict shortest.
SHORTCUT_SLACK_FRACTION = 0.0

# After corridor-map graph picks a winning hop, compose verifies that single
# plan has walkable NavMesh approach/exit legs before drawing polylines.
MAX_SHORTCUT_GRAPH_NAVMESH_CONFIRMS = 1

NEAR_SHORTCUT_NODE_XZ_CM = 2500.0
# Stacked lift nodes share XZ; only treat as "beside the door" when Y matches too.
NEAR_SHORTCUT_NODE_Y_CM = 250.0
# Board at the landing on your floor; exit at the landing on the destination floor.
SHORTCUT_FLOOR_MATCH_CM = 250.0
# When |start→end| Y exceeds this, the corridor-map via-chain baseline is
# flattened onto the ring and understates real walk cost — compare hops against
# max(baseline, direct NavMesh) so lifts can win cross-floor POI/seat routes.
CROSS_FLOOR_COMPARE_DY_CM = 350.0
# When player or destination is within this XZ distance of a shortcut node,
# hop ranking uses straight XZ instead of the corridor ring (avoids routing
# "around the ring" when already standing at the lift door).

LOG_PREFIX = "[shortcut_router]"
