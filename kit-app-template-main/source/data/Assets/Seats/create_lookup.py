"""Create seats_lookup.json directly from the composed USD scene.

Opens main_scene.usda, reads the seatId primvar and instance positions from
the PointInstancer, transforms positions to world space, and writes a compact
lookup JSON to the navmesh_route Kit extension's config folder.

Seat numbers come from the primvars:seatId custom attribute on the instancer,
so the mapping is always correct even when the original numbering has gaps.

No intermediate files needed (chairs_data.json is not used).

Requires: pxr (OpenUSD)
"""

import json
import os
from pxr import Usd, UsdGeom, Gf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MAIN_SCENE = os.path.join(SCRIPT_DIR, "..", "..", "scenes", "main_scene.usda")
OUTPUT = os.path.join(SCRIPT_DIR, "..", "..", "..", "extensions",
                      "younite.navmesh_route_extension", "config", "seats_lookup.json")

INSTANCER_PRIM_PATH = "/World/Skandinavium/seats_instanced/SeatInstancer"


def main():
    scene_path = os.path.normpath(MAIN_SCENE)
    print(f"Opening {scene_path}...")
    stage = Usd.Stage.Open(scene_path)
    if not stage:
        raise RuntimeError(f"Failed to open stage: {scene_path}")

    prim = stage.GetPrimAtPath(INSTANCER_PRIM_PATH)
    if not prim.IsValid():
        raise RuntimeError(f"Prim not found: {INSTANCER_PRIM_PATH}")

    instancer = UsdGeom.PointInstancer(prim)
    positions = instancer.GetPositionsAttr().Get()
    if not positions:
        raise RuntimeError("No positions found on PointInstancer")

    pv_api = UsdGeom.PrimvarsAPI(prim)
    seat_id_pv = pv_api.GetPrimvar("seatId")
    if not seat_id_pv or not seat_id_pv.IsDefined():
        raise RuntimeError("primvars:seatId not found on PointInstancer. "
                           "Regenerate the instancer with generate_instancer.py first.")
    seat_ids = seat_id_pv.Get()
    if len(seat_ids) != len(positions):
        raise RuntimeError(f"seatId count ({len(seat_ids)}) != positions count ({len(positions)})")

    xformable = UsdGeom.Xformable(prim)
    world_mtx = xformable.ComputeLocalToWorldTransform(Usd.TimeCode.Default())

    print(f"Found {len(positions)} instances with seatId primvar")
    print(f"Building world-space lookup...")

    lookup = {}
    for seat_id, pos in zip(seat_ids, positions):
        world_pos = world_mtx.Transform(Gf.Vec3d(pos[0], pos[1], pos[2]))
        lookup[str(seat_id)] = [round(world_pos[0], 1),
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
