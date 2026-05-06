"""
NavMesh Shortest Path Visualization
Creates floating glowing spheres showing the shortest path between two points using NavMesh.
Supports dynamic camera area costs (traffic/crowdness) to affect path scoring.
"""
import contextlib
import functools
import math
import os
import time
import carb
import omni.usd
import omni.anim.navigation.core as nav
from pxr import UsdGeom, UsdShade, Gf, Vt, Sdf, Usd
from typing import Callable, Optional, Dict, List, Sequence, Tuple, Union

# --------- CONFIG ---------
PATH_PRIM = "/World/ShortestPathCurve"
CURVE_WIDTH = 10.0  # legacy, kept for API compat

# Sphere waypoint visualization settings (stage units = centimeters)
SPHERE_RADIUS = 8.0        # radius of each waypoint sphere (cm)
SPHERE_SPACING = 200.0     # distance between consecutive spheres along the path (cm)
SPHERE_Y_OFFSET = 30.0     # how far above the ground the spheres float (cm)
SPHERE_COLOR = (0.15, 0.95, 0.1)          # bright green (diffuse)
SPHERE_EMISSIVE_INTENSITY = 4.0           # multiplier for emissive glow
# PreviewSurface fallback when ``flag.usd`` cannot be referenced (no MDL). Avoid ``SPHERE_COLOR``.
FLAG_FALLBACK_PREVIEW_DIFFUSE = (0.78, 0.82, 0.85)
# End-of-route marker (Kit viewport only; not bird-eye SVG). Prefer ``flag.usd`` reference;
# cache + neutral PreviewSurface only if reference compose fails.
ROUTE_END_FLAG_PRIM = "route_end_flag"
# Fallback material prim name under the path group (shared by cached meshes / placeholder).
ROUTE_FLAG_MAT = "route_flag_mat"
# Last-resort placeholder if the asset file failed to load entirely (geometry cache empty).
ROUTE_END_FLAG_PLACEHOLDER_PRIM = "route_end_flag_placeholder"
# Legacy prim names — still removed so old sessions do not leave stale beacons behind.
ROUTE_END_FLAG_BAKED_PRIM_LEGACY = "route_end_flag_baked"
ROUTE_END_BEACON_PRIM = "route_end_beacon"
# ``flag.usd`` defaultPrim is ``World`` (Y-up, metersPerUnit 0.01 = cm).
_FLAG_ASSET_PRIM = "/World"
# Target visual height in stage units (cm). Scale = TARGET / native bbox Y from the asset.
FLAG_ROUTE_END_TARGET_HEIGHT_CM = 100.0
# Y-up asset; no Blender Z-up tilt.
FLAG_ROUTE_END_ROT_X_DEG = 0.0
# Distance along the route polyline from the true destination toward the start (stage units = cm).
FLAG_ROUTE_END_OFFSET_CM = 50.0
# Height of flag anchor above the path sample point (cm). Independent of waypoint sphere offset.
FLAG_ROUTE_END_Y_LIFT_CM = 22.0
# --------------------------

Vec3Ref = Union[str, Sequence[float], Gf.Vec3d, Gf.Vec3f]

# Set by ``extension.py`` from the same ``_find_data_dir()`` used for POI JSON (single source of truth).
_ROUTE_FLAG_DATA_ROOT: Optional[str] = None


# Cached geometry from ``flag.usd`` — populated once on ``set_route_flag_data_root()``.
# Each entry holds local-frame (asset-space) mesh attributes already flattened through the
# asset's internal Xform hierarchy, so authoring meshes under the destination Xform applies
# the destination translate / rotate / uniform scale on top in one step.
class _FlagMeshGeom:
    __slots__ = ("name", "points", "face_vertex_counts", "face_vertex_indices")

    def __init__(self, name, points, face_vertex_counts, face_vertex_indices):
        self.name = name
        self.points = points
        self.face_vertex_counts = face_vertex_counts
        self.face_vertex_indices = face_vertex_indices


_ROUTE_FLAG_GEOMETRY: List[_FlagMeshGeom] = []
_ROUTE_FLAG_NATIVE_HEIGHT_CM: float = 0.0


def _load_route_flag_geometry(asset_path: str) -> Tuple[List[_FlagMeshGeom], float]:
    """Open the flag asset as a side stage and flatten every Mesh into asset-local space.

    Each mesh's points are pre-multiplied by its local-to-world transform inside the asset
    so the destination side only needs a single Xform with translate/rotate/uniform scale.
    Returns ``(meshes, native_height_cm)`` — empty list + 0.0 on failure.
    """
    meshes: List[_FlagMeshGeom] = []
    native_h = 0.0
    try:
        st = Usd.Stage.Open(asset_path)
        if not st:
            return [], 0.0

        root = st.GetDefaultPrim()
        if not root or not root.IsValid():
            root = st.GetPrimAtPath(_FLAG_ASSET_PRIM)
        if not root or not root.IsValid():
            return [], 0.0

        try:
            img = UsdGeom.Imageable(root)
            if img:
                bbox = img.ComputeWorldBound(Usd.TimeCode.Default(), UsdGeom.Tokens.default_)
                rng = bbox.ComputeAlignedRange()
                native_h = float(rng.GetMax()[1] - rng.GetMin()[1])
        except Exception:
            native_h = 0.0

        tc = Usd.TimeCode.Default()
        idx = 0
        for prim in Usd.PrimRange(root):
            if not prim.IsA(UsdGeom.Mesh):
                continue
            geom = UsdGeom.Mesh(prim)
            pts_attr = geom.GetPointsAttr()
            fvc_attr = geom.GetFaceVertexCountsAttr()
            fvi_attr = geom.GetFaceVertexIndicesAttr()
            if not pts_attr or not fvc_attr or not fvi_attr:
                continue
            pts = pts_attr.Get(tc)
            fvc = fvc_attr.Get(tc)
            fvi = fvi_attr.Get(tc)
            if not pts or not fvc or not fvi:
                continue

            mat = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(tc)
            transformed: List[Gf.Vec3f] = []
            for p in pts:
                wp = mat.Transform(Gf.Vec3d(float(p[0]), float(p[1]), float(p[2])))
                transformed.append(Gf.Vec3f(float(wp[0]), float(wp[1]), float(wp[2])))

            meshes.append(_FlagMeshGeom(
                name=f"mesh_{idx:02d}",
                points=Vt.Vec3fArray(transformed),
                face_vertex_counts=Vt.IntArray(list(fvc)),
                face_vertex_indices=Vt.IntArray(list(fvi)),
            ))
            idx += 1
    except Exception as e:
        carb.log_warn(f"[navmesh_route] route_end_flag: failed to read {asset_path}: {e}")
        return [], 0.0

    if native_h <= 1e-6:
        native_h = 600.0
    return meshes, native_h


