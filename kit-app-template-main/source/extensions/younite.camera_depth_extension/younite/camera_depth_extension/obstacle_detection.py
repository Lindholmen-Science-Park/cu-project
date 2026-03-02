"""
Obstacle detection by comparing a camera depth point cloud to the live virtual scene.

For each captured point, re-casts a ray from the camera position towards the
point through the current virtual scene.  If the ray still hits at (or very
near) the original point position the geometry is unchanged — skip it.  If
the ray misses or lands far from the original position, the geometry was
removed (or never existed in the virtual model) — that is a "ghost point"
representing a real-world obstacle.

This approach works identically for:
  - **Test data** (virtual capture → remove object → detect ghost)
  - **Real-world data** (sensor point cloud → compare against virtual model
    using a virtual camera at the same physical position)

Ghost footprints are projected onto the XZ ground plane, clustered into
rectangles, and written as NavMesh-blocking area meshes on the navigation
sublayer.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import numpy as np

import carb._carb as _carb_c
import omni.physx
import omni.kit.app

_NAV_LAYER_FILENAME = "navigation_layer.usda"
OBSTACLES_PARENT_PATH = "/World/CameraDepthObstacles"
MAX_OBSTACLE_SLOTS = 10
GROUND_OFFSET = 0.5          # flat mesh sits 0.5 cm above ground

# Ghost detection threshold (cm, matching stage units)
MATCH_TOLERANCE = 20.0       # re-cast hit within this of stored point → still exists
MAX_RAY_DISTANCE = 100_000.0 # 1 km

# Clustering
GRID_CELL_SIZE = 50.0        # cm — XZ clustering grid
MIN_POINTS_PER_CLUSTER = 3

# How many raycasts before yielding to the event loop
RAYS_PER_YIELD = 5000


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _find_nav_layer(stage):
    from pxr import Sdf
    root_layer = stage.GetRootLayer()
    for sub_path in root_layer.subLayerPaths:
        if _NAV_LAYER_FILENAME in sub_path:
            layer = Sdf.Layer.FindRelativeToLayer(root_layer, sub_path)
            if layer:
                return layer
    return None


def _next_obstacle_slot(used: set) -> Optional[str]:
    for n in range(1, MAX_OBSTACLE_SLOTS + 1):
        if n not in used:
            return f"camera_depth_obstacle_{n:02d}"
    return None


def _raycast_floor_y(cx: float, cz: float, start_y: float) -> Optional[float]:
    """Cast a ray straight down from (cx, start_y, cz) and return hit Y."""
    sq = omni.physx.get_physx_scene_query_interface()
    origin = _carb_c.Float3(cx, start_y, cz)
    direction = _carb_c.Float3(0.0, -1.0, 0.0)
    hit = sq.raycast_closest(origin, direction, float(MAX_RAY_DISTANCE), True)
    if hit and hit.get("hit", False):
        pos = hit.get("position")
        if pos is not None:
            return float(pos[1])
    return None


def _cluster_ghost_footprints(
    ghost_points: np.ndarray,
) -> List[Tuple[float, float, float, float]]:
    """Grid-based clustering of ghost point XZ footprints.

    Returns (center_x, center_z, half_w, half_d) per cluster.
    """
    if len(ghost_points) < MIN_POINTS_PER_CLUSTER:
        return []

    xs = ghost_points[:, 0]
    zs = ghost_points[:, 2]

    cell_x = np.floor(xs / GRID_CELL_SIZE).astype(int)
    cell_z = np.floor(zs / GRID_CELL_SIZE).astype(int)

    cells: Dict[Tuple[int, int], int] = {}
    for cx, cz in zip(cell_x, cell_z):
        key = (int(cx), int(cz))
        cells[key] = cells.get(key, 0) + 1

    occupied = {k for k, v in cells.items() if v >= MIN_POINTS_PER_CLUSTER}
    if not occupied:
        occupied = {k for k, v in cells.items() if v >= 1}
    if not occupied:
        return []

    # BFS to merge adjacent cells into rectangular clusters
    visited: set = set()
    clusters: List[set] = []
    for cell in occupied:
        if cell in visited:
            continue
        cluster: set = set()
        queue = [cell]
        while queue:
            c = queue.pop()
            if c in visited or c not in occupied:
                continue
            visited.add(c)
            cluster.add(c)
            cx, cz = c
            for dx, dz in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nb = (cx + dx, cz + dz)
                if nb in occupied and nb not in visited:
                    queue.append(nb)
        if cluster:
            clusters.append(cluster)

    bboxes: List[Tuple[float, float, float, float]] = []
    for cluster in clusters:
        x_indices = [c[0] for c in cluster]
        z_indices = [c[1] for c in cluster]
        x_min = min(x_indices) * GRID_CELL_SIZE
        x_max = (max(x_indices) + 1) * GRID_CELL_SIZE
        z_min = min(z_indices) * GRID_CELL_SIZE
        z_max = (max(z_indices) + 1) * GRID_CELL_SIZE
        center_x = (x_min + x_max) * 0.5
        center_z = (z_min + z_max) * 0.5
        half_w = (x_max - x_min) * 0.5
        half_d = (z_max - z_min) * 0.5
        bboxes.append((center_x, center_z, half_w, half_d))

    return bboxes[:MAX_OBSTACLE_SLOTS]


def _ensure_obstacle_material(stage, layer):
    from pxr import Gf, Sdf, Usd, UsdShade

    mat_path = f"{OBSTACLES_PARENT_PATH}/ObstacleMaterial"
    prim = stage.GetPrimAtPath(mat_path)
    if prim and prim.IsValid():
        mat = UsdShade.Material(prim)
        if mat:
            return mat

    with Usd.EditContext(stage, layer):
        mat = UsdShade.Material.Define(stage, mat_path)
        shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(
            Gf.Vec3f(1.0, 0.3, 0.0))
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(
            Gf.Vec3f(1.5, 0.45, 0.0))
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.45)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


# ------------------------------------------------------------------
# Ghost point detection (async — camera re-cast against virtual scene)
# ------------------------------------------------------------------

async def detect_and_create_areas(
    points_prim_path: str,
    camera_prim_path: str,
) -> int:
    """Detect ghost points by re-casting from camera and create NavMesh areas.

    For each captured point, shoots a ray from the camera origin towards the
    point.  If the current virtual scene still has geometry at that position,
    the point is skipped.  If not, it is a ghost — the geometry was removed
    (test case) or never existed in the virtual model (real-world sensor data).

    Returns the number of obstacle areas created.
    """
    import omni.usd
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

    stage = omni.usd.get_context().get_stage()
    if not stage:
        raise RuntimeError("No stage available")

    # -- Read captured point cloud --
    pts_prim = stage.GetPrimAtPath(points_prim_path)
    if not pts_prim or not pts_prim.IsValid():
        raise RuntimeError(f"Point cloud prim not found: {points_prim_path}")

    pts = UsdGeom.Points(pts_prim)
    raw_points = pts.GetPointsAttr().Get()
    if not raw_points or len(raw_points) == 0:
        print("[camera_depth] No points in point cloud")
        return 0

    arr = np.array([[p[0], p[1], p[2]] for p in raw_points], dtype=np.float32)
    total = len(arr)

    # -- Get camera origin for re-cast --
    cam_prim = stage.GetPrimAtPath(camera_prim_path)
    if not cam_prim or not cam_prim.IsValid():
        raise RuntimeError(f"Camera prim not found: {camera_prim_path}")

    cache = UsdGeom.XformCache()
    cam_T_world = cache.GetLocalToWorldTransform(cam_prim)
    cam_origin = cam_T_world.Transform(Gf.Vec3d(0, 0, 0))
    cam_origin_f3 = _carb_c.Float3(
        float(cam_origin[0]), float(cam_origin[1]), float(cam_origin[2]))

    print(f"[camera_depth] Analyzing {total} points "
          f"(re-casting from camera at {cam_origin[0]:.0f}, "
          f"{cam_origin[1]:.0f}, {cam_origin[2]:.0f})")

    sq = omni.physx.get_physx_scene_query_interface()
    app = omni.kit.app.get_app()

    # ── Camera re-cast: compare each point against current scene ─
    ghost_list: List[Tuple[float, float, float]] = []

    for i in range(total):
        px, py, pz = float(arr[i, 0]), float(arr[i, 1]), float(arr[i, 2])

        dx = px - float(cam_origin[0])
        dy = py - float(cam_origin[1])
        dz = pz - float(cam_origin[2])
        length = (dx * dx + dy * dy + dz * dz) ** 0.5
        if length < 1e-6:
            continue
        inv_len = 1.0 / length
        dx *= inv_len
        dy *= inv_len
        dz *= inv_len

        dir_f3 = _carb_c.Float3(dx, dy, dz)
        hit = sq.raycast_closest(cam_origin_f3, dir_f3, float(MAX_RAY_DISTANCE), True)

        is_ghost = False
        if not hit or not hit.get("hit", False):
            is_ghost = True
        else:
            hp = hit.get("position")
            if hp is not None:
                hx, hy, hz = float(hp[0]), float(hp[1]), float(hp[2])
                dist_sq = (hx - px) ** 2 + (hy - py) ** 2 + (hz - pz) ** 2
                if dist_sq > MATCH_TOLERANCE * MATCH_TOLERANCE:
                    is_ghost = True
            else:
                is_ghost = True

        if is_ghost:
            ghost_list.append((px, py, pz))

        if (i + 1) % RAYS_PER_YIELD == 0:
            await app.next_update_async()

    print(f"[camera_depth] {len(ghost_list)} ghost points / {total} total "
          f"({100 * len(ghost_list) / max(total, 1):.1f}%)")

    if not ghost_list:
        print("[camera_depth] No ghost points — scene matches capture")
        return 0

    ghost_arr = np.array(ghost_list, dtype=np.float32)

    fallback_y = float(np.min(ghost_arr[:, 1]))
    ray_start_y = float(np.max(ghost_arr[:, 1])) + 100.0

    bboxes = _cluster_ghost_footprints(ghost_arr)
    if not bboxes:
        print("[camera_depth] Ghost points too scattered to cluster")
        return 0

    print(f"[camera_depth] Clustered into {len(bboxes)} obstacle area(s)")

    # -- Remove existing obstacle areas --
    remove_obstacle_areas()

    # -- Create NavMesh area prims --
    nav_layer = _find_nav_layer(stage)
    if not nav_layer:
        print("[camera_depth] Navigation sublayer not found, using root layer")
        nav_layer = stage.GetRootLayer()

    material = _ensure_obstacle_material(stage, nav_layer)
    used_slots: set = set()
    count = 0

    with Usd.EditContext(stage, nav_layer):
        parent = stage.GetPrimAtPath(OBSTACLES_PARENT_PATH)
        if not parent or not parent.IsValid():
            stage.DefinePrim(OBSTACLES_PARENT_PATH, "Xform")

        for i, (cx, cz, half_w, half_d) in enumerate(bboxes):
            slot_name = _next_obstacle_slot(used_slots)
            if not slot_name:
                break
            slot_num = int(slot_name.split("_")[-1])
            used_slots.add(slot_num)

            gy = _raycast_floor_y(cx, cz, ray_start_y) or fallback_y

            obstacle_path = f"{OBSTACLES_PARENT_PATH}/Obstacle_{i:02d}"
            area_path = f"{obstacle_path}/Area"

            stage.DefinePrim(obstacle_path, "Xform")
            xform = UsdGeom.Xformable(stage.GetPrimAtPath(obstacle_path))
            xform.ClearXformOpOrder()
            xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                Gf.Vec3d(cx, gy, cz))

            area_y = GROUND_OFFSET
            points = [
                Gf.Vec3f(-half_w, area_y, -half_d),
                Gf.Vec3f(half_w, area_y, -half_d),
                Gf.Vec3f(half_w, area_y, half_d),
                Gf.Vec3f(-half_w, area_y, half_d),
                Gf.Vec3f(0, area_y, 0),
            ]
            center_idx = 4
            face_vertex_counts = [3, 3, 3, 3]
            face_vertex_indices = [
                0, center_idx, 1,
                1, center_idx, 2,
                2, center_idx, 3,
                3, center_idx, 0,
            ]
            normals = [Gf.Vec3f(0, 1, 0)] * len(face_vertex_indices)

            area_prim = stage.DefinePrim(area_path, "Mesh")
            mesh = UsdGeom.Mesh(area_prim)
            mesh.CreatePointsAttr().Set(points)
            mesh.CreateFaceVertexCountsAttr().Set(face_vertex_counts)
            mesh.CreateFaceVertexIndicesAttr().Set(face_vertex_indices)
            mesh.CreateNormalsAttr().Set(normals)
            mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
            mesh.CreateDoubleSidedAttr().Set(True)
            mesh.CreateSubdivisionSchemeAttr().Set("none")

            UsdShade.MaterialBindingAPI.Apply(area_prim)
            UsdShade.MaterialBindingAPI(area_prim).Bind(material)

            schemas = Sdf.TokenListOp()
            schemas.prependedItems = ["MaterialBindingAPI", "NavMeshAreaAPI"]
            area_prim.SetMetadata("apiSchemas", schemas)
            area_prim.CreateAttribute("nav:area", Sdf.ValueTypeNames.String).Set(slot_name)

            print(f"[camera_depth] Created area {obstacle_path} "
                  f"(slot={slot_name}, {half_w * 2:.0f}x{half_d * 2:.0f} cm)")
            count += 1

    return count


# ------------------------------------------------------------------
# Cleanup
# ------------------------------------------------------------------

def remove_obstacle_areas() -> int:
    """Remove all camera-depth obstacle prims from the nav layer."""
    try:
        import omni.usd
        from pxr import Sdf, Usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return 0

        parent = stage.GetPrimAtPath(OBSTACLES_PARENT_PATH)
        if not parent or not parent.IsValid():
            return 0

        nav_layer = _find_nav_layer(stage) or stage.GetRootLayer()
        children = [c.GetPath().pathString for c in parent.GetChildren()
                    if c.GetName() != "ObstacleMaterial"]
        count = 0

        with Usd.EditContext(stage, nav_layer):
            for path in children:
                stage.RemovePrim(path)
                count += 1
            if count > 0:
                stage.RemovePrim(OBSTACLES_PARENT_PATH)

        root_layer = stage.GetRootLayer()
        if root_layer and root_layer != nav_layer:
            stale = root_layer.GetPrimAtPath(OBSTACLES_PARENT_PATH)
            if stale:
                p = stale.nameParent
                if p:
                    del p.nameChildren[stale.name]

        if count > 0:
            print(f"[camera_depth] Removed {count} obstacle area(s)")
        return count
    except Exception as e:
        print(f"[camera_depth] remove error: {e}")
        import traceback
        traceback.print_exc()
        return 0


def has_obstacle_areas() -> bool:
    """Check if any camera-depth obstacle prims exist on stage."""
    try:
        import omni.usd
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        parent = stage.GetPrimAtPath(OBSTACLES_PARENT_PATH)
        if not parent or not parent.IsValid():
            return False
        for child in parent.GetChildren():
            if child.GetName() != "ObstacleMaterial":
                return True
        return False
    except Exception:
        return False
