"""
Incident placement: visible 3D box + flat NavMesh area mesh.

The box is the visual representation (sticks up from ground, clips into it
slightly). The flat mesh underneath carries NavMeshAreaAPI so the baker treats
it as a non-walkable area — same pattern as camera_navmesh_areas.py.

Supports rectangular dimensions (width × depth) for blocking corridors/doorways.
"""

import time
from typing import Optional

_NAV_LAYER_FILENAME = "navigation_layer.usda"
INCIDENTS_PARENT_PATH = "/World/Incidents"
DEFAULT_WIDTH = 100.0   # 1m
DEFAULT_DEPTH = 100.0   # 1m
DEFAULT_HEIGHT = 150.0  # 1.5m
MAX_INCIDENT_SLOTS = 20
GROUND_OFFSET = 0.5


def _find_nav_layer(stage):
    from pxr import Sdf
    root_layer = stage.GetRootLayer()
    for sub_path in root_layer.subLayerPaths:
        if _NAV_LAYER_FILENAME in sub_path:
            layer = Sdf.Layer.FindRelativeToLayer(root_layer, sub_path)
            if layer:
                return layer
    return None


def _next_incident_slot(stage, parent_path: str) -> str:
    used = set()
    parent = stage.GetPrimAtPath(parent_path)
    if parent and parent.IsValid():
        for child in parent.GetChildren():
            for desc in [child] + list(child.GetAllChildren()):
                area_attr = desc.GetAttribute("nav:area")
                if area_attr and area_attr.HasValue():
                    val = area_attr.Get()
                    if isinstance(val, str) and val.startswith("incident_"):
                        suffix = val.replace("incident_", "").strip()
                        if suffix.isdigit():
                            used.add(int(suffix))
    for n in range(1, MAX_INCIDENT_SLOTS + 1):
        if n not in used:
            return f"incident_{n:02d}"
    return "incident_01"


def _ensure_incident_material(stage, layer):
    from pxr import Gf, Sdf, Usd, UsdShade

    mat_path = f"{INCIDENTS_PARENT_PATH}/IncidentMaterial"
    prim = stage.GetPrimAtPath(mat_path)
    if prim and prim.IsValid():
        mat = UsdShade.Material(prim)
        if mat:
            return mat

    with Usd.EditContext(stage, layer):
        mat = UsdShade.Material.Define(stage, mat_path)
        shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(
            Gf.Vec3f(0.9, 0.35, 0.0))
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(
            Gf.Vec3f(0.9 * 1.6, 0.35 * 1.6, 0.0))
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.55)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def remove_all_incidents() -> int:
    """Remove all incident prims under /World/Incidents from the nav layer.

    Returns the number of incident groups removed.
    """
    try:
        import omni.usd
        from pxr import Sdf, Usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return 0

        parent = stage.GetPrimAtPath(INCIDENTS_PARENT_PATH)
        if not parent or not parent.IsValid():
            return 0

        nav_layer = _find_nav_layer(stage) or stage.GetRootLayer()
        children = [c.GetPath().pathString for c in parent.GetChildren()]
        count = 0

        with Usd.EditContext(stage, nav_layer):
            for path in children:
                stage.RemovePrim(path)
                count += 1
            stage.RemovePrim(INCIDENTS_PARENT_PATH)

        # Clean up any stale specs on the root layer (same pattern as camera areas)
        root_layer = stage.GetRootLayer()
        if root_layer and root_layer != nav_layer:
            stale = root_layer.GetPrimAtPath(INCIDENTS_PARENT_PATH)
            if stale:
                p = stale.nameParent
                if p:
                    del p.nameChildren[stale.name]

        print(f"[INCIDENT] Removed {count} incidents")
        return count
    except Exception as e:
        print(f"[INCIDENT] remove_all_incidents error: {e}")
        import traceback
        traceback.print_exc()
        return 0


def remove_single_incident(incident_path: str) -> bool:
    """Remove a single incident prim by its full path.

    Returns True if the prim was found and removed.
    """
    try:
        import omni.usd
        from pxr import Sdf, Usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False

        prim = stage.GetPrimAtPath(incident_path)
        if not prim or not prim.IsValid():
            print(f"[INCIDENT] Prim not found for removal: {incident_path}")
            return False

        nav_layer = _find_nav_layer(stage) or stage.GetRootLayer()

        with Usd.EditContext(stage, nav_layer):
            stage.RemovePrim(incident_path)

        root_layer = stage.GetRootLayer()
        if root_layer and root_layer != nav_layer:
            stale = root_layer.GetPrimAtPath(incident_path)
            if stale:
                p = stale.nameParent
                if p and stale.name in p.nameChildren:
                    del p.nameChildren[stale.name]

        print(f"[INCIDENT] Removed single incident: {incident_path}")
        return True
    except Exception as e:
        print(f"[INCIDENT] remove_single_incident error: {e}")
        import traceback
        traceback.print_exc()
        return False


