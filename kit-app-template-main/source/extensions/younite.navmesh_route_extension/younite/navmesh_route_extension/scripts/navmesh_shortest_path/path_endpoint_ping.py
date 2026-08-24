"""FP endpoint ping: three concentric rings pulse until the player route is cleared."""

from __future__ import annotations

import contextlib
import math
from typing import Optional, Tuple

from .constants import (
    PING_APPEAR_S,
    PING_BURST_FADE_START,
    PING_BURST_S,
    PING_PULSE_S,
    PING_INNER_R0,
    PING_INNER_R1,
    PING_INNER_Y_CM,
    PING_MID_R0,
    PING_MID_R1,
    PING_MID_Y_CM,
    PING_OUTER_R0,
    PING_OUTER_R1,
    PING_OUTER_Y_CM,
    PING_RING_END_SCALE,
    PING_RING_HEIGHT_CM,
    PING_RING_MIN_SCALE,
    PING_RING_INNER_PRIM,
    PING_RING_MAT,
    PING_RING_MID_PRIM,
    PING_RING_OUTER_PRIM,
    PING_COLOR,
    PING_EMISSIVE_INTENSITY,
    PING_RING_XFORM,
    SPHERE_RADIUS,
    SPHERE_Y_OFFSET,
)

Vec3 = Tuple[float, float, float]


def _smooth01(t: float) -> float:
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t)


def _mark_unlit_overlay(prim) -> None:
    from pxr import Sdf

    prim.CreateAttribute("primvars:doNotCastShadows", Sdf.ValueTypeNames.Bool).Set(True)
    prim.CreateAttribute("primvars:doNotReceiveShadows", Sdf.ValueTypeNames.Bool).Set(True)


def _annulus_mesh(outer_r: float, inner_r: float, segs: int = 32, height_cm: float = 1.0):
    """Extruded ring: top/bottom caps plus inner/outer walls."""
    half = max(0.15, float(height_cm)) * 0.5
    points = []
    for y in (-half, half):
        for r in (outer_r, inner_r):
            for i in range(segs):
                a = (2.0 * math.pi * i) / segs
                points.append((r * math.cos(a), y, r * math.sin(a)))
    # 0: bot outer, 1: bot inner, 2: top outer, 3: top inner
    bo, bi, to, ti = 0, segs, 2 * segs, 3 * segs
    counts = []
    indices = []

    def _quad(a: int, b: int, c: int, d: int) -> None:
        indices.extend([a, b, c, a, c, d])
        counts.extend([3, 3])

    for i in range(segs):
        n = (i + 1) % segs
        # Top cap (from +Y)
        _quad(to + i, to + n, ti + n, ti + i)
        # Bottom cap (from -Y)
        _quad(bo + n, bo + i, bi + i, bi + n)
        # Outer wall
        _quad(bo + i, bo + n, to + n, to + i)
        # Inner wall
        _quad(bi + n, bi + i, ti + i, ti + n)
    return points, counts, indices


