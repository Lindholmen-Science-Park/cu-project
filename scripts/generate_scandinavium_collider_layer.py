#!/usr/bin/env python3
"""
Regenerate sublayers/collider_layer.usda — PhysX triangle colliders on
WIP Scandinavium walkable/structure meshes.

Does not edit nucleus/. Nested overs must match the composed hierarchy under
/World/Skandinavium (payload defaultPrim Root is that prim).

Same policy as the old overlay + remove_colliders.py: floors, walls, stairs,
bleachers, doors, railings — not chairs, kiosks, glass, roofs, LODs, lights,
or Datasmith toilet-stall door elements (`toaletter`; they cook oversized
PhysX volumes that steal point-clicks in the foyer).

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
STADIUM_WRAPPER = DATA_DIR / "Assets" / "Skandinavium" / "scandinavium_asset_wip260901.usda"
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
    "lod",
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
    "skandilights",
    "class_objects",
    "looks",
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


def _should_keep(prim) -> bool:
    path = str(prim.GetPath()).lower()
    name = prim.GetName().lower()
    blob = f"{path} {name}"
    parts = path.split("/")
    if any(p in SKIP_PATH_PARTS for p in parts):
        return False
    if "/mtl" in path or path.endswith("/mtl"):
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


def collect_mesh_paths(stage) -> list[str]:
    from pxr import Usd, UsdGeom

    master = stage.GetPrimAtPath("/Root/MASTERPARENT_Skandi")
    if not master or not master.IsValid():
        raise RuntimeError("Missing /Root/MASTERPARENT_Skandi on stadium wrapper")
    kept: list[str] = []
    for prim in Usd.PrimRange(master):
        if not UsdGeom.Mesh(prim):
            continue
        if not _should_keep(prim):
            continue
        rel = str(prim.GetPath())
        if not rel.startswith("/Root/"):
            continue
        kept.append(rel[len("/Root/") :])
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
    print(f"kept {len(paths)} meshes under MASTERPARENT_Skandi")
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
