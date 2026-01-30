"""
NavMesh Shortest Path Visualization
Creates a curve showing the shortest path between two points using NavMesh.
Supports dynamic camera area costs (traffic/crowdness) to affect path scoring.
"""
import carb
import omni.usd
import omni.anim.navigation.core as nav
from pxr import UsdGeom, Gf, Vt, Sdf, Usd
from typing import Optional, Dict

# --------- CONFIG ---------
PATH_PRIM = "/World/ShortestPathCurve"
CURVE_WIDTH = 10.0  # in stage units (adjust for visibility)
# --------------------------


def get_world_translation(stage, prim_path: str) -> Gf.Vec3d:
    """Get world translation of a prim."""
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"Prim not found: {prim_path}")

    xform = UsdGeom.Xformable(prim)
    if not xform:
        raise RuntimeError(f"Prim is not Xformable: {prim_path}")

    # Compute world transform at default time
    mat = xform.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    t = mat.ExtractTranslation()
    return Gf.Vec3d(t[0], t[1], t[2])


def get_ground_position(stage, prim_path: str) -> Gf.Vec3d:
    """
    Get the ground position by raycasting downward from the prim's position.
    This provides accurate ground position regardless of the prim's geometry.
    """
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"Prim not found: {prim_path}")

    # Get world position of the prim's origin
    world_pos = get_world_translation(stage, prim_path)
    
    # Try to use PhysX raycast to find the ground
    try:
        import omni.physx
        import carb._carb as _carb_c
        
        sqi = omni.physx.get_physx_scene_query_interface()
        if sqi:
            # Start raycast from slightly above the player position (to avoid hitting the player itself)
            # Use a small offset (50 units = 0.5m in stage units where 1 unit = 0.01m)
            ray_start_offset = 50.0
            ray_origin = _carb_c.Float3(float(world_pos[0]), float(world_pos[1] + ray_start_offset), float(world_pos[2]))
            ray_direction = _carb_c.Float3(0.0, -1.0, 0.0)  # Downward
            max_distance = 500.0  # Maximum distance to search (5m in stage units)
            
            hit_result = sqi.raycast_closest(ray_origin, ray_direction, float(max_distance), bool(True))
            
            if hit_result and hit_result.get("hit", False):
                hit_pos = hit_result.get("position")
                if hit_pos:
                    try:
                        if isinstance(hit_pos, (list, tuple)) and len(hit_pos) >= 3:
                            return Gf.Vec3d(float(hit_pos[0]), float(hit_pos[1]), float(hit_pos[2]))
                        elif hasattr(hit_pos, '__getitem__'):
                            x = float(hit_pos[0]) if len(hit_pos) > 0 else world_pos[0]
                            y = float(hit_pos[1]) if len(hit_pos) > 1 else world_pos[1]
                            z = float(hit_pos[2]) if len(hit_pos) > 2 else world_pos[2]
                            return Gf.Vec3d(x, y, z)
                    except (IndexError, TypeError, ValueError):
                        pass
    except Exception as e:
        # If raycast fails, fall back to original position
        # Don't print error in normal operation to avoid spam
        pass
    
    # Fallback: return original position if raycast fails or is unavailable
    return world_pos


def ensure_curve(stage, curve_path: str) -> UsdGeom.BasisCurves:
    """Create or get a BasisCurves prim for path visualization."""
    prim = stage.GetPrimAtPath(curve_path)
    
    # Create or recreate prim if needed
    if not prim or not prim.IsValid():
        prim = stage.DefinePrim(curve_path, "BasisCurves")
        if not prim:
            raise RuntimeError(f"Failed to create prim at {curve_path}")
    
    # Get BasisCurves schema, recreate prim if it's not the right type
    curves = UsdGeom.BasisCurves(prim)
    if not curves:
        stage.RemovePrim(curve_path)
        prim = stage.DefinePrim(curve_path, "BasisCurves")
        curves = UsdGeom.BasisCurves(prim)
    
    # Configure curve attributes
    _set_curve_attr(curves, "type", "linear")
    _set_curve_attr(curves, "basis", "bezier")
    _set_curve_attr(curves, "wrap", "nonperiodic")
    
    return curves


def _set_curve_attr(curves: UsdGeom.BasisCurves, attr_name: str, value) -> None:
    """Helper to set curve attribute, creating if needed."""
    attr_map = {
        "type": ("CreateTypeAttr", "GetTypeAttr"),
        "basis": ("CreateBasisAttr", "GetBasisAttr"),
        "wrap": ("CreateWrapAttr", "GetWrapAttr"),
    }
    
    if attr_name not in attr_map:
        return
    
    create_method, get_method = attr_map[attr_name]
    attr = getattr(curves, create_method)()
    if not attr:
        attr = getattr(curves, get_method)()
    if attr:
        attr.Set(value)


