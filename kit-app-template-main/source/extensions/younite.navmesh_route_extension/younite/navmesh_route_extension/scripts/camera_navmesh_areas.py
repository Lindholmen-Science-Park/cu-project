"""
Camera NavMesh Areas — Phase 1: Debug Meshes

Discovers fixed cameras (UsdGeom.Camera) under /World, shoots an 11×11
frustum ray grid per camera.  Floor and wall hits are collected; ceiling
hits and misses are discarded.  An outlier filter removes stray rays
(e.g. through small windows), then the 2D convex hull of the remaining
XZ points becomes a coloured guide mesh on the session layer.

The meshes have no physics collider — purely visual, walkable by the
player.
"""

from typing import List, Optional, Tuple

import omni.usd
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

# ── Constants ──────────────────────────────────────────────────────────────────

CAMERA_AREAS_ROOT = "/World/NavmeshCameraAreas"
MESH_HEIGHT = 80.0  # prism height (cm) — extends below and above floor
MESH_SINK = 10.0   # how far below ground the mesh starts (cm)
MAX_RAY_DISTANCE = 1500.0  # 15 m — keeps footprint indoors
MIN_GROUND_NORMAL_Y = 0.5

_CAMERA_COLORS: List[Tuple[Tuple[float, float, float], float]] = [
    ((0.9, 0.15, 0.15), 1.6),   # red
    ((0.15, 0.55, 0.9), 1.6),   # blue
    ((0.15, 0.85, 0.25), 1.6),  # green
    ((0.85, 0.65, 0.1), 1.6),   # amber/orange
    ((0.7, 0.2, 0.85), 1.6),    # purple
    ((0.1, 0.8, 0.8), 1.6),     # cyan
]

_U_STEPS = [i / 5.0 for i in range(-5, 6)]             # -1.0 … 1.0  (11)
_V_STEPS = [-0.9 + i * 1.9 / 10.0 for i in range(11)]  # -0.9 … 1.0  (11)

# ── Helpers ────────────────────────────────────────────────────────────────────


def _get_physx_sqi():
    try:
        import omni.physx
        return omni.physx.get_physx_scene_query_interface()
    except Exception:
        return None


def _parse_vec3(raw) -> Optional[Gf.Vec3d]:
    if raw is None:
        return None
    try:
        if isinstance(raw, (list, tuple)) and len(raw) >= 3:
            return Gf.Vec3d(float(raw[0]), float(raw[1]), float(raw[2]))
        if hasattr(raw, "__getitem__"):
            return Gf.Vec3d(float(raw[0]), float(raw[1]), float(raw[2]))
    except Exception:
        pass
    return None


def _raycast(sqi, origin, direction, max_dist):
    import carb._carb as _carb_c
    o = _carb_c.Float3(float(origin[0]), float(origin[1]), float(origin[2]))
    d = _carb_c.Float3(float(direction[0]), float(direction[1]), float(direction[2]))
    result = sqi.raycast_closest(o, d, float(max_dist), bool(True))
    if not result or not result.get("hit", False):
        return None
    pos = _parse_vec3(result.get("position"))
    if pos is None:
        return None
    normal = _parse_vec3(result.get("normal")) or Gf.Vec3d(0, 1, 0)
    return (pos, normal)


def _discover_cameras(stage) -> List[str]:
    world = stage.GetPrimAtPath("/World")
    if not world or not world.IsValid():
        return []
    return [str(c.GetPath()) for c in world.GetChildren() if c.IsA(UsdGeom.Camera)]


def _find_ground_y(sqi, cam_pos: Gf.Vec3d) -> Optional[float]:
    result = _raycast(sqi, cam_pos, Gf.Vec3d(0, -1, 0), 10000.0)
    return result[0][1] if result else None



# ── Outlier filter & convex hull ──────────────────────────────────────────────