def set_route_flag_data_root(data_dir: Optional[str]) -> None:
    """Wire ``source/data`` so ``Assets/Flag/flag.usd`` resolves in packaged Kit layouts.

    Also pre-bakes the asset's mesh geometry into a module-level cache so route end flag
    authoring is single-shot (no USD reference + no async compose follow-up).
    """
    global _ROUTE_FLAG_DATA_ROOT, _ROUTE_FLAG_GEOMETRY, _ROUTE_FLAG_NATIVE_HEIGHT_CM
    _ROUTE_FLAG_DATA_ROOT = (data_dir or "").strip() or None
    try:
        _resolve_route_flag_asset_path_fallback.cache_clear()
    except Exception:
        pass
    _ROUTE_FLAG_GEOMETRY = []
    _ROUTE_FLAG_NATIVE_HEIGHT_CM = 0.0

    p = _resolve_route_flag_asset_path()
    if not p:
        print("[navmesh_route] Route end flag asset NOT FOUND under source/data/Assets/Flag/flag.usd (or .usdc)")
        return

    meshes, native_h = _load_route_flag_geometry(p)
    _ROUTE_FLAG_GEOMETRY = meshes
    _ROUTE_FLAG_NATIVE_HEIGHT_CM = native_h
    if meshes:
        print(
            f"[navmesh_route] Route end flag asset: {p} "
            f"({len(meshes)} mesh(es), native height {native_h:.1f} cm)"
        )
    else:
        print(f"[navmesh_route] Route end flag asset {p} contains no meshes — using placeholder sphere fallback")


def _usd_asset_path_fs(p: str) -> str:
    """USD asset paths avoid backslashes on Windows."""
    return os.path.normpath(p).replace("\\", "/")


_ROUTE_FLAG_FILENAMES = ("flag.usd", "flag.usdc")


def _resolve_route_flag_asset_path() -> Optional[str]:
    """Absolute filesystem path to ``Assets/Flag/flag.usd`` (or legacy ``flag.usdc``)."""
    dr = _ROUTE_FLAG_DATA_ROOT
    if dr:
        base = os.path.normpath(os.path.join(dr, "Assets", "Flag"))
        for fn in _ROUTE_FLAG_FILENAMES:
            p = os.path.join(base, fn)
            if os.path.isfile(p):
                return _usd_asset_path_fs(p)
    return _resolve_route_flag_asset_path_fallback()


def _find_flag_asset_under_probe(probe) -> Optional[str]:
    """Return first existing flag.usd / flag.usdc under typical ``.../data`` layouts."""
    from pathlib import Path

    rel_names = [Path("Assets") / "Flag" / fn for fn in _ROUTE_FLAG_FILENAMES]
    for rel in rel_names:
        if probe.name.lower() == "source" and (probe / "data" / rel).is_file():
            return _usd_asset_path_fs(str((probe / "data" / rel).resolve()))
        if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data" / rel).is_file():
            return _usd_asset_path_fs(str((probe / "source" / "data" / rel).resolve()))
        for sub in ("data",):
            c = probe / sub
            p = c / rel
            if c.is_dir() and p.is_file():
                return _usd_asset_path_fs(str(p.resolve()))
        c2 = probe / "source" / "data"
        p2 = c2 / rel
        if c2.is_dir() and p2.is_file():
            return _usd_asset_path_fs(str(p2.resolve()))
    return None


@functools.lru_cache(maxsize=1)
def _resolve_route_flag_asset_path_fallback() -> Optional[str]:
    from pathlib import Path

    probe = Path(__file__).resolve().parent
    for _ in range(12):
        hit = _find_flag_asset_under_probe(probe)
        if hit:
            return hit
        if probe.parent == probe:
            break
        probe = probe.parent

    here = Path(__file__).resolve().parent
    for fn in _ROUTE_FLAG_FILENAMES:
        rel = Path("Assets") / "Flag" / fn
        cwd_candidate = Path(os.getcwd()) / "source" / "data" / rel
        if cwd_candidate.is_file():
            return _usd_asset_path_fs(str(cwd_candidate.resolve()))

    for fn in _ROUTE_FLAG_FILENAMES:
        rel = Path("Assets") / "Flag" / fn
        dev_guess = (here / ".." / ".." / ".." / ".." / ".." / "data" / rel).resolve()
        if dev_guess.is_file():
            return _usd_asset_path_fs(str(dev_guess))

    return None


# --------- PATH SMOOTHING ---------
PATH_SMOOTH_ALPHA = 0.5       # blend factor toward neighbour midpoint (0 = none, 1 = full)
PATH_SMOOTH_ITERATIONS = 3    # number of Laplacian passes
PATH_SMOOTH_MIN_POINTS = 4    # skip smoothing for very short paths
# ----------------------------------

# --------- NAVMESH-VALIDATED PATH STRAIGHTENING ---------
# NavMesh sub-path may be at most this factor longer than straight-line XZ distance. Drift in open
# corridors adds ~1–3%; obstacles add 20%+. A 10% threshold cleanly separates the two.
STRAIGHTEN_LENGTH_RATIO = 1.10
# Wall-time cap for phase-1 validation only (no waypoint cap). Bad pockets near gaps can make
# many _is_segment_clear → query_shortest_path calls; abort and keep raw NavMesh polyline.
STRAIGHTEN_TIME_BUDGET_SEC = 0.15

# Reject before query_shortest_path if start/end are this far (XZ cm) from nearest NavMesh point.
# Clicks off walkable areas then fail fast (~2× closest_point) instead of holding the NavMesh
# lock in a long A* — keeps the next click responsive.
PATHFIND_FAST_REJECT_XZ_CM = 400.0

# After XZ reprojection, each intermediate point is snapped back to NavMesh via
# query_closest_point. If the snap moves it more than this (cm), the reprojection
# crossed a gap/wall — keep the original NavMesh point instead.
STRAIGHTEN_SNAP_TOLERANCE_CM = 50.0
# --------------------------------------------------------