def set_curve_points(curves: UsdGeom.BasisCurves, points_gf: list[Gf.Vec3f], width: float):
    """Set the points and attributes for the curve."""
    if not points_gf or len(points_gf) < 2:
        raise RuntimeError(f"Need at least 2 points, got {len(points_gf)}")
    
    # Points
    points_attr = curves.CreatePointsAttr()
    if not points_attr:
        points_attr = curves.GetPointsAttr()
    if points_attr:
        points_attr.Set(Vt.Vec3fArray(points_gf))
    else:
        raise RuntimeError("Failed to create/set points attribute")

    # Curve vertex counts - single curve with all points
    num_points = len(points_gf)
    vertex_counts_attr = curves.CreateCurveVertexCountsAttr()
    if not vertex_counts_attr:
        vertex_counts_attr = curves.GetCurveVertexCountsAttr()
    if vertex_counts_attr:
        vertex_counts_attr.Set(Vt.IntArray([num_points]))
    else:
        raise RuntimeError("Failed to create/set curveVertexCounts attribute")

    # Widths - constant width for all points
    widths_attr = curves.CreateWidthsAttr()
    if not widths_attr:
        widths_attr = curves.GetWidthsAttr()
    if widths_attr:
        widths_attr.Set(Vt.FloatArray([width] * num_points))
    else:
        # Widths are optional, so this is not critical
        print("Warning: Could not set widths attribute (optional)")
    
    # Make it visible - set display color to bright yellow/green
    display_color_attr = curves.CreateDisplayColorAttr()
    if display_color_attr:
        # Bright yellow for visibility
        color = Gf.Vec3f(1.0, 1.0, 0.0)  # Yellow
        display_color_attr.Set(Vt.Vec3fArray([color] * num_points))
    
    # Set purpose to default (visible)
    purpose_attr = curves.CreatePurposeAttr()
    if purpose_attr:
        purpose_attr.Set(UsdGeom.Tokens.default_)


def remove_path_curve(path_prim: str = PATH_PRIM) -> bool:
    """
    Remove the path curve visualization from the stage.
    
    Args:
        path_prim: USD path where the path curve is located (default: "/World/ShortestPathCurve")
    
    Returns:
        bool: True if the curve was removed (or didn't exist), False on error
    """
    try:
        ctx = omni.usd.get_context()
        stage = ctx.get_stage()
        if stage is None:
            return False
        
        prim = stage.GetPrimAtPath(path_prim)
        if prim and prim.IsValid():
            stage.RemovePrim(path_prim)
            return True
        return True  # Prim doesn't exist, which is fine
    except Exception as e:
        print(f"[NAVMESH_ROUTE] ⚠️ Error removing path curve: {e}")
        return False


def _build_area_costs(inav, navmesh, camera_area_costs: Optional[Dict[str, float]] = None) -> list:
    """
    Build area_costs array for query_shortest_path.
    Uses camera_area_costs overrides for named areas (e.g. cctv1_navmesh_area),
    otherwise uses default area costs from the stage.
    """
    area_count = navmesh.get_area_count()
    area_costs = []
    for i in range(area_count):
        area_name = navmesh.get_area_name(i)
        if camera_area_costs and area_name in camera_area_costs:
            area_costs.append(float(camera_area_costs[area_name]))
        else:
            try:
                default_cost = inav.get_area_default_cost(i)
                area_costs.append(float(default_cost) if default_cost >= 0 else 1.0)
            except Exception:
                area_costs.append(1.0)
    return area_costs


