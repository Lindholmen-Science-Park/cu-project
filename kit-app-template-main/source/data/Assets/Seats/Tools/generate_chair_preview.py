"""Generate a USDA preview using real chair models instead of cubes.

Same structure as seats_preview.usda (seats grouped by section, individual
prims per seat) but each seat is a real chair mesh extracted from
SM_Skandi-Seats.usd via the same prototype pipeline as generate_instancer.py.

The chair prototype is defined once under /_Prototype and each seat Xform
uses an internal reference to it.  This keeps the file compact despite
having thousands of seats.

Usage:  python generate_chair_preview.py
Requires: pxr (OpenUSD)
"""

from pxr import Usd, UsdGeom, UsdShade, Gf, Vt, Sdf
import json
import os
import re

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEATS_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
DATA_DIR = os.path.join(SEATS_DIR, "Data")
SOURCE_USD = os.path.join(SEATS_DIR, "SM_Skandi-Seats.usd")
INPUT_JSON = os.path.join(DATA_DIR, "extracted_seats_with_rows.json")
OUTPUT_USDA = os.path.join(SEATS_DIR, "seats_preview_chairs.usda")

# The source mesh lives in a cm stage (metersPerUnit=0.01) while the
# preview uses mm coordinates (metersPerUnit=0.001).  Scale factor = 10.
PROTO_SCALE = 10.0

# The prototype mesh faces the opposite direction to what the DXF rotation
# values expect, so rotate every seat by 180° to correct it.
ROTATION_OFFSET = 180.0

ROW_HEIGHTS_PATH = os.path.join(DATA_DIR, "row_heights.json")


def _load_row_heights():
    with open(ROW_HEIGHTS_PATH, encoding="utf-8") as f:
        raw = json.load(f)
    raw.pop("_comment", None)
    return {k: v for k, v in raw.items()}

TIER_COLORS = {
    "lower":       Gf.Vec3f(0.0, 0.7, 0.15),
    "lower2":      Gf.Vec3f(0.0, 0.4, 0.9),
    "extra_lower": Gf.Vec3f(0.9, 0.75, 0.0),
    "upper":       Gf.Vec3f(0.85, 0.12, 0.1),
    "wheelchair":  Gf.Vec3f(0.7, 0.2, 0.8),
}
DEFAULT_COLOR = Gf.Vec3f(0.5, 0.5, 0.5)


def sanitize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


# ── Prototype / material extraction (from generate_instancer.py) ──────────

def extract_prototype_data(stage):
    """Extract mesh data from Chair 0 to use as the prototype."""
    chair0_xform = stage.GetPrimAtPath(
        "/World/Stol_Scandinavium/Stol_Scandinavium_00"
    )
    mesh_prim = None
    for child in chair0_xform.GetChildren():
        if child.GetTypeName() == "Mesh":
            mesh_prim = child
            break

    mesh = UsdGeom.Mesh(mesh_prim)
    data = {
        "points": mesh.GetPointsAttr().Get(),
        "faceVertexCounts": mesh.GetFaceVertexCountsAttr().Get(),
        "faceVertexIndices": mesh.GetFaceVertexIndicesAttr().Get(),
        "normals": mesh.GetNormalsAttr().Get(),
        "normals_interpolation": mesh.GetNormalsInterpolation(),
    }

    pv_api = UsdGeom.PrimvarsAPI(mesh_prim)
    st_pv = pv_api.GetPrimvar("st")
    if st_pv and st_pv.HasValue():
        data["uvs"] = st_pv.Get()
        data["uv_indices"] = st_pv.GetIndices()
        data["uv_interpolation"] = st_pv.GetInterpolation()

    subsets = []
    for child in mesh_prim.GetChildren():
        if child.GetTypeName() == "GeomSubset":
            subset = UsdGeom.Subset(child)
            indices = subset.GetIndicesAttr().Get()
            family = subset.GetFamilyNameAttr().Get()
            element_type = subset.GetElementTypeAttr().Get()
            mat_binding = UsdShade.MaterialBindingAPI(child)
            bound_mat = mat_binding.GetDirectBinding().GetMaterialPath()
            subsets.append({
                "name": child.GetName(),
                "indices": indices,
                "familyName": family,
                "elementType": element_type,
                "materialPath": str(bound_mat) if bound_mat else None,
            })
    data["subsets"] = subsets
    return data


