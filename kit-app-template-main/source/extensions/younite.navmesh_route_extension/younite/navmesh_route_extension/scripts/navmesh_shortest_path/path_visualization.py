"""USD visualization — waypoint spheres along a polyline (session layer)."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

import carb
import omni.usd

from .constants import (
    CURVE_WIDTH,
    PATH_PRIM,
    SPHERE_COLOR_BRIDGE,
    SPHERE_COLOR_NAVMESH,
    SPHERE_COLOR_STREET,
    SPHERE_EMISSIVE_INTENSITY,
    SPHERE_RADIUS,
    SPHERE_SPACING,
    SPHERE_Y_OFFSET,
)

_KIND_COLOR = {
    "navmesh": SPHERE_COLOR_NAVMESH,
    "bridge": SPHERE_COLOR_BRIDGE,
    "street": SPHERE_COLOR_STREET,
}
from .navmesh_pathfind import calculate_path_points
from .route_end_flag import update_route_end_flag


def _sphere_kind(cls: str) -> str:
    """``navmesh`` / ``bridge`` / ``street`` for one segment class."""
    if cls == "bridge":
        return "bridge"
    if cls in ("navmesh", "shortcut", ""):
        return "navmesh"
    return "street"


def _seg_dist2(source: List, i: int, x: float, z: float) -> float:
    ax, az = float(source[i][0]), float(source[i][2])
    bx, bz = float(source[i + 1][0]), float(source[i + 1][2])
    dx, dz = bx - ax, bz - az
    len2 = dx * dx + dz * dz
    t = 0.0 if len2 < 1e-8 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / len2))
    px, pz = ax + dx * t, az + dz * t
    return (x - px) ** 2 + (z - pz) ** 2


def _kinds_for_display(
    display: List, source: List, classes: Optional[List[str]],
) -> List[str]:
    """One kind per display segment. All ``navmesh`` when classes do not line up.

    Display follows the same polyline in order, so the closest source segment
    only moves forward. One pass, not a search of every segment per sphere.
    """
    n = max(0, len(display) - 1)
    n_src = len(source) - 1
    if not classes or n_src < 1 or len(classes) != n_src:
        return ["navmesh"] * n
    out: List[str] = []
    hint = 0
    for i in range(n):
        a, b = display[i], display[i + 1]
        mx = (float(a[0]) + float(b[0])) * 0.5
        mz = (float(a[2]) + float(b[2])) * 0.5
        best_d = _seg_dist2(source, hint, mx, mz)
        while hint + 1 < n_src:
            nxt = _seg_dist2(source, hint + 1, mx, mz)
            if nxt > best_d:
                break
            hint += 1
            best_d = nxt
        out.append(_sphere_kind(classes[hint] if hint < len(classes) else ""))
    return out


def _resample_path(
    points: List, spacing: float, kinds: Optional[List[str]] = None,
) -> Tuple[List, List[str]]:
    """Evenly-spaced points, each tagged with its segment kind."""
    from pxr import Gf

    def _kind(i: int) -> str:
        if not kinds or i < 0 or i >= len(kinds):
            return "navmesh"
        return kinds[i]

    if len(points) < 2:
        return list(points), ["navmesh"] * len(points)

    result: List = [points[0]]
    result_kinds: List[str] = [_kind(0)]
    leftover = 0.0

    for i in range(1, len(points)):
        p0 = points[i - 1]
        p1 = points[i]
        kind = _kind(i - 1)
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
            result.append(
                Gf.Vec3f(
                    p0[0] + ux * d,
                    p0[1] + uy * d,
                    p0[2] + uz * d,
                )
            )
            result_kinds.append(kind)
            d += spacing

        leftover = seg_len - (d - spacing)

    last = points[-1]
    if len(result) > 0:
        prev = result[-1]
        gap = math.sqrt(
            (last[0] - prev[0]) ** 2 + (last[1] - prev[1]) ** 2 + (last[2] - prev[2]) ** 2
        )
        if gap > 1e-3:
            result.append(last)
            result_kinds.append(_kind(len(points) - 2))
    else:
        result.append(last)
        result_kinds.append("navmesh")

    return result, result_kinds


def _ensure_route_path_hierarchy(stage, group_path: str) -> None:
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


def _ensure_path_group(stage, group_path: str) -> None:
    from pxr import UsdGeom

    _ensure_route_path_hierarchy(stage, group_path)
    prim = stage.GetPrimAtPath(group_path)
    if prim and prim.IsValid():
        if not UsdGeom.Xform(prim):
            stage.RemovePrim(group_path)
            stage.DefinePrim(group_path, "Xform")
    else:
        stage.DefinePrim(group_path, "Xform")


def _ensure_glow_material(stage, mat_path: str, rgb: Tuple[float, float, float]):
    from pxr import Gf, Sdf, UsdShade

    mat = UsdShade.Material.Define(stage, mat_path)
    shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
    shader.CreateIdAttr("UsdPreviewSurface")

    color = Gf.Vec3f(float(rgb[0]), float(rgb[1]), float(rgb[2]))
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


def _paint_sphere(prim, kind: str, mats: dict) -> None:
    from pxr import Gf, UsdGeom, UsdShade, Vt

    rgb = _KIND_COLOR.get(kind, SPHERE_COLOR_NAVMESH)
    sphere = UsdGeom.Sphere(prim)
    if sphere:
        sphere.CreateDisplayColorAttr().Set(
            Vt.Vec3fArray([Gf.Vec3f(float(rgb[0]), float(rgb[1]), float(rgb[2]))])
        )
    UsdShade.MaterialBindingAPI.Apply(prim)
    mat = mats.get(kind) or mats["navmesh"]
    UsdShade.MaterialBindingAPI(prim).Bind(mat)


def _place_spheres(
    stage,
    group_path: str,
    positions: List,
    kinds: Optional[List[str]] = None,
    radius: float = SPHERE_RADIUS,
    y_offset: float = SPHERE_Y_OFFSET,
) -> None:
    from pxr import Gf, UsdGeom

    mats = {
        kind: _ensure_glow_material(stage, f"{group_path}/mat_{kind}", rgb)
        for kind, rgb in _KIND_COLOR.items()
    }
    needed = len(positions)

    group_prim = stage.GetPrimAtPath(group_path)
    existing: List[str] = []
    if group_prim and group_prim.IsValid():
        for child in group_prim.GetChildren():
            name = child.GetName()
            if name.startswith("wp_"):
                existing.append(str(child.GetPath()))
        existing.sort()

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
        kind = kinds[i] if kinds and i < len(kinds) else "navmesh"
        _paint_sphere(prim, kind, mats)

    for i in range(reuse_count, needed):
        sphere_path = f"{group_path}/wp_{i:04d}"
        prim = stage.DefinePrim(sphere_path, "Sphere")
        sphere = UsdGeom.Sphere(prim)
        sphere.CreateRadiusAttr().Set(float(radius))

        xform = UsdGeom.Xformable(prim)
        xform.ClearXformOpOrder()
        pos = positions[i]
        xform.AddTranslateOp().Set(
            Gf.Vec3d(
                float(pos[0]),
                float(pos[1]) + y_offset,
                float(pos[2]),
            )
        )
        kind = kinds[i] if kinds and i < len(kinds) else "navmesh"
        _paint_sphere(prim, kind, mats)

    for i in range(needed, len(existing)):
        stage.RemovePrim(existing[i])


def remove_path_curve(path_prim: str = PATH_PRIM) -> bool:
    """Remove the path visualization group from the stage."""
    try:
        ctx = omni.usd.get_context()
        stage = ctx.get_stage()
        if stage is None:
            return False

        try:
            from .path_endpoint_ping import stop_path_endpoint_ping

            stop_path_endpoint_ping()
        except Exception:
            pass
        prim = stage.GetPrimAtPath(path_prim)
        if prim and prim.IsValid():
            stage.RemovePrim(path_prim)
            return True
        return True
    except Exception as e:
        carb.log_warn(f"[navmesh_route] remove_path_curve({path_prim}): {e}")
        return False


def _trim_points_for_display(
    points_gf: list,
    trim_from_pos: Optional[Tuple[float, float, float]],
) -> list:
    """Drop polyline vertices already passed by the player (display only)."""
    if trim_from_pos is None or len(points_gf) < 2:
        return list(points_gf)
    try:
        from ...services.kit_services.route_measure.guided_route_progress import (
            trim_polyline_tail,
        )

        pts = [
            (float(p[0]), float(p[1]), float(p[2]))
            for p in points_gf
        ]
        trimmed, _trim_seg = trim_polyline_tail(trim_from_pos, pts)
        if len(trimmed) >= 2:
            from pxr import Gf

            return [
                Gf.Vec3f(float(p[0]), float(p[1]), float(p[2]))
                for p in trimmed
            ]
    except Exception:
        pass
    return list(points_gf)


def draw_path_curve(
    points_gf: list,
    path_prim: str = PATH_PRIM,
    curve_width: float = CURVE_WIDTH,
    *,
    trim_from_pos: Optional[Tuple[float, float, float]] = None,
    segment_classes: Optional[List[str]] = None,
) -> Tuple[bool, Optional[str]]:
    """Draw floating glowing spheres along an already-computed polyline.

    When ``trim_from_pos`` is set, only the remaining tail (ahead of the
    player) is drawn so pause / recalc does not leave a trail of spheres on
    the portion already walked.
    """
    try:
        ctx = omni.usd.get_context()
        stage = ctx.get_stage()
        if stage is None:
            return False, "No USD stage loaded. Open a scene first."

        if len(points_gf) < 2:
            return False, f"Need at least 2 path points, got {len(points_gf)}"

        display_pts = _trim_points_for_display(points_gf, trim_from_pos)
        if len(display_pts) < 2:
            display_pts = list(points_gf)

        kinds = _kinds_for_display(display_pts, points_gf, segment_classes)
        resampled, resampled_kinds = _resample_path(display_pts, SPHERE_SPACING, kinds)
        _ensure_path_group(stage, path_prim)
        update_route_end_flag(stage, path_prim, display_pts)
        _place_spheres(stage, path_prim, list(resampled), resampled_kinds)
        return True, None
    except Exception as e:
        return False, f"Failed to create path spheres: {e}"


def draw_path_endpoint_sphere(
    points_gf: list,
    path_prim: str = PATH_PRIM,
) -> Tuple[bool, Optional[str]]:
    """Dev-gated ring ping at the polyline end — no trail, no flag."""
    try:
        ctx = omni.usd.get_context()
        stage = ctx.get_stage()
        if stage is None:
            return False, "No USD stage loaded. Open a scene first."
        if not points_gf:
            return False, "Need a path endpoint"
        from .path_endpoint_ping import is_path_endpoint_ping_enabled, start_path_endpoint_ping

        if not is_path_endpoint_ping_enabled():
            return True, None
        _ensure_path_group(stage, path_prim)

        last = points_gf[-1]
        start_path_endpoint_ping(
            path_prim,
            (float(last[0]), float(last[1]), float(last[2])),
        )
        return True, None
    except Exception as e:
        return False, f"Failed to create endpoint ping: {e}"


def calculate_path(
    startpoint_path,
    endpoint_path,
    path_prim: str = PATH_PRIM,
    curve_width: float = CURVE_WIDTH,
    verbose: bool = True,
    camera_area_costs=None,
    start_use_ground: bool = True,
):
    """Calculate and visualize shortest path between two points using NavMesh."""
    success, points_gf, error_msg = calculate_path_points(
        startpoint_path,
        endpoint_path,
        start_use_ground=start_use_ground,
        camera_area_costs=camera_area_costs,
    )
    if not success:
        if verbose and error_msg:
            print(
                f"[navmesh_route] path failed: start={startpoint_path!r} "
                f"end={endpoint_path!r} — {error_msg}"
            )
        return False, 0, error_msg

    ok, draw_err = draw_path_curve(points_gf, path_prim=path_prim, curve_width=curve_width)
    if not ok:
        if verbose and draw_err:
            print(
                f"[navmesh_route] path draw failed: start={startpoint_path!r} "
                f"end={endpoint_path!r} prim={path_prim} — {draw_err}"
            )
        return False, 0, draw_err

    count = len(points_gf)
    if verbose:
        print(
            f"[navmesh_route] path ok: start={startpoint_path!r} end={endpoint_path!r} "
            f"prim={path_prim} nav_points={count}"
        )

    return True, count, None


def main():
    CUBE_A = "/World/Cube1"
    CUBE_B = "/World/Cube2"
    success, count, error = calculate_path(CUBE_A, CUBE_B)
    if not success:
        print(f"[navmesh_route] path test failed: {error}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[navmesh_route] path test error: {e}")
        import traceback

        traceback.print_exc()
