"""Dev overlay: PhysX collider vis + last-pick mesh highlight.

Point-and-click uses PhysX, not the shaded mesh. Invisible / highlighter-only
prims still steal rays. This toggle turns on Kit's collider debug draw and
paints the last pick as a translucent USD mesh so it is visible in the stream.
"""
from __future__ import annotations

from typing import Optional, Tuple

_PAYLOAD_ORCH_SOURCE = "younite.navmesh_dev_overlays"

_OVERLAY_ROOT = "/World/ColliderDebugOverlay"
_MESH_PATH = "/World/ColliderDebugOverlay/LastHitMesh"
_BOX_PATH = "/World/ColliderDebugOverlay/LastHitBounds"
_MARKER_PATH = "/World/ColliderDebugOverlay/LastHitMarker"
_MATERIAL_PATH = "/World/ColliderDebugOverlay/DebugMaterial"

_SETTING_DISPLAY_COLLIDERS = "/persistent/physics/visualizationDisplayColliders"

# 0 = off, 1 = selected, 2 = all (omni.physx.ui)
_DISPLAY_OFF = 0
_DISPLAY_ALL = 2

_DIFFUSE = (1.0, 0.42, 0.08)
_EMISSIVE_MUL = 0.45
_OPACITY = 0.38
_MARKER_RADIUS_M = 0.07
_MAX_CLONE_POINTS = 180_000


