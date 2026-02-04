# Resolve merge conflicts in test_scene_nav_mesh.usda by keeping HEAD version
import re

path = r"kit-app-template-main\source\data\scenes\test_scene_nav_mesh.usda"
with open(path, "r", encoding="utf-8", newline=None) as f:
    content = f.read()

# Conflict 2: resolution
content = re.sub(
    r"custom bool overrideClipRange = 0\s*<<<<<<< HEAD\s*uniform int2 resolution = \(1110, 481\)\s*=======\s*uniform int2 resolution = \(1110, 446\)\s*>>>>>>> 3fbf4651f97567ba4b4d8f470524155e39758d9e\s*\}",
    "custom bool overrideClipRange = 0\n                uniform int2 resolution = (1110, 481)\n            }",
    content,
    count=1,
)

# Conflict 3: OmniverseKit_Persp
content = re.sub(
    r"float focusDistance = 400\s*<<<<<<< HEAD\s*custom uniform vector3d omni:kit:centerOfInterest = \(0, 0, -6613\.848215115117\)\s*float3 xformOp:rotateXYZ = \(-37\.675503, -1284\.8881, 3\.126388e-13\)\s*float3 xformOp:scale = \(1, 1, 1\)\s*double3 xformOp:translate = \(2113\.9353537917295, 3906\.9691040915686, -322\.1188682346037\)\s*=======\s*custom uniform vector3d omni:kit:centerOfInterest = \(0, 0, -2490\.708475551287\)\s*float3 xformOp:rotateXYZ = \(-32\.02537, -1258\.6177, 3\.126388e-13\)\s*float3 xformOp:scale = \(1, 1, 1\)\s*double3 xformOp:translate = \(-1035\.5038527731117, 1527\.8848703816395, 2837\.010098658599\)\s*>>>>>>> 3fbf4651f97567ba4b4d8f470524155e39758d9e\s*uniform token\[\] xformOpOrder",
    "float focusDistance = 400\n    custom uniform vector3d omni:kit:centerOfInterest = (0, 0, -6613.848215115117)\n    float3 xformOp:rotateXYZ = (-37.675503, -1284.8881, 3.126388e-13)\n    float3 xformOp:scale = (1, 1, 1)\n    double3 xformOp:translate = (2113.9353537917295, 3906.9691040915686, -322.1188682346037)\n    uniform token[] xformOpOrder",
    content,
    count=1,
)

with open(path, "w", encoding="utf-8", newline="") as f:
    f.write(content)

print("Resolved conflicts. Checking for remaining markers...")
with open(path, "r", encoding="utf-8") as f:
    if "<<<<<<" in f.read():
        print("WARNING: Some conflict markers remain")
    else:
        print("OK: No conflict markers left")
