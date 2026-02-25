"""
Generate a PointInstancer USDA from chairs_data.json with USD VariantSet
support for multiple seating configurations.

Usage:
    # Single variant (backward compatible, all seats):
    python generate_instancer.py

    # Multiple variants:
    python generate_instancer.py --variants all_seats half_capacity:availability.json

    Each variant spec is either:
      name           -> no filter (all seats)
      name:file.json -> filtered by that availability JSON

Requires: pxr (OpenUSD)
"""

from pxr import Usd, UsdGeom, UsdShade, Gf, Vt, Sdf
import argparse
import json
import math
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCE_USD = os.path.join(SCRIPT_DIR, "SM_Skandi-Seats.usd")
CHAIRS_JSON = os.path.join(SCRIPT_DIR, "chairs_data.json")
OUTPUT_USDA = os.path.join(SCRIPT_DIR, "seats_instanced.usda")
CONFIG_DIR = os.path.normpath(os.path.join(
    SCRIPT_DIR, "..", "..", "..", "extensions",
    "younite.navmesh_route_extension", "config"))


def extract_prototype_data(stage):
    """Extract mesh data from Chair 0 to use as the prototype."""
    chair0_xform = stage.GetPrimAtPath("/World/Stol_Scandinavium/Stol_Scandinavium_00")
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
    """Extract material and shader definitions."""
    looks = stage.GetPrimAtPath("/World/Looks")
    materials = []
    for mat_prim in looks.GetChildren():
        if mat_prim.GetTypeName() == "Material":
            mat_data = {"name": mat_prim.GetName(), "shaders": []}

            for shader_prim in mat_prim.GetChildren():
                if shader_prim.GetTypeName() == "Shader":
                    shader = UsdShade.Shader(shader_prim)
                    shader_data = {
                        "name": shader_prim.GetName(),
                        "id": shader.GetIdAttr().Get(),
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


def mirror_points_x(points):
    """Create X-mirrored version of a point array."""
    return Vt.Vec3fArray([Gf.Vec3f(-p[0], p[1], p[2]) for p in points])


def mirror_normals_x(normals):
    """Create X-mirrored normals (flip X component)."""
    return Vt.Vec3fArray([Gf.Vec3f(-n[0], n[1], n[2]) for n in normals])


def compute_quaternion_z(angle_deg):
    """Compute quaternion for rotation around Z axis."""
    angle_rad = math.radians(angle_deg)
    w = math.cos(angle_rad / 2.0)
    z = math.sin(angle_rad / 2.0)
    return Gf.Quath(w, 0.0, 0.0, z)


def create_mesh_prim(stage, mesh_path, proto_data, mat_path_map, mirror_x=False):
    """Create a Mesh prim with all geometry, UVs, and material subsets."""
    mesh = UsdGeom.Mesh.Define(stage, mesh_path)

    points = proto_data["points"]
    normals = proto_data["normals"]

    if mirror_x:
        points = mirror_points_x(points)
        if normals:
            normals = mirror_normals_x(normals)
        fvc = list(proto_data["faceVertexCounts"])
        fvi = list(proto_data["faceVertexIndices"])
        reversed_fvi = []
        offset = 0
        for count in fvc:
            face_indices = fvi[offset:offset + count]
            reversed_fvi.extend(reversed(face_indices))
            offset += count
        mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray(reversed_fvi))
    else:
        mesh.GetFaceVertexIndicesAttr().Set(proto_data["faceVertexIndices"])

    mesh.GetPointsAttr().Set(points)
    mesh.GetFaceVertexCountsAttr().Set(proto_data["faceVertexCounts"])

    if normals:
        mesh.GetNormalsAttr().Set(normals)
        mesh.SetNormalsInterpolation(proto_data["normals_interpolation"])

    if "uvs" in proto_data:
        pv_api = UsdGeom.PrimvarsAPI(mesh.GetPrim())
        st_pv = pv_api.CreatePrimvar(
            "st", Sdf.ValueTypeNames.TexCoord2fArray, proto_data["uv_interpolation"]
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


def filter_chairs(all_chairs, avail_file):
    """Filter chairs by availability JSON. Returns filtered list."""
    if not avail_file:
        return list(all_chairs)
    avail_path = os.path.normpath(
        avail_file if os.path.isabs(avail_file)
        else os.path.join(SCRIPT_DIR, avail_file)
    )
    with open(avail_path) as f:
        avail_data = json.load(f)
    available_set = set(avail_data["available_seats"])
    return [c for c in all_chairs if c["name"].split("_")[-1] in available_set]


def build_instance_arrays(chairs):
    """Build PointInstancer arrays from a list of chair dicts."""
    pos_list, ori_list, scale_list, idx_list, seat_ids = [], [], [], [], []
    for chair in chairs:
        t = chair["translate"]
        pos_list.append(Gf.Vec3f(t[0], t[1], t[2]))
        ori_list.append(compute_quaternion_z(chair["facing_angle_z"]))
        scale_list.append(Gf.Vec3f(1.0, 1.0, 1.0))
        idx_list.append(chair.get("proto_index", 0))
        seat_ids.append(chair["name"].split("_")[-1])
    return pos_list, ori_list, scale_list, idx_list, seat_ids


def set_instancer_arrays(instancer, pos_list, ori_list, scale_list, idx_list, seat_ids):
    """Set all arrays on a PointInstancer prim."""
    instancer.GetPositionsAttr().Set(Vt.Vec3fArray(pos_list))
    instancer.GetOrientationsAttr().Set(Vt.QuathArray(ori_list))
    instancer.GetScalesAttr().Set(Vt.Vec3fArray(scale_list))
    instancer.GetProtoIndicesAttr().Set(Vt.IntArray(idx_list))

    pv_api = UsdGeom.PrimvarsAPI(instancer.GetPrim())
    seat_id_pv = pv_api.CreatePrimvar(
        "seatId", Sdf.ValueTypeNames.StringArray, UsdGeom.Tokens.constant
    )
    seat_id_pv.Set(seat_ids)


def parse_variant_specs(specs):
    """Parse variant specs like 'all_seats' or 'half_capacity:availability.json'."""
    variants = []
    for spec in specs:
        if ':' in spec:
            name, path = spec.split(':', 1)
            variants.append((name, path))
        else:
            variants.append((spec, None))
    return variants


def write_variant_config(variant_specs):
    """Write seating_variants.json to the extension config folder."""
    config = {}
    for name, avail_file in variant_specs:
        if avail_file:
            basename = os.path.basename(avail_file).replace('.json', '')
            config_name = f"availability_{name}.json"
            src = os.path.normpath(
                avail_file if os.path.isabs(avail_file)
                else os.path.join(SCRIPT_DIR, avail_file)
            )
            dst = os.path.join(CONFIG_DIR, config_name)
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(src) as f:
                data = json.load(f)
            with open(dst, 'w') as f:
                json.dump(data, f, separators=(',', ':'))
            config[name] = config_name
            print(f"  Copied availability -> {dst}")
        else:
            config[name] = None

    config_path = os.path.join(CONFIG_DIR, "seating_variants.json")
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)
    print(f"  Wrote variant config -> {config_path}")