def smooth_path_xz(
    points: List[Tuple[float, float, float]],
    *,
    alpha: float = PATH_SMOOTH_ALPHA,
    iterations: int = PATH_SMOOTH_ITERATIONS,
    min_points: int = PATH_SMOOTH_MIN_POINTS,
) -> List[Tuple[float, float, float]]:
    """Laplacian smoothing on XZ only; Y is preserved from the original NavMesh.

    For each interior point, blend toward the midpoint of its neighbours::

        x_new = (1 - alpha) * x + alpha * (x_prev + x_next) / 2

    First and last points are pinned.  Multiple iterations compound the
    effect, producing noticeably straighter corridors without pulling the
    path off the NavMesh (displacement stays within a few cm).
    """
    n = len(points)
    if n < min_points or iterations <= 0 or alpha <= 0.0:
        return points

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    zs = [p[2] for p in points]

    keep = 1.0 - alpha
    half_alpha = alpha * 0.5

    for _ in range(iterations):
        new_xs = list(xs)
        new_zs = list(zs)
        for i in range(1, n - 1):
            new_xs[i] = keep * xs[i] + half_alpha * (xs[i - 1] + xs[i + 1])
            new_zs[i] = keep * zs[i] + half_alpha * (zs[i - 1] + zs[i + 1])
        xs = new_xs
        zs = new_zs

    return [(xs[i], ys[i], zs[i]) for i in range(n)]


def _to_gf_vec3d(value: Vec3Ref) -> Gf.Vec3d:
    if isinstance(value, Gf.Vec3d):
        return value
    if isinstance(value, Gf.Vec3f):
        return Gf.Vec3d(float(value[0]), float(value[1]), float(value[2]))
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return Gf.Vec3d(float(value[0]), float(value[1]), float(value[2]))
    raise TypeError(f"Unsupported Vec3Ref type: {type(value)}")


def resolve_position(stage, ref: Vec3Ref, *, use_ground: bool = False) -> Gf.Vec3d:
    """
    Resolve a start/end reference into a world position.

    - If ref is a USD prim path (str): uses prim world translation (or ground-projected translation if use_ground=True)
    - If ref is a vec/sequence: uses it as a world position
    """
    if isinstance(ref, str):
        return get_ground_position(stage, ref) if use_ground else get_world_translation(stage, ref)
    return _to_gf_vec3d(ref)


def get_world_translation(stage, prim_path: str) -> Gf.Vec3d:
    """Get world translation of a prim."""
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"Prim not found: {prim_path}")

    xform = UsdGeom.Xformable(prim)
    if not xform:
        raise RuntimeError(f"Prim is not Xformable: {prim_path}")

    # Compute world transform at default time
    mat = xform.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    t = mat.ExtractTranslation()
    return Gf.Vec3d(t[0], t[1], t[2])


def get_ground_position(stage, prim_path: str) -> Gf.Vec3d:
    """
    Get the ground position by raycasting downward from the prim's position.
    This provides accurate ground position regardless of the prim's geometry.
    """
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"Prim not found: {prim_path}")

    # Get world position of the prim's origin
    world_pos = get_world_translation(stage, prim_path)
    
    # Try to use PhysX raycast to find the ground
    try:
        import omni.physx
        import carb._carb as _carb_c
        
        sqi = omni.physx.get_physx_scene_query_interface()
        if sqi:
            # Start raycast from slightly above the player position (to avoid hitting the player itself)
            # Use a small offset (50 units = 0.5m in stage units where 1 unit = 0.01m)
            ray_start_offset = 50.0
            ray_origin = _carb_c.Float3(float(world_pos[0]), float(world_pos[1] + ray_start_offset), float(world_pos[2]))
            ray_direction = _carb_c.Float3(0.0, -1.0, 0.0)  # Downward
            max_distance = 500.0  # Maximum distance to search (5m in stage units)
            
            hit_result = sqi.raycast_closest(ray_origin, ray_direction, float(max_distance), bool(True))
            
            if hit_result and hit_result.get("hit", False):
                hit_pos = hit_result.get("position")
                if hit_pos:
                    try:
                        if isinstance(hit_pos, (list, tuple)) and len(hit_pos) >= 3:
                            return Gf.Vec3d(float(hit_pos[0]), float(hit_pos[1]), float(hit_pos[2]))
                        elif hasattr(hit_pos, '__getitem__'):
                            x = float(hit_pos[0]) if len(hit_pos) > 0 else world_pos[0]
                            y = float(hit_pos[1]) if len(hit_pos) > 1 else world_pos[1]
                            z = float(hit_pos[2]) if len(hit_pos) > 2 else world_pos[2]
                            return Gf.Vec3d(x, y, z)
                    except (IndexError, TypeError, ValueError):
                        pass
    except Exception as e:
        # If raycast fails, fall back to original position
        # Don't print error in normal operation to avoid spam
        pass
    
    # Fallback: return original position if raycast fails or is unavailable
    return world_pos


def path_length_cm(points: Union[List[Gf.Vec3f], List[Tuple[float, float, float]]]) -> float:
    """
    Compute total path length in stage units (centimeters) from a point
    list.  Accepts ``Gf.Vec3f``, ``carb.Float3``, tuples, or any
    ``[0]/[1]/[2]``-indexable type.  Returns 0.0 if fewer than 2 points.

    For distance-only queries where the polyline itself is not needed,
    prefer ``navmesh_path_length_cm`` which skips the heavy
    ``calculate_path_points`` pipeline.
    """
    if len(points) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(points)):
        p0, p1 = points[i - 1], points[i]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        dz = p1[2] - p0[2]
        total += math.sqrt(dx * dx + dy * dy + dz * dz)
    return total


def navmesh_path_length_cm(
    start: Tuple[float, float, float],
    end: Tuple[float, float, float],
    *,
    camera_area_costs: Optional[Dict[str, float]] = None,
    navmesh_override: Optional[object] = None,
) -> float:
    """Lightweight NavMesh distance query.

    Skips the heavy ``calculate_path_points`` pipeline (position
    resolution, stage access, ``Gf`` conversion) but performs the same
    endpoint snap validation and distance calculation (extracted polyline
    + ``path_length_cm``).

    When ``navmesh_override`` is provided the query runs against that
    cached ``INavMesh`` handle instead of ``inav.get_navmesh()`` — used by
    the mode cache to keep wheelchair / walking meshes separate.

    Returns the path length in stage units (cm), or ``float('inf')`` on
    failure.
    """
    try:
        inav = nav.acquire_interface()
        if not inav:
            return float("inf")
        if navmesh_override is not None:
            navmesh = navmesh_override
        else:
            navmesh = inav.get_navmesh()
        if not navmesh:
            return float("inf")

        s = carb.Float3(float(start[0]), float(start[1]), float(start[2]))
        e = carb.Float3(float(end[0]), float(end[1]), float(end[2]))

        if _endpoint_snap_errors_navmesh(navmesh, s, e):
            return float("inf")

        area_costs = _build_area_costs(inav, navmesh, camera_area_costs)

        try:
            path = navmesh.query_shortest_path(
                start_pos=s,
                end_pos=e,
                area_costs=area_costs if area_costs else [],
                straighten=True,
            )
        except Exception:
            return float("inf")
        if path is None or path.get_point_count() <= 1:
            return float("inf")
        return path_length_cm(path.get_points())
    except Exception:
        return float("inf")


