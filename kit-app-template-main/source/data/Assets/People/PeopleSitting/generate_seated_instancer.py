"""
Generate a PointInstancer USD file that places sitting people at every seat
position from extracted_seats_with_rows.json.

Coordinate system matches seats_instanced.usda: metersPerUnit = 0.001, upAxis = "Z".

Uses the PeopleSitting character wrapper files as prototype references.
Each wrapper already has the Props + Animations references and SkelBindingAPI
bindings with root-relative paths that USD's reference composition will remap
automatically into the PointInstancer's prototype namespace.
"""
import json
import math
import os
import random

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEAT_DATA = os.path.join(SCRIPT_DIR, "..", "..", "Seats", "Data", "extracted_seats_with_rows.json")
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "..", "..", "..", "Instances", "seated_people_pointinstancer.usda")

PROTOTYPES = [
    {"name": "sitting_bwom20008m4",  "file": "char_01_bwom20008m4_ANI.usda"},
    {"name": "sitting_cman20003m4",  "file": "char_02_cman20003m4_ANIv00001.usda"},
    {"name": "sitting_cwom0309m4",   "file": "char_03_cwom0309m4_ANIv00004.usda"},
    {"name": "sitting_bman21092m4",  "file": "char_04_bman21092m4_ANIv00002.usda"},
    {"name": "sitting_bman21096m4",  "file": "char_05_bman21096m4_ANIv00002.usda"},
    {"name": "sitting_bman21108m4",  "file": "char_06_bman21108m4_ANIv00001.usda"},
    {"name": "sitting_bwom0324m4",   "file": "char_07_bwom0324m4_ANIv00001.usda"},
    {"name": "sitting_bwom0325m4",   "file": "char_08_bwom0325m4_ANI.usda"},
    {"name": "sitting_bwom0328m4",   "file": "char_09_bwom0328m4_ANIv00001.usda"},
]

WRAPPER_DIR = "../Assets/People/PeopleSitting/characters"

# Adjust if characters appear rotated incorrectly (degrees).
ROTATION_OFFSET_DEG = 0.0

# Scale factor for character prototypes.
# Props/Animations are UE exports (cm). Seats are in mm.
PROTO_SCALE = 10.0

SEED = 42


def rotation_deg_to_quat(deg):
    """Convert a Z-axis rotation in degrees to a quaternion (w, x, y, z)."""
    rad = math.radians(deg + ROTATION_OFFSET_DEG)
    w = math.cos(rad / 2.0)
    z = math.sin(rad / 2.0)
    return (w, 0.0, 0.0, z)


def main():
    with open(SEAT_DATA, "r", encoding="utf-8") as f:
        seats = json.load(f)

    num_seats = len(seats)
    num_protos = len(PROTOTYPES)

    rng = random.Random(SEED)
    proto_indices = [rng.randint(0, num_protos - 1) for _ in range(num_seats)]

    print(f"Seats: {num_seats}")
    print(f"Prototypes: {num_protos}")

    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("#usda 1.0\n")
        f.write("(\n")
        f.write('    defaultPrim = "SeatedPeopleInstancer"\n')
        f.write("    metersPerUnit = 0.001\n")
        f.write('    upAxis = "Z"\n')
        f.write(")\n\n")

        f.write('def PointInstancer "SeatedPeopleInstancer"\n')
        f.write("{\n")

        # Prototypes list
        f.write("    rel prototypes = [\n")
        for i, proto in enumerate(PROTOTYPES):
            comma = "," if i < num_protos - 1 else ""
            f.write(f'        </SeatedPeopleInstancer/{proto["name"]}>{comma}\n')
        f.write("    ]\n\n")

        # Positions
        f.write("    point3f[] positions = [\n")
        for i, seat in enumerate(seats):
            comma = "," if i < num_seats - 1 else ""
            f.write(f'        ({seat["x"]}, {seat["y"]}, {seat["z"]}){comma}\n')
        f.write("    ]\n\n")

        # Orientations
        f.write("    quath[] orientations = [\n")
        for i, seat in enumerate(seats):
            q = rotation_deg_to_quat(seat["rotation"])
            comma = "," if i < num_seats - 1 else ""
            f.write(f"        ({q[0]:.6f}, {q[1]:.6f}, {q[2]:.6f}, {q[3]:.6f}){comma}\n")
        f.write("    ]\n\n")

        # Scales
        f.write("    float3[] scales = [\n")
        for i in range(num_seats):
            comma = "," if i < num_seats - 1 else ""
            f.write(f"        ({PROTO_SCALE}, {PROTO_SCALE}, {PROTO_SCALE}){comma}\n")
        f.write("    ]\n\n")

        # Proto indices
        f.write("    int[] protoIndices = [\n")
        for i, idx in enumerate(proto_indices):
            comma = "," if i < num_seats - 1 else ""
            f.write(f"        {idx}{comma}\n")
        f.write("    ]\n\n")

        # Prototype definitions — reference the wrapper .usda files which
        # already compose Props + Animations + SkelBindingAPI internally.
        # USD's reference path-remapping will fix the skel:animationSource
        # relationship targets automatically.
        for proto in PROTOTYPES:
            f.write(f'    def Xform "{proto["name"]}" (\n')
            f.write(f'        prepend references = @{WRAPPER_DIR}/{proto["file"]}@\n')
            f.write("    )\n")
            f.write("    {\n")
            f.write("    }\n\n")

        f.write("}\n")

    print(f"Generated: {OUTPUT_FILE}")
    print(f"Total instances: {num_seats}")


if __name__ == "__main__":
    main()
