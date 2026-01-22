"""
NavMesh Shortest Path Visualization
Creates a curve showing the shortest path between two cubes using NavMesh
"""
import carb
import omni.usd
from pxr import UsdGeom, Gf, Vt, Sdf, Usd

import omni.anim.navigation.core as nav

# --------- CONFIG ---------
CUBE_A = "/World/Cube1"
CUBE_B = "/World/Cube2"
PATH_PRIM = "/World/ShortestPathCurve"
CURVE_WIDTH =10.0  # in stage units (adjust for visibility)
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


def ensure_curve(stage, curve_path: str) -> UsdGeom.BasisCurves:
    """Create or get a BasisCurves prim for path visualization."""
    prim = stage.GetPrimAtPath(curve_path)
    
    if not prim or not prim.IsValid():
        # Create new prim
        prim = stage.DefinePrim(curve_path, "BasisCurves")
        if not prim:
            raise RuntimeError(f"Failed to create prim at {curve_path}")
    
    # Get or create BasisCurves schema
    curves = UsdGeom.BasisCurves(prim)
    if not curves:
        # If prim exists but isn't BasisCurves, we need to recreate it
        # First, remove the old prim
        stage.RemovePrim(curve_path)
        prim = stage.DefinePrim(curve_path, "BasisCurves")
        curves = UsdGeom.BasisCurves(prim)
    
    # Set curve type and basis
    type_attr = curves.CreateTypeAttr()
    if not type_attr:
        type_attr = curves.GetTypeAttr()
    if type_attr:
        type_attr.Set("linear")
    
    basis_attr = curves.CreateBasisAttr()
    if not basis_attr:
        basis_attr = curves.GetBasisAttr()
    if basis_attr:
        # For linear curves, basis doesn't matter much, but bezier is common
        basis_attr.Set("bezier")
    
    wrap_attr = curves.CreateWrapAttr()
    if not wrap_attr:
        wrap_attr = curves.GetWrapAttr()
    if wrap_attr:
        wrap_attr.Set("nonperiodic")
    
    return curves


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


def main():
    """Main function to compute and visualize shortest path."""
    print("\n" + "="*60)
    print("NAVMESH SHORTEST PATH VISUALIZATION")
    print("="*60)
    
    # Get stage
    ctx = omni.usd.get_context()
    stage = ctx.get_stage()
    if stage is None:
        raise RuntimeError("No USD stage loaded. Open a scene first.")

    print(f"\n1. Checking cubes...")
    
    # Get cube positions (world)
    try:
        a = get_world_translation(stage, CUBE_A)
        print(f"   ✓ Cube1 position: ({a[0]:.2f}, {a[1]:.2f}, {a[2]:.2f})")
    except Exception as e:
        raise RuntimeError(f"Failed to get Cube1 position: {e}")
    
    try:
        b = get_world_translation(stage, CUBE_B)
        print(f"   ✓ Cube2 position: ({b[0]:.2f}, {b[1]:.2f}, {b[2]:.2f})")
    except Exception as e:
        raise RuntimeError(f"Failed to get Cube2 position: {e}")

    # Nav interface + navmesh
    print(f"\n2. Getting NavMesh...")
    try:
        inav = nav.acquire_interface()
        if not inav:
            raise RuntimeError("Failed to acquire navigation interface")
        
        navmesh = inav.get_navmesh()
        if not navmesh:
            raise RuntimeError("No baked NavMesh available. Bake it first (Navigation UI).")
        
        print("   ✓ NavMesh interface acquired")
    except Exception as e:
        raise RuntimeError(f"NavMesh error: {e}")

    # Convert to carb.Float3 for the API
    start = carb.Float3(float(a[0]), float(a[1]), float(a[2]))
    end   = carb.Float3(float(b[0]), float(b[1]), float(b[2]))

    # Query shortest path
    print(f"\n3. Querying shortest path...")
    try:
        path = navmesh.query_shortest_path(start_pos=start, end_pos=end)
        
        count = path.get_point_count()
        print(f"   ✓ Path query returned {count} points")
        
        if count <= 1:
            raise RuntimeError(
                f"Path query returned {count} points. "
                "Usually means start/end are not on/near the navmesh. "
                "Make sure both cubes are on walkable surfaces within the NavMesh volume."
            )
        
        pts = path.get_points()
        print(f"   ✓ Path computed successfully")
        
    except Exception as e:
        raise RuntimeError(f"Path query failed: {e}")

    # Convert returned points to USD Vec3f
    points_gf = [Gf.Vec3f(p.x, p.y, p.z) for p in pts]
    print(f"\n4. Creating curve visualization at {PATH_PRIM}...")

    # Create/update curve prim
    try:
        curves = ensure_curve(stage, PATH_PRIM)
        set_curve_points(curves, points_gf, CURVE_WIDTH)
        print(f"   ✓ Curve created/updated successfully")
    except Exception as e:
        raise RuntimeError(f"Failed to create curve: {e}")

    print(f"\n" + "="*60)
    print(f"SUCCESS!")
    print(f"="*60)
    print(f"Path with {count} waypoints visualized at: {PATH_PRIM}")
    print(f"The curve should appear in yellow in the viewport.")
    print(f"\nIf you don't see it:")
    print(f"  - Make sure the viewport is showing curves/lines")
    print(f"  - Check that {PATH_PRIM} is visible in the Stage panel")
    print(f"  - The curve is yellow - look for it between the cubes")
    print(f"="*60)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()