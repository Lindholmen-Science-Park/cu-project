"""CRS name aliases for APIs and EU deliverables."""
from __future__ import annotations

# Keys are normalized (lower, no spaces). Values are EPSG codes.
CRS_ALIASES: dict[str, str] = {
    # WGS 84 — Google Maps, OSM, most REST APIs (lat/lon)
    "wgs84": "EPSG:4326",
    "wgs-84": "EPSG:4326",
    "epsg:4326": "EPSG:4326",
    "crs84": "EPSG:4326",
    "google": "EPSG:4326",
    "googlemaps": "EPSG:4326",
    "latlon": "EPSG:4326",
    # Web Mercator — some map tile / slippy-map endpoints
    "webmercator": "EPSG:3857",
    "epsg:3857": "EPSG:3857",
    "3857": "EPSG:3857",
    # Sweden — city tiles (CBO)
    "sweref991200": "EPSG:5845",
    "sweref99_12_00": "EPSG:5845",
    "sweref9912": "EPSG:3006",
    "epsg:3006": "EPSG:3006",
    "epsg:5845": "EPSG:5845",
    "3006": "EPSG:3006",
    "5845": "EPSG:5845",
    # EU / neighbour grids (examples for future municipal feeds)
    "etrs89utm32n": "EPSG:25832",
    "epsg:25832": "EPSG:25832",
    "etrs89utm33n": "EPSG:25833",
    "epsg:25833": "EPSG:25833",
    "lambert93": "EPSG:2154",
    "epsg:2154": "EPSG:2154",
    "etrs89laea": "EPSG:3035",
    "epsg:3035": "EPSG:3035",
    "tm35fin": "EPSG:3067",
    "epsg:3067": "EPSG:3067",
}

DEFAULT_AXIS_ORDER: dict[str, str] = {
    "EPSG:4326": "lonLatHeight",
    "EPSG:3857": "eastNorthUp",
    "EPSG:3006": "eastNorthUp",
    "EPSG:5845": "eastNorthUp",
    "EPSG:25832": "eastNorthUp",
    "EPSG:25833": "eastNorthUp",
    "EPSG:2154": "eastNorthUp",
    "EPSG:3035": "eastNorthUp",
    "EPSG:3067": "eastNorthUp",
}
