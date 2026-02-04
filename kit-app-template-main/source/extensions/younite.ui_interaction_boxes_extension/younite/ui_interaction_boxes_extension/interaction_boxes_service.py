from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Any, Dict, List, Optional, Tuple


@dataclass
class IBoxScreenItem:
    prim_path: str
    name: str
    world: Tuple[float, float, float]
    screen: Optional[Tuple[int, int]]
    in_view: bool


class InteractionBoxesService:
    """
    Discovers iBox_* prims and projects their world positions to viewport pixels for the streaming web viewer.
    Resolution: viewport texture, else active viewport window. "In front" always from USD camera (-Z).
    """

    def __init__(self, *, name_prefix: str = "iBox_"):
        self._name_prefix = name_prefix or "iBox_"
        self._ibox_paths: List[str] = []
        self._ibox_name_to_path: Dict[str, str] = {}
        self._last_scan_ms: int = 0

    def get_name_prefix(self) -> str:
        return str(self._name_prefix or "iBox_")

    def set_name_prefix(self, prefix: str) -> None:
        self._name_prefix = (prefix or "iBox_").strip() or "iBox_"
        # force rescan next time
        self._last_scan_ms = 0

    def maybe_refresh_cache(self, *, stage, now_ms: int, min_rescan_interval_ms: int = 1000) -> None:
        """Rescan stage occasionally to catch added/removed iBoxes."""
        if not stage:
            self._ibox_paths = []
            self._ibox_name_to_path = {}
            return
        if (now_ms - int(self._last_scan_ms)) < int(min_rescan_interval_ms):
            return
        self._last_scan_ms = int(now_ms)
        self._ibox_paths, self._ibox_name_to_path = self._scan_stage(stage)

    def get_ibox_prim_path(self, ibox_id: str) -> Optional[str]:
        try:
            return str(self._ibox_name_to_path.get(str(ibox_id), "") or "") or None
        except Exception:
            return None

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
                    # We prefer Xform-like prims, but allow any prim that has a local-to-world transform.
                    p = str(prim.GetPath())
                    out.append(p)
                    if name and name not in by_name:
                        by_name[name] = p
                except Exception:
                    continue
        except Exception:
            return ([], {})
        return out, by_name

    def project_all(
        self,
        *,
        usd_context,
        viewport_api,
        now_ms: int,
        should_include_world: Optional[Callable[[str, Tuple[float, float, float]], bool]] = None,
    ) -> Tuple[List[IBoxScreenItem], Optional[Tuple[int, int]]]:
        """
        Returns (items, viewport_resolution).
        viewport_resolution is (width, height) or None if unknown.
        """
        stage = None
        try:
            stage = usd_context.get_stage() if usd_context else None
        except Exception:
            stage = None

        self.maybe_refresh_cache(stage=stage, now_ms=now_ms)

        viewport_res = self._get_viewport_resolution(viewport_api)
        items: List[IBoxScreenItem] = []

        if not stage or not viewport_api:
            return items, viewport_res

        from pxr import Gf, UsdGeom

        for p in list(self._ibox_paths):
            try:
                prim = stage.GetPrimAtPath(p)
                if not prim or not prim.IsValid():
                    continue
                name = prim.GetName() or ""

                xformable = UsdGeom.Xformable(prim)
                l2w = xformable.ComputeLocalToWorldTransform(0)
                t = l2w.ExtractTranslation()
                world = (float(t[0]), float(t[1]), float(t[2]))

                if should_include_world is not None:
                    try:
                        if not bool(should_include_world(name, world)):
                            continue
                    except Exception:
                        # If the filter fails, default to include.
                        pass

                screen_x, screen_y, in_view = self._world_to_screen(Gf.Vec3d(world[0], world[1], world[2]), viewport_api, usd_context)
                screen = None
                if screen_x is not None and screen_y is not None:
                    screen = (int(screen_x), int(screen_y))

                items.append(
                    IBoxScreenItem(
                        prim_path=str(prim.GetPath()),
                        name=name,
                        world=world,
                        screen=screen,
                        in_view=bool(in_view),
                    )
                )
            except Exception:
                continue

        return items, viewport_res

    def _get_viewport_resolution(self, viewport_api) -> Optional[Tuple[int, int]]:
        """
        Viewport size in pixels for streaming-only. Uses carb renderer resolution.
        When prewarm/resolution negotiation is in place, this can be switched to read
        from the negotiated resolution (e.g. viewport attribute or session setting).
        """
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

    def _is_in_front_of_camera(self, world_pos, viewport_api, usd_context) -> Optional[bool]:
        """
        True = in front, False = behind, None = unknown (no camera). Only reject when we have a
        valid camera and the point is behind (USD: camera looks down -Z, so camera_pos[2] < 0 = in front).
        """
        try:
            from pxr import UsdGeom, Gf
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

    def _world_to_screen(self, world_pos, viewport_api, usd_context) -> Tuple[Optional[int], Optional[int], bool]:
        """
        Project world position to viewport pixels. No upfront rejection so projection always runs.
        Behind-camera is only filtered when we have a valid camera (inside each path).
        """
        from pxr import Gf
        pos = Gf.Vec3d(world_pos[0], world_pos[1], world_pos[2])

        res = self._get_viewport_resolution(viewport_api)
        if not res or res[0] <= 0 or res[1] <= 0:
            return None, None, False
        width, height = res

        # Path 1: viewport world_to_ndc (preferred when available)
        try:
            wtndc = getattr(viewport_api, "world_to_ndc", None)
            if wtndc is not None and hasattr(wtndc, "Transform"):
                v = wtndc.Transform(pos)
                ndc_x, ndc_y = float(v[0]), float(v[1])
                # Reject behind camera only when we can check via camera prim (NDC z convention varies)
                in_front = self._is_in_front_of_camera(pos, viewport_api, usd_context)
                if in_front is False:
                    return None, None, False
                in_view = abs(ndc_x) <= 1.0 and abs(ndc_y) <= 1.0
                x_px = int((ndc_x + 1.0) * 0.5 * width)
                y_px = int((1.0 - ndc_y) * 0.5 * height)
                return x_px, y_px, bool(in_view)
        except Exception:
            pass

        # Path 2: camera prim projection (USD camera looks down -Z)
        try:
            from pxr import UsdGeom
            camera_path = getattr(viewport_api, "camera_path", None)
            if not camera_path:
                return None, None, False
            stage = usd_context.get_stage() if usd_context else None
            if not stage:
                return None, None, False
            camera_prim = stage.GetPrimAtPath(camera_path)
            if not camera_prim or not camera_prim.IsValid():
                return None, None, False
            xform = UsdGeom.Xformable(camera_prim)
            world_to_camera = xform.ComputeLocalToWorldTransform(0).GetInverse()
            camera_pos = world_to_camera.Transform(pos)
            if float(camera_pos[2]) >= 0.0:
                return None, None, False
            camera = UsdGeom.Camera(camera_prim)
            focal_length = float(camera.GetFocalLengthAttr().Get() or 0.0) or 0.0
            h_ap = float(camera.GetHorizontalApertureAttr().Get() or 0.0) or 0.0
            v_ap = float(camera.GetVerticalApertureAttr().Get() or 0.0) or 0.0
            if focal_length == 0.0 or h_ap == 0.0 or v_ap == 0.0:
                return None, None, False
            aspect = float(width) / float(height)
            ndc_x = -float(camera_pos[0]) / (float(camera_pos[2]) * (h_ap / focal_length) * 0.5)
            ndc_y = -float(camera_pos[1]) / (float(camera_pos[2]) * (v_ap / focal_length) * 0.5 / aspect)
            in_view = abs(ndc_x) <= 1.0 and abs(ndc_y) <= 1.0
            x_px = int((ndc_x + 1.0) * 0.5 * width)
            y_px = int((1.0 - ndc_y) * 0.5 * height)
            return x_px, y_px, bool(in_view)
        except Exception:
            return None, None, False

    def project_world_point(
        self,
        *,
        usd_context,
        viewport_api,
        world: Tuple[float, float, float],
    ) -> Tuple[Optional[Tuple[int, int]], bool]:
        """Project an arbitrary world point to viewport pixels."""
        try:
            from pxr import Gf

            sx, sy, in_view = self._world_to_screen(Gf.Vec3d(world[0], world[1], world[2]), viewport_api, usd_context)
            if sx is None or sy is None:
                return None, bool(in_view)
            return (int(sx), int(sy)), bool(in_view)
        except Exception:
            return None, False

def now_ms() -> int:
    return int(time.time() * 1000)

