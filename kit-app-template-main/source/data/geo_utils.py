"""
Geo-referencing utilities for converting lat/lon coordinates to scene coordinates.

Reference point: Skandinavium
- Lat₀ = 57.6993°
- Lon₀ = 11.9877°
- Scene origin (0, 0, 0) corresponds to Skandinavium

Coordinate system:
- +X = East
- +Z = South (so North is -Z)
- +Y = Up
- 1 unit = 1 cm (metersPerUnit = 0.01)
"""

import math

# Reference point (Skandinavium)
LAT_REF = 57.6993  # degrees
LON_REF = 11.9877  # degrees

# Earth radius in meters
EARTH_RADIUS_M = 6_378_137.0

# Scene origin offset (Skandinavium position in scene)
# From main_scene.usda: Skandinavium is at approximately (-4194.92, -1103.15, -5580.08)
# But user says Skandinavium is at 0,0,0, so we'll use that as reference
SCENE_ORIGIN_X = 0.0
SCENE_ORIGIN_Y = 0.0
SCENE_ORIGIN_Z = 0.0


def dms_to_decimal(degrees: int, minutes: int, seconds: float, direction: str = "") -> float:
    """
    Convert Degrees, Minutes, Seconds (DMS) to Decimal Degrees (DD).
    
    Args:
        degrees: Degrees component
        minutes: Minutes component
        seconds: Seconds component (can be float)
        direction: "N", "S", "E", "W" (optional, for lat/lon sign)
    
    Returns:
        Decimal degrees value
    
    Examples:
        dms_to_decimal(57, 41, 29.39, "N") -> 57.6914972...
        dms_to_decimal(11, 58, 28.79, "E") -> 11.9746638...
    """
    decimal = degrees + (minutes / 60.0) + (seconds / 3600.0)
    
    # Apply direction sign (S and W are negative)
    if direction.upper() in ("S", "W"):
        decimal = -decimal
    
    return decimal


def lat_lon_to_scene_coords(lat: float, lon: float, height: float = 0.0) -> tuple[float, float, float]:
    """
    Convert latitude/longitude coordinates to scene coordinates.
    
    Args:
        lat: Latitude in degrees
        lon: Longitude in degrees
        height: Height above ground in meters (default: 0)
    
    Returns:
        Tuple of (X, Y, Z) scene coordinates in cm
    """
    # Convert to radians
    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    lat_ref_rad = math.radians(LAT_REF)
    lon_ref_rad = math.radians(LON_REF)
    
    # Calculate deltas
    delta_lat = lat - LAT_REF
    delta_lon = lon - LON_REF
    
    # Convert deltas to radians
    delta_lat_rad = math.radians(delta_lat)
    delta_lon_rad = math.radians(delta_lon)
    
    # Calculate north and east offsets in meters
    north_m = delta_lat_rad * EARTH_RADIUS_M
    east_m = delta_lon_rad * EARTH_RADIUS_M * math.cos(lat_ref_rad)
    
    # Convert to centimeters (1 unit = 1 cm)
    north_cm = north_m * 100.0
    east_cm = east_m * 100.0
    height_cm = height * 100.0
    
    # Map to scene coordinates
    # +X = East, +Z = South (so North is -Z)
    X = SCENE_ORIGIN_X + east_cm
    Z = SCENE_ORIGIN_Z - north_cm  # Negative because north is -Z
    Y = SCENE_ORIGIN_Y + height_cm
    
    return (X, Y, Z)


def scene_coords_to_lat_lon(x: float, y: float, z: float) -> tuple[float, float]:
    """
    Convert scene coordinates back to latitude/longitude.
    
    Args:
        x: X coordinate in cm (East)
        y: Y coordinate in cm (Up, ignored)
        z: Z coordinate in cm (South)
    
    Returns:
        Tuple of (lat, lon) in degrees
    """
    # Convert from cm to meters
    east_m = (x - SCENE_ORIGIN_X) / 100.0
    north_m = -(z - SCENE_ORIGIN_Z) / 100.0  # Negative because north is -Z
    
    # Convert to radians
    lat_ref_rad = math.radians(LAT_REF)
    
    # Calculate deltas
    delta_lat_rad = north_m / EARTH_RADIUS_M
    delta_lon_rad = east_m / (EARTH_RADIUS_M * math.cos(lat_ref_rad))
    
    # Convert to degrees
    lat = LAT_REF + math.degrees(delta_lat_rad)
    lon = LON_REF + math.degrees(delta_lon_rad)
    
    return (lat, lon)


def get_bounding_box_10km() -> tuple[float, float, float, float]:
    """
    Get bounding box coordinates for a 10 km x 10 km area centered on Skandinavium.
    
    Returns:
        Tuple of (min_x, max_x, min_z, max_z) in cm
    """
    # 10 km = 10,000 m = 1,000,000 cm
    half_size_cm = 500_000.0  # 5 km in each direction
    
    min_x = SCENE_ORIGIN_X - half_size_cm
    max_x = SCENE_ORIGIN_X + half_size_cm
    min_z = SCENE_ORIGIN_Z - half_size_cm
    max_z = SCENE_ORIGIN_Z + half_size_cm
    
    return (min_x, max_x, min_z, max_z)


# Example POI coordinates
POI_SKANDINAVIUM = {
    "name": "Skandinavium",
    "lat": 57.6993,
    "lon": 11.9877,
    "description": "Indoor arena in Gothenburg"
}

POI_GOTHIA_TOWERS = {
    "name": "Gothia Towers",
    "lat": 57.6974794,
    "lon": 11.9890508,
    "description": "Landmark hotel complex"
}

# Example: Converting DMS to Decimal Degrees
# Latitude: 57° 41' 29.39" N -> dms_to_decimal(57, 41, 29.39, "N") = 57.6914972...
# Longitude: 11° 58' 28.79" E -> dms_to_decimal(11, 58, 28.79, "E") = 11.9746638...


