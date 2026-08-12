"""Dev-only ambient-zone coverage overlay — node spheres + dense pen-thin ray spokes.

Shows where each ``environmental_sound_node_*`` group can reach under a horizontal wall scan out to
``falloffEndCm``. Distinct colors per group; uncolored space between spoke fans ≈ gaps.
Authored on the USD session layer; not pathfinding / NavMesh.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

_OVERLAY_ROOT = "/World/EnvironmentalSoundCoverageViz"
_PAYLOAD_SOURCE = "environmental_sound_coverage_viz"

# Wall-scan spokes (approximation of audible reach; not exact ear↔ear LOS).
_NUM_H_RAYS = 240
_WALL_INSET_CM = 8.0
_MIN_BOUNDARY_CM = 25.0
_GROUND_PROBE_OFFSET_CM = 400.0
_FLOOR_TOLERANCE_CM = 40.0
_MIN_FLOOR_NORMAL_Y = 0.7
_CLIFF_SEARCH_STEPS = 4
_GROUND_LIFT_CM = 2.5
_MARKER_RADIUS_CM = 42.0
_MARKER_EMISSIVE = 2.4
# Hairline BasisCurves widths (cm) — reads like pen strokes in the viewport.
_RAY_WIDTH_CM = 0.7
_STEM_WIDTH_CM = 1.0

# Stable per-group palette (RGB 0–1). Unknown groups cycle fallbacks.
_GROUP_COLORS: Dict[str, Tuple[float, float, float]] = {
    "foyer": (0.12, 0.78, 0.88),
    "arena": (0.96, 0.52, 0.10),
    "entre": (0.22, 0.86, 0.42),
    "outside-scandinavium": (0.78, 0.32, 0.95),
}
_FALLBACK_COLORS: List[Tuple[float, float, float]] = [
    (0.90, 0.30, 0.45),
    (0.35, 0.55, 0.95),
    (0.95, 0.85, 0.20),
    (0.55, 0.90, 0.75),
]

_SAFE_RE = re.compile(r"[^A-Za-z0-9_]+")


def group_color(group_id: str, index: int = 0) -> Tuple[float, float, float]:
    known = _GROUP_COLORS.get(str(group_id))
    if known:
        return known
    return _FALLBACK_COLORS[int(index) % len(_FALLBACK_COLORS)]


def _safe_token(value: str) -> str:
    token = _SAFE_RE.sub("_", str(value).strip())
    return token or "anon"


def _parse_vec3(raw) -> Optional[Tuple[float, float, float]]:
    if raw is None:
        return None
    try:
        if isinstance(raw, (list, tuple)) and len(raw) >= 3:
            return float(raw[0]), float(raw[1]), float(raw[2])
        if hasattr(raw, "__getitem__"):
            return float(raw[0]), float(raw[1]), float(raw[2])
    except Exception:
        pass
    return None


def _raycast(sqi, origin, direction, max_dist):
    import carb._carb as _carb_c

    o = _carb_c.Float3(float(origin[0]), float(origin[1]), float(origin[2]))
    d = _carb_c.Float3(float(direction[0]), float(direction[1]), float(direction[2]))
    result = sqi.raycast_closest(o, d, float(max_dist), True)
    if not result or not result.get("hit", False):
        return None
    pos = _parse_vec3(result.get("position"))
    if pos is None:
        return None
    normal = _parse_vec3(result.get("normal")) or (0.0, 1.0, 0.0)
    return pos, normal


def _find_ground_y(sqi, pos: Tuple[float, float, float]) -> float:
    if not sqi:
        return float(pos[1])
    probe_y = float(pos[1]) + _GROUND_PROBE_OFFSET_CM
    probe = (float(pos[0]), probe_y, float(pos[2]))
    hit = _raycast(sqi, probe, (0.0, -1.0, 0.0), _GROUND_PROBE_OFFSET_CM + 800.0)
    if hit:
        hit_y = float(hit[0][1])
        if hit_y <= float(pos[1]) + 80.0:
            return hit_y
    return float(pos[1]) - 125.0


def _has_walkable_floor(sqi, x: float, z: float, ground_y: float) -> bool:
    if not sqi:
        return True
    probe = (x, float(ground_y) + 80.0, z)
    hit = _raycast(sqi, probe, (0.0, -1.0, 0.0), 80.0 + _FLOOR_TOLERANCE_CM)
    if not hit:
        return False
    pos, normal = hit
    if abs(float(pos[1]) - float(ground_y)) > _FLOOR_TOLERANCE_CM:
        return False
    return float(normal[1]) >= _MIN_FLOOR_NORMAL_Y


def _radial_wall_scan(
    sqi,
    ear_pos: Tuple[float, float, float],
    ground_y: float,
    max_radius_cm: float,
) -> List[Tuple[float, float]]:
    """Horizontal wall/cliff footprint from ear height; vertices on ground XZ."""
    cx, cz = float(ear_pos[0]), float(ear_pos[2])
    ey = float(ear_pos[1])
    max_r = max(_MIN_BOUNDARY_CM, float(max_radius_cm))
    boundary: List[Tuple[float, float]] = []

    for i in range(_NUM_H_RAYS):
        angle = 2.0 * math.pi * i / _NUM_H_RAYS
        dx = math.cos(angle)
        dz = math.sin(angle)
        dist = max_r
        if sqi:
            hit = _raycast(sqi, (cx, ey, cz), (dx, 0.0, dz), max_r)
            if hit:
                hx, _, hz = hit[0]
                hit_dist = math.sqrt((hx - cx) ** 2 + (hz - cz) ** 2)
                dist = max(_MIN_BOUNDARY_CM, hit_dist - _WALL_INSET_CM)

        if sqi:
            lo, hi = _MIN_BOUNDARY_CM, dist
            for _ in range(_CLIFF_SEARCH_STEPS):
                mid = 0.5 * (lo + hi)
                bx = cx + dx * mid
                bz = cz + dz * mid
                if _has_walkable_floor(sqi, bx, bz, ground_y):
                    lo = mid
                else:
                    hi = mid
            dist = lo

        boundary.append((cx + dx * dist, cz + dz * dist))

    return boundary


def _ensure_material(
    stage,
    session,
    mat_path: str,
    rgb: Tuple[float, float, float],
    opacity: float,
    emissive_mul: float,
):
    from pxr import Gf, Sdf, Usd, UsdShade

    prim = stage.GetPrimAtPath(mat_path)
    if prim and prim.IsValid():
        mat = UsdShade.Material(prim)
        if mat:
            return mat

    with Usd.EditContext(stage, session):
        mat = UsdShade.Material.Define(stage, mat_path)
        shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")
        diffuse = Gf.Vec3f(float(rgb[0]), float(rgb[1]), float(rgb[2]))
        emissive = Gf.Vec3f(
            float(rgb[0]) * float(emissive_mul),
            float(rgb[1]) * float(emissive_mul),
            float(rgb[2]) * float(emissive_mul),
        )
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(diffuse)
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(emissive)
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(float(opacity))
        try:
            shader.CreateInput("opacityThreshold", Sdf.ValueTypeNames.Float).Set(0.0)
        except Exception:
            pass
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _create_marker_sphere(
    stage,
    session,
    prim_path: str,
    ear_pos: Tuple[float, float, float],
    material,
    rgb: Tuple[float, float, float],
) -> None:
    from pxr import Gf, Usd, UsdGeom, UsdShade

    with Usd.EditContext(stage, session):
        existing = stage.GetPrimAtPath(prim_path)
        if existing and existing.IsValid():
            stage.RemovePrim(prim_path)
        sphere = UsdGeom.Sphere.Define(stage, prim_path)
        sphere.CreateRadiusAttr().Set(float(_MARKER_RADIUS_CM))
        sphere.GetDisplayColorAttr().Set(
            [Gf.Vec3f(float(rgb[0]), float(rgb[1]), float(rgb[2]))]
        )
        xformable = UsdGeom.Xformable(sphere.GetPrim())
        xformable.ClearXformOpOrder()
        xformable.AddTranslateOp().Set(
            Gf.Vec3d(float(ear_pos[0]), float(ear_pos[1]), float(ear_pos[2]))
        )
        UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim())
        UsdShade.MaterialBindingAPI(sphere.GetPrim()).Bind(material)


def _create_ray_spokes(
    stage,
    session,
    prim_path: str,
    ear_pos: Tuple[float, float, float],
    boundary_xz: List[Tuple[float, float]],
    ground_y: float,
    rgb: Tuple[float, float, float],
) -> None:
    """Thin BasisCurves from floating node → floor perimeter (mimics radial scan)."""
    from pxr import Gf, Usd, UsdGeom

    if len(boundary_xz) < 2:
        return

    floor_y = float(ground_y) + _GROUND_LIFT_CM
    origin = Gf.Vec3f(float(ear_pos[0]), float(ear_pos[1]), float(ear_pos[2]))
    foot = Gf.Vec3f(float(ear_pos[0]), floor_y, float(ear_pos[2]))

    points: List[Gf.Vec3f] = [origin, foot]
    counts: List[int] = [2]
    widths: List[float] = [_STEM_WIDTH_CM, _STEM_WIDTH_CM]

    for bx, bz in boundary_xz:
        end = Gf.Vec3f(float(bx), floor_y, float(bz))
        points.extend([origin, end])
        counts.append(2)
        widths.extend([_RAY_WIDTH_CM, _RAY_WIDTH_CM])

    color = Gf.Vec3f(float(rgb[0]), float(rgb[1]), float(rgb[2]))

    with Usd.EditContext(stage, session):
        existing = stage.GetPrimAtPath(prim_path)
        if existing and existing.IsValid():
            stage.RemovePrim(prim_path)
        curves = UsdGeom.BasisCurves.Define(stage, prim_path)
        curves.CreateTypeAttr("linear")
        curves.CreateCurveVertexCountsAttr(counts)
        curves.CreatePointsAttr(points)
        curves.CreateWidthsAttr(widths)
        curves.SetWidthsInterpolation(UsdGeom.Tokens.vertex)
        curves.GetDisplayColorAttr().Set([color])
        curves.CreateDisplayOpacityAttr().Set([0.85])


def _set_root_visible(visible: bool) -> None:
    try:
        import omni.usd
        from pxr import UsdGeom
    except Exception:
        return
    stage = omni.usd.get_context().get_stage()
    if not stage:
        return
    root = stage.GetPrimAtPath(_OVERLAY_ROOT)
    if not root or not root.IsValid():
        return
    try:
        from younite.payload_orchestrator_core_extension import show_hide, Priority

        if show_hide(_OVERLAY_ROOT, visible, Priority.MEDIUM, source=_PAYLOAD_SOURCE):
            return
    except Exception:
        pass
    imageable = UsdGeom.Imageable(root)
    if imageable:
        if visible:
            imageable.MakeVisible()
        else:
            imageable.MakeInvisible()


def strip_overlay() -> None:
    try:
        import omni.usd
        from pxr import Usd
    except Exception:
        return
    stage = omni.usd.get_context().get_stage()
    if not stage:
        return
    root = stage.GetPrimAtPath(_OVERLAY_ROOT)
    if not root or not root.IsValid():
        return
    try:
        from younite.payload_orchestrator_core_extension import hide, Priority

        hide(_OVERLAY_ROOT, Priority.LOW, source=_PAYLOAD_SOURCE)
    except Exception:
        pass
    try:
        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, session):
            stage.RemovePrim(_OVERLAY_ROOT)
    except Exception:
        pass


def build_overlay(catalog: Optional[Dict[str, Any]]) -> int:
    """Build coverage meshes from the v3 catalog. Returns anchor count drawn."""
    from .physx_query import get_physx_scene_query

    try:
        import omni.usd
        from pxr import Usd, UsdGeom
    except Exception as exc:
        print(f"[environmental_sounds] coverage viz USD import failed: {exc}")
        return 0

    if not catalog or not catalog.get("enabled"):
        print("[environmental_sounds] coverage viz skipped — catalog disabled")
        return 0

    stage = omni.usd.get_context().get_stage()
    if not stage:
        return 0

    zones = catalog.get("zones") or []
    if not isinstance(zones, list) or not zones:
        print("[environmental_sounds] coverage viz skipped — no zones")
        return 0

    falloff_end = float(catalog.get("falloffEndCm", 5000.0))
    los_max = float(catalog.get("losMaxRadiusCm", 5500.0))
    outer_r = min(falloff_end, los_max)

    sqi = get_physx_scene_query()
    session = stage.GetSessionLayer()
    strip_overlay()

    with Usd.EditContext(stage, session):
        UsdGeom.Xform.Define(stage, _OVERLAY_ROOT)

    drawn = 0
    for zi, zone in enumerate(zones):
        if not isinstance(zone, dict):
            continue
        group_id = str(zone.get("id") or f"group_{zi}")
        anchors = zone.get("anchors") or []
        if not isinstance(anchors, list) or not anchors:
            continue

        rgb = group_color(group_id, zi)
        gtoken = _safe_token(group_id)
        group_root = f"{_OVERLAY_ROOT}/{gtoken}"
        with Usd.EditContext(stage, session):
            UsdGeom.Xform.Define(stage, group_root)

        marker_mat = _ensure_material(
            stage,
            session,
            f"{group_root}/MatMarker",
            rgb,
            0.92,
            _MARKER_EMISSIVE,
        )

        for anchor in anchors:
            if not isinstance(anchor, dict):
                continue
            pos = anchor.get("position")
            if not isinstance(pos, (list, tuple)) or len(pos) < 3:
                continue
            ear = (float(pos[0]), float(pos[1]), float(pos[2]))
            aid = _safe_token(str(anchor.get("id") or drawn))
            ground_y = _find_ground_y(sqi, ear)
            cx, cz = ear[0], ear[2]

            outer_xz = _radial_wall_scan(sqi, ear, ground_y, outer_r)
            _create_marker_sphere(
                stage,
                session,
                f"{group_root}/node_{aid}",
                ear,
                marker_mat,
                rgb,
            )
            if len(outer_xz) >= 1:
                _create_ray_spokes(
                    stage,
                    session,
                    f"{group_root}/rays_{aid}",
                    ear,
                    outer_xz,
                    ground_y,
                    rgb,
                )
            drawn += 1

    if drawn:
        _set_root_visible(True)
        print(
            f"[environmental_sounds] coverage viz built — {drawn} anchor(s), "
            f"{_NUM_H_RAYS} spokes/node, reach={outer_r:.0f}cm"
        )
    else:
        print("[environmental_sounds] coverage viz built nothing (no valid anchors)")
    return drawn


def set_coverage_visible(visible: bool, catalog: Optional[Dict[str, Any]]) -> None:
    """Show/hide coverage overlay; rebuild when turning on."""
    if not visible:
        strip_overlay()
        print("[environmental_sounds] coverage viz hidden")
        return
    build_overlay(catalog)
