"""
Camera frustum footprint computation.

Computes a camera's ground coverage area by shooting an 11x11 ray grid
from the camera frustum and building a 2D convex hull of floor/wall hits.
Self-contained: no USD prim creation, pure geometry computation.
"""

from typing import Dict, List, Optional, Tuple

import omni.usd
from pxr import Gf, Usd, UsdGeom

MAX_RAY_DISTANCE = 1500.0
MIN_GROUND_NORMAL_Y = 0.5

_U_STEPS = [i / 5.0 for i in range(-5, 6)]
_V_STEPS = [-0.9 + i * 1.9 / 10.0 for i in range(11)]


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


def _find_ground_y(sqi, cam_pos: Gf.Vec3d) -> Optional[float]:
    result = _raycast(sqi, cam_pos, Gf.Vec3d(0, -1, 0), 10000.0)
    return result[0][1] if result else None


def _filter_outliers(
    points: List[Tuple[float, float]],
    cam_xz: Tuple[float, float],
    forward_xz: Tuple[float, float],
    factor: float = 5.0,
) -> List[Tuple[float, float]]:
    if len(points) < 5:
        return points
    fx, fz = forward_xz
    cx, cz = cam_xz
    lat_dists: List[float] = []
    for px, pz in points:
        dx, dz = px - cx, pz - cz
        lat = abs(dx * (-fz) + dz * fx)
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


def point_in_convex_hull(px: float, pz: float, hull: List[Tuple[float, float]]) -> bool:
    """Test if a point (px, pz) is inside a convex hull (CCW or CW winding)."""
    n = len(hull)
    if n < 3:
        return False
    positive = 0
    negative = 0
    for i in range(n):
        x1, z1 = hull[i]
        x2, z2 = hull[(i + 1) % n]
        cross = (x2 - x1) * (pz - z1) - (z2 - z1) * (px - x1)
        if cross > 0:
            positive += 1
        elif cross < 0:
            negative += 1
        if positive > 0 and negative > 0:
            return False
    return True


def compute_camera_footprint(camera_prim_path: str) -> Optional[Dict]:
    """
    Compute the ground footprint of a camera by frustum ray scanning.

    Returns dict with hull_xz, ground_y, centroid, bbox — or None on failure.
    """
    ctx = omni.usd.get_context()
    stage = ctx.get_stage()
    if not stage:
        print("[camera_footprint] No stage available")
        return None

    sqi = _get_physx_sqi()
    if not sqi:
        print("[camera_footprint] PhysX not available")
        return None

    prim = stage.GetPrimAtPath(camera_prim_path)
    if not prim or not prim.IsValid():
        print(f"[camera_footprint] Camera prim not found: {camera_prim_path}")
        return None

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

    fwd_world = rot_mtx.TransformDir(Gf.Vec3d(0, 0, -1))
    fwd_len = (fwd_world[0] ** 2 + fwd_world[2] ** 2) ** 0.5
    if fwd_len < 0.001:
        print(f"[camera_footprint] Camera points straight up/down")
        return None
    forward_xz = (fwd_world[0] / fwd_len, fwd_world[2] / fwd_len)
    cam_xz = (cam_pos[0], cam_pos[2])

    all_xz: List[Tuple[float, float]] = []
    floor_ys: List[float] = []

    for v in _V_STEPS:
        for u in _U_STEPS:
            local_dir = Gf.Vec3d(u * half_h, v * half_v, -1.0).GetNormalized()
            world_dir = rot_mtx.TransformDir(local_dir).GetNormalized()
            result = _raycast(sqi, cam_pos, world_dir, MAX_RAY_DISTANCE)
            if result is not None:
                pos, normal = result
                if normal[1] <= -MIN_GROUND_NORMAL_Y:
                    continue
                all_xz.append((float(pos[0]), float(pos[2])))
                if normal[1] >= MIN_GROUND_NORMAL_Y:
                    floor_ys.append(float(pos[1]))

    if len(all_xz) < 3:
        print(f"[camera_footprint] Too few hit points for {camera_prim_path}")
        return None

    if floor_ys:
        ground_y = sorted(floor_ys)[len(floor_ys) // 2]
    else:
        ground_y = _find_ground_y(sqi, cam_pos)
        if ground_y is None:
            print(f"[camera_footprint] No ground found for {camera_prim_path}")
            return None

    cleaned = _filter_outliers(all_xz, cam_xz, forward_xz)
    hull = _convex_hull_2d(cleaned)

    if len(hull) < 3:
        print(f"[camera_footprint] Degenerate hull for {camera_prim_path}")
        return None

    n = len(hull)
    cx = sum(x for x, _ in hull) / n
    cz = sum(z for _, z in hull) / n
    min_x = min(x for x, _ in hull)
    max_x = max(x for x, _ in hull)
    min_z = min(z for _, z in hull)
    max_z = max(z for _, z in hull)

    print(f"[camera_footprint] Computed footprint for {camera_prim_path}: "
          f"{n} hull vertices, ground_y={ground_y:.1f}, "
          f"bbox=({min_x:.0f},{min_z:.0f})-({max_x:.0f},{max_z:.0f})")

    return {
        "hull_xz": hull,
        "ground_y": float(ground_y),
        "centroid": (float(cx), float(cz)),
        "bbox": (float(min_x), float(max_x), float(min_z), float(max_z)),
    }
