"""Generate a PointInstancer USD from extracted_seats_with_rows.json.

Uses the enriched DXF-based seat data (with row heights from the 3D model)
instead of the old chairs_data.json.  Key differences from generate_instancer.py:

  * Source: extracted_seats_with_rows.json  (raw CAD x,y,z; tier pivot in instancer)
  * seatId primvar: full IDs like "A-4-15" (not numeric "00")
  * Rotation is explicit → no mirrored prototypes needed (2 protos: chair + highlight)
  * Wheelchair seats: separate invisible Xforms (position markers, no mesh)
  * Coordinate system: mm (metersPerUnit=0.001); prototype mesh scaled ×10 (cm→mm)
  * Auto-generates availability files for half/third capacity variants

Usage:
    python generate_instancer.py            # outputs .usda (text)
    python generate_instancer.py --usdc     # outputs .usdc (binary, smaller/faster)

Requires: pxr (OpenUSD)
"""

from pxr import Usd, UsdGeom, UsdShade, Gf, Vt, Sdf
import argparse
import json
import math
import os

from seat_pivot_offset import visual_seat_xy_mm

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEATS_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
DATA_DIR = os.path.join(SEATS_DIR, "Data")
SOURCE_USD = os.path.join(SEATS_DIR, "SM_Skandi-Seats.usd")
SEATS_JSON = os.path.join(DATA_DIR, "extracted_seats_with_rows.json")
CONFIG_DIR = os.path.normpath(os.path.join(
    SCRIPT_DIR, "..", "..", "..", "..", "extensions",
    "younite.navmesh_route_extension", "config"))

PROTO_SCALE = 10.0
ROTATION_OFFSET = 180.0

# Proto indices:  0 = orange/red (upper),  1 = white (lower),  2 = highlight
LOWER_TIERS = {"lower", "lower2", "extra_lower", "parkett"}


# ── Prototype & material extraction (same as generate_instancer.py) ───────

def extract_prototype_data(stage):
    chair0 = stage.GetPrimAtPath(
        "/World/Stol_Scandinavium/Stol_Scandinavium_00")
    mesh_prim = next(
        c for c in chair0.GetChildren() if c.GetTypeName() == "Mesh")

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
            mat_api = UsdShade.MaterialBindingAPI(child)
            subsets.append({
                "name": child.GetName(),
                "indices": subset.GetIndicesAttr().Get(),
                "familyName": subset.GetFamilyNameAttr().Get(),
                "elementType": subset.GetElementTypeAttr().Get(),
                "materialPath": str(mat_api.GetDirectBinding().GetMaterialPath() or ""),
            })
    data["subsets"] = subsets
    return data


def extract_materials(stage):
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

        mat_data = {"name": mat_prim.GetName(), "shaders": [], "outputs": mat_outputs}
        for shader_prim in mat_prim.GetChildren():
            if shader_prim.GetTypeName() != "Shader":
                continue
            shader = UsdShade.Shader(shader_prim)
            shader_data = {
                "name": shader_prim.GetName(),
                "id": shader.GetIdAttr().Get(),
                "implementationSource": shader_prim.GetAttribute(
                    "info:implementationSource").Get(),
                "mdl_sourceAsset": shader_prim.GetAttribute(
                    "info:mdl:sourceAsset").Get(),
                "mdl_subIdentifier": shader_prim.GetAttribute(
                    "info:mdl:sourceAsset:subIdentifier").Get(),
                "inputs": {},
            }
            for inp in shader.GetInputs():
                val = inp.Get()
                if val is not None:
                    shader_data["inputs"][inp.GetBaseName()] = {
                        "type": str(inp.GetTypeName()), "value": val}
            mat_data["shaders"].append(shader_data)
        materials.append(mat_data)
    return materials


# ── USD helpers ───────────────────────────────────────────────────────────

