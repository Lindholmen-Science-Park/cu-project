"""
Incident placement: visible 3D cube + flat NavMesh area mesh.

The cube is the visual representation (sticks up from ground, clips into it
slightly). The flat mesh underneath carries NavMeshAreaAPI so the baker treats
it as a non-walkable area — same pattern as camera_navmesh_areas.py.
"""

import time
from typing import Optional

_NAV_LAYER_FILENAME = "navigation_layer.usda"
INCIDENTS_PARENT_PATH = "/World/Incidents"
DEFAULT_INCIDENT_SIZE = 400.0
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


class IncidentPlacementService:
    """Place incident: visible cube + flat NavMesh area mesh underneath."""

    def __init__(self):
        self._parent_path = INCIDENTS_PARENT_PATH

    def place_incident(
        self,
        world_pos: tuple,
        label: Optional[str] = None,
        normal: Optional[tuple] = None,
        size: float = DEFAULT_INCIDENT_SIZE,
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

            label_str = str(label) if label else "Incident"
            incident_name = f"Incident_{int(time.time() * 1000)}"
            incident_path = f"{self._parent_path}/{incident_name}"
            cube_path = f"{incident_path}/Cube"
            area_path = f"{incident_path}/Area"
            slot_name = _next_incident_slot(stage, self._parent_path)

            material = _ensure_incident_material(stage, nav_layer)

            cx, cy, cz = float(world_pos[0]), float(world_pos[1]), float(world_pos[2])
            half = float(size) / 2.0

            with Usd.EditContext(stage, nav_layer):
                # Ensure parent Xform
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

                # -- Visible cube (local coords, offset up so it clips into ground) --
                cube = UsdGeom.Cube.Define(stage, cube_path)
                cube.GetSizeAttr().Set(float(size))
                cube_xform = UsdGeom.Xformable(cube)
                cube_xform.ClearXformOpOrder()
                cube_xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                    Gf.Vec3d(0, size * 0.3, 0))
                UsdGeom.Imageable(cube).MakeVisible()
                cube_prim = stage.GetPrimAtPath(cube_path)
                if cube_prim and cube_prim.IsValid():
                    UsdShade.MaterialBindingAPI.Apply(cube_prim)
                    UsdShade.MaterialBindingAPI(cube_prim).Bind(material)

                # -- Flat NavMesh area mesh (local coords at ground level) --
                area_y = GROUND_OFFSET
                points = [
                    Gf.Vec3f(-half, area_y, -half),
                    Gf.Vec3f(half, area_y, -half),
                    Gf.Vec3f(half, area_y, half),
                    Gf.Vec3f(-half, area_y, half),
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

            print(f"[INCIDENT] Created incident at {incident_path} (slot={slot_name}, size={size})")
            return incident_path
        except Exception as e:
            print(f"[INCIDENT] Error creating incident: {e}")
            import traceback
            traceback.print_exc()
            return None
