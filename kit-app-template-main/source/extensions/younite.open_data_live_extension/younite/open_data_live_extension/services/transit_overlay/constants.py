"""Shared constants for the live transit overlay."""

from __future__ import annotations

ROOT = "/World/TransitLiveOverlay"
DEFAULT_CENTER = (57.69924, 11.98767)  # Skandinavium anchor (see cesium-geolocation topic)
# Tight default: stadium + inner city only — widen with ``TRANSIT_LIVE_RADIUS_KM`` if needed.
DEFAULT_RADIUS_KM_VASTTRAFIK = 3.2
VASTTRAFIK_TOKEN_URL = "https://ext-api.vasttrafik.se/token"
VASTTRAFIK_PLANERA_BASE_DEFAULT = "https://ext-api.vasttrafik.se/pr/v4"

# Vehicle dimensions in cm (Omniverse 1 unit = 1 cm).
# Layout: scale = (width X, height Y, length Z); +Z is local forward at yaw 0.
BUS_SCALE_CM = (250.0, 300.0, 1000.0)   # 2.5 m wide × 3 m tall × 10 m long
TRAM_SCALE_CM = (265.0, 335.0, 3300.0)  # 2.65 m wide × 3.35 m tall × 33 m long
BUS_COLOR = (0.2, 0.45, 1.0)            # blue
TRAM_COLOR = (0.15, 0.85, 0.35)         # green

BUS_MODEL_RELATIVE_PATH = "Assets/Bus/bus_edited.usd"
TRAM_MODEL_RELATIVE_PATH = "Assets/Tram/tram.usd"
BUS_MODEL_YAW_BIAS_DEG = -90.0
TRAM_MODEL_YAW_BIAS_DEG = 0.0
TRAM_MODEL_SCALE_COMP = (0.068785699, 0.052383697, 0.147449638)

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