def extract_materials(stage):
    """Extract material and shader definitions from source stage."""
    looks = stage.GetPrimAtPath("/World/Looks")
    materials = []
    for mat_prim in looks.GetChildren():
        if mat_prim.GetTypeName() != "Material":
            continue
        mat = UsdShade.Material(mat_prim)
        mat_outputs = []
        for out in mat.GetOutputs():
            src = out.GetConnectedSource()
            if src and src[0]:
                mat_outputs.append({
                    "name": out.GetFullName(),
                    "render_context": out.GetBaseName(),
                    "source_name": src[1],
                })

        mat_data = {
            "name": mat_prim.GetName(),
            "shaders": [],
            "outputs": mat_outputs,
        }

        for shader_prim in mat_prim.GetChildren():
            if shader_prim.GetTypeName() != "Shader":
                continue
            shader = UsdShade.Shader(shader_prim)
            impl_src = shader_prim.GetAttribute("info:implementationSource").Get()
            mdl_asset = shader_prim.GetAttribute("info:mdl:sourceAsset").Get()
            mdl_sub = shader_prim.GetAttribute(
                "info:mdl:sourceAsset:subIdentifier"
            ).Get()

            shader_data = {
                "name": shader_prim.GetName(),
                "id": shader.GetIdAttr().Get(),
                "implementationSource": impl_src,
                "mdl_sourceAsset": mdl_asset,
                "mdl_subIdentifier": mdl_sub,
                "inputs": {},
            }
            for inp in shader.GetInputs():
                val = inp.Get()
                if val is not None:
                    shader_data["inputs"][inp.GetBaseName()] = {
                        "type": str(inp.GetTypeName()),
                        "value": val,
                    }
            mat_data["shaders"].append(shader_data)
        materials.append(mat_data)
    return materials


# ── Mesh creation ─────────────────────────────────────────────────────────

def create_mesh_prim(stage, mesh_path, proto_data, mat_path_map):
    """Create a Mesh prim with full geometry, UVs, and material subsets."""
    mesh = UsdGeom.Mesh.Define(stage, mesh_path)

    mesh.GetPointsAttr().Set(proto_data["points"])
    mesh.GetFaceVertexCountsAttr().Set(proto_data["faceVertexCounts"])
    mesh.GetFaceVertexIndicesAttr().Set(proto_data["faceVertexIndices"])

    normals = proto_data["normals"]
    if normals:
        mesh.GetNormalsAttr().Set(normals)
        mesh.SetNormalsInterpolation(proto_data["normals_interpolation"])

    if "uvs" in proto_data:
        pv_api = UsdGeom.PrimvarsAPI(mesh.GetPrim())
        st_pv = pv_api.CreatePrimvar(
            "st",
            Sdf.ValueTypeNames.TexCoord2fArray,
            proto_data["uv_interpolation"],
        )
        st_pv.Set(proto_data["uvs"])
        if proto_data["uv_indices"]:
            st_pv.SetIndices(proto_data["uv_indices"])

    for subset_data in proto_data["subsets"]:
        subset_path = f"{mesh_path}/{subset_data['name']}"
        subset = UsdGeom.Subset.Define(stage, subset_path)
        subset.GetIndicesAttr().Set(subset_data["indices"])
        if subset_data["elementType"]:
            subset.GetElementTypeAttr().Set(subset_data["elementType"])
        if subset_data["familyName"]:
            subset.GetFamilyNameAttr().Set(subset_data["familyName"])

        if subset_data["materialPath"]:
            orig_mat_name = subset_data["materialPath"].split("/")[-1]
            if orig_mat_name in mat_path_map:
                new_mat_path = mat_path_map[orig_mat_name]
                binding_api = UsdShade.MaterialBindingAPI.Apply(
                    stage.GetPrimAtPath(subset_path)
                )
                binding_api.Bind(
                    UsdShade.Material(stage.GetPrimAtPath(new_mat_path))
                )


