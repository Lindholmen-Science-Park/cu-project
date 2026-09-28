"""Shared constants for the live transit overlay."""

from __future__ import annotations

ROOT = "/World/TransitLiveOverlay"
DEFAULT_CENTER = (57.69924, 11.98767)  # Skandinavium anchor (see cesium-geolocation topic)
# Tight default: stadium + inner city only — widen with ``TRANSIT_LIVE_RADIUS_KM`` if needed.
DEFAULT_RADIUS_KM_VASTTRAFIK = 3.2
VASTTRAFIK_TOKEN_URL = "https://ext-api.vasttrafik.se/token"
VASTTRAFIK_PLANERA_BASE_DEFAULT = "https://ext-api.vasttrafik.se/pr/v4"

# Vehicle dimensions in stage metres (cube fallback).
# Layout: scale = (width X, height Y, length Z); +Z is local forward at yaw 0.
BUS_SCALE_M = (2.50, 3.00, 10.0)   # 2.5 m wide × 3 m tall × 10 m long
TRAM_SCALE_M = (2.65, 3.35, 33.0)  # 2.65 m wide × 3.35 m tall × 33 m long
BUS_COLOR = (0.2, 0.45, 1.0)            # blue
TRAM_COLOR = (0.15, 0.85, 0.35)         # green

BUS_MODEL_RELATIVE_PATH = "Assets/Bus/bus_edited.usd"
TRAM_MODEL_RELATIVE_PATH = "Assets/Tram/tram.usd"
BUS_MODEL_YAW_BIAS_DEG = -90.0
TRAM_MODEL_YAW_BIAS_DEG = 0.0
TRAM_MODEL_SCALE_COMP = (0.068785699, 0.052383697, 0.147449638)
# Bus/tram USDs were authored for the cm stage (mesh metres × parent scale 100).
# On metre ``main_scene`` that reads as ~100× world size unless we resolve units.
MODEL_CM_TO_M = 0.01

DEFAULT_TRAM_ROUTE_IDS_GOTHENBURG = frozenset(
    {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "13"}
)
TRAM_TRANSPORT_MODE_HINTS = (
    "tram",
    "spårvagn",
    "sparvagn",
    "light_rail",
    "lightrail",
    "streetcar",
)

PAYLOAD_ORCHESTRATOR_SOURCE = "transit_live_overlay"