def _filter_outliers(
    points: List[Tuple[float, float]],
    cam_xz: Tuple[float, float],
    forward_xz: Tuple[float, float],
    factor: float = 5.0,
) -> List[Tuple[float, float]]:
    """
    Reject points by LATERAL distance from the camera's forward axis.
    Points far down the corridor (forward) are fine; points escaping
    sideways through windows/holes are outliers.
    """
    if len(points) < 5:
        return points

    fx, fz = forward_xz
    cx, cz = cam_xz

    lat_dists: List[float] = []
    for px, pz in points:
        dx, dz = px - cx, pz - cz
        lat = abs(dx * (-fz) + dz * fx)  # perpendicular to forward
        lat_dists.append(lat)

    med_lat = sorted(lat_dists)[len(lat_dists) // 2]
    threshold = max(med_lat * factor, 200.0)

    kept = [p for p, d in zip(points, lat_dists) if d <= threshold]
    return kept if len(kept) >= 3 else points


def _cross_2d(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _convex_hull_2d(points):
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts
    lower = []
    for p in pts:
        while len(lower) >= 2 and _cross_2d(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and _cross_2d(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


# ── USD helpers ───────────────────────────────────────────────────────────────


def _ensure_debug_material(stage, layer, cam_name, color_index):
    mat_path = f"{CAMERA_AREAS_ROOT}/Material_{cam_name}"
    prim = stage.GetPrimAtPath(mat_path)
    if prim and prim.IsValid():
        mat = UsdShade.Material(prim)
        if mat:
            return mat

    diffuse, emul = _CAMERA_COLORS[color_index % len(_CAMERA_COLORS)]
    with Usd.EditContext(stage, layer):
        mat = UsdShade.Material.Define(stage, mat_path)
        shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(
            Gf.Vec3f(diffuse[0], diffuse[1], diffuse[2]))
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(
            Gf.Vec3f(diffuse[0] * emul, diffuse[1] * emul, diffuse[2] * emul))
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.45)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _create_footprint_mesh(stage, layer, prim_path, hull_xz, ground_y, material):
    n = len(hull_xz)
    if n < 3:
        return
    y_bot = ground_y - MESH_SINK
    y_top = y_bot + MESH_HEIGHT
    points = [Gf.Vec3f(float(x), float(y_bot), float(z)) for x, z in hull_xz]
    points += [Gf.Vec3f(float(x), float(y_top), float(z)) for x, z in hull_xz]

    fc: List[int] = []
    fi: List[int] = []
    fc.append(n); fi.extend(range(n, 2 * n))
    fc.append(n); fi.extend(range(n - 1, -1, -1))
    for i in range(n):
        j = (i + 1) % n
        fc.append(4); fi.extend([i, j, n + j, n + i])

    with Usd.EditContext(stage, layer):
        existing = stage.GetPrimAtPath(prim_path)
        if existing and existing.IsValid():
            stage.RemovePrim(prim_path)
        prim = stage.DefinePrim(prim_path, "Mesh")
        mesh = UsdGeom.Mesh(prim)
        mesh.CreatePointsAttr().Set(points)
        mesh.CreateFaceVertexCountsAttr().Set(fc)
        mesh.CreateFaceVertexIndicesAttr().Set(fi)
        mesh.CreateDoubleSidedAttr().Set(True)
        UsdShade.MaterialBindingAPI.Apply(prim)
        UsdShade.MaterialBindingAPI(prim).Bind(material)


# ── Public API ─────────────────────────────────────────────────────────────────


def ensure_camera_area_cubes() -> List[str]:
    """Frustum-scan all cameras, build convex-hull guide meshes."""
    ctx = omni.usd.get_context()
    stage = ctx.get_stage()
    if not stage:
        print("[camera_areas] No stage available"); return []

    sqi = _get_physx_sqi()
    if not sqi:
        print("[camera_areas] PhysX not available"); return []

    cameras = _discover_cameras(stage)
    if not cameras:
        print("[camera_areas] No cameras under /World"); return []

    session_layer = stage.GetSessionLayer()
    with Usd.EditContext(stage, session_layer):
        root = stage.GetPrimAtPath(CAMERA_AREAS_ROOT)
        if not root or not root.IsValid():
            stage.DefinePrim(CAMERA_AREAS_ROOT, "Xform")

    created: List[str] = []
    for cam_idx, cam_path in enumerate(cameras):
        cam_name = cam_path.rsplit("/", 1)[-1]

        prim = stage.GetPrimAtPath(cam_path)
        xformable = UsdGeom.Xformable(prim)
        world_mtx = xformable.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        cam_pos = Gf.Vec3d(world_mtx.ExtractTranslation())

        focal = prim.GetAttribute("focalLength").Get() or 50.0
        h_ap = prim.GetAttribute("horizontalAperture").Get() or 20.955
        v_ap = prim.GetAttribute("verticalAperture").Get() or 15.2908
        half_h = float(h_ap) / (2.0 * float(focal))
        half_v = float(v_ap) / (2.0 * float(focal))

        rot_mtx = Gf.Matrix4d(world_mtx)
        rot_mtx.SetRow(3, Gf.Vec4d(0, 0, 0, 1))

        ground_y = _find_ground_y(sqi, cam_pos)
        if ground_y is None:
            print(f"[camera_areas] No ground below {cam_name}"); continue

        # Camera forward direction projected onto XZ
        fwd_world = rot_mtx.TransformDir(Gf.Vec3d(0, 0, -1))
        fwd_len = (fwd_world[0] ** 2 + fwd_world[2] ** 2) ** 0.5
        if fwd_len < 0.001:
            print(f"[camera_areas] {cam_name} points straight up/down"); continue
        forward_xz = (fwd_world[0] / fwd_len, fwd_world[2] / fwd_len)
        cam_xz = (cam_pos[0], cam_pos[2])

        # ── Frustum scan — collect ALL valid XZ points ─────────────────────
        all_xz: List[Tuple[float, float]] = []
        stats = {"floor": 0, "wall": 0, "ceiling": 0, "miss": 0}

        for v in _V_STEPS:
            for u in _U_STEPS:
                local_dir = Gf.Vec3d(u * half_h, v * half_v, -1.0).GetNormalized()
                world_dir = rot_mtx.TransformDir(local_dir).GetNormalized()

                result = _raycast(sqi, cam_pos, world_dir, MAX_RAY_DISTANCE)
                if result is not None:
                    pos, normal = result
                    if normal[1] <= -MIN_GROUND_NORMAL_Y:
                        stats["ceiling"] += 1
                    else:
                        all_xz.append((float(pos[0]), float(pos[2])))
                        stats["floor" if normal[1] >= MIN_GROUND_NORMAL_Y else "wall"] += 1
                else:
                    stats["miss"] += 1

        if len(all_xz) < 3:
            print(f"[camera_areas] Too few points for {cam_name}  {stats}"); continue

        cleaned = _filter_outliers(all_xz, cam_xz, forward_xz)
        hull = _convex_hull_2d(cleaned)

        if len(hull) < 3:
            print(f"[camera_areas] Degenerate hull for {cam_name}"); continue

        material = _ensure_debug_material(stage, session_layer, cam_name, cam_idx)
        _create_footprint_mesh(
            stage, session_layer,
            f"{CAMERA_AREAS_ROOT}/{cam_name}", hull, ground_y, material)

        color_name = ["red", "blue", "green", "amber", "purple", "cyan"][
            cam_idx % len(_CAMERA_COLORS)]
        created.append(cam_name)
        outliers_removed = len(all_xz) - len(cleaned)
        print(
            f"[camera_areas] {cam_name} ({color_name})  "
            f"hull={len(hull)}  points={len(all_xz)}  "
            f"outliers={outliers_removed}  {stats}")

    return created


def set_camera_area_cubes_visible(visible: bool) -> None:
    ctx = omni.usd.get_context()
    stage = ctx.get_stage()
    if not stage:
        return
    root = stage.GetPrimAtPath(CAMERA_AREAS_ROOT)
    if not root or not root.IsValid():
        if visible:
            ensure_camera_area_cubes()
            root = stage.GetPrimAtPath(CAMERA_AREAS_ROOT)
            if not root or not root.IsValid():
                return
        else:
            return
    imageable = UsdGeom.Imageable(root)
    if imageable:
        if visible:
            imageable.MakeVisible()
        else:
            imageable.MakeInvisible()