def estimate_walk_time_seconds(length_cm: float, speed_m_per_s: float = 1.4) -> float:
    """
    Estimate walk time in seconds from path length.
    Stage units are centimeters; speed is in meters per second.
    """
    if speed_m_per_s <= 0:
        return 0.0
    length_m = length_cm / 100.0
    return length_m / speed_m_per_s


def _resample_path(points: List[Gf.Vec3f], spacing: float) -> List[Gf.Vec3f]:
    """Resample a polyline into evenly-spaced points along its length."""
    if len(points) < 2:
        return list(points)

    result: List[Gf.Vec3f] = [points[0]]
    leftover = 0.0

    for i in range(1, len(points)):
        p0 = points[i - 1]
        p1 = points[i]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        dz = p1[2] - p0[2]
        seg_len = math.sqrt(dx * dx + dy * dy + dz * dz)

        if seg_len < 1e-6:
            continue

        inv = 1.0 / seg_len
        ux, uy, uz = dx * inv, dy * inv, dz * inv

        d = spacing - leftover
        while d <= seg_len:
            result.append(Gf.Vec3f(
                p0[0] + ux * d,
                p0[1] + uy * d,
                p0[2] + uz * d,
            ))
            d += spacing

        leftover = seg_len - (d - spacing)

    last = points[-1]
    if len(result) > 0:
        prev = result[-1]
        gap = math.sqrt(
            (last[0] - prev[0]) ** 2 +
            (last[1] - prev[1]) ** 2 +
            (last[2] - prev[2]) ** 2
        )
        if gap > 1e-3:
            result.append(last)
    else:
        result.append(last)

    return result


def _ensure_route_path_hierarchy(stage, group_path: str) -> None:
    """Ensure ancestor Xforms exist (e.g. ``/World/NavmeshRoutes`` for per-route ``path_prim``).

    ``seat_nav`` draws under ``/World/NavmeshRoutes/seat_nav`` — that subtree is not in the
    base scene; without parents, reference authoring on ``route_end_flag`` can fail silently
    while waypoint spheres still succeed on a partially-created group.
    """
    if not group_path or not str(group_path).startswith("/"):
        return
    segments = [s for s in str(group_path).strip("/").split("/") if s]
    if len(segments) < 2:
        return
    acc = ""
    for seg in segments[:-1]:
        acc = f"{acc}/{seg}" if acc else f"/{seg}"
        pr = stage.GetPrimAtPath(acc)
        if not pr or not pr.IsValid():
            stage.DefinePrim(acc, "Xform")


def _ensure_path_group(stage, group_path: str):
    """Create the parent Xform if it doesn't exist yet (no teardown)."""
    _ensure_route_path_hierarchy(stage, group_path)
    prim = stage.GetPrimAtPath(group_path)
    if prim and prim.IsValid():
        if not UsdGeom.Xform(prim):
            stage.RemovePrim(group_path)
            stage.DefinePrim(group_path, "Xform")
    else:
        stage.DefinePrim(group_path, "Xform")


def _ensure_glow_material(stage, mat_path: str) -> UsdShade.Material:
    """Get or create the shared green emissive material (created once, reused)."""
    prim = stage.GetPrimAtPath(mat_path)
    if prim and prim.IsValid():
        mat = UsdShade.Material(prim)
        if mat:
            return mat

    mat = UsdShade.Material.Define(stage, mat_path)

    shader_path = f"{mat_path}/Shader"
    shader = UsdShade.Shader.Define(stage, shader_path)
    shader.CreateIdAttr("UsdPreviewSurface")

    color = Gf.Vec3f(SPHERE_COLOR[0], SPHERE_COLOR[1], SPHERE_COLOR[2])
    emissive = Gf.Vec3f(
        color[0] * SPHERE_EMISSIVE_INTENSITY,
        color[1] * SPHERE_EMISSIVE_INTENSITY,
        color[2] * SPHERE_EMISSIVE_INTENSITY,
    )

    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(color)
    shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(emissive)
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
    shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
    shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.85)

    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _ensure_route_flag_fallback_material(stage, mat_path: str) -> UsdShade.Material:
    """Neutral PreviewSurface if ``flag.usd`` reference cannot be composed (no MDL)."""
    prim = stage.GetPrimAtPath(mat_path)
    if prim and prim.IsValid():
        mat = UsdShade.Material(prim)
        if not mat:
            mat = UsdShade.Material.Define(stage, mat_path)
    else:
        mat = UsdShade.Material.Define(stage, mat_path)

    shader_path = f"{mat_path}/Shader"
    sh_prim = stage.GetPrimAtPath(shader_path)
    if sh_prim and sh_prim.IsValid():
        shader = UsdShade.Shader(sh_prim)
    else:
        shader = UsdShade.Shader.Define(stage, shader_path)
    shader.CreateIdAttr("UsdPreviewSurface")

    c = Gf.Vec3f(
        float(FLAG_FALLBACK_PREVIEW_DIFFUSE[0]),
        float(FLAG_FALLBACK_PREVIEW_DIFFUSE[1]),
        float(FLAG_FALLBACK_PREVIEW_DIFFUSE[2]),
    )
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(c)
    shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.0, 0.0, 0.0))
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.55)
    shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _route_flag_yaw_deg_toward(ax: float, az: float, bx: float, bz: float) -> float:
    """Yaw about +Y so local +Z faces from (ax,az) toward (bx,bz) on the XZ plane."""
    dx = bx - ax
    dz = bz - az
    if dx * dx + dz * dz < 1e-8:
        return 0.0
    return math.degrees(math.atan2(dx, dz))


def _world_pos_before_path_end(points: List[Gf.Vec3f], offset_cm: float) -> Optional[Gf.Vec3f]:
    """Walk backward along the polyline by ``offset_cm`` from the last point (3D segment lengths)."""
    if not points:
        return None
    if len(points) < 2:
        return Gf.Vec3f(points[0])
    if offset_cm <= 0.0:
        return Gf.Vec3f(points[-1])

    remaining = float(offset_cm)
    cur_idx = len(points) - 1
    while cur_idx > 0:
        a = points[cur_idx - 1]
        b = points[cur_idx]
        vx = float(b[0] - a[0])
        vy = float(b[1] - a[1])
        vz = float(b[2] - a[2])
        seg_len = math.sqrt(vx * vx + vy * vy + vz * vz)
        if seg_len < 1e-8:
            cur_idx -= 1
            continue
        if remaining <= seg_len:
            nx = float(b[0]) - (vx / seg_len) * remaining
            ny = float(b[1]) - (vy / seg_len) * remaining
            nz = float(b[2]) - (vz / seg_len) * remaining
            return Gf.Vec3f(nx, ny, nz)
        remaining -= seg_len
        cur_idx -= 1

    return Gf.Vec3f(float(points[0][0]), float(points[0][1]), float(points[0][2]))