class _EndpointPing:
    def __init__(self, style: str):
        self._style = "burst" if style == "burst" else "pulse"
        self._sub = None
        self._elapsed = 0.0
        self._group_path = ""
        self._xform_path = ""
        self._emission = None
        self._ring_y_ops = {}

    def start(self, group_path: str, world_pos: Vec3) -> None:
        self.stop()
        self._group_path = str(group_path)
        self._xform_path = f"{self._group_path}/{PING_RING_XFORM}"
        self._elapsed = 0.0
        if not self._author(world_pos):
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._sub = ed.observe_event(
                observer_name="younite.navmesh_route_extension/pathEndpointPing",
                event_name=kit_app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update,
                order=0,
            )
        except Exception as e:
            print(f"[navmesh_route] endpoint ping update subscribe failed: {e}")
            self.stop()

    def stop(self) -> None:
        self._sub = None
        self._elapsed = 0.0
        self._emission = None
        self._ring_y_ops = {}
        if not self._group_path:
            return
        try:
            import omni.usd
            from pxr import Usd

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                self._group_path = ""
                return
            session = stage.GetSessionLayer()
            ctx = Usd.EditContext(stage, session) if session else contextlib.nullcontext()
            with ctx:
                for path in (self._xform_path, f"{self._group_path}/{PING_RING_MAT}"):
                    prim = stage.GetPrimAtPath(path)
                    if prim and prim.IsValid():
                        stage.RemovePrim(path)
        except Exception:
            pass
        self._group_path = ""
        self._xform_path = ""

    def _on_update(self, event) -> None:
        try:
            payload = getattr(event, "payload", None) or {}
            dt = float(payload.get("dt", 1.0 / 60.0))
        except Exception:
            dt = 1.0 / 60.0
        if dt <= 0.0 or dt > 0.25:
            dt = 1.0 / 60.0
        self._elapsed += dt
        if self._apply_pose():
            stop_path_endpoint_ping()

    def _author(self, world_pos: Vec3) -> bool:
        try:
            import omni.usd
            from pxr import Gf, Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return False
            session = stage.GetSessionLayer()
            ctx = Usd.EditContext(stage, session) if session else contextlib.nullcontext()
            tx = float(world_pos[0])
            ty = float(world_pos[1]) + SPHERE_Y_OFFSET
            tz = float(world_pos[2])
            with ctx:
                ring_mat = self._define_glow_material(
                    stage, f"{self._group_path}/{PING_RING_MAT}"
                )
                xform_prim = stage.DefinePrim(self._xform_path, "Xform")
                xx = UsdGeom.Xformable(xform_prim)
                xx.ClearXformOpOrder()
                xx.AddTranslateOp().Set(Gf.Vec3d(tx, ty, tz))
                xx.AddScaleOp().Set(Gf.Vec3f(0.0, 0.0, 0.0))
                _mark_unlit_overlay(xform_prim)

                unit = float(SPHERE_RADIUS) * 1.15
                burst = self._style == "burst"
                self._author_ring(
                    stage,
                    f"{self._xform_path}/{PING_RING_INNER_PRIM}",
                    unit * PING_INNER_R1,
                    unit * PING_INNER_R0,
                    ring_mat,
                    0.0 if burst else PING_INNER_Y_CM,
                    PING_RING_INNER_PRIM,
                )
                self._author_ring(
                    stage,
                    f"{self._xform_path}/{PING_RING_MID_PRIM}",
                    unit * PING_MID_R1,
                    unit * PING_MID_R0,
                    ring_mat,
                    0.0 if burst else PING_MID_Y_CM,
                    PING_RING_MID_PRIM,
                )
                self._author_ring(
                    stage,
                    f"{self._xform_path}/{PING_RING_OUTER_PRIM}",
                    unit * PING_OUTER_R1,
                    unit * PING_OUTER_R0,
                    ring_mat,
                    0.0 if burst else PING_OUTER_Y_CM,
                    PING_RING_OUTER_PRIM,
                )
            return True
        except Exception as e:
            print(f"[navmesh_route] endpoint ping author failed: {e}")
            return False

    def _author_ring(
        self,
        stage,
        prim_path: str,
        outer_r: float,
        inner_r: float,
        mat,
        y_cm: float = 0.0,
        ring_key: str = "",
    ) -> None:
        from pxr import Gf, UsdGeom, UsdShade, Vt

        prim = stage.DefinePrim(prim_path, "Mesh")
        mesh = UsdGeom.Mesh(prim)
        pts, counts, indices = _annulus_mesh(
            outer_r, max(0.4, inner_r), height_cm=PING_RING_HEIGHT_CM
        )
        mesh.CreatePointsAttr().Set(Vt.Vec3fArray([Gf.Vec3f(p[0], p[1], p[2]) for p in pts]))
        mesh.CreateFaceVertexCountsAttr().Set(counts)
        mesh.CreateFaceVertexIndicesAttr().Set(indices)
        mesh.CreateDoubleSidedAttr().Set(True)
        mesh.CreateDisplayColorAttr().Set(
            Vt.Vec3fArray([Gf.Vec3f(PING_COLOR[0], PING_COLOR[1], PING_COLOR[2])])
        )
        xform = UsdGeom.Xformable(prim)
        xform.ClearXformOpOrder()
        y_op = xform.AddTranslateOp()
        y_op.Set(Gf.Vec3d(0.0, float(y_cm), 0.0))
        if ring_key:
            self._ring_y_ops[ring_key] = y_op
        _mark_unlit_overlay(prim)
        UsdShade.MaterialBindingAPI.Apply(prim)
        UsdShade.MaterialBindingAPI(prim).Bind(mat)

    def _define_glow_material(self, stage, mat_path: str):
        from pxr import Gf, Sdf, UsdShade

        # UsdPreviewSurface is always lit — there is no ignore-light primvar.
        # OmniEmissive is Kit's fully self-lit MDL (no scene-light shading).
        mat = UsdShade.Material.Define(stage, mat_path)
        shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
        shader.CreateImplementationSourceAttr(UsdShade.Tokens.sourceAsset)
        shader.SetSourceAsset("OmniEmissive.mdl", "mdl")
        shader.SetSourceAssetSubIdentifier("OmniEmissive", "mdl")
        shader.CreateInput("emissive_color", Sdf.ValueTypeNames.Color3f).Set(
            Gf.Vec3f(PING_COLOR[0], PING_COLOR[1], PING_COLOR[2])
        )
        shader.CreateInput("emission_intensity", Sdf.ValueTypeNames.Float).Set(
            float(PING_EMISSIVE_INTENSITY)
        )
        shader.CreateInput("backface_emission", Sdf.ValueTypeNames.Bool).Set(True)
        self._emission = shader.GetInput("emission_intensity")
        conn = shader.ConnectableAPI()
        mat.CreateSurfaceOutput("mdl").ConnectToSource(conn, "out")
        mat.CreateDisplacementOutput("mdl").ConnectToSource(conn, "out")
        mat.CreateVolumeOutput("mdl").ConnectToSource(conn, "out")
        return mat

    def _apply_pose(self) -> bool:
        try:
            import omni.usd
            from pxr import Gf, Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return False
            t = self._elapsed
            y_scale = 1.0
            ys = {
                PING_RING_INNER_PRIM: PING_INNER_Y_CM,
                PING_RING_MID_PRIM: PING_MID_Y_CM,
                PING_RING_OUTER_PRIM: PING_OUTER_Y_CM,
            }
            if self._style == "burst":
                dur = max(PING_BURST_S, 1e-4)
                if t >= dur:
                    return True
                fade_at = min(0.95, max(0.05, float(PING_BURST_FADE_START)))
                frac = t / dur
                end_s = float(PING_RING_END_SCALE)
                if frac <= fade_at:
                    u = _smooth01(frac / fade_at)
                    ring_s = PING_RING_MIN_SCALE + (end_s - PING_RING_MIN_SCALE) * u
                else:
                    u = 1.0
                    fade_u = _smooth01((frac - fade_at) / max(1e-4, 1.0 - fade_at))
                    ring_s = end_s * (1.0 - fade_u)
                y_scale = ring_s
                # Local Y compensated by parent Y-scale so the stack lands on
                # the authored cm max. Color stays the authored lime.
                lift = 1.0 / max(end_s if frac > fade_at else ring_s, 1e-4)
                ys = {
                    PING_RING_INNER_PRIM: PING_INNER_Y_CM * u * lift,
                    PING_RING_MID_PRIM: PING_MID_Y_CM * u * lift,
                    PING_RING_OUTER_PRIM: PING_OUTER_Y_CM * u * lift,
                }
            elif t <= PING_APPEAR_S:
                u = _smooth01(t / max(PING_APPEAR_S, 1e-4))
                ring_s = PING_RING_MIN_SCALE * u
            else:
                period = max(PING_PULSE_S, 1e-4)
                cycle = (t - PING_APPEAR_S) % period
                half = period * 0.5
                if cycle <= half:
                    u = _smooth01(cycle / half)
                else:
                    u = _smooth01(1.0 - (cycle - half) / half)
                ring_s = PING_RING_MIN_SCALE + (PING_RING_END_SCALE - PING_RING_MIN_SCALE) * u

            session = stage.GetSessionLayer()
            ctx = Usd.EditContext(stage, session) if session else contextlib.nullcontext()
            with ctx:
                xform = stage.GetPrimAtPath(self._xform_path)
                if xform and xform.IsValid():
                    ops = UsdGeom.Xformable(xform).GetOrderedXformOps()
                    if len(ops) >= 2:
                        ops[1].Set(Gf.Vec3f(float(ring_s), float(y_scale), float(ring_s)))
                if self._style == "burst":
                    for key, y_cm in ys.items():
                        op = self._ring_y_ops.get(key)
                        if op is not None:
                            op.Set(Gf.Vec3d(0.0, float(y_cm), 0.0))
            return False
        except Exception:
            return False


_active: Optional[_EndpointPing] = None
_enabled: bool = False
_style: str = "pulse"


def _normalize_ping_style(style) -> str:
    return "burst" if str(style or "").strip().lower() == "burst" else "pulse"


def _set_active(ping: Optional[_EndpointPing]) -> None:
    global _active
    _active = ping


def is_path_endpoint_ping_enabled() -> bool:
    return _enabled


def set_path_endpoint_ping_style(style: str) -> None:
    global _style
    _style = _normalize_ping_style(style)


def set_path_endpoint_ping_enabled(enabled: bool, style: Optional[str] = None) -> None:
    global _enabled
    if style is not None:
        set_path_endpoint_ping_style(style)
    _enabled = bool(enabled)
    if not _enabled:
        stop_path_endpoint_ping()


def start_path_endpoint_ping(group_path: str, world_pos: Vec3) -> None:
    global _active
    if not _enabled:
        return
    if _active is not None:
        _active.stop()
        _active = None
    ping = _EndpointPing(_style)
    ping.start(group_path, world_pos)
    _active = ping


def stop_path_endpoint_ping() -> None:
    global _active
    if _active is not None:
        _active.stop()
        _active = None