def write_materials(stage, materials):
    """Write extracted materials to the output stage under /Seats/Looks."""
    stage.DefinePrim("/Seats/Looks", "Scope")
    mat_path_map = {}

    for mat_data in materials:
        mat_path = f"/Seats/Looks/{mat_data['name']}"
        mat = UsdShade.Material.Define(stage, mat_path)
        mat_path_map[mat_data["name"]] = mat_path

        for sh_data in mat_data["shaders"]:
            shader_path = f"{mat_path}/{sh_data['name']}"
            shader = UsdShade.Shader.Define(stage, shader_path)
            if sh_data["id"]:
                shader.CreateIdAttr(sh_data["id"])

            shader_prim = shader.GetPrim()
            if sh_data.get("implementationSource"):
                shader_prim.CreateAttribute(
                    "info:implementationSource",
                    Sdf.ValueTypeNames.Token,
                    custom=False,
                ).Set(sh_data["implementationSource"])
            if sh_data.get("mdl_sourceAsset"):
                shader_prim.CreateAttribute(
                    "info:mdl:sourceAsset",
                    Sdf.ValueTypeNames.Asset,
                    custom=False,
                ).Set(sh_data["mdl_sourceAsset"])
            if sh_data.get("mdl_subIdentifier"):
                shader_prim.CreateAttribute(
                    "info:mdl:sourceAsset:subIdentifier",
                    Sdf.ValueTypeNames.Token,
                    custom=False,
                ).Set(sh_data["mdl_subIdentifier"])

            for inp_name, inp_info in sh_data["inputs"].items():
                val = inp_info["value"]
                type_name = inp_info["type"]
                inp = shader.CreateInput(
                    inp_name, Sdf.ValueTypeNames.Find(type_name)
                )
                inp.Set(val)

            shader.CreateOutput("out", Sdf.ValueTypeNames.Token)

        for out_data in mat_data.get("outputs", []):
            render_ctx = out_data["render_context"]
            source_name = out_data["source_name"]
            first_shader = mat_data["shaders"][0]["name"] if mat_data["shaders"] else None
            if not first_shader:
                continue
            shader_api = UsdShade.Shader(
                stage.GetPrimAtPath(f"{mat_path}/{first_shader}")
            ).ConnectableAPI()
            if "displacement" in render_ctx:
                mat.CreateDisplacementOutput(renderContext="mdl").ConnectToSource(
                    shader_api, source_name
                )
            elif "surface" in render_ctx:
                mat.CreateSurfaceOutput(renderContext="mdl").ConnectToSource(
                    shader_api, source_name
                )
            elif "volume" in render_ctx:
                mat.CreateVolumeOutput(renderContext="mdl").ConnectToSource(
                    shader_api, source_name
                )

        if not mat_data.get("outputs") and mat_data["shaders"]:
            sh = mat_data["shaders"][0]
            if sh.get("id") and "UsdPreviewSurface" in str(sh["id"]):
                shader_api = UsdShade.Shader(
                    stage.GetPrimAtPath(f"{mat_path}/{sh['name']}")
                ).ConnectableAPI()
                mat.CreateSurfaceOutput().ConnectToSource(shader_api, "surface")

    return mat_path_map


# ── Main ──────────────────────────────────────────────────────────────────