def write_materials(stage, materials, root="/World"):
    stage.DefinePrim(f"{root}/Looks", "Scope")
    mat_path_map = {}

    for mat_data in materials:
        mat_path = f"{root}/Looks/{mat_data['name']}"
        mat = UsdShade.Material.Define(stage, mat_path)
        mat_path_map[mat_data["name"]] = mat_path

        for sh in mat_data["shaders"]:
            sp = f"{mat_path}/{sh['name']}"
            shader = UsdShade.Shader.Define(stage, sp)
            if sh["id"]:
                shader.CreateIdAttr(sh["id"])
            p = shader.GetPrim()
            if sh.get("implementationSource"):
                p.CreateAttribute("info:implementationSource",
                                  Sdf.ValueTypeNames.Token, custom=False
                                  ).Set(sh["implementationSource"])
            if sh.get("mdl_sourceAsset"):
                p.CreateAttribute("info:mdl:sourceAsset",
                                  Sdf.ValueTypeNames.Asset, custom=False
                                  ).Set(sh["mdl_sourceAsset"])
            if sh.get("mdl_subIdentifier"):
                p.CreateAttribute("info:mdl:sourceAsset:subIdentifier",
                                  Sdf.ValueTypeNames.Token, custom=False
                                  ).Set(sh["mdl_subIdentifier"])
            for inp_name, inp_info in sh["inputs"].items():
                shader.CreateInput(
                    inp_name, Sdf.ValueTypeNames.Find(inp_info["type"])
                ).Set(inp_info["value"])
            shader.CreateOutput("out", Sdf.ValueTypeNames.Token)

        for out_data in mat_data.get("outputs", []):
            rc = out_data["render_context"]
            sn = out_data["source_name"]
            first = mat_data["shaders"][0]["name"] if mat_data["shaders"] else None
            if not first:
                continue
            api = UsdShade.Shader(stage.GetPrimAtPath(
                f"{mat_path}/{first}")).ConnectableAPI()
            if "displacement" in rc:
                mat.CreateDisplacementOutput(renderContext="mdl"
                                             ).ConnectToSource(api, sn)
            elif "surface" in rc:
                mat.CreateSurfaceOutput(renderContext="mdl"
                                        ).ConnectToSource(api, sn)
            elif "volume" in rc:
                mat.CreateVolumeOutput(renderContext="mdl"
                                       ).ConnectToSource(api, sn)

        if not mat_data.get("outputs") and mat_data["shaders"]:
            sh = mat_data["shaders"][0]
            if sh.get("id") and "UsdPreviewSurface" in str(sh["id"]):
                api = UsdShade.Shader(stage.GetPrimAtPath(
                    f"{mat_path}/{sh['name']}")).ConnectableAPI()
                mat.CreateSurfaceOutput().ConnectToSource(api, "surface")

    return mat_path_map


def create_highlight_material(stage, mat_path_map, root="/World"):
    hl_path = f"{root}/Looks/HighlightMaterial"
    hl_mat = UsdShade.Material.Define(stage, hl_path)
    mat_path_map["HighlightMaterial"] = hl_path
    sh_path = f"{hl_path}/HighlightMaterial"
    sh = UsdShade.Shader.Define(stage, sh_path)
    p = sh.GetPrim()
    p.CreateAttribute("info:implementationSource",
                      Sdf.ValueTypeNames.Token, custom=False).Set("sourceAsset")
    p.CreateAttribute("info:mdl:sourceAsset",
                      Sdf.ValueTypeNames.Asset, custom=False
                      ).Set(Sdf.AssetPath("OmniPBR.mdl"))
    p.CreateAttribute("info:mdl:sourceAsset:subIdentifier",
                      Sdf.ValueTypeNames.Token, custom=False).Set("OmniPBR")
    sh.CreateInput("diffuse_color_constant",
                   Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.2, 0.9, 0.3))
    sh.CreateInput("enable_emission",
                   Sdf.ValueTypeNames.Bool).Set(True)
    sh.CreateInput("emissive_color",
                   Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.2, 1.0, 0.3))
    sh.CreateInput("emissive_intensity",
                   Sdf.ValueTypeNames.Float).Set(5000.0)
    sh.CreateOutput("out", Sdf.ValueTypeNames.Token)
    conn = sh.ConnectableAPI()
    hl_mat.CreateSurfaceOutput(renderContext="mdl").ConnectToSource(conn, "out")
    hl_mat.CreateDisplacementOutput(renderContext="mdl").ConnectToSource(conn, "out")
    hl_mat.CreateVolumeOutput(renderContext="mdl").ConnectToSource(conn, "out")


