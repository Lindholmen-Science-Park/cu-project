"""Session-layer debug markers for external wayfinding API waypoints."""

from __future__ import annotations

from typing import List, Sequence, Tuple

import omni.usd

_LOG_TAG = "[external_wayfind]"

DEBUG_ROOT = "/World/ExternalWayfind/Debug"
ROUTE_ROOT = f"{DEBUG_ROOT}/Route"
# Stage units are metres (metersPerUnit = 1).
SPHERE_RADIUS_M = 0.45  # ~0.45 m emissive node marker
MARKER_COLOR = (1.0, 0.55, 0.12)
MARKER_EMISSIVE = 6.0
LINE_WIDTH = 0.22
LINE_COLOR = (1.0, 0.45, 0.05)


def _session_edit(stage):
    from pxr import Usd

    session = stage.GetSessionLayer()
    if session is None:
        raise RuntimeError("No session layer on stage")
    return Usd.EditContext(stage, session)


def _remove_prim(stage, path: str) -> None:
    prim = stage.GetPrimAtPath(path)
    if prim and prim.IsValid():
        stage.RemovePrim(path)


def clear_debug_visuals() -> None:
    try:
        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return
        prim = stage.GetPrimAtPath(DEBUG_ROOT)
        if prim and prim.IsValid():
            with _session_edit(stage):
                stage.RemovePrim(DEBUG_ROOT)
    except Exception as exc:
        print(f"{_LOG_TAG} clear failed: {exc}")


def _clear_child(path: str) -> None:
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        return
    with _session_edit(stage):
        _remove_prim(stage, path)


def _ensure_hierarchy(stage, group_path: str) -> None:
    segments = [s for s in str(group_path).strip("/").split("/") if s]
    if len(segments) < 2:
        return
    acc = ""
    for seg in segments[:-1]:
        acc = f"{acc}/{seg}" if acc else f"/{seg}"
        pr = stage.GetPrimAtPath(acc)
        if not pr or not pr.IsValid():
            stage.DefinePrim(acc, "Xform")


def _ensure_glow_material(stage, mat_path: str):
    from pxr import Gf, Sdf, UsdShade

    mat = UsdShade.Material.Define(stage, mat_path)
    shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(
        Gf.Vec3f(MARKER_COLOR[0], MARKER_COLOR[1], MARKER_COLOR[2])
    )
    shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(
        Gf.Vec3f(MARKER_COLOR[0], MARKER_COLOR[1], MARKER_COLOR[2])
    )
    shader.CreateInput("emissiveIntensity", Sdf.ValueTypeNames.Float).Set(float(MARKER_EMISSIVE))
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _place_sphere(stage, prim_path: str, x: float, y: float, z: float, mat) -> None:
    """Emissive sphere centred on the waypoint node."""
    from pxr import Gf, UsdGeom, UsdShade, Vt

    radius = float(SPHERE_RADIUS_M)
    prim = stage.DefinePrim(prim_path, "Sphere")
    sphere = UsdGeom.Sphere(prim)
    sphere.CreateRadiusAttr().Set(radius)

    xform = UsdGeom.Xformable(prim)
    xform.ClearXformOpOrder()
    xform.AddTranslateOp().Set(Gf.Vec3d(float(x), float(y), float(z)))

    UsdShade.MaterialBindingAPI.Apply(prim)
    UsdShade.MaterialBindingAPI(prim).Bind(mat)
    sphere.CreateDisplayColorAttr().Set(
        Vt.Vec3fArray([Gf.Vec3f(MARKER_COLOR[0], MARKER_COLOR[1], MARKER_COLOR[2])])
    )


def draw_waypoint_markers(positions: Sequence[Tuple[float, float, float]]) -> int:
    """Place one orange sphere per API waypoint + connecting polyline on the session layer."""
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No USD stage")

    _clear_child(ROUTE_ROOT)
    if not positions:
        return 0

    markers_path = f"{ROUTE_ROOT}/Waypoints"
    with _session_edit(stage):
        _ensure_hierarchy(stage, markers_path)
        stage.DefinePrim(markers_path, "Xform")
        mat = _ensure_glow_material(stage, f"{markers_path}/GlowMaterial")

        for i, (x, y, z) in enumerate(positions):
            node_path = f"{markers_path}/node_{i:04d}"
            _place_sphere(stage, node_path, float(x), float(y), float(z), mat)
            print(
                f"{_LOG_TAG} node {i}: USD ({float(x):.1f}, {float(y):.1f}, {float(z):.1f}) "
                f"r={SPHERE_RADIUS_M:.2f} m"
            )

        if len(positions) >= 2:
            _draw_polyline(stage, list(positions))

    print(
        f"{_LOG_TAG} drew {len(positions)} sphere marker(s) under {DEBUG_ROOT}"
    )
    return len(positions)


def _draw_polyline(stage, positions: List[Tuple[float, float, float]]) -> None:
    from pxr import Gf, UsdGeom

    curve_path = f"{ROUTE_ROOT}/RouteLine"
    _ensure_hierarchy(stage, curve_path)
    pts = [Gf.Vec3f(float(x), float(y), float(z)) for x, y, z in positions]
    curves = UsdGeom.BasisCurves.Define(stage, curve_path)
    curves.CreateTypeAttr("linear")
    curves.CreateCurveVertexCountsAttr([len(pts)])
    curves.CreatePointsAttr(pts)
    curves.CreateWidthsAttr([LINE_WIDTH] * len(pts))
    curves.CreateDisplayColorAttr([Gf.Vec3f(LINE_COLOR[0], LINE_COLOR[1], LINE_COLOR[2])])