class IncidentPlacementService:
    """Place incident: visible box + flat NavMesh area mesh underneath."""

    def __init__(self):
        self._parent_path = INCIDENTS_PARENT_PATH

    def place_incident(
        self,
        world_pos: tuple,
        label: Optional[str] = None,
        normal: Optional[tuple] = None,
        width: Optional[float] = None,
        depth: Optional[float] = None,
        height: Optional[float] = None,
    ) -> Optional[str]:
        try:
            import omni.usd
            from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

            stage = omni.usd.get_context().get_stage()
            if not stage:
                print("[INCIDENT] No stage available")
                return None

            nav_layer = _find_nav_layer(stage)
            if not nav_layer:
                print("[INCIDENT] Navigation sublayer not found, falling back to root layer")
                nav_layer = stage.GetRootLayer()

            w = float(width) if width else DEFAULT_WIDTH
            d = float(depth) if depth else DEFAULT_DEPTH
            h = float(height) if height else DEFAULT_HEIGHT

            label_str = str(label) if label else "Incident"
            incident_name = f"Incident_{int(time.time() * 1000)}"
            incident_path = f"{self._parent_path}/{incident_name}"
            box_path = f"{incident_path}/Box"
            area_path = f"{incident_path}/Area"
            slot_name = _next_incident_slot(stage, self._parent_path)

            material = _ensure_incident_material(stage, nav_layer)

            cx, cy, cz = float(world_pos[0]), float(world_pos[1]), float(world_pos[2])
            half_w = w / 2.0
            half_d = d / 2.0

            with Usd.EditContext(stage, nav_layer):
                incidents_root = stage.GetPrimAtPath(self._parent_path)
                if not incidents_root or not incidents_root.IsValid():
                    stage.DefinePrim(self._parent_path, "Xform")
                    rp = stage.GetPrimAtPath(self._parent_path)
                    if rp:
                        UsdGeom.Imageable(rp).MakeVisible()

                # -- Incident group Xform (translated to world pos) --
                stage.DefinePrim(incident_path, "Xform")
                xform = UsdGeom.Xformable(stage.GetPrimAtPath(incident_path))
                xform.ClearXformOpOrder()
                xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                    Gf.Vec3d(cx, cy, cz))
                stage.GetPrimAtPath(incident_path).CreateAttribute(
                    "incident:label", Sdf.ValueTypeNames.String).Set(label_str)

                # -- Visible box (UsdGeom.Cube scaled to width × height × depth) --
                cube = UsdGeom.Cube.Define(stage, box_path)
                cube.GetSizeAttr().Set(1.0)
                cube_xform = UsdGeom.Xformable(cube)
                cube_xform.ClearXformOpOrder()
                cube_xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                    Gf.Vec3d(0, h * 0.3, 0))
                cube_xform.AddScaleOp(UsdGeom.XformOp.PrecisionDouble).Set(
                    Gf.Vec3d(w, h, d))
                UsdGeom.Imageable(cube).MakeVisible()
                box_prim = stage.GetPrimAtPath(box_path)
                if box_prim and box_prim.IsValid():
                    UsdShade.MaterialBindingAPI.Apply(box_prim)
                    UsdShade.MaterialBindingAPI(box_prim).Bind(material)
                    from pxr import UsdPhysics
                    UsdPhysics.CollisionAPI.Apply(box_prim)

                # -- Flat NavMesh area mesh (local coords at ground level) --
                area_y = GROUND_OFFSET
                points = [
                    Gf.Vec3f(-half_w, area_y, -half_d),
                    Gf.Vec3f(half_w, area_y, -half_d),
                    Gf.Vec3f(half_w, area_y, half_d),
                    Gf.Vec3f(-half_w, area_y, half_d),
                    Gf.Vec3f(0, area_y, 0),
                ]
                center_idx = 4
                face_vertex_counts = [3, 3, 3, 3]
                face_vertex_indices = [
                    0, center_idx, 1,
                    1, center_idx, 2,
                    2, center_idx, 3,
                    3, center_idx, 0,
                ]
                normals = [Gf.Vec3f(0, 1, 0)] * len(face_vertex_indices)

                area_prim = stage.DefinePrim(area_path, "Mesh")
                mesh = UsdGeom.Mesh(area_prim)
                mesh.CreatePointsAttr().Set(points)
                mesh.CreateFaceVertexCountsAttr().Set(face_vertex_counts)
                mesh.CreateFaceVertexIndicesAttr().Set(face_vertex_indices)
                mesh.CreateNormalsAttr().Set(normals)
                mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
                mesh.CreateDoubleSidedAttr().Set(True)
                mesh.CreateSubdivisionSchemeAttr().Set("none")

                UsdShade.MaterialBindingAPI.Apply(area_prim)
                UsdShade.MaterialBindingAPI(area_prim).Bind(material)

                schemas = Sdf.TokenListOp()
                schemas.prependedItems = ["MaterialBindingAPI", "NavMeshAreaAPI"]
                area_prim.SetMetadata("apiSchemas", schemas)
                area_prim.CreateAttribute("nav:area", Sdf.ValueTypeNames.String).Set(slot_name)

            print(f"[INCIDENT] Created incident at {incident_path} (slot={slot_name}, {w:.0f}x{d:.0f}x{h:.0f})")
            return incident_path
        except Exception as e:
            print(f"[INCIDENT] Error creating incident: {e}")
            import traceback
            traceback.print_exc()
            return None