def create_mesh_prim(stage, mesh_path, proto_data, mat_path_map,
                     mat_remap=None):
    mesh = UsdGeom.Mesh.Define(stage, mesh_path)
    mesh.GetPointsAttr().Set(proto_data["points"])
    mesh.GetFaceVertexCountsAttr().Set(proto_data["faceVertexCounts"])
    mesh.GetFaceVertexIndicesAttr().Set(proto_data["faceVertexIndices"])
    if proto_data["normals"]:
        mesh.GetNormalsAttr().Set(proto_data["normals"])
        mesh.SetNormalsInterpolation(proto_data["normals_interpolation"])
    if "uvs" in proto_data:
        pv = UsdGeom.PrimvarsAPI(mesh.GetPrim()).CreatePrimvar(
            "st", Sdf.ValueTypeNames.TexCoord2fArray,
            proto_data["uv_interpolation"])
        pv.Set(proto_data["uvs"])
        if proto_data["uv_indices"]:
            pv.SetIndices(proto_data["uv_indices"])

    for sd in proto_data["subsets"]:
        sp = f"{mesh_path}/{sd['name']}"
        subset = UsdGeom.Subset.Define(stage, sp)
        subset.GetIndicesAttr().Set(sd["indices"])
        if sd["elementType"]:
            subset.GetElementTypeAttr().Set(sd["elementType"])
        if sd["familyName"]:
            subset.GetFamilyNameAttr().Set(sd["familyName"])
        if sd["materialPath"]:
            mat_name = sd["materialPath"].split("/")[-1]
            if mat_remap and mat_name in mat_remap:
                mat_name = mat_remap[mat_name]
            if mat_name in mat_path_map:
                UsdShade.MaterialBindingAPI.Apply(
                    stage.GetPrimAtPath(sp)
                ).Bind(UsdShade.Material(
                    stage.GetPrimAtPath(mat_path_map[mat_name])))


def compute_quaternion_z(angle_deg):
    rad = math.radians(angle_deg)
    return Gf.Quath(math.cos(rad / 2.0), 0.0, 0.0, math.sin(rad / 2.0))


# ── Availability generation ──────────────────────────────────────────────

def generate_availability(all_seats, skip):
    """Pick every Nth seat within each (section, row), return set of IDs."""
    grouped = {}
    for s in all_seats:
        key = (s.get("section", ""), str(s.get("row", "")))
        grouped.setdefault(key, []).append(s)

    available = []
    for key in sorted(grouped):
        row_seats = grouped[key]
        try:
            row_seats.sort(key=lambda s: int(s["seat_number"]))
        except (ValueError, KeyError):
            row_seats.sort(key=lambda s: str(s.get("seat_number", "")))
        for i, seat in enumerate(row_seats):
            if i % skip == 0:
                available.append(seat["id"])
    return available


def write_availability(ids, event_name, filename):
    path = os.path.join(DATA_DIR, filename)
    with open(path, 'w') as f:
        json.dump({"event": event_name, "available_seats": sorted(ids)},
                  f, indent=2)
    print(f"  Wrote {filename} ({len(ids)} seats)")
    return path


# ── Instance arrays ──────────────────────────────────────────────────────

def build_instance_arrays(seats):
    """Build PointInstancer arrays from seat dicts (non-wheelchair only)."""
    pos, ori, scl, idx, ids = [], [], [], [], []
    for s in seats:
        vx, vy = visual_seat_xy_mm(s)
        pos.append(Gf.Vec3f(vx, vy, s["z"]))
        ori.append(compute_quaternion_z(s.get("rotation", 0) + ROTATION_OFFSET))
        scl.append(Gf.Vec3f(PROTO_SCALE, PROTO_SCALE, PROTO_SCALE))
        proto = 1 if s.get("tier", "upper") in LOWER_TIERS else 0
        idx.append(proto)
        ids.append(s["id"])
    return pos, ori, scl, idx, ids


