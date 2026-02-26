"""
Extract per-chair data (position, rotation, prototype variant) from the
source SM_Skandi-Seats.usd and write it to chairs_data.json.

The source model has 11,887 identical chair meshes placed around a stadium
bowl. Each mesh has the rotation baked into vertex positions. This script:

1. Reads every chair Xform under /World/Stol_Scandinavium
2. Uses Chair 0 as the reference prototype
3. Computes each chair's exact Z-rotation via Kabsch/SVD alignment
4. Detects mirrored chairs (X-reflected variant)
5. Detects per-chair material variant (orange UnrealMaterial vs white Material__15)

proto_index encoding:
  0 = normal + orange, 1 = mirrored + orange,
  2 = normal + white,  3 = mirrored + white

Requires: pxr (OpenUSD), numpy
"""

from pxr import Usd, UsdGeom, UsdShade
import json
import math
import os
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCE_USD = os.path.join(SCRIPT_DIR, "SM_Skandi-Seats.usd")
OUTPUT_JSON = os.path.join(SCRIPT_DIR, "chairs_data.json")


def get_mesh_xy(chair_prim):
    """Return Nx2 numpy array of the chair mesh's XY vertex positions."""
    for child in chair_prim.GetChildren():
        if child.GetTypeName() == "Mesh":
            pts = UsdGeom.Mesh(child).GetPointsAttr().Get()
            return np.array([[p[0], p[1]] for p in pts])
    return None


def fit_rotation_2d(ref_centered, target_centered):
    """Kabsch 2D: find optimal rotation angle and residual error."""
    H = ref_centered.T @ target_centered
    U, S, Vt = np.linalg.svd(H)
    d = np.linalg.det(Vt.T @ U.T)
    R = Vt.T @ np.diag([1, d]) @ U.T
    rotated = (R @ ref_centered.T).T
    residual = np.sqrt(((rotated - target_centered) ** 2).sum(axis=1)).mean()
    angle = math.degrees(math.atan2(R[1, 0], R[0, 0]))
    return angle, residual


def main():
    print(f"Opening {SOURCE_USD}...")
    stage = Usd.Stage.Open(SOURCE_USD)

    print(f"Up axis: {UsdGeom.GetStageUpAxis(stage)}")
    print(f"Meters per unit: {UsdGeom.GetStageMetersPerUnit(stage)}")

    parent = stage.GetPrimAtPath("/World/Stol_Scandinavium")
    children = list(parent.GetChildren())
    print(f"Found {len(children)} chair prims\n")

    # Prepare reference templates from Chair 0
    ref_xy = get_mesh_xy(children[0])
    ref_centroid = ref_xy.mean(axis=0)
    ref_centered = ref_xy - ref_centroid
    ref_mirrored = ref_centered * np.array([-1, 1])  # X-flip variant

    chairs_data = []
    counts = {0: 0, 1: 0, 2: 0, 3: 0}

    for idx, chair_xform in enumerate(children):
        xformable = UsdGeom.Xformable(chair_xform)
        translate = None
        for op in xformable.GetOrderedXformOps():
            if "translate" in str(op.GetOpName()):
                translate = op.Get()
                break

        # Compute rotation via SVD against both prototypes
        target_xy = get_mesh_xy(chair_xform)
        target_centered = target_xy - target_xy.mean(axis=0)

        angle_normal, res_normal = fit_rotation_2d(ref_centered, target_centered)
        angle_mirror, res_mirror = fit_rotation_2d(ref_mirrored, target_centered)

        if res_normal <= res_mirror:
            facing_angle = angle_normal
            mirror_bit = 0
        else:
            facing_angle = angle_mirror
            mirror_bit = 1

        # Detect material variant via GeomSubset bindings
        uses_white = False
        for child in chair_xform.GetChildren():
            if child.GetTypeName() == "Mesh":
                for subset in child.GetChildren():
                    if subset.GetTypeName() == "GeomSubset":
                        mat_path = UsdShade.MaterialBindingAPI(
                            subset).GetDirectBinding().GetMaterialPath()
                        if "Material__15" in str(mat_path):
                            uses_white = True
                            break
                break

        # 0=normal/orange, 1=mirror/orange, 2=normal/white, 3=mirror/white
        proto_index = mirror_bit + (2 if uses_white else 0)
        counts[proto_index] += 1

        chairs_data.append({
            "name": chair_xform.GetName(),
            "path": str(chair_xform.GetPath()),
            "translate": [translate[0], translate[1], translate[2]],
            "facing_angle_z": round(facing_angle, 4),
            "proto_index": proto_index,
            "scale": [1.0, 1.0, 1.0],
            "mesh_count": 1,
        })

        if idx < 5 or idx % 2000 == 0:
            best_res = min(res_normal, res_mirror)
            mat_label = "white" if uses_white else "orange"
            print(f"  {chair_xform.GetName()}: proto={proto_index} ({mat_label}), "
                  f"rotation={facing_angle:.2f} deg, residual={best_res:.4f} cm")

    print(f"\n=== Summary ===")
    print(f"Total chairs:       {len(chairs_data)}")
    print(f"Normal/orange  (0): {counts[0]}")
    print(f"Mirror/orange  (1): {counts[1]}")
    print(f"Normal/white   (2): {counts[2]}")
    print(f"Mirror/white   (3): {counts[3]}")

    with open(OUTPUT_JSON, 'w') as f:
        json.dump(chairs_data, f, indent=2)
    print(f"Saved to {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
