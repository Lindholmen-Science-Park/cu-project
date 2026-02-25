"""
Place incident cubes on the navigation sublayer so the NavMesh baker treats them
as blocking obstacles. Uses the same layer as camera NavMesh areas (navigation_layer.usda).
"""

import time
from typing import Optional

_NAV_LAYER_FILENAME = "navigation_layer.usda"
INCIDENTS_PARENT_PATH = "/World/Incidents"
DEFAULT_INCIDENT_SIZE = 120.0  # Slightly larger than marker cubes (100)


def _find_nav_layer(stage):
    """Find the navigation sublayer in the root layer stack."""
    from pxr import Sdf
    root_layer = stage.GetRootLayer()
    for sub_path in root_layer.subLayerPaths:
        if _NAV_LAYER_FILENAME in sub_path:
            layer = Sdf.Layer.FindRelativeToLayer(root_layer, sub_path)
            if layer:
                return layer
    return None


class IncidentPlacementService:
    """Place incident cubes on the navigation sublayer; rebake is triggered by the extension."""

    def __init__(self):
        self._parent_path = INCIDENTS_PARENT_PATH

    def place_incident(
        self,
        world_pos: tuple,
        label: Optional[str] = None,
        normal: Optional[tuple] = None,
        size: float = DEFAULT_INCIDENT_SIZE,
    ) -> Optional[str]:
        """
        Create an incident cube on the navigation sublayer at world_pos.
        The cube is an obstacle: no NavMeshAreaAPI, so the baker will treat it as blocked.
        Returns the prim path or None on failure.
        """
        try:
            import omni.usd
            from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

            stage = omni.usd.get_context().get_stage()
            if not stage:
                print("[INCIDENT] No stage available")
                return None

            nav_layer = _find_nav_layer(stage)
            if not nav_layer:
                print("[INCIDENT] Navigation sublayer not found; incident will not affect NavMesh")
                # Fallback: create on root layer so it's still visible and can block if baker reads it
                edit_layer = stage.GetRootLayer()
            else:
                edit_layer = nav_layer

            incident_name = f"Incident_{int(time.time() * 1000)}"
            incident_path = f"{self._parent_path}/{incident_name}"

            with Usd.EditContext(stage, edit_layer):
                # Ensure parent Xform exists
                parent = stage.GetPrimAtPath(self._parent_path)
                if not parent or not parent.IsValid():
                    stage.DefinePrim(self._parent_path, "Xform")
                    parent = stage.GetPrimAtPath(self._parent_path)
                    if parent:
                        UsdGeom.Imageable(parent).MakeVisible()

                cube = UsdGeom.Cube.Define(stage, incident_path)
                if not cube:
                    print("[INCIDENT] Failed to define cube")
                    return None

                cube.GetSizeAttr().Set(float(size))

                xform = UsdGeom.Xformable(cube)
                xform.ClearXformOpOrder()
                translate_op = xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
                translate_op.Set(Gf.Vec3d(world_pos[0], world_pos[1], world_pos[2]))

                UsdGeom.Imageable(cube).MakeVisible()

                prim = stage.GetPrimAtPath(incident_path)
                if prim and prim.IsValid():
                    try:
                        UsdPhysics.CollisionAPI.Apply(prim)
                    except Exception:
                        pass
                    # Store label/type for UI and future use (e.g. "Incident", "Under construction", "Wet area")
                    label_str = str(label) if label else "Incident"
                    prim.CreateAttribute("incident:label", Sdf.ValueTypeNames.String).Set(label_str)
                    prim.SetDisplayName(label_str)

            print(f"[INCIDENT] Created incident cube at {incident_path} (label={label or 'Incident'})")
            return incident_path
        except Exception as e:
            print(f"[INCIDENT] Error creating incident cube: {e}")
            return None