def set_instancer_arrays(instancer, pos, ori, scl, idx, ids):
    instancer.GetPositionsAttr().Set(Vt.Vec3fArray(pos))
    instancer.GetOrientationsAttr().Set(Vt.QuathArray(ori))
    instancer.GetScalesAttr().Set(Vt.Vec3fArray(scl))
    instancer.GetProtoIndicesAttr().Set(Vt.IntArray(idx))

    pv = UsdGeom.PrimvarsAPI(instancer.GetPrim()).CreatePrimvar(
        "seatId", Sdf.ValueTypeNames.StringArray, UsdGeom.Tokens.varying)
    pv.Set(ids)


def filter_by_availability(seats, avail_ids):
    avail_set = set(avail_ids)
    return [s for s in seats if s["id"] in avail_set]


# ── Lookup generation ────────────────────────────────────────────────────

def write_lookup(all_seats):
    """Write seats_lookup.json mapping seat ID → [x, y, z]."""
    lookup = {}
    for s in all_seats:
        lookup[s["id"]] = [round(s["x"], 1), round(s["y"], 1), round(s["z"], 1)]

    os.makedirs(CONFIG_DIR, exist_ok=True)
    out = os.path.join(CONFIG_DIR, "seats_lookup.json")
    with open(out, 'w') as f:
        json.dump(lookup, f, separators=(',', ':'))
    print(f"  Wrote seats_lookup.json ({len(lookup)} seats, "
          f"{os.path.getsize(out) / 1024:.0f} KB)")


# ── Variant config ───────────────────────────────────────────────────────

def write_variant_config(variant_specs):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    config = {}
    for name, avail_file in variant_specs:
        if avail_file:
            config_name = f"availability_{name}.json"
            src = os.path.normpath(
                avail_file if os.path.isabs(avail_file)
                else os.path.join(DATA_DIR, avail_file))
            dst = os.path.join(CONFIG_DIR, config_name)
            with open(src) as f:
                data = json.load(f)
            with open(dst, 'w') as f:
                json.dump(data, f, separators=(',', ':'))
            config[name] = config_name
        else:
            config[name] = None

    out = os.path.join(CONFIG_DIR, "seating_variants.json")
    with open(out, 'w') as f:
        json.dump(config, f, indent=2)
    print(f"  Wrote seating_variants.json -> {out}")


