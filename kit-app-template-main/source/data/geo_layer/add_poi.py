"""
Helper script to create Points of Interest (POIs) as separate USD files.

Usage:
    python add_poi.py --name "Location Name" --lat 57.6993 --lon 11.9877 [--height 0] [--description "Description"] [--output-dir .]
"""

import argparse
import sys
import os
from pathlib import Path

# Add parent directory to path to import geo_utils
sys.path.insert(0, str(Path(__file__).parent.parent))
from geo_utils import lat_lon_to_scene_coords


def sanitize_name(name: str) -> str:
    """Sanitize name for USD prim (remove spaces, special chars)."""
    return name.replace(" ", "").replace("-", "").replace(".", "").replace("_", "")


def generate_poi_usda(name: str, lat: float, lon: float, height: float = 0.0, description: str = "") -> str:
    """
    Generate USD file content for a POI.
    
    Args:
        name: POI name
        lat: Latitude in degrees
        lon: Longitude in degrees
        height: Height above ground in meters
        description: Description text
    
    Returns:
        USD file content string
    """
    sanitized_name = sanitize_name(name)
    
    # Calculate scene coordinates
    x, y, z = lat_lon_to_scene_coords(lat, lon, height)
    
    # Generate USD file content
    usda_content = f'''#usda 1.0
(
    defaultPrim = "{sanitized_name}"
    metersPerUnit = 0.01
    upAxis = "Y"
)

def Xform "{sanitized_name}" (
    customData = {{
        string geo:lat = "{lat}"
        string geo:lon = "{lon}"
        string geo:name = "{name}"
        string geo:description = "{description}"
    }}
)
{{
    # Scene coordinates: X={x:.2f}, Y={y:.2f}, Z={z:.2f}
    double3 xformOp:translate = ({x:.2f}, {y:.2f}, {z:.2f})
    uniform token[] xformOpOrder = ["xformOp:translate"]
    
    # Visual marker for POI
    def Sphere "Marker"
    {{
        double radius = 500  # 5 meters radius
        color3f[] primvars:displayColor = [(0.8, 0.8, 0.2)]  # Yellow
    }}
}}
'''
    return usda_content


def generate_geo_layer_reference(name: str) -> str:
    """
    Generate the reference code to add to geo_layer.usda.
    
    Args:
        name: POI name (sanitized)
    
    Returns:
        Reference code string
    """
    sanitized_name = sanitize_name(name)
    filename = f"{sanitized_name.lower()}_geo.usda"
    
    reference_code = f'''        # {name}
        def "{sanitized_name}" (
            prepend references = @{filename}@
        )
        {{
        }}
'''
    return reference_code


def main():
    parser = argparse.ArgumentParser(description="Create a POI USD file")
    parser.add_argument("--name", required=True, help="POI name")
    parser.add_argument("--lat", type=float, required=True, help="Latitude in degrees")
    parser.add_argument("--lon", type=float, required=True, help="Longitude in degrees")
    parser.add_argument("--height", type=float, default=0.0, help="Height above ground in meters (default: 0)")
    parser.add_argument("--description", default="", help="Description text")
    parser.add_argument("--output-dir", default=".", help="Output directory for the POI file (default: current directory)")
    
    args = parser.parse_args()
    
    # Generate POI USD file content
    poi_content = generate_poi_usda(args.name, args.lat, args.lon, args.height, args.description)
    
    # Generate filename
    sanitized_name = sanitize_name(args.name)
    filename = f"{sanitized_name.lower()}_geo.usda"
    output_path = Path(args.output_dir) / filename
    
    # Write file
    output_path.write_text(poi_content, encoding='utf-8')
    print(f"✓ Created POI file: {output_path}")
    
    # Show coordinates
    x, y, z = lat_lon_to_scene_coords(args.lat, args.lon, args.height)
    print(f"  Scene coordinates: X={x:.2f}, Y={y:.2f}, Z={z:.2f}")
    
    # Generate reference code for geo_layer.usda
    reference_code = generate_geo_layer_reference(args.name)
    print(f"\n# Add this reference to geo_layer.usda in the POIs Xform:\n")
    print(reference_code)


if __name__ == "__main__":
    main()
