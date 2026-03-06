"""Create seats_lookup.json for ALL seats (not filtered by availability).

Reads the full seat list from extracted_seats_with_rows.json and the world
transform from the composed main_scene.usda.  Seat IDs use the full format
(e.g. "A-4-15").  This ensures the lookup always contains every seat so the
Kit extension can distinguish "not found" from "not available" at runtime.

Wheelchair spots are included (they share the same parent transform).

Requires: pxr (OpenUSD)
"""

import json
import os
from pxr import Usd, UsdGeom, Gf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEATS_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
DATA_DIR = os.path.join(SEATS_DIR, "Data")
SEATS_JSON = os.path.join(DATA_DIR, "extracted_seats_with_rows.json")
MAIN_SCENE = os.path.join(SEATS_DIR, "..", "..", "scenes", "main_scene.usda")
OUTPUT = os.path.join(SEATS_DIR, "..", "..", "..", "extensions",
                      "younite.navmesh_route_extension", "config", "seats_lookup.json")

INSTANCER_PRIM_PATH = "/World/Skandinavium/seats_instanced/SeatInstancer"


def main():
    with open(SEATS_JSON, encoding="utf-8") as f:
        seats = json.load(f)
    print(f"Loaded {len(seats)} seats from extracted_seats_with_rows.json")

    scene_path = os.path.normpath(MAIN_SCENE)
    print(f"Opening {scene_path} for world transform...")
    stage = Usd.Stage.Open(scene_path)
    if not stage:
        raise RuntimeError(f"Failed to open stage: {scene_path}")

    prim = stage.GetPrimAtPath(INSTANCER_PRIM_PATH)
    if not prim.IsValid():
        raise RuntimeError(f"Prim not found: {INSTANCER_PRIM_PATH}")

    xformable = UsdGeom.Xformable(prim)
    world_mtx = xformable.ComputeLocalToWorldTransform(Usd.TimeCode.Default())

    print("Building world-space lookup...")

    lookup = {}
    for s in seats:
        local_pos = Gf.Vec3d(s["x"], s["y"], s.get("z", 0.0))
        world_pos = world_mtx.Transform(local_pos)
        lookup[s["id"]] = [round(world_pos[0], 1),
                           round(world_pos[1], 1),
                           round(world_pos[2], 1)]

    os.makedirs(os.path.dirname(os.path.normpath(OUTPUT)), exist_ok=True)
    out_path = os.path.normpath(OUTPUT)
    with open(out_path, 'w') as f:
        json.dump(lookup, f, separators=(',', ':'))

    size_kb = os.path.getsize(out_path) / 1024
    print(f"\nCreated {out_path}")
    print(f"  {len(lookup)} seats, {size_kb:.0f} KB")


if __name__ == "__main__":
    main()
