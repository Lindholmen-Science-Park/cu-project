"""Dev overlay: 1 m spheres + closed polylines for arena_rings.json."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

_PAYLOAD_ORCH_SOURCE = "younite.navmesh_dev_overlays"
_OVERLAY_ROOT = "/World/ArenaRingsOverlay"
_SPHERE_RADIUS_M = 1.0
_LINE_WIDTH_M = 0.12
_Y_SIT_M = _SPHERE_RADIUS_M

_RING_STYLE: Dict[str, Tuple[float, float, float]] = {
    "outer_footprint": (0.92, 0.95, 1.0),
    "arena_cylinder": (1.0, 0.48, 0.08),
    "foyer_wing": (1.0, 0.88, 0.12),
    "inner_wall": (0.12, 0.55, 1.0),
    "bowl_high": (0.95, 0.18, 0.55),
}


def _ensure_material(stage, session, mat_path: str, rgb: Tuple[float, float, float], opacity: float = 0.95):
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
        emissive = Gf.Vec3f(rgb[0] * 1.8, rgb[1] * 1.8, rgb[2] * 1.8)
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(diffuse)
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(emissive)
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(float(opacity))
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _ring_points_world(ring: dict, fallback_y: float) -> List[Tuple[float, float, float]]:
    ring_y = float(ring.get("y") if ring.get("y") is not None else fallback_y)
    out: List[Tuple[float, float, float]] = []
    for p in ring.get("points") or []:
        try:
            x = float(p["x"])
            z = float(p["z"])
        except (KeyError, TypeError, ValueError):
            continue
        y = float(p["y"]) if "y" in p and p["y"] is not None else ring_y
        out.append((x, y + _Y_SIT_M, z))
    return out


class ArenaRingsOverlayService:
    """Draw arena_rings.json vertices as 1 m spheres plus a closed polyline per ring."""

    def __init__(self) -> None:
        self._feature_enabled = False

    def is_feature_enabled(self) -> bool:
        return self._feature_enabled

    def set_feature_enabled(self, enabled: bool) -> None:
        en = bool(enabled)
        self._feature_enabled = en
        if not en:
            self._strip_usd()
            try:
                from younite.payload_orchestrator_core_extension import hide, Priority

                hide(_OVERLAY_ROOT, Priority.LOW, source=_PAYLOAD_ORCH_SOURCE)
            except Exception:
                pass
        else:
            ok = self.recompute()
            if not ok:
                print("[ARENA_RINGS_OVERLAY] recompute failed on enable")
                self._feature_enabled = False
                en = False
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("arenaRingsOverlayStatus", {"visible": en})
        except Exception:
            pass
        try:
            from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
                get_world_state_sync_service,
            )

            wss = get_world_state_sync_service()
            if wss:
                wss.set("arenaRingsOverlayVisible", en)
        except Exception:
            pass

    def on_stage_ready(self) -> None:
        if self._feature_enabled:
            self.recompute()

    def _strip_usd(self) -> None:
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
        session = stage.GetSessionLayer()
        if not session:
            return
        with Usd.EditContext(stage, session):
            stage.RemovePrim(_OVERLAY_ROOT)

    def recompute(self) -> bool:
        if not self._feature_enabled:
            return False
        try:
            from younite.navmesh_route_extension.services.kit_services.navigation_graph.arena_rings import (
                load_arena_rings,
            )
        except Exception as exc:
            print(f"[ARENA_RINGS_OVERLAY] arena_rings loader unavailable: {exc}")
            return False
        data = load_arena_rings(force_reload=True)
        if not data:
            print("[ARENA_RINGS_OVERLAY] arena_rings.json missing or invalid")
            return False
        nested = data.get("rings") or {}
        fallback_y = float(data.get("ground_y") or 5.34)

        try:
            import omni.usd
            from pxr import Gf, Usd, UsdGeom, UsdShade
        except Exception as exc:
            print(f"[ARENA_RINGS_OVERLAY] pxr unavailable: {exc}")
            return False

        stage = omni.usd.get_context().get_stage()
        if not stage:
            print("[ARENA_RINGS_OVERLAY] No stage")
            return False
        session = stage.GetSessionLayer()
        if not session:
            print("[ARENA_RINGS_OVERLAY] No session layer")
            return False

        drawn = 0
        with Usd.EditContext(stage, session):
            existing = stage.GetPrimAtPath(_OVERLAY_ROOT)
            if existing and existing.IsValid():
                stage.RemovePrim(_OVERLAY_ROOT)
            UsdGeom.Xform.Define(stage, _OVERLAY_ROOT)

            for name, rgb in _RING_STYLE.items():
                ring = nested.get(name) or {}
                pts = _ring_points_world(ring, fallback_y)
                if len(pts) < 2:
                    continue
                mat = _ensure_material(
                    stage, session, f"{_OVERLAY_ROOT}/Mat_{name}", rgb,
                )
                positions = [Gf.Vec3f(*p) for p in pts]
                inst_path = f"{_OVERLAY_ROOT}/Markers_{name}"
                instancer = UsdGeom.PointInstancer.Define(stage, inst_path)
                proto = f"{inst_path}/Proto"
                sphere = UsdGeom.Sphere.Define(stage, proto)
                sphere.CreateRadiusAttr().Set(float(_SPHERE_RADIUS_M))
                sphere.GetDisplayColorAttr().Set([Gf.Vec3f(*rgb)])
                UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim()).Bind(mat)
                instancer.CreatePositionsAttr(positions)
                instancer.CreateProtoIndicesAttr([0] * len(positions))
                instancer.CreatePrototypesRel().SetTargets([proto])

                loop = list(positions) + [positions[0]]
                curves = UsdGeom.BasisCurves.Define(stage, f"{_OVERLAY_ROOT}/Loop_{name}")
                curves.CreateTypeAttr("linear")
                curves.CreateCurveVertexCountsAttr([len(loop)])
                curves.CreatePointsAttr(loop)
                curves.CreateWidthsAttr([_LINE_WIDTH_M] * len(loop))
                curves.SetWidthsInterpolation(UsdGeom.Tokens.vertex)
                curves.GetDisplayColorAttr().Set([Gf.Vec3f(*rgb)])
                curves.CreateDisplayOpacityAttr().Set([0.95])
                drawn += len(pts)

        try:
            from younite.payload_orchestrator_core_extension import show_hide, Priority

            show_hide(_OVERLAY_ROOT, True, Priority.MEDIUM, source=_PAYLOAD_ORCH_SOURCE)
        except Exception as exc:
            print(f"[ARENA_RINGS_OVERLAY] show_hide failed: {exc}")

        print(f"[ARENA_RINGS_OVERLAY] drew {drawn} spheres (r={_SPHERE_RADIUS_M} m)")
        return True


_OVERLAY: Optional[ArenaRingsOverlayService] = None


def get_arena_rings_overlay() -> ArenaRingsOverlayService:
    global _OVERLAY
    if _OVERLAY is None:
        _OVERLAY = ArenaRingsOverlayService()
    return _OVERLAY
