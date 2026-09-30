#!/usr/bin/env python3
"""
Regenerate sublayers/collider_layer.usda — PhysX triangle colliders on
Scandinavium walkable/structure meshes.

Does not edit nucleus/. Nested overs must match the composed hierarchy under
/World/Skandinavium (payload defaultPrim Root is that prim).

Same policy as the old overlay + remove_colliders.py: floors, walls, stairs,
bleachers, doors, railings — not chairs, kiosks, glass, roofs, LODs, lights,
empty Mesh prims (no points; PhysX cannot cook), or Datasmith toilet-stall
door elements (`toaletter`; they cook oversized PhysX volumes that steal
point-clicks in the foyer).

Run from repo root (Kit USD libs on PYTHONPATH, or this script locates them)::

    python scripts/generate_scandinavium_collider_layer.py
    python scripts/generate_scandinavium_collider_layer.py --dry-run
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "kit-app-template-main" / "source" / "data"
STADIUM_WRAPPER = DATA_DIR / "Assets" / "Skandinavium" / "scandinavium_asset.usda"
MASTER_PARENT_NAMES = ("MASTERPARENT_Scandi", "MASTERPARENT_Skandi")
OUTPUT_PATH = DATA_DIR / "scenes" / "sublayers" / "collider_layer.usda"

PHYSICS_APIS = (
    "PhysicsCollisionAPI",
    "PhysxCollisionAPI",
    "PhysxTriangleMeshCollisionAPI",
    "PhysicsMeshCollisionAPI",
)

# Name/path must contain one of these (case-insensitive).
ALLOW = (
    "floor",
    "golv",
    "bleach",
    "laktare",
    "stair",
    "trappa",
    "wall",
    "vagg",
    "door",
    "dorr",
    "railing",
    "ramp",
    "beton",
    "betong",
    "foaje",
    "plastmatta",
    "karmar",
    "pelare",
    "parkett",
    "concrete",
    "bjalklag",
    "gallerdurk",
    "linoleum",
    "entrance",
    "threshold",
    "pillar",
    "corridor",
    "aisle",
)

# Exact prim names kept even when they miss ALLOW, hit DENY, or sit in a
# skipped group. Sourced from the previous WIP collider overlay so a
# regenerate does not drop hand-picked meshes. Names that vanished from
# 260909 stay listed in case they return.
MANUAL_KEEP = {
    # Previous overlay extras that the allow-list misses
    "object090",
    "object091",
    "object130",
    "object137",
    "object138",
    "arena_sm_toilet_129",  # was Object090
    "arena_sm_toilet_130",  # was Object091
    "sm_skandi_arena_sm_glas_nya_delen__2",
    "sm_skandi_arena_sm_solid_blocks_inside_004",
    "sm_skandi_arena_sm_solid_blocks_inside_005",
    "sm_skandi_arena_sm_solid_blocks_inside_006",
    "sm_skandi_arena_sm_solid_blocks_inside_007",
    "sm_skandi_arena_sm_sektion_bokstaver_017",
    "sm_skandi_arena_mark___mark_2",
    # Hand-authored on collider_layer (allow-list misses ground/mark; LOD* skipped)
    "lod1473",
    "sm_skandi_arena_sm_ground",
    "sm_skandi_arena_sm_mark___mark_3__visualisering_",
    "sm_skandi_arena_mark___asfalt",
    # Hand-authored NavMeshExcludeAPI on navigation_layer.usda
    "sm_skandi_arena_sm_klinker_grey_pressrum",
    "sm_skandi_arena_sm_golv_kallare_base003",
    "sm_skandi_arena_sm_golv_ljus_betong",
    "sm_skandi_arena_sm_golv_gra_betong",
    "sm_skandi_arena_sm_betong_arena_ramper_01",
    "sm_skandi_arena_sm_tak___ovre_golv_kontrollrum",
    "sm_skandi_arena_sm_golv_kontrollrum",
    "sm_skandi_arena_sm_trappa_kontrollrum",
    "sm_skandi_arena_sm_tygmatta_mork_vip001",
    "sm_skandi_arena_sm_tygmatta_mork_vip002",
    "sm_skandi_arena_sm_tygmatta_mork_vip003",
    "sm_skandi_arena_sm_tygmatta_mork_vip004",
    "sm_skandi_arena_sm_tygmatta_mork_vip005",
    "sm_skandi_arena_sm_tygmatta_mork_vip006",
    "sm_skandi_arena_sm_tygmatta_mork_vip007",
    "sm_skandi_arena_sm_kakel_grey_frolunda_duschar",
    "sm_skandi_arena_sm_betong_lougeer_000",
    "sm_skandi_arena_sm_betong_lougeer_001",
    "sm_skandi_arena_sm_betong_lougeer_002",
    "sm_skandi_arena_sm_betong_lougeer_003",
    "sm_skandi_arena_sm_betong_lougeer_004",
    "sm_skandi_arena_sm_betong_lougeer_005",
    "sm_skandi_arena_sm_blocks_stairs",
    "sm_skandi_arena_sm_inside_blocks_stairs_001",
    "sm_skandi_arena_sm_inside_blocks_stairs_002",
    "sm_skandi_arena_sm_inside_blocks_stairs_003",
    "sm_skandi_arena_sm_inside_blocks_stairs_004",
    "sm_skandi_arena_sm_inside_blocks_stairs_005",
    "sm_skandi_arena_sm_skarmar_002",
    "sm_skandi_arena_sm_rc_railings_foaje_01",
    "sm_skandi_arena_sm_rc_railings_foaje_01_shape",
    "lod20",
    "lod23",
    "lod1440",
    "lod1444",
    "lod1675",
    "lod1926",
    "lod2400",
    "lod2688",
    "lod48934",
    "lod48935",
    "sm_skandi_arena_sm_orange_wall_glod",
    "sm_skandi_arena_sm_wall_white_bredvid_glod",
    # Hand-authored so a camera footprint stops at the foyer wall instead of
    # bleeding through. Orange plate facade 014–017 and the facade posts.
    "sm_skandi_arena_sm_orange_platfasad_interior_014",
    "sm_skandi_arena_sm_orange_platfasad_interior_015",
    "sm_skandi_arena_sm_orange_platfasad_interior_016",
    "sm_skandi_arena_sm_orange_platfasad_interior_017",
    "sm_skandi_arena_sm_fasad_stolpar_del2_konstruktion_000",
    "sm_skandi_arena_sm_fasad_stolpar_del3_konstruktion",
    # Hand-authored foyer stops added on collider_layer after the first set:
    # more facade posts and orange plates, wardrobes, McDonald's, Espresso
    # House, a kiosk, and two elevator shafts. Kiosk/ceiling/shaft would
    # otherwise be denied.
    "sm_skandi_arena_sm_fasad_stolpar_del3_konstruktion_006",
    "sm_skandi_arena_sm_fasad_stolpar_del3_konstruktion_007",
    "sm_skandi_arena_sm_fasad_stolpar_del3_konstruktion_008",
    "sm_skandi_arena_sm_fasad_stolpar_del3_konstruktion_009",
    "sm_skandi_arena_sm_orange_platfasad_interior_027",
    "sm_skandi_arena_sm_orange_platfasad_interior_028",
    "sm_skandi_arena_sm_orange_platfasad_interior_029",
    "sm_skandi_arena_sm_orange_platfasad_interior_030",
    "sm_skandi_arena_sm_garderober",
    "sm_skandi_arena_sm_garderob_socklar_metall_01",
    "sm_skandi_arena_sm_plane001_2",
    "sm_skandi_arena_sm_mcdonalds_disk_red",
    "sm_skandi_arena_sm_mcdonald_sockel_grey",
    "sm_skandi_arena_sm_mcdonalds_stangt",
    "sm_skandi_arena_sm_eh_front_kylar",
    "sm_skandi_arena_sm_espresso_house_sockel_svart",
    "sm_skandi_arena_sm_espresso_house_sockel_metall",
    "sm_skandi_arena_sm_espresso_house_wood",
    "sm_skandi_arena_sm_espresso_house_metal_mesh_ceiling_",
    "sm_skandi_arena_sm_soptunnor_sortering045",
    "sm_skandi_arena_sm_kiosk_bench007",
    "sm_skandi_arena_sm_kiosk_insidor_light_green_002",
    "sm_skandelevatorshaft_004",
    "sm_skandelevatorshaft_025_shape",
    "sm_karmar_159",
    "sm_skandi_arena_sm_golv_unknown_001",
    "sm_skandi_arena_sm_inside_stadium_stairs_000",
    "sm_skandi_arena_sm_inside_stadium_stairs_009",
    # Hand-authored on collider_layer: front-section Object346 (allow-list
    # miss) and the surroundings wheelchair ramp.
    "object346",
    "sm_skandi_arena_wheelchairramp",
    # Old elevator door prims (removed in 260909; new cabs use prefix below)
    "elvdoorc_001",
    "elvdoorc_001_shape",
    "elvdoorc_002",
    "elvdoorc_003",
    "elvdoorc_003_shape",
    "elvdoorc_004",
    "elvdoorc_005",
    "elvdoorc_005_shape",
    "elvdoorc_006",
    "elvdoorc_006_shape",
    "elvdoorc_007",
    "elvdoorc_008",
    "elvdoorc_008_shape",
    "elvdoorc_009",
    "elvdoorc_009_shape",
    "elvdoordual_001_shape",
    "elvdoordual_002_shape",
    "elvdoordual_003_shape",
    "elvdoordual_004_shape",
    "elvdoordual_005_shape",
    "elvdoordual_006_shape",
    "elvdoordual_007_shape",
    "elvdoordual_008_shape",
    "elvdoordual_009_shape",
    "elvdoordual_010_shape",
    "elvdoordual_011_shape",
    "elvdoordual_012_shape",
    "elvdoordual_013_shape",
    "elvdoordual_014_shape",
    "elvdoordual_015_shape",
}

# New elevator cab/door meshes (ElvDoor* was deleted). Shafts stay out.
MANUAL_KEEP_PREFIXES = (
    "sm_skandelevator_",
)

# Skip if any of these appear in path or name.
DENY = (
    "chair",
    "kiosk",
    "screen",
    "banner",
    "sign",
    "lamp",
    "light",
    "hinge",
    "handle",
    "fridge",
    "cabinet",
    "shelf",
    "booth",
    "garbage",
    "bollard",
    "pipe",
    "insulation",
    "emissive",
    "sofa",
    "trash",
    "popcorn",
    "monitor",
    "mixer",
    "glass",
    "window",
    "roof",
    "ceiling",
    "takplat",
    "poster",
    "wastebasket",
    "paperholder",
    "soap",
    "sink",
    "towel",
    "reklam",
    "mdsign",
    "people",
    "crowd",
    "instancer",
    # Datasmith stall-door fragments (SM_Dorrar_toaletter_*). Triangle-mesh
    # cook falls back to a volume far larger than the visible door.
    "toaletter",
)

SKIP_PATH_PARTS = (
    "parent_arenaroof",
    "_03_arenaroof",
    "skandilights",
    "class_objects",
    "looks",
    "_11_swappablesignsscreens",
)


def _ensure_pxr() -> None:
    try:
        from pxr import Usd  # noqa: F401

        return
    except ImportError:
        pass
    cache = (
        REPO_ROOT
        / "kit-app-template-main"
        / "_build"
        / "windows-x86_64"
        / "release"
        / "extscache"
    )
    matches = sorted(cache.glob("omni.usd.libs-*")) if cache.is_dir() else []
    if not matches:
        raise SystemExit(
            "Could not import pxr. Run with Kit USD on PYTHONPATH, or build "
            "kit-app-template-main so extscache/omni.usd.libs-* exists."
        )
    lib = matches[-1]
    sys.path.insert(0, str(lib))
    bin_dir = lib / "bin"
    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


def _is_manual_keep(name: str) -> bool:
    if name in MANUAL_KEEP:
        return True
    if "shaft" in name:
        return False
    return any(name.startswith(prefix) for prefix in MANUAL_KEEP_PREFIXES)


def _should_keep(prim) -> bool:
    path = str(prim.GetPath()).lower()
    name = prim.GetName().lower()
    blob = f"{path} {name}"
    parts = path.split("/")
    if "/mtl" in path or path.endswith("/mtl"):
        return False
    if _is_manual_keep(name):
        return True
    if any(p in SKIP_PATH_PARTS for p in parts):
        return False
    if name.startswith("lod") or "/lod" in path:
        return False
    if any(d in blob for d in DENY):
        return False
    return any(a in blob for a in ALLOW)


@dataclass
class _Node:
    collide: bool = False
    children: dict[str, "_Node"] = field(default_factory=dict)


def _insert(root: _Node, parts: list[str]) -> None:
    node = root
    for i, part in enumerate(parts):
        node = node.children.setdefault(part, _Node())
        if i == len(parts) - 1:
            node.collide = True


def _emit_node(name: str, node: _Node, indent: int) -> list[str]:
    pad = " " * indent
    inner = pad + "    "
    apis = ", ".join(f'"{a}"' for a in PHYSICS_APIS)
    lines: list[str] = []
    if node.collide:
        lines.append(f'{pad}over "{name}" (')
        lines.append(f"{inner}prepend apiSchemas = [{apis}]")
        lines.append(f"{pad})")
        lines.append(f"{pad}{{")
        lines.append(f'{inner}uniform token physics:approximation = "none"')
        lines.append(f"{inner}bool physics:collisionEnabled = 1")
    else:
        lines.append(f'{pad}over "{name}"')
        lines.append(f"{pad}{{")
    for child_name in sorted(node.children):
        lines.extend(_emit_node(child_name, node.children[child_name], indent + 4))
    lines.append(f"{pad}}}")
    return lines


def _mesh_has_points(prim) -> bool:
    """PhysX triangle cook needs authored/composed mesh points."""
    from pxr import UsdGeom

    mesh = UsdGeom.Mesh(prim)
    if not mesh:
        return False
    attr = mesh.GetPointsAttr()
    pts = attr.Get() if attr else None
    return pts is not None and len(pts) > 0


def collect_mesh_paths(stage) -> list[str]:
    from pxr import Usd, UsdGeom

    master = None
    for name in MASTER_PARENT_NAMES:
        candidate = stage.GetPrimAtPath(f"/Root/{name}")
        if candidate and candidate.IsValid():
            master = candidate
            break
    if not master or not master.IsValid():
        raise RuntimeError(
            "Missing /Root/MASTERPARENT_Scandi (or MASTERPARENT_Skandi) on stadium wrapper"
        )
    kept: list[str] = []
    skipped_empty = 0
    for prim in Usd.PrimRange(master):
        if not UsdGeom.Mesh(prim):
            continue
        if not _should_keep(prim):
            continue
        if not _mesh_has_points(prim):
            skipped_empty += 1
            continue
        rel = str(prim.GetPath())
        if not rel.startswith("/Root/"):
            continue
        kept.append(rel[len("/Root/") :])
    if skipped_empty:
        print(f"skipped {skipped_empty} empty Mesh prims (no points — PhysX cannot cook)")
    return kept


def write_layer(paths: list[str], dest: Path) -> None:
    tree = _Node()
    for rel in paths:
        parts = [p for p in rel.split("/") if p]
        if parts:
            _insert(tree, parts)
    body: list[str] = []
    for name in sorted(tree.children):
        body.extend(_emit_node(name, tree.children[name], 8))
    header = """#usda 1.0
#
# Auto-generated PhysX overs for Scandinavium WIP meshes.
# Re-run: python scripts/generate_scandinavium_collider_layer.py
# Do not copy old SC_* paths. Do not edit nucleus/.

over "World"
{
    over "Skandinavium"
    {
"""
    dest.write_text(header + "\n".join(body) + "\n    }\n}\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    _ensure_pxr()
    from pxr import Usd

    if not STADIUM_WRAPPER.is_file():
        raise SystemExit(f"Stadium wrapper not found: {STADIUM_WRAPPER}")

    stage = Usd.Stage.Open(str(STADIUM_WRAPPER))
    if stage is None:
        raise SystemExit(f"Could not open {STADIUM_WRAPPER}")

    paths = collect_mesh_paths(stage)
    print(f"kept {len(paths)} meshes under stadium master parent")
    if args.dry_run:
        for p in paths[:40]:
            print(f"  {p}")
        if len(paths) > 40:
            print(f"  ... {len(paths) - 40} more")
        return

    write_layer(paths, OUTPUT_PATH)
    print(f"wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