def _remove_route_flag_placeholder(stage, group_path: str) -> None:
    pth = f"{group_path}/{ROUTE_END_FLAG_PLACEHOLDER_PRIM}"
    prim = stage.GetPrimAtPath(pth)
    if prim and prim.IsValid():
        stage.RemovePrim(pth)


def _remove_route_end_beacon(stage, group_path: str) -> None:
    """Remove legacy sphere beacon from older builds (replaced by scaled ``flag.usd`` reference)."""
    pth = f"{group_path}/{ROUTE_END_BEACON_PRIM}"
    prim = stage.GetPrimAtPath(pth)
    if prim and prim.IsValid():
        stage.RemovePrim(pth)


def _remove_route_end_flag(stage, group_path: str) -> None:
    _remove_route_flag_placeholder(stage, group_path)
    _remove_route_flag_baked(stage, group_path)
    _remove_route_end_beacon(stage, group_path)
    flag_path = f"{group_path}/{ROUTE_END_FLAG_PRIM}"
    prim = stage.GetPrimAtPath(flag_path)
    if prim and prim.IsValid():
        stage.RemovePrim(flag_path)


def _remove_route_flag_baked(stage, group_path: str) -> None:
    """Remove legacy ``route_end_flag_baked`` subtree authored by older builds (pre-cache flag pipeline)."""
    pth = f"{group_path}/{ROUTE_END_FLAG_BAKED_PRIM_LEGACY}"
    prim = stage.GetPrimAtPath(pth)
    if prim and prim.IsValid():
        stage.RemovePrim(pth)


def _author_route_flag_usd_reference(
    stage,
    flag_path: str,
    tx: float,
    ty: float,
    tz: float,
    yaw_deg: float,
    uniform_scale: float,
    asset_fs_path: str,
) -> bool:
    """Reference ``flag.usd`` defaultPrim (``/World``) so materials match Composer (OmniPBR)."""
    session = stage.GetSessionLayer()
    ctx = Usd.EditContext(stage, session) if session else contextlib.nullcontext()
    ap = _usd_asset_path_fs(asset_fs_path)
    try:
        with ctx:
            prim0 = stage.GetPrimAtPath(flag_path)
            if prim0 and prim0.IsValid():
                stage.RemovePrim(flag_path)
            prim = stage.DefinePrim(flag_path, "Xform")
            xform = UsdGeom.Xformable(prim)
            xform.ClearXformOpOrder()
            xform.AddTranslateOp().Set(Gf.Vec3d(tx, ty, tz))
            xform.AddRotateXYZOp().Set(
                Gf.Vec3f(float(FLAG_ROUTE_END_ROT_X_DEG), float(yaw_deg), 0.0)
            )
            xform.AddScaleOp().Set(Gf.Vec3f(uniform_scale, uniform_scale, uniform_scale))
            prim.GetReferences().AddReference(Sdf.Reference(ap, Sdf.Path("/World")))
        return True
    except Exception as e:
        carb.log_warn(f"[navmesh_route] route_end_flag: flag.usd reference failed: {e}")
        return False


def _ensure_route_flag_placeholder_sphere(
    stage,
    group_path: str,
    center: Tuple[float, float, float],
) -> None:
    """Placeholder if geometry cache is empty and ``flag.usd`` reference is unavailable."""
    _remove_route_flag_placeholder(stage, group_path)
    path = f"{group_path}/{ROUTE_END_FLAG_PLACEHOLDER_PRIM}"
    prim = stage.DefinePrim(path, "Sphere")
    UsdGeom.Sphere(prim).CreateRadiusAttr().Set(max(float(SPHERE_RADIUS) * 3.5, 28.0))
    xf = UsdGeom.Xformable(prim)
    xf.ClearXformOpOrder()
    xf.AddTranslateOp().Set(Gf.Vec3d(center[0], center[1], center[2]))
    mat = _ensure_route_flag_fallback_material(stage, f"{group_path}/{ROUTE_FLAG_MAT}")
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(mat)


def _author_route_flag_from_cache(
    stage,
    flag_path: str,
    mat_path: str,
    tx: float,
    ty: float,
    tz: float,
    yaw_deg: float,
    uniform_scale: float,
) -> int:
    """Cached mesh + neutral PreviewSurface if ``flag.usd`` reference failed."""
    if not _ROUTE_FLAG_GEOMETRY:
        return 0

    session = stage.GetSessionLayer()
    ctx = Usd.EditContext(stage, session) if session else contextlib.nullcontext()
    mat = _ensure_route_flag_fallback_material(stage, mat_path)

    authored = 0
    try:
        with ctx:
            prim = stage.GetPrimAtPath(flag_path)
            if prim and prim.IsValid():
                stage.RemovePrim(flag_path)
            prim = stage.DefinePrim(flag_path, "Xform")

            xform = UsdGeom.Xformable(prim)
            xform.ClearXformOpOrder()
            xform.AddTranslateOp().Set(Gf.Vec3d(tx, ty, tz))
            xform.AddRotateXYZOp().Set(
                Gf.Vec3f(float(FLAG_ROUTE_END_ROT_X_DEG), float(yaw_deg), 0.0)
            )
            xform.AddScaleOp().Set(Gf.Vec3f(uniform_scale, uniform_scale, uniform_scale))

            for geom in _ROUTE_FLAG_GEOMETRY:
                dst = f"{flag_path}/{geom.name}"
                mprim = stage.DefinePrim(dst, "Mesh")
                mesh = UsdGeom.Mesh(mprim)
                mesh.CreatePointsAttr(geom.points)
                mesh.CreateFaceVertexCountsAttr(geom.face_vertex_counts)
                mesh.CreateFaceVertexIndicesAttr(geom.face_vertex_indices)
                try:
                    mesh.CreateSubdivisionSchemeAttr().Set(UsdGeom.Tokens.none)
                except Exception:
                    pass
                try:
                    mesh.CreateDoubleSidedAttr(True)
                except Exception:
                    pass
                UsdShade.MaterialBindingAPI.Apply(mprim).Bind(mat)
                authored += 1
    except Exception as e:
        carb.log_warn(f"[NAVMESH_ROUTE] route_end_flag author failed: {e}")
        return 0

    return authored


