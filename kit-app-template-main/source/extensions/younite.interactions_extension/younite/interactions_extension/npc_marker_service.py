"""3D tetrahedron markers above NPC avatars — glowing, rotating, bobbing."""

from __future__ import annotations

import math
import time

_MARKER_ROOT = "/World/_NpcMarkers"
_MARKER_MATERIAL = f"{_MARKER_ROOT}/_MarkerMaterial"

_BASE_RADIUS = 10.0
_PYRAMID_HEIGHT = 15.0
_HOVER_OFFSET = 30.0
_BOB_AMPLITUDE = 4.0
_BOB_PERIOD = 2.5
_ROTATION_PERIOD = 4.0

_GLOW_COLOR = (0.3, 1.0, 0.0)  # neon green (emissive only — diffuse is black)
_EMISSIVE_MULTIPLIER = 2.0


class NpcMarkerService:
    def __init__(self):
        self._markers: dict[str, dict] = {}
        self._start_time = time.time()

    # ------------------------------------------------------------------

    def create_markers(self, npc_prim_paths: list[str]) -> None:
        try:
            import omni.usd
            from pxr import Usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, session):
                self._ensure_root(stage)
                self._ensure_material(stage)
                for prim_path in npc_prim_paths:
                    if prim_path not in self._markers:
                        self._create_single_marker(stage, prim_path)
        except Exception as e:
            print(f"[interactions] marker creation failed: {e}")

    # ------------------------------------------------------------------

    def _ensure_root(self, stage) -> None:
        from pxr import UsdGeom

        root = stage.GetPrimAtPath(_MARKER_ROOT)
        if not root or not root.IsValid():
            UsdGeom.Xform.Define(stage, _MARKER_ROOT)

    def _ensure_material(self, stage) -> None:
        from pxr import UsdShade, Sdf, Gf

        mat_prim = stage.GetPrimAtPath(_MARKER_MATERIAL)
        if mat_prim and mat_prim.IsValid():
            return

        material = UsdShade.Material.Define(stage, _MARKER_MATERIAL)
        shader = UsdShade.Shader.Define(stage, f"{_MARKER_MATERIAL}/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")

        emissive = Gf.Vec3f(
            _GLOW_COLOR[0] * _EMISSIVE_MULTIPLIER,
            _GLOW_COLOR[1] * _EMISSIVE_MULTIPLIER,
            _GLOW_COLOR[2] * _EMISSIVE_MULTIPLIER,
        )

        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0, 0, 0))
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(emissive)
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(1.0)

        material.CreateSurfaceOutput().ConnectToSource(
            shader.ConnectableAPI(), "surface"
        )

    # ------------------------------------------------------------------

    def _create_single_marker(self, stage, npc_prim_path: str) -> None:
        from pxr import UsdGeom, UsdShade, Gf, Vt

        top = self._get_collider_top(stage, npc_prim_path)
        if top is None:
            print(f"[interactions] no Collider top for {npc_prim_path}, skipping marker")
            return

        safe_name = npc_prim_path.replace("/", "_").strip("_")
        marker_path = f"{_MARKER_ROOT}/{safe_name}"

        if stage.GetPrimAtPath(marker_path):
            existing = stage.GetPrimAtPath(marker_path)
            if existing.IsValid():
                return

        r = _BASE_RADIUS
        h = _PYRAMID_HEIGHT
        sin60 = math.sin(math.radians(60))
        cos60 = math.cos(math.radians(60))

        v0 = Gf.Vec3f(0, 0, -r)
        v1 = Gf.Vec3f(r * sin60, 0, r * cos60)
        v2 = Gf.Vec3f(-r * sin60, 0, r * cos60)
        v3 = Gf.Vec3f(0, -h, 0)

        mesh = UsdGeom.Mesh.Define(stage, marker_path)
        mesh.GetPointsAttr().Set(Vt.Vec3fArray([v0, v1, v2, v3]))
        mesh.GetFaceVertexCountsAttr().Set(Vt.IntArray([3, 3, 3, 3]))
        mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray([
            0, 2, 1,  # top cap
            0, 1, 3,  # side A
            1, 2, 3,  # side B
            2, 0, 3,  # side C
        ]))
        mesh.GetDoubleSidedAttr().Set(True)
        mesh.GetDisplayColorAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*_GLOW_COLOR)]))
        mesh.GetExtentAttr().Set(Vt.Vec3fArray([
            Gf.Vec3f(-r, -h, -r),
            Gf.Vec3f(r, 0, r),
        ]))

        base_y = top[1] + _HOVER_OFFSET
        xformable = UsdGeom.Xformable(mesh.GetPrim())
        xformable.ClearXformOpOrder()
        xformable.AddTranslateOp().Set(Gf.Vec3d(top[0], base_y, top[2]))
        xformable.AddRotateYOp().Set(0.0)

        mat = UsdShade.Material(stage.GetPrimAtPath(_MARKER_MATERIAL))
        if mat:
            UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(mat)

        self._markers[npc_prim_path] = {
            "marker_path": marker_path,
            "base_x": top[0],
            "base_y": base_y,
            "base_z": top[2],
        }
        print(f"[interactions] 3D marker created: {marker_path}")

    # ------------------------------------------------------------------

    @staticmethod
    def _get_collider_top(stage, prim_path: str):
        from pxr import UsdGeom, Usd, Gf

        collider = stage.GetPrimAtPath(f"{prim_path}/Collider")
        if not collider or not collider.IsValid():
            return None
        cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        l2w = cache.GetLocalToWorldTransform(collider)
        top = l2w.Transform(Gf.Vec3d(0, 1, 0))
        return (float(top[0]), float(top[1]), float(top[2]))

    # ------------------------------------------------------------------

    def hide(self) -> None:
        self._set_visibility(invisible=True)

    def show(self) -> None:
        self._set_visibility(invisible=False)

    def _set_visibility(self, invisible: bool) -> None:
        try:
            import omni.usd
            from pxr import UsdGeom, Usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, session):
                for info in self._markers.values():
                    prim = stage.GetPrimAtPath(info["marker_path"])
                    if not prim or not prim.IsValid():
                        continue
                    img = UsdGeom.Imageable(prim)
                    if invisible:
                        img.MakeInvisible()
                    else:
                        img.MakeVisible()
        except Exception:
            pass

    # ------------------------------------------------------------------

    def update(self) -> None:
        if not self._markers:
            return
        try:
            import omni.usd
            from pxr import Gf, UsdGeom, Usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            t = time.time() - self._start_time
            bob_y = _BOB_AMPLITUDE * math.sin(2.0 * math.pi * t / _BOB_PERIOD)
            rot_deg = (t / _ROTATION_PERIOD) * 360.0

            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, session):
                for info in self._markers.values():
                    prim = stage.GetPrimAtPath(info["marker_path"])
                    if not prim or not prim.IsValid():
                        continue
                    xformable = UsdGeom.Xformable(prim)
                    ops = xformable.GetOrderedXformOps()
                    if len(ops) >= 2:
                        ops[0].Set(Gf.Vec3d(
                            info["base_x"],
                            info["base_y"] + bob_y,
                            info["base_z"],
                        ))
                        ops[1].Set(rot_deg % 360.0)
        except Exception:
            pass

    # ------------------------------------------------------------------

    def destroy(self) -> None:
        try:
            import omni.usd
            from pxr import Usd

            stage = omni.usd.get_context().get_stage()
            if stage:
                session = stage.GetSessionLayer()
                with Usd.EditContext(stage, session):
                    root = stage.GetPrimAtPath(_MARKER_ROOT)
                    if root and root.IsValid():
                        stage.RemovePrim(_MARKER_ROOT)
        except Exception:
            pass
        self._markers.clear()