def main():
    parser = argparse.ArgumentParser(description="Generate PointInstancer USDA with seating variants")
    parser.add_argument("--variants", nargs="+",
                        help="Variant specs: name or name:availability.json")
    parser.add_argument("availability", nargs="?", default=None,
                        help="(Legacy) Single availability JSON file")
    args = parser.parse_args()

    print("Loading source USD...")
    source_stage = Usd.Stage.Open(SOURCE_USD)

    print("Extracting prototype mesh from Chair 0...")
    proto_data = extract_prototype_data(source_stage)
    print(f"  Points: {len(proto_data['points'])}")
    print(f"  Faces: {len(proto_data['faceVertexCounts'])}")
    print(f"  Subsets: {len(proto_data['subsets'])}")

    print("Loading chairs JSON...")
    with open(CHAIRS_JSON) as f:
        all_chairs = json.load(f)
    print(f"  {len(all_chairs)} chairs loaded")

    # Determine variant specs
    if args.variants:
        variant_specs = parse_variant_specs(args.variants)
    elif args.availability:
        variant_specs = [("all_seats", None), ("filtered", args.availability)]
    else:
        variant_specs = [("all_seats", None)]

    use_variants = len(variant_specs) > 1

    print(f"\nCreating instanced USDA at {OUTPUT_USDA}...")
    if use_variants:
        print(f"  Variants: {[name for name, _ in variant_specs]}")

    stage = Usd.Stage.CreateNew(OUTPUT_USDA)
    stage.SetMetadata("upAxis", "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 0.01)
    stage.SetStartTimeCode(0)
    stage.SetEndTimeCode(100)
    stage.SetTimeCodesPerSecond(60)

    world = UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(world.GetPrim())

    # ── Materials (shared across variants) ──
    stage.DefinePrim("/World/Looks", "Scope")
    materials = extract_materials(source_stage)
    mat_path_map = {}

    for mat_data in materials:
        mat_path = f"/World/Looks/{mat_data['name']}"
        mat = UsdShade.Material.Define(stage, mat_path)
        mat_path_map[mat_data["name"]] = mat_path

        for sh_data in mat_data["shaders"]:
            shader_path = f"{mat_path}/{sh_data['name']}"
            shader = UsdShade.Shader.Define(stage, shader_path)
            if sh_data["id"]:
                shader.CreateIdAttr(sh_data["id"])

            for inp_name, inp_info in sh_data["inputs"].items():
                val = inp_info["value"]
                type_name = inp_info["type"]
                inp = shader.CreateInput(inp_name, Sdf.ValueTypeNames.Find(type_name))
                inp.Set(val)

            if sh_data["id"] and "UsdPreviewSurface" in str(sh_data["id"]):
                mat.CreateSurfaceOutput().ConnectToSource(
                    shader.ConnectableAPI(), "surface"
                )

    # ── PointInstancer ──
    instancer = UsdGeom.PointInstancer.Define(stage, "/World/SeatInstancer")

    # ── Prototypes (shared across variants) ──
    proto_scope = stage.DefinePrim("/World/SeatInstancer/Prototypes", "Scope")
    proto_scope.SetSpecifier(Sdf.SpecifierDef)

    UsdGeom.Xform.Define(stage, "/World/SeatInstancer/Prototypes/Chair")
    create_mesh_prim(
        stage, "/World/SeatInstancer/Prototypes/Chair/ChairMesh",
        proto_data, mat_path_map, mirror_x=False
    )

    UsdGeom.Xform.Define(stage, "/World/SeatInstancer/Prototypes/ChairMirrored")
    create_mesh_prim(
        stage, "/World/SeatInstancer/Prototypes/ChairMirrored/ChairMesh",
        proto_data, mat_path_map, mirror_x=True
    )

    instancer.GetPrototypesRel().SetTargets([
        Sdf.Path("/World/SeatInstancer/Prototypes/Chair"),
        Sdf.Path("/World/SeatInstancer/Prototypes/ChairMirrored"),
    ])

    # ── Variant data ──
    if use_variants:
        instancer_prim = instancer.GetPrim()
        vset = instancer_prim.GetVariantSets().AddVariantSet("seating")

        for variant_name, avail_file in variant_specs:
            chairs = filter_chairs(all_chairs, avail_file)
            pos, ori, scl, idx, ids = build_instance_arrays(chairs)

            normal_count = sum(1 for c in chairs if c.get("proto_index", 0) == 0)
            mirror_count = len(chairs) - normal_count
            print(f"\n  Variant '{variant_name}': {len(chairs)} seats "
                  f"(normal={normal_count}, mirrored={mirror_count})")

            vset.AddVariant(variant_name)
            vset.SetVariantSelection(variant_name)
            with vset.GetVariantEditContext():
                set_instancer_arrays(instancer, pos, ori, scl, idx, ids)

        # Default to first variant
        vset.SetVariantSelection(variant_specs[0][0])
        write_variant_config(variant_specs)
    else:
        chairs = filter_chairs(all_chairs, variant_specs[0][1])
        pos, ori, scl, idx, ids = build_instance_arrays(chairs)

        normal_count = sum(1 for c in chairs if c.get("proto_index", 0) == 0)
        mirror_count = len(chairs) - normal_count
        print(f"  {len(chairs)} seats (normal={normal_count}, mirrored={mirror_count})")

        set_instancer_arrays(instancer, pos, ori, scl, idx, ids)

    stage.GetRootLayer().Save()
    print("\nDone!")

    file_size = os.path.getsize(OUTPUT_USDA)
    source_size = os.path.getsize(SOURCE_USD)
    print(f"\nSource file:  {source_size:>12,} bytes")
    print(f"Output file:  {file_size:>12,} bytes")
    print(f"Reduction:    {(1 - file_size/source_size)*100:.1f}%")
    if use_variants:
        print(f"Variants:     {len(variant_specs)}")
    print(f"Prototypes:   2 (normal + X-mirrored)")


if __name__ == "__main__":
    main()