def _update_route_end_flag(
    stage,
    group_path: str,
    path_polyline: List[Gf.Vec3f],
) -> bool:
    """Place ``flag.usd`` (reference) near the path end; mesh preview only if reference fails."""
    flag_path = f"{group_path}/{ROUTE_END_FLAG_PRIM}"
    if len(path_polyline) < 2:
        _remove_route_end_flag(stage, group_path)
        return True

    anchor = _world_pos_before_path_end(path_polyline, FLAG_ROUTE_END_OFFSET_CM)
    if anchor is None:
        _remove_route_end_flag(stage, group_path)
        return True

    dest = path_polyline[-1]
    yaw = _route_flag_yaw_deg_toward(
        float(anchor[0]),
        float(anchor[2]),
        float(dest[0]),
        float(dest[2]),
    )
    tx = float(anchor[0])
    ty = float(anchor[1]) + float(FLAG_ROUTE_END_Y_LIFT_CM)
    tz = float(anchor[2])

    mat_path = f"{group_path}/{ROUTE_FLAG_MAT}"

    _remove_route_flag_baked(stage, group_path)
    _remove_route_end_beacon(stage, group_path)

    nh = float(_ROUTE_FLAG_NATIVE_HEIGHT_CM)
    den = nh if nh > 1e-6 else 600.0
    uniform = float(FLAG_ROUTE_END_TARGET_HEIGHT_CM) / den

    ap = _resolve_route_flag_asset_path()
    if ap and _author_route_flag_usd_reference(
        stage, flag_path, tx, ty, tz, yaw, uniform, ap,
    ):
        _remove_route_flag_placeholder(stage, group_path)
        return True

    if _ROUTE_FLAG_GEOMETRY and nh > 1e-6:
        uniform_m = float(FLAG_ROUTE_END_TARGET_HEIGHT_CM) / nh
        authored = _author_route_flag_from_cache(
            stage, flag_path, mat_path, tx, ty, tz, yaw, uniform_m,
        )
        if authored > 0:
            _remove_route_flag_placeholder(stage, group_path)
            return True
        carb.log_warn("[NAVMESH_ROUTE] route_end_flag: cache author returned 0 — falling back to placeholder")

    prim = stage.GetPrimAtPath(flag_path)
    if prim and prim.IsValid():
        stage.RemovePrim(flag_path)
    _ensure_route_flag_placeholder_sphere(stage, group_path, (tx, ty, tz))
    return True


def _place_spheres(
    stage,
    group_path: str,
    positions: List[Gf.Vec3f],
    radius: float = SPHERE_RADIUS,
    y_offset: float = SPHERE_Y_OFFSET,
) -> None:
    """Incrementally update sphere positions — reuse existing prims, add/remove only as needed."""
    mat_path = f"{group_path}/GlowMaterial"
    mat = _ensure_glow_material(stage, mat_path)
    needed = len(positions)

    # Collect existing waypoint sphere prims (wp_NNNN naming convention)
    group_prim = stage.GetPrimAtPath(group_path)
    existing: List[str] = []
    if group_prim and group_prim.IsValid():
        for child in group_prim.GetChildren():
            name = child.GetName()
            if name.startswith("wp_"):
                existing.append(str(child.GetPath()))
        existing.sort()

    # Update positions on spheres we can reuse
    reuse_count = min(needed, len(existing))
    for i in range(reuse_count):
        prim = stage.GetPrimAtPath(existing[i])
        xform = UsdGeom.Xformable(prim)
        ops = xform.GetOrderedXformOps()
        pos = positions[i]
        new_pos = Gf.Vec3d(float(pos[0]), float(pos[1]) + y_offset, float(pos[2]))
        if ops:
            ops[0].Set(new_pos)
        else:
            xform.ClearXformOpOrder()
            xform.AddTranslateOp().Set(new_pos)

    # Create new spheres if we need more
    for i in range(reuse_count, needed):
        sphere_path = f"{group_path}/wp_{i:04d}"
        prim = stage.DefinePrim(sphere_path, "Sphere")
        sphere = UsdGeom.Sphere(prim)
        sphere.CreateRadiusAttr().Set(float(radius))

        xform = UsdGeom.Xformable(prim)
        xform.ClearXformOpOrder()
        pos = positions[i]
        xform.AddTranslateOp().Set(Gf.Vec3d(
            float(pos[0]),
            float(pos[1]) + y_offset,
            float(pos[2]),
        ))

        UsdShade.MaterialBindingAPI.Apply(prim)
        UsdShade.MaterialBindingAPI(prim).Bind(mat)

        sphere.CreateDisplayColorAttr().Set(Vt.Vec3fArray([
            Gf.Vec3f(SPHERE_COLOR[0], SPHERE_COLOR[1], SPHERE_COLOR[2])
        ]))

    # Remove excess spheres if we have too many
    for i in range(needed, len(existing)):
        stage.RemovePrim(existing[i])


def remove_path_curve(path_prim: str = PATH_PRIM) -> bool:
    """
    Remove the path curve visualization from the stage.
    
    Args:
        path_prim: USD path where the path curve is located (default: "/World/ShortestPathCurve")
    
    Returns:
        bool: True if the curve was removed (or didn't exist), False on error
    """
    try:
        ctx = omni.usd.get_context()
        stage = ctx.get_stage()
        if stage is None:
            return False

        prim = stage.GetPrimAtPath(path_prim)
        if prim and prim.IsValid():
            stage.RemovePrim(path_prim)
            return True
        return True  # Prim doesn't exist, which is fine
    except Exception as e:
        print(f"[NAVMESH_ROUTE] ⚠️ Error removing path curve: {e}")
        return False


def _is_segment_clear(
    navmesh,
    p_start: Gf.Vec3f,
    p_end: Gf.Vec3f,
    ratio_threshold: float = STRAIGHTEN_LENGTH_RATIO,
) -> bool:
    """Check if two waypoints have a clear (obstacle-free) path between them.

    Queries the NavMesh for a shortest path from *p_start* to *p_end* and
    compares the resulting path length to the straight-line distance.  If
    the ratio is close to 1.0 (within *ratio_threshold*), there are no
    obstacles and the segment can be safely straightened.
    """
    dx = float(p_end[0] - p_start[0])
    dy = float(p_end[1] - p_start[1])
    dz = float(p_end[2] - p_start[2])
    straight_dist = math.sqrt(dx * dx + dy * dy + dz * dz)

    if straight_dist < 1.0:
        return True

    try:
        start = carb.Float3(float(p_start[0]), float(p_start[1]), float(p_start[2]))
        end = carb.Float3(float(p_end[0]), float(p_end[1]), float(p_end[2]))
        path = navmesh.query_shortest_path(start_pos=start, end_pos=end, straighten=True)
        if path is None or path.get_point_count() <= 1:
            return False
        return (path.length() / straight_dist) <= ratio_threshold
    except Exception:
        return False


