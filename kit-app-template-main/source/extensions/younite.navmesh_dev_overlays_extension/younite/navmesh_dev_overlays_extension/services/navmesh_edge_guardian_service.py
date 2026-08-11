from __future__ import annotations

import math
import time
from typing import List, Optional, Tuple

_PAYLOAD_ORCH_SOURCE = "younite.navmesh_dev_overlays"
_WORLD_PATH = "/World"
_PLAYER_PATH = "/World/PlayerCharacter"

_ROOT = "/World/NavMeshEdgeGuardian"
_CURVES_PATH = f"{_ROOT}/Lines"
_MATERIAL_PATH = f"{_ROOT}/GuardianMaterial"

_PROXIMITY_CM = 250.0
_PATCH_HALF_CM = 300.0
_GRID_STEP_CM = 100.0
_GRID_LINES = 6
_CURVE_WIDTH = 10.0
_INSET_CM = 6.0
_WAVE_AMP_CM = 14.0
_WAVE_FREQ = 0.012
_UPDATE_INTERVAL_S = 0.1
_HEADROOM_CM = 400.0

_DIFFUSE = (0.25, 0.85, 1.0)
_EMISSIVE_MUL = 0.55

Bounds = Tuple[Tuple[float, float, float], Tuple[float, float, float]]


