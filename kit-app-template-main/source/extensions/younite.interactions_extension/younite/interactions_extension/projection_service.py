from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class AnchorInfo:
    prim_path: str
    name: str
    world: Tuple[float, float, float]


class ProjectionService:
    """
    Discovers anchor prims (by name prefix) and projects world positions to viewport pixels.
    Copied/adapted from the iBox projection service, but kept local to interactions_extension.
    """

    def __init__(self, *, name_prefix: str = "iBox_"):
        self._name_prefix = (name_prefix or "iBox_").strip() or "iBox_"
        self._anchor_paths: List[str] = []
        self._anchor_name_to_path: Dict[str, str] = {}
        self._last_scan_ms: int = 0

    def maybe_refresh_cache(self, *, stage, now_ms: int, min_rescan_interval_ms: int = 1000) -> None:
        if not stage:
            self._anchor_paths = []
            self._anchor_name_to_path = {}
            return
        if (now_ms - int(self._last_scan_ms)) < int(min_rescan_interval_ms):
            return
        self._last_scan_ms = int(now_ms)
        self._anchor_paths, self._anchor_name_to_path = self._scan_stage(stage)

    def _scan_stage(self, stage) -> Tuple[List[str], Dict[str, str]]:
        prefix = self._name_prefix
        out: List[str] = []
        by_name: Dict[str, str] = {}
        try:
            for prim in stage.Traverse():
                try:
                    if not prim or not prim.IsValid():
                        continue
                    name = prim.GetName() or ""
                    if not name.startswith(prefix):
                        continue
                    p = str(prim.GetPath())
                    out.append(p)
                    if name and name not in by_name:
                        by_name[name] = p
                except Exception:
                    continue
        except Exception:
            return ([], {})
        return out, by_name

    def get_anchor_path(self, anchor_id: str) -> Optional[str]:
        try:
            p = str(self._anchor_name_to_path.get(str(anchor_id), "") or "")
            return p or None
        except Exception:
            return None

    @staticmethod
    def _get_viewport_resolution(viewport_api) -> Optional[Tuple[int, int]]:
        try:
            import carb.settings

            s = carb.settings.get_settings()
            for k_w, k_h in [
                ("/app/renderer/resolution/width", "/app/renderer/resolution/height"),
                ("/renderer/resolution/width", "/renderer/resolution/height"),
            ]:
                try:
                    w = int(s.get(k_w) or 0)
                    h = int(s.get(k_h) or 0)
                    if w > 0 and h > 0:
                        return (w, h)
                except Exception:
                    continue
        except Exception:
            pass
        return None

    @staticmethod
    def _is_in_front_of_camera(world_pos, viewport_api, usd_context) -> Optional[bool]:
        try:
            from pxr import UsdGeom, Gf
        except Exception:
            return None
        try:
            camera_path = getattr(viewport_api, "camera_path", None)
            if not camera_path or not usd_context:
                return None
            stage = usd_context.get_stage()
            if not stage:
                return None
            camera_prim = stage.GetPrimAtPath(camera_path)
            if not camera_prim or not camera_prim.IsValid():
                return None
            xform = UsdGeom.Xformable(camera_prim)
            world_to_camera = xform.ComputeLocalToWorldTransform(0).GetInverse()
            pos = Gf.Vec3d(world_pos[0], world_pos[1], world_pos[2]) if not isinstance(world_pos, Gf.Vec3d) else world_pos
            camera_pos = world_to_camera.Transform(pos)
            return float(camera_pos[2]) < 0.0
        except Exception:
            return None

    def world_to_screen(self, *, world: Tuple[float, float, float], viewport_api, usd_context) -> Tuple[Optional[Tuple[int, int]], bool]:
        try:
            from pxr import Gf
        except Exception:
            return None, False

        res = self._get_viewport_resolution(viewport_api)
        if not res or res[0] <= 0 or res[1] <= 0:
            return None, False
        width, height = res

        pos = Gf.Vec3d(float(world[0]), float(world[1]), float(world[2]))

        # Path 1: viewport world_to_ndc (preferred)
        try:
            wtndc = getattr(viewport_api, "world_to_ndc", None)
            if wtndc is not None and hasattr(wtndc, "Transform"):
                v = wtndc.Transform(pos)
                ndc_x, ndc_y = float(v[0]), float(v[1])
                in_front = self._is_in_front_of_camera(pos, viewport_api, usd_context)
                if in_front is False:
                    return None, False
                in_view = abs(ndc_x) <= 1.0 and abs(ndc_y) <= 1.0
                x_px = int((ndc_x + 1.0) * 0.5 * width)
                y_px = int((1.0 - ndc_y) * 0.5 * height)
                return (x_px, y_px), bool(in_view)
        except Exception:
            pass

        # Path 2: camera prim projection
        try:
            from pxr import UsdGeom

            camera_path = getattr(viewport_api, "camera_path", None)
            if not camera_path:
                return None, False
            stage = usd_context.get_stage() if usd_context else None
            if not stage:
                return None, False
            camera_prim = stage.GetPrimAtPath(camera_path)
            if not camera_prim or not camera_prim.IsValid():
                return None, False
            xform = UsdGeom.Xformable(camera_prim)
            world_to_camera = xform.ComputeLocalToWorldTransform(0).GetInverse()
            camera_pos = world_to_camera.Transform(pos)
            if float(camera_pos[2]) >= 0.0:
                return None, False
            camera = UsdGeom.Camera(camera_prim)
            focal_length = float(camera.GetFocalLengthAttr().Get() or 0.0) or 0.0
            h_ap = float(camera.GetHorizontalApertureAttr().Get() or 0.0) or 0.0
            v_ap = float(camera.GetVerticalApertureAttr().Get() or 0.0) or 0.0
            if focal_length == 0.0 or h_ap == 0.0 or v_ap == 0.0:
                return None, False
            aspect = float(width) / float(height)
            ndc_x = -float(camera_pos[0]) / (float(camera_pos[2]) * (h_ap / focal_length) * 0.5)
            ndc_y = -float(camera_pos[1]) / (float(camera_pos[2]) * (v_ap / focal_length) * 0.5 / aspect)
            in_view = abs(ndc_x) <= 1.0 and abs(ndc_y) <= 1.0
            x_px = int((ndc_x + 1.0) * 0.5 * width)
            y_px = int((1.0 - ndc_y) * 0.5 * height)
            return (x_px, y_px), bool(in_view)
        except Exception:
            return None, False

    @staticmethod
    def get_anchor_world(stage, prim_path: str) -> Optional[Tuple[float, float, float]]:
        try:
            from pxr import UsdGeom
        except Exception:
            return None
        try:
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                return None
            xformable = UsdGeom.Xformable(prim)
            l2w = xformable.ComputeLocalToWorldTransform(0)
            t = l2w.ExtractTranslation()
            return (float(t[0]), float(t[1]), float(t[2]))
        except Exception:
            return None

