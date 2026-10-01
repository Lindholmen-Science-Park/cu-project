"""USD visualization — waypoint spheres along a polyline (session layer)."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

import carb
import omni.usd

from .constants import (
    CURVE_WIDTH,
    PATH_PRIM,
    SPHERE_COLOR,
    SPHERE_EMISSIVE_INTENSITY,
    SPHERE_RADIUS,
    SPHERE_SPACING,
    SPHERE_Y_OFFSET,
)
from .navmesh_pathfind import calculate_path_points
from .route_end_flag import update_route_end_flag

# Player-to-trail gap longer than this is the straight join the mover walks.
_APPROACH_SPHERE_MIN_M = 2.0


def _resample_path(points: List, spacing: float) -> List:
    """Evenly-spaced points along ``points``."""
    from pxr import Gf

    if len(points) < 2:
        return list(points)

    result: List = [points[0]]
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
            result.append(
                Gf.Vec3f(
                    p0[0] + ux * d,
                    p0[1] + uy * d,
                    p0[2] + uz * d,
                )
            )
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
    else:
        result.append(last)

    return result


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


def _ensure_glow_material(stage, mat_path: str):
    from pxr import Gf, Sdf, UsdShade

    mat = UsdShade.Material.Define(stage, mat_path)
    shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
    shader.CreateIdAttr("UsdPreviewSurface")

    color = Gf.Vec3f(*SPHERE_COLOR)
    emissive = Gf.Vec3f(*(c * SPHERE_EMISSIVE_INTENSITY for c in SPHERE_COLOR))

    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(color)
    shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(emissive)
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
    shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
    shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.85)

    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _paint_sphere(prim, mat) -> None:
    from pxr import Gf, UsdGeom, UsdShade, Vt

    sphere = UsdGeom.Sphere(prim)
    if sphere:
        sphere.CreateDisplayColorAttr().Set(
            Vt.Vec3fArray([Gf.Vec3f(*SPHERE_COLOR)])
        )
    UsdShade.MaterialBindingAPI.Apply(prim)
    UsdShade.MaterialBindingAPI(prim).Bind(mat)


def _place_spheres(
    stage,
    group_path: str,
    positions: List,
    radius: float = SPHERE_RADIUS,
    y_offset: float = SPHERE_Y_OFFSET,
) -> None:
    from pxr import Gf, UsdGeom

    mat = _ensure_glow_material(stage, f"{group_path}/mat")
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
        _paint_sphere(prim, mat)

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
        _paint_sphere(prim, mat)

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


def _prepend_approach(
    display: list,
    player: Optional[Tuple[float, float, float]],
) -> list:
    """Draw the straight join from the player to the first trail point.

    The mover beelines to that point. The stored polyline starts there, so
    the join had no spheres.
    """
    if player is None or len(display) < 1:
        return display
    dx = float(display[0][0]) - float(player[0])
    dz = float(display[0][2]) - float(player[2])
    if dx * dx + dz * dz < _APPROACH_SPHERE_MIN_M * _APPROACH_SPHERE_MIN_M:
        return display
    from pxr import Gf

    head = Gf.Vec3f(float(player[0]), float(player[1]), float(player[2]))
    return [head] + list(display)


def draw_path_curve(
    points_gf: list,
    path_prim: str = PATH_PRIM,
    curve_width: float = CURVE_WIDTH,
    *,
    trim_from_pos: Optional[Tuple[float, float, float]] = None,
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

        display_pts = _prepend_approach(display_pts, trim_from_pos)
        resampled = _resample_path(display_pts, SPHERE_SPACING)
        _ensure_path_group(stage, path_prim)
        update_route_end_flag(stage, path_prim, display_pts)
        _place_spheres(stage, path_prim, list(resampled))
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