def main():
    print("Loading source USD for prototype extraction...")
    source_stage = Usd.Stage.Open(SOURCE_USD)

    print("Extracting prototype mesh from Chair 0...")
    proto_data = extract_prototype_data(source_stage)
    print(f"  Points: {len(proto_data['points'])}")
    print(f"  Faces:  {len(proto_data['faceVertexCounts'])}")
    print(f"  Subsets: {len(proto_data['subsets'])}")

    print("Extracting materials...")
    materials = extract_materials(source_stage)
    print(f"  {len(materials)} materials")

    print(f"Loading row heights from {os.path.basename(ROW_HEIGHTS_PATH)}...")
    row_heights = _load_row_heights()
    print(f"  {len(row_heights)} row levels")

    print(f"Loading seat data from {INPUT_JSON}...")
    with open(INPUT_JSON, encoding="utf-8") as f:
        seats = json.load(f)
    print(f"  {len(seats)} seats loaded")

    # ── Deduplicate prim names (same logic as generate_seat_preview.py) ──
    seen = {}
    for s in seats:
        pn = sanitize(s["id"])
        sec = sanitize(s.get("section", s["id"].split("-")[0]))
        key = (sec, pn)
        if key in seen:
            seen[key] += 1
            s["_prim"] = f"{pn}_d{seen[key]}"
        else:
            seen[key] = 0
            s["_prim"] = pn

    sections = {}
    for s in seats:
        sec = sanitize(s.get("section", s["id"].split("-")[0]))
        sections.setdefault(sec, []).append(s)

    # ── Create output stage ──
    print(f"Creating {OUTPUT_USDA}...")
    stage = Usd.Stage.CreateNew(OUTPUT_USDA)
    stage.SetMetadata("upAxis", "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 0.001)

    root = UsdGeom.Xform.Define(stage, "/Seats")
    stage.SetDefaultPrim(root.GetPrim())

    # ── Materials ──
    mat_path_map = write_materials(stage, materials)

    # ── Define prototype chair once under /Seats/_Prototype ──
    proto_xform = UsdGeom.Xform.Define(stage, "/Seats/_Prototype")
    create_mesh_prim(
        stage, "/Seats/_Prototype/ChairMesh", proto_data, mat_path_map
    )
    # Hide the prototype itself — seats reference it via inherits
    proto_xform.GetVisibilityAttr().Set(UsdGeom.Tokens.invisible)

    # ── Create seat Xforms per section ──
    total = 0
    for sec_name in sorted(sections):
        sec_seats = sections[sec_name]
        sec_path = f"/Seats/{sec_name}"
        UsdGeom.Xform.Define(stage, sec_path)

        for s in sec_seats:
            prim_name = s["_prim"]
            seat_path = f"{sec_path}/{prim_name}"

            seat_xform = UsdGeom.Xform.Define(stage, seat_path)
            seat_prim = seat_xform.GetPrim()

            seat_prim.GetInherits().AddInherit("/Seats/_Prototype")

            # Override visibility so inherited "invisible" doesn't hide seats
            seat_xform.GetVisibilityAttr().Set(UsdGeom.Tokens.inherited)

            x = s["x"]
            y = s["y"]
            rot = s.get("rotation", 0.0)
            tier = s.get("tier", "upper")

            row_key = str(s.get("row", ""))
            if row_key == "WC":
                row_key = "WC"
            z = row_heights.get(row_key, 0.0)

            seat_xform.AddTranslateOp().Set(Gf.Vec3d(x, y, z))
            seat_xform.AddRotateZOp().Set(rot + ROTATION_OFFSET)
            seat_xform.AddScaleOp().Set(
                Gf.Vec3f(PROTO_SCALE, PROTO_SCALE, PROTO_SCALE)
            )

            color = TIER_COLORS.get(tier, DEFAULT_COLOR)
            pv_api = UsdGeom.PrimvarsAPI(seat_prim)
            display_pv = pv_api.CreatePrimvar(
                "displayColor",
                Sdf.ValueTypeNames.Color3fArray,
                UsdGeom.Tokens.constant,
            )
            display_pv.Set(Vt.Vec3fArray([color]))

            total += 1

        print(f"  Section {sec_name}: {len(sec_seats)} seats")

    stage.GetRootLayer().Save()

    file_size = os.path.getsize(OUTPUT_USDA)
    size_mb = file_size / (1024 * 1024)
    print(f"\nDone!  {OUTPUT_USDA}")
    print(f"  {total} seat prims, {size_mb:.1f} MB")


if __name__ == "__main__":
    main()
