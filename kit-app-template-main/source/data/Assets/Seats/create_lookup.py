"""Create seats_lookup.json for ALL seats (not filtered by availability).

Reads the full seat list from chairs_data.json (never filtered) and the
world transform from the composed main_scene.usda. This ensures the lookup
always contains every seat so the Kit extension can distinguish "not found"
from "not available" at runtime.

Requires: pxr (OpenUSD)
"""

import json
import os
from pxr import Usd, UsdGeom, Gf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CHAIRS_JSON = os.path.join(SCRIPT_DIR, "chairs_data.json")
MAIN_SCENE = os.path.join(SCRIPT_DIR, "..", "..", "scenes", "main_scene.usda")
OUTPUT = os.path.join(SCRIPT_DIR, "..", "..", "..", "extensions",
                      "younite.navmesh_route_extension", "config", "seats_lookup.json")

INSTANCER_PRIM_PATH = "/World/Skandinavium/seats_instanced/SeatInstancer"


def main():
    with open(CHAIRS_JSON) as f:
        chairs = json.load(f)
    print(f"Loaded {len(chairs)} chairs from chairs_data.json")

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

    print(f"Building world-space lookup...")

    lookup = {}
    for chair in chairs:
        seat_id = chair["name"].split("_")[-1]
        t = chair["translate"]
        world_pos = world_mtx.Transform(Gf.Vec3d(t[0], t[1], t[2]))
        lookup[seat_id] = [round(world_pos[0], 1),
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
