"""Dev overlay: coloured spheres at CMS nav placements (toilets, exits, …)."""
from __future__ import annotations

import importlib
from typing import Dict, List, Optional, Tuple

_DEBUG_ROOT = "/World/_DevCmsMarkerDebug"
_LOG = "[interactions:cms_marker_debug]"
_SPHERE_RADIUS_M = 0.45
_LIFT_M = 0.6

# kind, module, prim-path getter, display RGB
_KIND_SOURCES: Tuple[Tuple[str, str, str, Tuple[float, float, float]], ...] = (
    ("toilet", "younite.cms_extension.toilet_registry", "get_cms_restroom_prim_paths", (0.15, 0.75, 0.95)),
    ("quiet", "younite.cms_extension.quiet_area_registry", "get_cms_quiet_zone_prim_paths", (0.20, 0.85, 0.35)),
    ("exit", "younite.cms_extension.emergency_exit_registry", "get_cms_emergency_exit_prim_paths", (0.95, 0.25, 0.20)),
    ("kiosk", "younite.cms_extension.kiosk_registry", "get_cms_kiosk_prim_paths", (0.95, 0.65, 0.10)),
    ("ticket", "younite.cms_extension.ticket_office_registry", "get_cms_ticket_office_prim_paths", (0.35, 0.40, 0.95)),
    ("elevator", "younite.cms_extension.elevator_registry", "get_cms_elevator_prim_paths", (0.65, 0.30, 0.90)),
)


def _safe_leaf(path: str) -> str:
    return str(path or "").rstrip("/").replace("/", "_").strip("_") or "marker"


def _world_translation(stage, prim_path: str):
    from pxr import Usd, UsdGeom

    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return None
    mat = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    t = mat.ExtractTranslation()
    return (float(t[0]), float(t[1]), float(t[2]))


class CmsMarkerDebugService:
    """Session-layer spheres on CMS nav xforms so placements can be checked in the viewport."""

    def __init__(self) -> None:
        self._visible = False
        self._tracked: Dict[str, str] = {}
        self._last_sig: Optional[Tuple[Tuple[str, str, float, float, float], ...]] = None

    @property
    def visible(self) -> bool:
        return self._visible

    def set_visible(self, visible: bool) -> None:
        self._visible = bool(visible)
        self._last_sig = None
        print(f"{_LOG} visible={self._visible}")
        self.sync()

    def sync(self) -> None:
        try:
            import omni.usd
            from pxr import Gf, Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            session = stage.GetSessionLayer()
            if session is None:
                return

            if not self._visible:
                with Usd.EditContext(stage, session):
                    root = stage.GetPrimAtPath(_DEBUG_ROOT)
                    if root and root.IsValid():
                        stage.RemovePrim(_DEBUG_ROOT)
                self._tracked.clear()
                self._last_sig = None
                return

            markers = self._collect_markers(stage)
            sig = tuple(
                (kind, path, round(world[0], 2), round(world[1], 2), round(world[2], 2))
                for kind, path, _color, world in markers
            )
            if sig == self._last_sig:
                return
            self._last_sig = sig
            with Usd.EditContext(stage, session):
                self._ensure_root(stage)
                wanted: Dict[str, str] = {}
                for kind, prim_path, color, world in markers:
                    leaf = f"{kind}_{_safe_leaf(prim_path)}"
                    debug_path = f"{_DEBUG_ROOT}/{leaf}"
                    wanted[prim_path] = debug_path
                    wx, wy, wz = world
                    sphere = UsdGeom.Sphere.Define(stage, debug_path)
                    sphere.CreateRadiusAttr(_SPHERE_RADIUS_M)
                    xf = UsdGeom.Xformable(sphere.GetPrim())
                    xf.ClearXformOpOrder()
                    xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                        Gf.Vec3d(wx, wy + _LIFT_M, wz)
                    )
                    sphere.GetDisplayColorAttr().Set([Gf.Vec3f(*color)])
                stale = [
                    path
                    for path, dbg in self._tracked.items()
                    if path not in wanted or wanted[path] != dbg
                ]
                for prim_path in stale:
                    dbg = self._tracked.get(prim_path)
                    if dbg and stage.GetPrimAtPath(dbg):
                        stage.RemovePrim(dbg)
                self._tracked = wanted

            from .config_loader.session_navmesh_exclude import prepend_navmesh_exclude_api

            for debug_path in self._tracked.values():
                try:
                    prepend_navmesh_exclude_api(stage, session, debug_path)
                except Exception:
                    pass

            counts: Dict[str, int] = {}
            for kind, _path, _color, _world in markers:
                counts[kind] = counts.get(kind, 0) + 1
            summary = " ".join(f"{kind}={counts[kind]}" for kind in sorted(counts)) or "none"
            print(f"{_LOG} sync — {len(markers)} sphere(s): {summary}")
        except Exception as ex:
            print(f"{_LOG} sync failed: {ex}")

    @staticmethod
    def _ensure_root(stage) -> None:
        from pxr import UsdGeom

        root = stage.GetPrimAtPath(_DEBUG_ROOT)
        if not root or not root.IsValid():
            UsdGeom.Xform.Define(stage, _DEBUG_ROOT)

    @staticmethod
    def _collect_markers(stage) -> List[Tuple[str, str, Tuple[float, float, float], Tuple[float, float, float]]]:
        out: List[Tuple[str, str, Tuple[float, float, float], Tuple[float, float, float]]] = []
        for kind, module_name, getter_name, color in _KIND_SOURCES:
            try:
                module = importlib.import_module(module_name)
                getter = getattr(module, getter_name)
                paths = getter() or []
            except Exception as ex:
                print(f"{_LOG} {kind} registry skipped: {ex}")
                continue
            for prim_path in paths:
                path = str(prim_path or "").strip()
                if not path:
                    continue
                world = _world_translation(stage, path)
                if world is None:
                    print(f"{_LOG} missing prim {path} ({kind})")
                    continue
                out.append((kind, path, color, world))
        return out