def _straighten_path(
    navmesh,
    points_gf: List[Gf.Vec3f],
) -> List[Gf.Vec3f]:
    """Straighten a NavMesh path using the NavMesh's own pathfinding for validation.

    For each anchor waypoint, scans forward (farthest-first) to find the
    longest segment where the NavMesh confirms a near-straight path exists
    (path length ≈ straight-line distance).  Intermediate waypoints are
    reprojected onto the validated straight line in XZ while preserving
    every original Y value and waypoint count.

    This never shortcuts through obstacles because every proposed segment
    is validated by re-querying the NavMesh's own pathfinder.
    """
    n = len(points_gf)
    if n < 3:
        return points_gf

    deadline = time.monotonic() + STRAIGHTEN_TIME_BUDGET_SEC

    # --- Phase 1: greedy reverse scan for key indices ---
    keys: List[int] = [0]
    anchor = 0

    while anchor < n - 1:
        if time.monotonic() > deadline:
            return list(points_gf)
        best = anchor + 1
        for candidate in range(n - 1, anchor + 1, -1):
            if time.monotonic() > deadline:
                return list(points_gf)
            if _is_segment_clear(navmesh, points_gf[anchor], points_gf[candidate]):
                best = candidate
                break
        keys.append(best)
        anchor = best

    if keys[-1] != n - 1:
        keys.append(n - 1)

    # --- Phase 2: reproject XZ onto straight segments, preserve Y ---
    # Each reprojected point is validated against the NavMesh: if the nearest
    # NavMesh point is too far from the reprojected position, the straight line
    # crossed a gap or wall and the original point is kept instead.
    result = list(points_gf)
    tol_sq = STRAIGHTEN_SNAP_TOLERANCE_CM * STRAIGHTEN_SNAP_TOLERANCE_CM

    for seg in range(len(keys) - 1):
        i_start = keys[seg]
        i_end = keys[seg + 1]
        if i_end - i_start <= 1:
            continue

        sx = float(points_gf[i_start][0])
        sz = float(points_gf[i_start][2])
        ex = float(points_gf[i_end][0])
        ez = float(points_gf[i_end][2])

        seg_dx = ex - sx
        seg_dz = ez - sz
        seg_sq = seg_dx * seg_dx + seg_dz * seg_dz

        if seg_sq < 1e-12:
            continue

        prev_t = 0.0
        for i in range(i_start + 1, i_end):
            px = float(points_gf[i][0])
            pz = float(points_gf[i][2])
            t = ((px - sx) * seg_dx + (pz - sz) * seg_dz) / seg_sq
            t = max(prev_t, min(1.0, t))
            prev_t = t
            new_x = float(sx + seg_dx * t)
            new_z = float(sz + seg_dz * t)
            orig_y = float(points_gf[i][1])

            # Validate: is the reprojected point actually on the NavMesh?
            try:
                probe = carb.Float3(new_x, orig_y, new_z)
                snap = navmesh.query_closest_point(target=probe)
                if snap is not None:
                    cp, _ = snap
                    dx2 = float(cp.x) - new_x
                    dz2 = float(cp.z) - new_z
                    if dx2 * dx2 + dz2 * dz2 > tol_sq:
                        continue
            except Exception:
                continue

            result[i] = Gf.Vec3f(new_x, orig_y, new_z)

    return result


def _build_area_costs(inav, navmesh, camera_area_costs: Optional[Dict[str, float]] = None) -> list:
    """
    Build area_costs array for query_shortest_path.
    Uses camera_area_costs overrides for named areas (e.g. cctv1_navmesh_area),
    otherwise uses default area costs from the stage.

    Negative defaults (e.g. ``incident_blocked`` with ``defaultCost = -1``) are
    passed through as-is — the navmesh treats negative ``area_costs`` entries
    as non-walkable, identical to the per-area ``defaultCost`` semantics. The
    previous clamp to ``1.0`` silently re-enabled walking through incidents
    and any other "non-walkable" area whenever an explicit ``area_costs``
    list was provided to ``query_shortest_path``.
    """
    area_count = navmesh.get_area_count()
    area_costs = []
    for i in range(area_count):
        area_name = navmesh.get_area_name(i)
        if camera_area_costs and area_name in camera_area_costs:
            area_costs.append(float(camera_area_costs[area_name]))
        else:
            try:
                default_cost = inav.get_area_default_cost(i)
                area_costs.append(float(default_cost))
            except Exception:
                area_costs.append(1.0)
    return area_costs


def _endpoint_snap_errors_navmesh(
    navmesh,
    start: carb.Float3,
    end: carb.Float3,
) -> Optional[str]:
    """If either endpoint is too far from the NavMesh in XZ, return error; else None."""
    tol_sq = PATHFIND_FAST_REJECT_XZ_CM * PATHFIND_FAST_REJECT_XZ_CM
    try:
        r_end = navmesh.query_closest_point(target=end)
        if r_end is None:
            return "No NavMesh near target — click closer to walkable ground."
        ce, _ = r_end
        dx = float(ce.x) - float(end.x)
        dz = float(ce.z) - float(end.z)
        if dx * dx + dz * dz > tol_sq:
            return "Target is too far from walkable NavMesh."
        r_start = navmesh.query_closest_point(target=start)
        if r_start is None:
            return "No NavMesh near start position."
        cs, _ = r_start
        dx = float(cs.x) - float(start.x)
        dz = float(cs.z) - float(start.z)
        if dx * dx + dz * dz > tol_sq:
            return "Start is too far from walkable NavMesh."
    except Exception:
        return None
    return None