class ColliderDebugOverlayService:
    """Tools → Show colliders. Kit PhysX vis + last-pick USD highlight."""

    def __init__(self) -> None:
        self._feature_enabled: bool = False
        self._last_hit_path: str = ""

    def is_feature_enabled(self) -> bool:
        return self._feature_enabled

    def set_feature_enabled(self, enabled: bool) -> None:
        en = bool(enabled)
        self._feature_enabled = en
        if not en:
            self._last_hit_path = ""
            self._set_physx_collider_vis(False)
            self._strip_usd()
            try:
                from younite.payload_orchestrator_core_extension import hide, Priority

                hide(_OVERLAY_ROOT, Priority.LOW, source=_PAYLOAD_ORCH_SOURCE)
            except Exception:
                pass
        else:
            self._set_physx_collider_vis(True)
            try:
                from younite.payload_orchestrator_core_extension import show_hide, Priority

                show_hide(_OVERLAY_ROOT, True, Priority.MEDIUM, source=_PAYLOAD_ORCH_SOURCE)
            except Exception as exc:
                print(f"[COLLIDER_DEBUG] overlay visibility request failed: {exc}")
        self._push_status()
        print(f"[COLLIDER_DEBUG] visible={en}")

    def on_pick_response(self, payload: dict) -> None:
        if not self._feature_enabled:
            return
        hit = payload.get("hit") if isinstance(payload, dict) else None
        if not isinstance(hit, dict):
            self._last_hit_path = ""
            self._strip_usd()
            return
        prim_path = str(hit.get("primPath") or "").strip()
        if prim_path.startswith(_OVERLAY_ROOT):
            return
        world = hit.get("world") if isinstance(hit.get("world"), dict) else {}
        wx = world.get("x")
        wy = world.get("y")
        wz = world.get("z")
        marker: Optional[Tuple[float, float, float]] = None
        try:
            if wx is not None and wy is not None and wz is not None:
                marker = (float(wx), float(wy), float(wz))
        except (TypeError, ValueError):
            marker = None
        self._last_hit_path = prim_path
        self._rebuild_last_hit(prim_path, marker)
        name = str(hit.get("primName") or prim_path or "none")
        if marker:
            print(
                f"[COLLIDER_DEBUG] last pick: {name} at "
                f"({marker[0]:.1f}, {marker[1]:.1f}, {marker[2]:.1f})"
            )
        else:
            print(f"[COLLIDER_DEBUG] last pick: {name}")

    def _push_status(self) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("colliderDebugStatus", {"visible": self._feature_enabled})
        except Exception:
            pass
        try:
            from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
                get_world_state_sync_service,
            )

            wss = get_world_state_sync_service()
            if wss:
                wss.set("colliderDebugOverlayVisible", self._feature_enabled)
        except Exception:
            pass

    @staticmethod
    def _set_physx_collider_vis(on: bool) -> None:
        try:
            import carb.settings

            s = carb.settings.get_settings()
            s.set(_SETTING_DISPLAY_COLLIDERS, _DISPLAY_ALL if on else _DISPLAY_OFF)
        except Exception as exc:
            print(f"[COLLIDER_DEBUG] PhysX vis setting failed: {exc}")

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
        root = stage.GetPrimAtPath(_OVERLAY_ROOT)
        if not root or not root.IsValid():
            return
        try:
            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, session):
                stage.RemovePrim(_OVERLAY_ROOT)
        except Exception:
            pass

    def _rebuild_last_hit(
        self,
        prim_path: str,
        marker: Optional[Tuple[float, float, float]],
    ) -> None:
        try:
            import omni.usd
            from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, Vt
        except Exception as exc:
            print(f"[COLLIDER_DEBUG] USD import failed: {exc}")
            return

        ctx = omni.usd.get_context()
        stage = ctx.get_stage() if ctx else None
        if not stage:
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, session):
            root = stage.GetPrimAtPath(_OVERLAY_ROOT)
            if root and root.IsValid():
                try:
                    stage.RemovePrim(_OVERLAY_ROOT)
                except Exception:
                    pass

            UsdGeom.Xform.Define(stage, _OVERLAY_ROOT)
            mat = self._define_material(stage, Sdf, UsdShade, Gf)

            geom = self._world_mesh_from_prim(stage, prim_path, Gf, UsdGeom)
            if geom is not None:
                pts, f_counts, f_indices = geom
                mesh = UsdGeom.Mesh.Define(stage, _MESH_PATH)
                mesh_prim = mesh.GetPrim()
                mesh.CreatePointsAttr(Vt.Vec3fArray(pts))
                mesh.CreateFaceVertexCountsAttr(Vt.IntArray(f_counts))
                mesh.CreateFaceVertexIndicesAttr(Vt.IntArray(f_indices))
                try:
                    mesh.CreateSubdivisionSchemeAttr().Set(UsdGeom.Tokens.none)
                except Exception:
                    pass
                try:
                    mesh.CreateDoubleSidedAttr(True)
                except Exception:
                    pass
                self._bind_material(mesh_prim, mat)
            else:
                box = self._world_aabb(stage, prim_path, UsdGeom)
                if box is not None:
                    mn, mx = box
                    cube = UsdGeom.Cube.Define(stage, _BOX_PATH)
                    prim = cube.GetPrim()
                    xf = UsdGeom.Xformable(prim)
                    xf.ClearXformOpOrder()
                    cx = (mn[0] + mx[0]) * 0.5
                    cy = (mn[1] + mx[1]) * 0.5
                    cz = (mn[2] + mx[2]) * 0.5
                    sx = max(0.02, (mx[0] - mn[0]) * 0.5)
                    sy = max(0.02, (mx[1] - mn[1]) * 0.5)
                    sz = max(0.02, (mx[2] - mn[2]) * 0.5)
                    xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Vec3d(cx, cy, cz))
                    xf.AddScaleOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Vec3d(sx, sy, sz))
                    self._bind_material(prim, mat)

            if marker is not None:
                sphere = UsdGeom.Sphere.Define(stage, _MARKER_PATH)
                sprim = sphere.GetPrim()
                sphere.CreateRadiusAttr(_MARKER_RADIUS_M)
                xf = UsdGeom.Xformable(sprim)
                xf.ClearXformOpOrder()
                xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                    Gf.Vec3d(marker[0], marker[1], marker[2])
                )
                self._bind_material(sprim, mat)

        try:
            from younite.payload_orchestrator_core_extension import show_hide, Priority

            show_hide(_OVERLAY_ROOT, True, Priority.MEDIUM, source=_PAYLOAD_ORCH_SOURCE)
        except Exception:
            pass

    @staticmethod
    def _define_material(stage, Sdf, UsdShade, Gf):
        mat = UsdShade.Material.Define(stage, _MATERIAL_PATH)
        shader = UsdShade.Shader.Define(stage, _MATERIAL_PATH + "/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")
        dc = Gf.Vec3f(float(_DIFFUSE[0]), float(_DIFFUSE[1]), float(_DIFFUSE[2]))
        em = Gf.Vec3f(
            float(_DIFFUSE[0]) * _EMISSIVE_MUL,
            float(_DIFFUSE[1]) * _EMISSIVE_MUL,
            float(_DIFFUSE[2]) * _EMISSIVE_MUL,
        )
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(dc)
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(em)
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(_OPACITY)
        try:
            shader.CreateInput("opacityThreshold", Sdf.ValueTypeNames.Float).Set(0.0)
        except Exception:
            pass
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        return mat

    @staticmethod
    def _bind_material(prim, mat) -> None:
        try:
            from pxr import UsdShade

            UsdShade.MaterialBindingAPI.Apply(prim)
            UsdShade.MaterialBindingAPI(prim).Bind(mat)
        except Exception:
            pass

    @staticmethod
    def _world_mesh_from_prim(stage, prim_path: str, Gf, UsdGeom):
        if not prim_path:
            return None
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return None
        mesh_prim = prim
        if not prim.IsA(UsdGeom.Mesh):
            found = None
            for child in prim.GetChildren():
                if child.IsA(UsdGeom.Mesh):
                    found = child
                    break
            if found is None:
                return None
            mesh_prim = found
        mesh = UsdGeom.Mesh(mesh_prim)
        points = mesh.GetPointsAttr().Get()
        counts = mesh.GetFaceVertexCountsAttr().Get()
        indices = mesh.GetFaceVertexIndicesAttr().Get()
        if not points or not counts or not indices:
            return None
        npts = len(points)
        if npts > _MAX_CLONE_POINTS:
            print(
                f"[COLLIDER_DEBUG] skip mesh clone ({npts} pts > {_MAX_CLONE_POINTS}); "
                "using bounds box"
            )
            return None
        xf_cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        xf = xf_cache.GetLocalToWorldTransform(mesh_prim)
        pts = []
        for p in points:
            wp = xf.Transform(Gf.Vec3d(float(p[0]), float(p[1]), float(p[2])))
            pts.append(Gf.Vec3f(float(wp[0]), float(wp[1]), float(wp[2])))
        f_counts = [int(c) for c in counts]
        f_indices = [int(i) for i in indices]
        if len(pts) < 3 or not f_counts:
            return None
        return pts, f_counts, f_indices

    @staticmethod
    def _world_aabb(stage, prim_path: str, UsdGeom):
        if not prim_path:
            return None
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return None
        try:
            cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "proxy", "guide", "render"])
            bbox = cache.ComputeWorldBound(prim)
            r = bbox.ComputeAlignedBox() if hasattr(bbox, "ComputeAlignedBox") else bbox.GetRange()
            mn, mx = r.GetMin(), r.GetMax()
            return (mn, mx)
        except Exception:
            return None
