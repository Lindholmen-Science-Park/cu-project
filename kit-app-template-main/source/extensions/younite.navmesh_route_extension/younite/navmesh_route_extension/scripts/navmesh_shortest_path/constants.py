"""
Tunables for NavMesh path visualization, route-end flag, smoothing, and straightening.

Stage units are metres (`main_scene` metersPerUnit = 1).
"""

# Path curve / waypoint group defaults (legacy API compat)
PATH_PRIM = "/World/ShortestPathCurve"
CURVE_WIDTH = 0.10

# Sphere waypoint visualization
SPHERE_RADIUS = 0.08
SPHERE_SPACING = 2.0
SPHERE_Y_OFFSET = 0.30
# Trail colors. NavMesh keeps the original green. The street matches the
# cyan OSM route line. The bridge is amber so the handover reads at a glance.
SPHERE_COLOR = (0.15, 0.95, 0.1)
SPHERE_COLOR_NAVMESH = SPHERE_COLOR
SPHERE_COLOR_BRIDGE = (1.0, 0.55, 0.08)
SPHERE_COLOR_STREET = (0.0, 0.95, 0.95)
SPHERE_EMISSIVE_INTENSITY = 4.0

# Casual point-and-click endpoint ping (three concentric rings, shared scale)
PING_RING_XFORM = "ping_rings"
PING_RING_INNER_PRIM = "ping_ring_inner"
PING_RING_MID_PRIM = "ping_ring_mid"
PING_RING_OUTER_PRIM = "ping_ring_outer"
PING_RING_MAT = "PingRingMat"
PING_APPEAR_S = 0.20
PING_PULSE_S = 1.65
PING_BURST_S = 1.85
PING_BURST_FADE_START = 0.55
PING_RING_MIN_SCALE = 1.05
PING_RING_END_SCALE = 2.5
# Radii as fractions of a shared unit (gaps are unused bands).
PING_INNER_R0 = 0.22
PING_INNER_R1 = 0.42
PING_MID_R0 = 0.70
PING_MID_R1 = 1.00
PING_OUTER_R0 = 1.22
PING_OUTER_R1 = 1.50
# Height steps (m) above the ping origin — inner lowest, outer highest.
PING_INNER_Y_M = 0.0
PING_MID_Y_M = 0.12
PING_OUTER_Y_M = 0.26
PING_RING_HEIGHT_M = 0.01
# Same lime as InteractionMarkerService _GLOW_COLOR. Intensity is OmniEmissive
# emission_intensity (self-lit; not a UsdPreviewSurface diffuse bake).
PING_COLOR = (0.3, 1.0, 0.0)
PING_EMISSIVE_INTENSITY = 8.0

# PreviewSurface fallback when ``flag.usd`` cannot be referenced (no MDL)
FLAG_FALLBACK_PREVIEW_DIFFUSE = (0.78, 0.82, 0.85)

# End-of-route marker (Kit viewport only; not bird-eye SVG)
ROUTE_END_FLAG_PRIM = "route_end_flag"
ROUTE_FLAG_MAT = "route_flag_mat"
ROUTE_END_FLAG_PLACEHOLDER_PRIM = "route_end_flag_placeholder"
ROUTE_END_FLAG_BAKED_PRIM_LEGACY = "route_end_flag_baked"
ROUTE_END_BEACON_PRIM = "route_end_beacon"

_FLAG_ASSET_PRIM = "/World"
# Scaled visual height (uniform scale = TARGET / native bbox Y). Do not increase this to “raise” the flag.
FLAG_ROUTE_END_TARGET_HEIGHT_M = 1.0
# World-space: top of flag ≈ anchor.y + this (m). Base Y = anchor.y + TOP − TARGET (asset origin at base).
FLAG_ROUTE_END_TOP_ABOVE_ANCHOR_M = 2.0
FLAG_ROUTE_END_ROT_X_DEG = 0.0
FLAG_ROUTE_END_YAW_OFFSET_DEG = 180.0
FLAG_ROUTE_END_OFFSET_M = 0.35

ROUTE_FLAG_FILENAMES = ("flag.usd", "flag.usdc")

# Laplacian smoothing (XZ only)
PATH_SMOOTH_ALPHA = 0.5
PATH_SMOOTH_ITERATIONS = 3
PATH_SMOOTH_MIN_POINTS = 4

# NavMesh-validated straightening
STRAIGHTEN_LENGTH_RATIO = 1.10
STRAIGHTEN_TIME_BUDGET_SEC = 0.15
PATHFIND_FAST_REJECT_XZ_M = 4.0
# Casual point-and-click: hit must lie on walkable NavMesh within this 3D
# distance (metres). Rejects wall/counter collider hits whose closest walkable
# point is on the floor below (same XZ, large Y delta). Keep aligned with
# route_composer ``NAVMESH_TOLERANCE_M``.
PATHFIND_CLICK_ON_MESH_M = 0.50
STRAIGHTEN_SNAP_TOLERANCE_M = 0.50