def calculate_path_points(
    start_ref: Vec3Ref,
    end_ref: Vec3Ref,
    *,
    start_use_ground: bool = True,
    camera_area_costs: Optional[Dict[str, float]] = None,
    apply_navmesh_validated_straighten: bool = False,
    is_stale: Optional[Callable[[], bool]] = None,
    navmesh_override: Optional[object] = None,
) -> Tuple[bool, list[Gf.Vec3f], Optional[str]]:
    """
    Compute shortest-path polyline points (no drawing).

    Args:
        apply_navmesh_validated_straighten: If True, run `_straighten_path` after the NavMesh
            query. Used for single-segment walking routes (player, seat, exit, restroom, NPC).
            Multi-segment corridor waypoint legs keep this False to avoid O(n²) sub-query lag.
        is_stale: If provided, called before the expensive ``query_shortest_path``; if it
            returns True the function bails early with a "superseded" error so stale clicks
            never enter the heavy native call.
        navmesh_override: If provided, query this cached ``INavMesh`` handle instead of the
            active one returned by ``inav.get_navmesh()``. Used by the mode cache to keep
            wheelchair / walking meshes resident in memory at the same time.

    Returns:
        (success, points_gf, error_message)
    """
    ctx = omni.usd.get_context()
    stage = ctx.get_stage()
    if stage is None:
        return False, [], "No USD stage loaded. Open a scene first."

    try:
        start_pos = resolve_position(stage, start_ref, use_ground=start_use_ground)
    except Exception as e:
        return False, [], f"Failed to get start point position: {e}"

    try:
        end_pos = resolve_position(stage, end_ref, use_ground=False)
    except Exception as e:
        return False, [], f"Failed to get end point position: {e}"

    try:
        inav = nav.acquire_interface()
        if not inav:
            return False, [], "Failed to acquire navigation interface"

        if navmesh_override is not None:
            navmesh = navmesh_override
        else:
            try:
                if hasattr(inav, "is_navmesh_baking") and inav.is_navmesh_baking():
                    return False, [], "NavMesh is currently baking. Please wait a moment and try again."
            except Exception:
                pass

            navmesh = inav.get_navmesh()
            if not navmesh:
                return False, [], "No baked NavMesh available. Bake it first (Navigation UI)."
    except Exception as e:
        return False, [], f"NavMesh error: {e}"

    start = carb.Float3(float(start_pos[0]), float(start_pos[1]), float(start_pos[2]))
    end = carb.Float3(float(end_pos[0]), float(end_pos[1]), float(end_pos[2]))

    snap_err = _endpoint_snap_errors_navmesh(navmesh, start, end)
    if snap_err:
        return False, [], snap_err

    area_costs = _build_area_costs(inav, navmesh, camera_area_costs)

    if is_stale and is_stale():
        return False, [], "superseded"

    try:
        query_kwargs = dict(
            start_pos=start,
            end_pos=end,
            area_costs=area_costs if area_costs else [],
            straighten=True,
        )
        path = navmesh.query_shortest_path(**query_kwargs)
        if path is None:
            return False, [], "Path query returned None — start or end may be outside the NavMesh."
        count = path.get_point_count()
        if count <= 1:
            return (
                False,
                [],
                (
                    f"Path query returned {count} points. "
                    "Usually means start/end are not on/near the navmesh. "
                    "Make sure both points are on walkable surfaces within the NavMesh volume."
                ),
            )
        pts = path.get_points()
    except Exception as e:
        return False, [], f"Path query failed: {e}"

    points_gf = [Gf.Vec3f(p.x, p.y, p.z) for p in pts]

    # Failed main query returns above; no straightening or smoothing runs on failure.
    if apply_navmesh_validated_straighten and len(points_gf) >= 3:
        try:
            points_gf = _straighten_path(navmesh, points_gf)
        except Exception:
            pass

    return True, points_gf, None


def draw_path_curve(
    points_gf: list[Gf.Vec3f],
    path_prim: str = PATH_PRIM,
    curve_width: float = CURVE_WIDTH,
) -> Tuple[bool, Optional[str]]:
    """Draw floating glowing spheres along an already-computed polyline."""
    try:
        ctx = omni.usd.get_context()
        stage = ctx.get_stage()
        if stage is None:
            return False, "No USD stage loaded. Open a scene first."

        if len(points_gf) < 2:
            return False, f"Need at least 2 path points, got {len(points_gf)}"

        resampled = _resample_path(points_gf, SPHERE_SPACING)
        _ensure_path_group(stage, path_prim)
        _update_route_end_flag(stage, path_prim, points_gf)
        _place_spheres(stage, path_prim, list(resampled))
        return True, None
    except Exception as e:
        return False, f"Failed to create path spheres: {e}"


def calculate_path(
    startpoint_path: Vec3Ref,
    endpoint_path: Vec3Ref,
    path_prim: str = PATH_PRIM,
    curve_width: float = CURVE_WIDTH,
    verbose: bool = True,
    camera_area_costs: Optional[Dict[str, float]] = None,
    start_use_ground: bool = True,
):
    """
    Calculate and visualize shortest path between two points using NavMesh.
    
    Args:
        startpoint_path: USD prim path OR world position (x,y,z) for the start point
        endpoint_path: USD prim path OR world position (x,y,z) for the end point
        path_prim: USD path where the path curve will be created/updated (default: "/World/ShortestPathCurve")
        curve_width: Width of the curve visualization (default: 10.0)
        verbose: Whether to print progress messages (default: True)
        camera_area_costs: Optional dict mapping area name -> cost (e.g. {"cctv1_navmesh_area": 5.0})
                          Higher cost = pathfinder prefers avoiding that area (traffic/crowdness).
        start_use_ground: If start is a prim path, resolve start position using ground projection (default: True).
    
    Returns:
        tuple: (success: bool, point_count: int, error_message: str or None)
    """
    if verbose:
        print("\n" + "="*60)
        print("NAVMESH SHORTEST PATH VISUALIZATION")
        print("="*60)
    
    success, points_gf, error_msg = calculate_path_points(
        startpoint_path,
        endpoint_path,
        start_use_ground=start_use_ground,
        camera_area_costs=camera_area_costs,
    )
    if not success:
        if verbose and error_msg:
            print(f"   ❌ {error_msg}")
        return False, 0, error_msg

    if verbose:
        print(f"\n4. Creating sphere visualization at {path_prim}...")

    ok, draw_err = draw_path_curve(points_gf, path_prim=path_prim, curve_width=curve_width)
    if not ok:
        if verbose and draw_err:
            print(f"   ❌ {draw_err}")
        return False, 0, draw_err

    count = len(points_gf)

    if verbose:
        print(f"\n" + "="*60)
        print(f"SUCCESS!")
        print(f"="*60)
        print(f"Path with {count} waypoints visualized as glowing spheres at: {path_prim}")
        print(f"Green glowing spheres should appear floating above the path.")
        print(f"\nIf you don't see them:")
        print(f"  - Check that {path_prim} is visible in the Stage panel")
        print(f"  - The spheres are bright green and hover ~30cm above ground")
        print(f"="*60)
    
    return True, count, None


def main():
    """Main function for standalone execution (backward compatibility)."""
    # Default paths for backward compatibility
    CUBE_A = "/World/Cube1"
    CUBE_B = "/World/Cube2"
    success, count, error = calculate_path(CUBE_A, CUBE_B)
    if not success:
        print(f"\n❌ ERROR: {error}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

