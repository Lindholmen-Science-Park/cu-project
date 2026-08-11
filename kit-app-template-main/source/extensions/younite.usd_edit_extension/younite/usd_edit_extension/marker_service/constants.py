"""Shared constants for marker edit visualization."""

MARKER_DOTS_ROOT = "/World/MarkerEditDots"
DIRECTION_LINE_PATH = "/World/MarkerDirectionLine"
PROTO_NORMAL_PATH = f"{MARKER_DOTS_ROOT}/Prototypes/NormalDot"
PROTO_SELECTED_PATH = f"{MARKER_DOTS_ROOT}/Prototypes/SelectedDot"
MATERIAL_NORMAL_PATH = f"{MARKER_DOTS_ROOT}/Prototypes/NormalMat"
MATERIAL_SELECTED_PATH = f"{MARKER_DOTS_ROOT}/Prototypes/SelectedMat"
INSTANCER_PATH = f"{MARKER_DOTS_ROOT}/Instancer"

DOT_RADIUS_NORMAL = 5.0
DOT_RADIUS_SELECTED = 7.0
COLOR_NORMAL = (0.2, 0.9, 0.3)
COLOR_SELECTED = (1.0, 0.2, 0.2)

# CMS rich-media anchors (no longer iconGroup rows in engine.json after CMS split).
RICH_MEDIA_ANCHOR_PATTERNS = (
    "spatial_sound_*",
    "video_360_*",
    "ipad",
)