# ── Main ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Generate PointInstancer USD from extracted seat data")
    parser.add_argument("--usdc", action="store_true",
                        help="Output binary .usdc instead of text .usda")
    args = parser.parse_args()

    ext = ".usdc" if args.usdc else ".usda"
    output_path = os.path.join(SEATS_DIR, f"seats_instanced{ext}")

    print("Loading source USD for prototype...")
    source_stage = Usd.Stage.Open(SOURCE_USD)
    proto_data = extract_prototype_data(source_stage)
    print(f"  Prototype: {len(proto_data['points'])} pts, "
          f"{len(proto_data['faceVertexCounts'])} faces")

    materials = extract_materials(source_stage)
    print(f"  {len(materials)} materials extracted")

    print(f"Loading seats from {os.path.basename(SEATS_JSON)}...")
    with open(SEATS_JSON, encoding="utf-8") as f:
        all_seats = json.load(f)
    print(f"  {len(all_seats)} total seats")

    chair_seats = [s for s in all_seats
                   if s.get("tier") not in ("wheelchair", "companion")]
    wc_seats = [s for s in all_seats if s.get("tier") == "wheelchair"]
    comp_seats = [s for s in all_seats if s.get("tier") == "companion"]
    print(f"  {len(chair_seats)} chairs + {len(wc_seats)} wheelchair spots"
          f" + {len(comp_seats)} companion seats")

    # ── Generate availability files ──
    # Wheelchair spots are always available in every variant.
    wc_ids = [s["id"] for s in wc_seats]
    print("\nGenerating availability files...")
    all_ids = [s["id"] for s in chair_seats] + wc_ids
    all_file = write_availability(
        all_ids, "all_seats", "availability_all_seats.json")

    half_ids = generate_availability(chair_seats, skip=2) + wc_ids
    half_file = write_availability(
        half_ids, "half_capacity", "availability_half.json")

    third_ids = generate_availability(chair_seats, skip=3) + wc_ids
    third_file = write_availability(
        third_ids, "one_third_capacity", "availability_third.json")

    variant_specs = [
        ("all_seats", all_file),
        ("half_capacity", half_file),
        ("one_third_capacity", third_file),
    ]

    # ── Create output stage ──
    print(f"\nCreating {os.path.basename(output_path)}...")
    stage = Usd.Stage.CreateNew(output_path)
    stage.SetMetadata("upAxis", "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 0.001)
    stage.SetStartTimeCode(0)
    stage.SetEndTimeCode(100)
    stage.SetTimeCodesPerSecond(60)

    world = UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(world.GetPrim())

    # ── Materials ──
    mat_path_map = write_materials(stage, materials)
    create_highlight_material(stage, mat_path_map)

    # ── Prototypes ──
    # 0 = Chair (orange/red, upper tier)
    # 1 = ChairWhite (lower tier)
    # 2 = ChairHighlight (green glow, used at runtime)
    instancer = UsdGeom.PointInstancer.Define(stage, "/World/SeatInstancer")
    proto_scope = stage.DefinePrim("/World/SeatInstancer/Prototypes", "Scope")
    proto_scope.SetSpecifier(Sdf.SpecifierDef)

    UsdGeom.Xform.Define(
        stage, "/World/SeatInstancer/Prototypes/Chair")
    create_mesh_prim(
        stage, "/World/SeatInstancer/Prototypes/Chair/ChairMesh",
        proto_data, mat_path_map)

    white_remap = {"UnrealMaterial": "Material__15"}
    UsdGeom.Xform.Define(
        stage, "/World/SeatInstancer/Prototypes/ChairWhite")
    create_mesh_prim(
        stage, "/World/SeatInstancer/Prototypes/ChairWhite/ChairMesh",
        proto_data, mat_path_map, mat_remap=white_remap)

    hl_remap = {"UnrealMaterial": "HighlightMaterial",
                "Material__15": "HighlightMaterial"}
    UsdGeom.Xform.Define(
        stage, "/World/SeatInstancer/Prototypes/ChairHighlight")
    create_mesh_prim(
        stage, "/World/SeatInstancer/Prototypes/ChairHighlight/ChairMesh",
        proto_data, mat_path_map, mat_remap=hl_remap)

    instancer.GetPrototypesRel().SetTargets([
        Sdf.Path("/World/SeatInstancer/Prototypes/Chair"),
        Sdf.Path("/World/SeatInstancer/Prototypes/ChairWhite"),
        Sdf.Path("/World/SeatInstancer/Prototypes/ChairHighlight"),
    ])

    # ── VariantSet "seating" ──
    instancer_prim = instancer.GetPrim()
    vset = instancer_prim.GetVariantSets().AddVariantSet("seating")

    comp_pos, comp_ori, comp_scl, comp_idx, comp_ids = \
        build_instance_arrays(comp_seats) if comp_seats else ([], [], [], [], [])

    for vname, avail_file in variant_specs:
        if avail_file:
            with open(avail_file) as f:
                avail_data = json.load(f)
            seats = filter_by_availability(chair_seats, avail_data["available_seats"])
        else:
            seats = chair_seats

        pos, ori, scl, idx, ids = build_instance_arrays(seats)
        pos += comp_pos
        ori += comp_ori
        scl += comp_scl
        idx += comp_idx
        ids += comp_ids
        n_upper = sum(1 for i in idx if i == 0)
        n_lower = sum(1 for i in idx if i == 1)
        print(f"  Variant '{vname}': {len(seats)} chairs + {len(comp_seats)} "
              f"companion (upper/red={n_upper}, lower/white={n_lower})")

        vset.AddVariant(vname)
        vset.SetVariantSelection(vname)
        with vset.GetVariantEditContext():
            set_instancer_arrays(instancer, pos, ori, scl, idx, ids)

    # ── Event variant (from separate event extraction) ──
    EVENT_SEATS_JSON = os.path.join(DATA_DIR, "extracted_event_seats.json")
    if os.path.isfile(EVENT_SEATS_JSON):
        print(f"\nLoading event seats from {os.path.basename(EVENT_SEATS_JSON)}...")
        with open(EVENT_SEATS_JSON, encoding="utf-8") as f:
            event_all = json.load(f)
        event_chairs = [s for s in event_all
                        if s.get("tier") not in ("wheelchair", "companion")]
        event_wc = [s for s in event_all if s.get("tier") == "wheelchair"]
        event_comp = [s for s in event_all if s.get("tier") == "companion"]
        print(f"  {len(event_chairs)} chairs + {len(event_wc)} wheelchair spots"
              f" + {len(event_comp)} companion seats")

        ev_comp_pos, ev_comp_ori, ev_comp_scl, ev_comp_idx, ev_comp_ids = \
            build_instance_arrays(event_comp) if event_comp else ([], [], [], [], [])

        vname = "event_playstation_c"
        pos, ori, scl, idx, ids = build_instance_arrays(event_chairs)
        pos += ev_comp_pos
        ori += ev_comp_ori
        scl += ev_comp_scl
        idx += ev_comp_idx
        ids += ev_comp_ids
        n_upper = sum(1 for i in idx if i == 0)
        n_lower = sum(1 for i in idx if i == 1)
        print(f"  Variant '{vname}': {len(event_chairs)} chairs + "
              f"{len(event_comp)} companion "
              f"(upper/red={n_upper}, lower/white={n_lower})")

        vset.AddVariant(vname)
        vset.SetVariantSelection(vname)
        with vset.GetVariantEditContext():
            set_instancer_arrays(instancer, pos, ori, scl, idx, ids)

        event_wc_ids = [s["id"] for s in event_wc]
        event_avail_ids = [s["id"] for s in event_chairs] + event_wc_ids
        event_avail_file = write_availability(
            event_avail_ids, vname, "availability_event_playstation_c.json")
        variant_specs.append((vname, event_avail_file))

    vset.SetVariantSelection("all_seats")

    # ── Wheelchair spots (position-only Xforms) ──
    if wc_seats:
        wc_scope = UsdGeom.Xform.Define(stage, "/World/WheelchairSpots")
        for s in wc_seats:
            safe_name = s["id"].replace("-", "_")
            xf = UsdGeom.Xform.Define(
                stage, f"/World/WheelchairSpots/{safe_name}")
            xf.AddTranslateOp().Set(Gf.Vec3d(s["x"], s["y"], s["z"]))
            xf.AddRotateZOp().Set(s.get("rotation", 0.0))
            xf_prim = xf.GetPrim()
            xf_prim.CreateAttribute(
                "seatId", Sdf.ValueTypeNames.String, custom=True
            ).Set(s["id"])
        print(f"  {len(wc_seats)} wheelchair Xforms under /World/WheelchairSpots")

    stage.GetRootLayer().Save()

    # ── Config files ──
    print("\nWriting config files...")
    write_variant_config(variant_specs)
    print("  NOTE: Run create_lookup.py separately to generate world-space seats_lookup.json")

    file_size = os.path.getsize(output_path)
    print(f"\nDone!  {output_path}")
    print(f"  File size: {file_size / (1024*1024):.1f} MB")
    print(f"  Prototypes: 3 (ChairRed + ChairWhite + ChairHighlight)")
    print(f"  Variants: {[v[0] for v in variant_specs]}")
    print(f"  Wheelchair spots: {len(wc_seats)}")
    print(f"  Companion seats: {len(comp_seats)} (visual only, all variants)")


if __name__ == "__main__":
    main()
