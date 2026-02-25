"""
Place incident cubes: visible on session layer (like markers), and on navigation
sublayer so the NavMesh baker treats them as blocking obstacles.
"""

import time
from typing import Optional

_NAV_LAYER_FILENAME = "navigation_layer.usda"
INCIDENTS_PARENT_PATH = "/World/Incidents"
# 4x marker size (markers use 100)
DEFAULT_INCIDENT_SIZE = 400.0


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


# Pre-registered in main_scene.usda: incident_01 .. incident_20 (defaultCost = -1)
INCIDENT_SLOT_COUNT = 20


def _next_incident_slot(stage, layer, parent_path: str) -> str:
    """Return next free slot name incident_01..incident_20 by scanning nav layer for existing nav:area."""
    from pxr import Sdf, Usd
    used = set()
    with Usd.EditContext(stage, layer):
        parent = stage.GetPrimAtPath(parent_path)
        if parent and parent.IsValid():
            for child in parent.GetChildren():
                area_attr = child.GetAttribute("nav:area")
                if area_attr:
                    try:
                        val = area_attr.Get()
                        if isinstance(val, str) and val.startswith("incident_"):
                            suffix = val.replace("incident_", "").strip()
                            if suffix.isdigit():
                                used.add(int(suffix))
                    except Exception:
                        pass
    for n in range(1, INCIDENT_SLOT_COUNT + 1):
        if n not in used:
            return f"incident_{n:02d}"
    return "incident_01"  # round-robin if all used


def _create_cube_at(stage, layer, parent_path: str, incident_path: str, world_pos: tuple, size: float, label_str: str, nav_area_name: Optional[str] = None):
    """Create a single incident cube on the given layer. If nav_area_name, add NavMeshAreaAPI and nav:area."""
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics
    with Usd.EditContext(stage, layer):
        parent = stage.GetPrimAtPath(parent_path)
        if not parent or not parent.IsValid():
            stage.DefinePrim(parent_path, "Xform")
            parent = stage.GetPrimAtPath(parent_path)
            if parent:
                UsdGeom.Imageable(parent).MakeVisible()
        cube = UsdGeom.Cube.Define(stage, incident_path)
        if not cube:
            return False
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
            prim.CreateAttribute("incident:label", Sdf.ValueTypeNames.String).Set(label_str)
            prim.SetDisplayName(label_str)
            if nav_area_name:
                schemas = Sdf.TokenListOp()
                schemas.prependedItems = ["NavMeshAreaAPI"]
                prim.SetMetadata("apiSchemas", schemas)
                prim.CreateAttribute("nav:area", Sdf.ValueTypeNames.String).Set(nav_area_name)
    return True


class IncidentPlacementService:
    """Place incident cubes: visible on session layer, and on nav layer for NavMesh."""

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
        Create an incident cube at world_pos. Always create on session layer so it
        is visible (like markers); also create on navigation sublayer so the
        baker treats it as a blocking obstacle.
        Returns the prim path or None on failure.
        """
        try:
            import omni.usd
            from pxr import Sdf, Usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                print("[INCIDENT] No stage available")
                return None

            incident_name = f"Incident_{int(time.time() * 1000)}"
            incident_path = f"{self._parent_path}/{incident_name}"
            label_str = str(label) if label else "Incident"

            # 1) Session layer: so the cube is always visible (same as markers)
            session_layer = stage.GetSessionLayer()
            if session_layer:
                ok = _create_cube_at(stage, session_layer, self._parent_path, incident_path, world_pos, size, label_str, nav_area_name=None)
                if not ok:
                    print("[INCIDENT] Failed to create cube on session layer")
                    return None
            else:
                print("[INCIDENT] No session layer; creating on root")
                _create_cube_at(stage, stage.GetRootLayer(), self._parent_path, incident_path, world_pos, size, label_str, nav_area_name=None)

            # 2) Navigation sublayer: cube + NavMeshAreaAPI with nav:area = incident_01, incident_02, ... (pre-registered in main_scene)
            nav_layer = _find_nav_layer(stage)
            slot_name = None
            if nav_layer:
                slot_name = _next_incident_slot(stage, nav_layer, self._parent_path)
                _create_cube_at(stage, nav_layer, self._parent_path, incident_path, world_pos, size, label_str, nav_area_name=slot_name)
            else:
                print("[INCIDENT] Navigation sublayer not found; paths may not avoid this incident until next load")

            print(f"[INCIDENT] Created incident cube at {incident_path} (slot={slot_name}, size={size}, label={label_str})")
            return incident_path
        except Exception as e:
            print(f"[INCIDENT] Error creating incident cube: {e}")
            import traceback
            traceback.print_exc()
            return None