class NavMeshEdgeGuardianService:
    def __init__(self) -> None:
        self._feature_enabled = False
        self._patch_visible = False
        self._bounds: Optional[Bounds] = None
        self._need_bounds = False
        self._usd_ready = False
        self._accum = 0.0
        self._phase = 0.0
        self._volume_bounds_cache: Optional[Tuple[int, Bounds]] = None

    def is_feature_enabled(self) -> bool:
        return self._feature_enabled

    def set_feature_enabled(self, enabled: bool) -> None:
        en = bool(enabled)
        self._feature_enabled = en
        self._patch_visible = False
        self._accum = 0.0
        if not en:
            self._need_bounds = False
            self._bounds = None
            self._clear_feature_state()
        else:
            self._bounds = None
            self._need_bounds = True

        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("navmeshEdgeGuardianStatus", {"visible": en})
        except Exception:
            pass
        try:
            from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
                get_world_state_sync_service,
            )

            wss = get_world_state_sync_service()
            if wss:
                wss.set("navmeshEdgeGuardianVisible", en)
        except Exception:
            pass

    def update(self, dt: float) -> None:
        if not self._feature_enabled:
            return
        self._accum += max(0.0, float(dt))
        if self._accum < _UPDATE_INTERVAL_S:
            return
        self._accum = 0.0
        self._phase = time.time()

        if self._need_bounds:
            self._need_bounds = False
            self._bounds = self._resolve_bounds()
            if self._bounds is None:
                self._feature_enabled = False
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2

                    dispatch_to_events2("navmeshEdgeGuardianStatus", {"visible": False})
                except Exception:
                    pass
                return

        player = self._resolve_player_position()
        if player is None or self._bounds is None:
            self._set_patch_visible(False)
            return

        mn, mx = self._bounds
        px, py, pz = player
        if not self._inside_aabb(px, py, pz, mn, mx):
            self._set_patch_visible(False)
            return

        near_faces = self._near_face_indices(px, py, pz, mn, mx)
        if not near_faces:
            self._set_patch_visible(False)
            return

        points: List = []
        counts: List[int] = []
        for face_idx in near_faces:
            face_pts, face_counts = self._build_patch_points(
                px, py, pz, mn, mx, face_idx, self._phase
            )
            points.extend(face_pts)
            counts.extend(face_counts)

        if not points:
            self._set_patch_visible(False)
            return

        if not self._ensure_usd_shell():
            return

        self._write_curves(points, counts)
        self._set_patch_visible(True)

    def _clear_feature_state(self) -> None:
        self._usd_ready = False
        self._strip_usd()
        try:
            from younite.payload_orchestrator_core_extension import hide, Priority

            hide(_ROOT, Priority.LOW, source=_PAYLOAD_ORCH_SOURCE)
        except Exception:
            pass

    def _set_patch_visible(self, visible: bool) -> None:
        vis = bool(visible)
        if vis == self._patch_visible:
            return
        self._patch_visible = vis
        try:
            from younite.payload_orchestrator_core_extension import show_hide, hide, Priority

            if vis:
                show_hide(_ROOT, True, Priority.MEDIUM, source=_PAYLOAD_ORCH_SOURCE)
            else:
                hide(_ROOT, Priority.LOW, source=_PAYLOAD_ORCH_SOURCE)
        except Exception:
            pass

    def _strip_usd(self) -> None:
        try:
            import omni.usd
            from pxr import Usd
        except Exception:
            return
        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return
        root = stage.GetPrimAtPath(_ROOT)
        if not root or not root.IsValid():
            return
        try:
            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, session):
                stage.RemovePrim(_ROOT)
        except Exception:
            pass

    def _resolve_bounds(self) -> Optional[Bounds]:
        try:
            import omni.usd
        except Exception:
            return None
        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return None

        stage_id = id(stage)
        if self._volume_bounds_cache is not None:
            cached_id, cached_bounds = self._volume_bounds_cache
            if cached_id == stage_id:
                return cached_bounds

        bounds = self._bounds_from_include_volumes(stage)
        if bounds is not None:
            self._volume_bounds_cache = (stage_id, bounds)
        return bounds

    def _bounds_from_include_volumes(self, stage) -> Optional[Bounds]:
        try:
            from pxr import Gf, UsdGeom
        except Exception:
            return None

        world = stage.GetPrimAtPath(_WORLD_PATH)
        if not world or not world.IsValid():
            return None

        min_x = min_y = min_z = float("inf")
        max_x = max_y = max_z = float("-inf")
        got = False

        for prim in world.GetChildren():
            if prim.GetTypeName() != "NavMeshVolume":
                continue
            vol_type = "Include"
            attr = prim.GetAttribute("nav:volume:type")
            if attr and attr.IsValid():
                val = attr.Get()
                if val:
                    vol_type = str(val)
            if vol_type != "Include":
                continue

            box = self._world_aabb_from_volume_prim(prim)
            if box is None:
                continue
            mn, mx = box
            min_x = min(min_x, mn[0])
            min_y = min(min_y, mn[1])
            min_z = min(min_z, mn[2])
            max_x = max(max_x, mx[0])
            max_y = max(max_y, mx[1])
            max_z = max(max_z, mx[2])
            got = True

        if not got:
            return None
        return ((min_x, min_y, min_z), (max_x, max_y, max_z))

    def _world_aabb_from_volume_prim(self, prim) -> Optional[Bounds]:
        try:
            from pxr import Gf, Usd, UsdGeom
        except Exception:
            return None

        extent = None
        try:
            boundable = UsdGeom.Boundable(prim)
            if boundable:
                extent = boundable.GetExtentAttr().Get()
        except Exception:
            extent = None
        if not extent:
            attr = prim.GetAttribute("extent")
            if attr and attr.IsValid():
                extent = attr.Get()
        if not extent or len(extent) < 2:
            return None

        xf = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        e0, e1 = extent[0], extent[1]
        corners = (
            (e0[0], e0[1], e0[2]),
            (e1[0], e0[1], e0[2]),
            (e0[0], e1[1], e0[2]),
            (e1[0], e1[1], e0[2]),
            (e0[0], e0[1], e1[2]),
            (e1[0], e0[1], e1[2]),
            (e0[0], e1[1], e1[2]),
            (e1[0], e1[1], e1[2]),
        )
        min_x = min_y = min_z = float("inf")
        max_x = max_y = max_z = float("-inf")
        for lx, ly, lz in corners:
            w = xf.Transform(Gf.Vec3d(lx, ly, lz))
            min_x = min(min_x, float(w[0]))
            min_y = min(min_y, float(w[1]))
            min_z = min(min_z, float(w[2]))
            max_x = max(max_x, float(w[0]))
            max_y = max(max_y, float(w[1]))
            max_z = max(max_z, float(w[2]))
        max_y += _HEADROOM_CM
        return ((min_x, min_y, min_z), (max_x, max_y, max_z))

    def _resolve_player_position(self) -> Optional[Tuple[float, float, float]]:
        try:
            import omni.usd
            from pxr import Usd, UsdGeom
        except Exception:
            return None
        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return None
        for path in (_PLAYER_PATH, "/World/Player", "/World/Characters/Player"):
            prim = stage.GetPrimAtPath(path)
            if not prim or not prim.IsValid():
                continue
            xf = UsdGeom.Xformable(prim)
            if not xf:
                continue
            m = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            t = m.ExtractTranslation()
            return (float(t[0]), float(t[1]), float(t[2]))
        return None

    @staticmethod
    def _inside_aabb(px: float, py: float, pz: float, mn: Bounds[0], mx: Bounds[1]) -> bool:
        return mn[0] <= px <= mx[0] and mn[1] <= py <= mx[1] and mn[2] <= pz <= mx[2]

    @staticmethod
    def _near_face_indices(
        px: float, py: float, pz: float, mn: Bounds[0], mx: Bounds[1]
    ) -> List[int]:
        dists = [
            px - mn[0],
            mx[0] - px,
            py - mn[1],
            mx[1] - py,
            pz - mn[2],
            mx[2] - pz,
        ]
        return [i for i, d in enumerate(dists) if d <= _PROXIMITY_CM]

    @staticmethod
    def _face_point(
        face_idx: int,
        u: float,
        v: float,
        mn: Bounds[0],
        mx: Bounds[1],
    ) -> Tuple[float, float, float]:
        inset = _INSET_CM
        if face_idx == 0:
            return (mn[0] + inset, v, u)
        if face_idx == 1:
            return (mx[0] - inset, v, u)
        if face_idx == 2:
            return (u, mn[1] + inset, v)
        if face_idx == 3:
            return (u, mx[1] - inset, v)
        if face_idx == 4:
            return (u, v, mn[2] + inset)
        return (u, v, mx[2] - inset)

    def _face_uv_center(
        self, px: float, py: float, pz: float, face_idx: int
    ) -> Tuple[float, float]:
        if face_idx in (0, 1):
            return pz, py
        if face_idx in (2, 3):
            return px, pz
        return px, py

    def _face_uv_limits(
        self, face_idx: int, mn: Bounds[0], mx: Bounds[1]
    ) -> Tuple[float, float, float, float]:
        if face_idx in (0, 1):
            return mn[2], mx[2], mn[1], mx[1]
        if face_idx in (2, 3):
            return mn[0], mx[0], mn[2], mx[2]
        return mn[0], mx[0], mn[1], mx[1]

    def _build_patch_points(
        self,
        px: float,
        py: float,
        pz: float,
        mn: Bounds[0],
        mx: Bounds[1],
        face_idx: int,
        phase: float,
    ) -> Tuple[List, List[int]]:
        try:
            from pxr import Gf
        except Exception:
            return [], []

        u0, v0 = self._face_uv_center(px, py, pz, face_idx)
        u_min, u_max, v_min, v_max = self._face_uv_limits(face_idx, mn, mx)

        u_lo = max(u_min, u0 - _PATCH_HALF_CM)
        u_hi = min(u_max, u0 + _PATCH_HALF_CM)
        v_lo = max(v_min, v0 - _PATCH_HALF_CM)
        v_hi = min(v_max, v0 + _PATCH_HALF_CM)
        if u_hi - u_lo < _GRID_STEP_CM or v_hi - v_lo < _GRID_STEP_CM:
            return [], []

        u_vals = self._axis_values(u_lo, u_hi)
        v_vals = self._axis_values(v_lo, v_hi)

        points: List[Gf.Vec3f] = []
        counts: List[int] = []

        for u in u_vals:
            p0 = self._face_point(face_idx, u, v_vals[0], mn, mx)
            p1 = self._face_point(face_idx, u, v_vals[-1], mn, mx)
            points.append(Gf.Vec3f(*p0))
            points.append(Gf.Vec3f(*p1))
            counts.append(2)

        for v in v_vals:
            u_start = u_vals[0]
            u_end = u_vals[-1]
            p0 = self._face_point(face_idx, u_start, v, mn, mx)
            p1 = self._face_point(face_idx, u_end, v, mn, mx)
            wave0 = math.sin(u_start * _WAVE_FREQ + phase * 2.2) * _WAVE_AMP_CM
            wave1 = math.sin(u_end * _WAVE_FREQ + phase * 2.2) * _WAVE_AMP_CM
            p0, p1 = self._apply_wave_offset(p0, p1, face_idx, wave0, wave1)
            points.append(Gf.Vec3f(*p0))
            points.append(Gf.Vec3f(*p1))
            counts.append(2)

        return points, counts

    @staticmethod
    def _axis_values(lo: float, hi: float) -> List[float]:
        span = hi - lo
        n = max(2, min(_GRID_LINES, int(round(span / _GRID_STEP_CM)) + 1))
        if n <= 1:
            return [lo, hi]
        step = span / float(n - 1)
        return [lo + step * i for i in range(n)]

    @staticmethod
    def _apply_wave_offset(
        p0: Tuple[float, float, float],
        p1: Tuple[float, float, float],
        face_idx: int,
        w0: float,
        w1: float,
    ) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
        if face_idx in (0, 1):
            return (p0[0], p0[1] + w0, p0[2]), (p1[0], p1[1] + w1, p1[2])
        if face_idx in (2, 3):
            return (p0[0], p0[1], p0[2] + w0), (p1[0], p1[1], p1[2] + w1)
        return (p0[0], p0[1] + w0, p0[2]), (p1[0], p1[1] + w1, p1[2])

    def _ensure_usd_shell(self) -> bool:
        if self._usd_ready:
            return True
        try:
            import omni.usd
            from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, Vt
        except Exception:
            return False
        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return False
        session = stage.GetSessionLayer()
        if not session:
            return False
        try:
            with Usd.EditContext(stage, session):
                UsdGeom.Xform.Define(stage, _ROOT)
                mat = UsdShade.Material.Define(stage, _MATERIAL_PATH)
                shader = UsdShade.Shader.Define(stage, f"{_MATERIAL_PATH}/Shader")
                shader.CreateIdAttr("UsdPreviewSurface")
                dc = Gf.Vec3f(*[float(c) for c in _DIFFUSE])
                em = Gf.Vec3f(
                    float(_DIFFUSE[0]) * _EMISSIVE_MUL,
                    float(_DIFFUSE[1]) * _EMISSIVE_MUL,
                    float(_DIFFUSE[2]) * _EMISSIVE_MUL,
                )
                shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(dc)
                shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(em)
                shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
                shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
                shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.42)
                try:
                    shader.CreateInput("opacityThreshold", Sdf.ValueTypeNames.Float).Set(0.0)
                except Exception:
                    pass
                mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")

                curves = UsdGeom.BasisCurves.Define(stage, _CURVES_PATH)
                curves.CreateTypeAttr("linear")
                curves.CreatePointsAttr(Vt.Vec3fArray())
                curves.CreateCurveVertexCountsAttr(Vt.IntArray())
                curves.CreateWidthsAttr(Vt.FloatArray([_CURVE_WIDTH, _CURVE_WIDTH]))
                try:
                    UsdShade.MaterialBindingAPI.Apply(curves.GetPrim()).Bind(mat)
                except Exception:
                    pass
            self._usd_ready = True
            return True
        except Exception:
            return False

    def _write_curves(self, points: List, counts: List[int]) -> None:
        try:
            import omni.usd
            from pxr import Usd, UsdGeom, Vt
        except Exception:
            return
        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return
        session = stage.GetSessionLayer()
        if not session:
            return
        try:
            with Usd.EditContext(stage, session):
                curves = UsdGeom.BasisCurves.Get(stage, _CURVES_PATH)
                if not curves:
                    return
                curves.GetPointsAttr().Set(Vt.Vec3fArray(points))
                curves.GetCurveVertexCountsAttr().Set(Vt.IntArray(counts))
                n_pts = len(points)
                widths = Vt.FloatArray([_CURVE_WIDTH] * max(1, n_pts))
                curves.GetWidthsAttr().Set(widths)
        except Exception:
            pass
