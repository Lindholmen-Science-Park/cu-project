import carb
import omni.usd
from pxr import UsdGeom, Gf, Usd, UsdPhysics
from typing import Optional
import time


class MarkerPlacementService:
    """Service for placing visual markers at world positions.
    
    Creates cube markers that can be used to visualize click positions,
    waypoints, or other points of interest in the scene.
    """

    def __init__(self):
        self._markers_parent_path = "/ClickMarkers"

    def place_marker(self, world_pos: tuple, normal: Optional[tuple] = None, size: float = 100.0) -> Optional[str]:
        """
        Create a marker cube at the specified world position.
        
        Args:
            world_pos: Tuple of (x, y, z) world coordinates
            normal: Optional surface normal tuple (x, y, z) for orientation (not currently used)
            size: Size of the marker cube in cm (default: 100.0)
        
        Returns:
            str: Path to created marker prim, or None if failed
        """
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                carb.log_warn("[MARKER] No stage available for creating marker")
                return None
            
            # Create a unique name for the marker
            marker_name = f"ClickMarker_{int(time.time() * 1000)}"
            marker_path = f"{self._markers_parent_path}/{marker_name}"
            
            # Create parent Xform if it doesn't exist
            markers_parent = stage.GetPrimAtPath(self._markers_parent_path)
            if not markers_parent or not markers_parent.IsValid():
                UsdGeom.Xform.Define(stage, self._markers_parent_path)
                # Make sure parent is visible
                parent_prim = stage.GetPrimAtPath(self._markers_parent_path)
                if parent_prim:
                    imageable = UsdGeom.Imageable(parent_prim)
                    imageable.MakeVisible()
            
            # Create a cube prim
            cube = UsdGeom.Cube.Define(stage, marker_path)
            if not cube:
                carb.log_error("[MARKER] Failed to define cube")
                return None

            # Set cube size
            cube.GetSizeAttr().Set(size)

            # Get the xformable and set position
            xform = UsdGeom.Xformable(cube)
            
            # Clear any existing transform ops and add a translate op
            xform.ClearXformOpOrder()
            translate_op = xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
            translate_op.Set(Gf.Vec3d(world_pos[0], world_pos[1], world_pos[2]))
            
            # Ensure the marker is visible
            imageable = UsdGeom.Imageable(cube)
            imageable.MakeVisible()
            
            # Add a PhysX/Physics collider so PhysX raycasts can hit the cube
            try:
                prim = stage.GetPrimAtPath(marker_path)
                if prim and prim.IsValid():
                    UsdPhysics.CollisionAPI.Apply(prim)
            except Exception:
                # Non-fatal: marker will still be visible even without collider
                pass
            
            carb.log_info(f"[MARKER] ✅ Created marker cube at {marker_path}")
            return marker_path
                
        except Exception as e:
            carb.log_error(f"[MARKER] ❌ Error creating marker cube: {e}")
            return None