def calculate_path(startpoint_path: str, endpoint_path: str, path_prim: str = PATH_PRIM, curve_width: float = CURVE_WIDTH, verbose: bool = True, camera_area_costs: Optional[Dict[str, float]] = None):
    """
    Calculate and visualize shortest path between two points using NavMesh.
    
    Args:
        startpoint_path: USD path to the start point prim (e.g., "/World/PlayerCharacter")
        endpoint_path: USD path to the end point prim (e.g., "/World/EndPoint_Cube")
        path_prim: USD path where the path curve will be created/updated (default: "/World/ShortestPathCurve")
        curve_width: Width of the curve visualization (default: 10.0)
        verbose: Whether to print progress messages (default: True)
        camera_area_costs: Optional dict mapping area name -> cost (e.g. {"cctv1_navmesh_area": 5.0})
                          Higher cost = pathfinder prefers avoiding that area (traffic/crowdness).
    
    Returns:
        tuple: (success: bool, point_count: int, error_message: str or None)
    """
    if verbose:
        print("\n" + "="*60)
        print("NAVMESH SHORTEST PATH VISUALIZATION")
        print("="*60)
    
    # Get stage
    ctx = omni.usd.get_context()
    stage = ctx.get_stage()
    if stage is None:
        error_msg = "No USD stage loaded. Open a scene first."
        if verbose:
            print(f"\n❌ ERROR: {error_msg}")
        return False, 0, error_msg

    if verbose:
        print(f"\n1. Checking start and end points...")
    
    # Get start and end positions (world)
    # Use ground position for start point to account for player character being a capsule with center at origin
    try:
        start_pos = get_ground_position(stage, startpoint_path)
        if verbose:
            print(f"   ✓ Start point ({startpoint_path}) ground position: ({start_pos[0]:.2f}, {start_pos[1]:.2f}, {start_pos[2]:.2f})")
    except Exception as e:
        error_msg = f"Failed to get start point position: {e}"
        if verbose:
            print(f"   ❌ {error_msg}")
        return False, 0, error_msg
    
    try:
        end_pos = get_world_translation(stage, endpoint_path)
        if verbose:
            print(f"   ✓ End point ({endpoint_path}) position: ({end_pos[0]:.2f}, {end_pos[1]:.2f}, {end_pos[2]:.2f})")
    except Exception as e:
        error_msg = f"Failed to get end point position: {e}"
        if verbose:
            print(f"   ❌ {error_msg}")
        return False, 0, error_msg

    # Nav interface + navmesh
    if verbose:
        print(f"\n2. Getting NavMesh...")
    
    try:
        inav = nav.acquire_interface()
        if not inav:
            error_msg = "Failed to acquire navigation interface"
            if verbose:
                print(f"   ❌ {error_msg}")
            return False, 0, error_msg

        # If a bake is currently running, don't query yet.
        try:
            if hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking():
                error_msg = "NavMesh is currently baking. Please wait a moment and try again."
                if verbose:
                    print(f"   ⏳ {error_msg}")
                return False, 0, error_msg
        except Exception:
            pass
        
        navmesh = inav.get_navmesh()
        if not navmesh:
            error_msg = "No baked NavMesh available. Bake it first (Navigation UI)."
            if verbose:
                print(f"   ❌ {error_msg}")
            return False, 0, error_msg
        
        if verbose:
            print("   ✓ NavMesh interface acquired")
    except Exception as e:
        error_msg = f"NavMesh error: {e}"
        if verbose:
            print(f"   ❌ {error_msg}")
        return False, 0, error_msg

    # Convert to carb.Float3 for the API
    start = carb.Float3(float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))
    end   = carb.Float3(float(end_pos[0]), float(end_pos[1]), float(end_pos[2]))

    # Build area costs (camera traffic/crowdness overrides)
    area_costs = _build_area_costs(inav, navmesh, camera_area_costs)
    if verbose and camera_area_costs:
        print(f"   Using camera area costs: {camera_area_costs}")

    # Query shortest path
    if verbose:
        print(f"\n3. Querying shortest path...")
    try:
        path = navmesh.query_shortest_path(
            start_pos=start,
            end_pos=end,
            area_costs=area_costs if area_costs else []
        )
        
        count = path.get_point_count()
        if verbose:
            print(f"   ✓ Path query returned {count} points")
        
        if count <= 1:
            error_msg = (
                f"Path query returned {count} points. "
                "Usually means start/end are not on/near the navmesh. "
                "Make sure both points are on walkable surfaces within the NavMesh volume."
            )
            if verbose:
                print(f"   ❌ {error_msg}")
            return False, 0, error_msg
        
        pts = path.get_points()
        if verbose:
            print(f"   ✓ Path computed successfully")
        
    except Exception as e:
        error_msg = f"Path query failed: {e}"
        if verbose:
            print(f"   ❌ {error_msg}")
        return False, 0, error_msg

    # Convert returned points to USD Vec3f
    points_gf = [Gf.Vec3f(p.x, p.y, p.z) for p in pts]
    if verbose:
        print(f"\n4. Creating curve visualization at {path_prim}...")

    # Create/update curve prim
    try:
        curves = ensure_curve(stage, path_prim)
        set_curve_points(curves, points_gf, curve_width)
        if verbose:
            print(f"   ✓ Curve created/updated successfully")
    except Exception as e:
        error_msg = f"Failed to create curve: {e}"
        if verbose:
            print(f"   ❌ {error_msg}")
        return False, 0, error_msg

    if verbose:
        print(f"\n" + "="*60)
        print(f"SUCCESS!")
        print(f"="*60)
        print(f"Path with {count} waypoints visualized at: {path_prim}")
        print(f"The curve should appear in yellow in the viewport.")
        print(f"\nIf you don't see it:")
        print(f"  - Make sure the viewport is showing curves/lines")
        print(f"  - Check that {path_prim} is visible in the Stage panel")
        print(f"  - The curve is yellow - look for it between the points")
        print(f"="*60)
    
    return True, count, None


def main():
    """Main function for standalone execution (backward compatibility)."""
    # Default paths for backward compatibility
    CUBE_A = "/World/Cube1"
    CUBE_B = "/World/Cube2"
    success, count, error = calculate_path(CUBE_A, CUBE_B)
    if not success:
        print(f"\n❌ ERROR: {error}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

