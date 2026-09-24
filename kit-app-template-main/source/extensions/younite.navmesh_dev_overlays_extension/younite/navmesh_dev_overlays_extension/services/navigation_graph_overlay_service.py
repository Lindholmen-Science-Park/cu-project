"""Dev overlay for the unified navigation graph — all nodes + connection lines."""

from __future__ import annotations

import json
import math
import os
import time
from typing import Dict, List, Optional, Tuple

_PAYLOAD_ORCH_SOURCE = "younite.navmesh_dev_overlays"
_OVERLAY_ROOT = "/World/NavigationGraphOverlay"
_CURVES_PATH = f"{_OVERLAY_ROOT}/Edges"
_HIGHLIGHT_CURVES_PATH = f"{_OVERLAY_ROOT}/HighlightEdge"
_Y_LIFT_M = 0.08
_EDGE_WIDTH_M = 0.0055
_ROW_EDGE_WIDTH_M = 0.0045
_STAIR_EDGE_WIDTH_M = 0.0075
_OVERLAY_ALG_VERSION = 17

_KIND_COLORS = {
    "outside": (0.18, 0.82, 0.38),
    "main_entrance": (1.0, 0.38, 0.08),
    "section_entrance": (1.0, 0.72, 0.12),
    "corridor": (0.12, 0.52, 1.0),
    "stair": (0.92, 0.18, 0.95),
    "bowl": (0.98, 0.22, 0.18),
    "transfer": (0.62, 0.22, 1.0),
}

_KIND_RADIUS_M = {
    "outside": 0.20,
    "main_entrance": 0.22,
    "section_entrance": 0.20,
    "corridor": 0.16,
    "stair": 0.14,
    "bowl": 0.08,
    "transfer": 0.18,
}

_EDGE_COLORS = {
    "walk": (0.10, 0.55, 1.0),
    "stair": (1.0, 0.42, 0.08),
    "transfer": (0.72, 0.28, 1.0),
    "wheelchair": (0.10, 0.78, 0.42),
    "bowl_walk": (1.0, 0.48, 0.12),
}


def _graph_json_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    extensions_dir = os.path.normpath(os.path.join(here, "..", "..", "..", ".."))
    return os.path.join(
        extensions_dir,
        "younite.navmesh_route_extension",
        "config",
        "navigation_graph.json",
    )


def _load_graph_nodes() -> List[dict]:
    try:
        from .navigation_graph_service import get_navigation_graph_service

        svc = get_navigation_graph_service()
        nodes = list(svc.nodes_by_id().values())
        if nodes:
            return nodes
    except Exception as exc:
        print(f"[NAV_GRAPH_OVERLAY] service load failed: {exc}")
    path = _graph_json_path()
    if not os.path.isfile(path):
        print(f"[NAV_GRAPH_OVERLAY] Missing {path} — add navigation_graph.json or Save graph in Node Planner")
        return []
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        return list(raw.get("nodes") or [])
    except Exception as exc:
        print(f"[NAV_GRAPH_OVERLAY] Failed to load {path}: {exc}")
        return []


def _ray_sphere_intersect_t(
    origin: Tuple[float, float, float],
    direction: Tuple[float, float, float],
    center: Tuple[float, float, float],
    radius_m: float,
) -> Optional[float]:
    """Return smallest positive ray parameter t where the ray hits the sphere."""
    ox, oy, oz = origin
    dx, dy, dz = direction
    cx, cy, cz = center
    lx, ly, lz = cx - ox, cy - oy, cz - oz
    tca = lx * dx + ly * dy + lz * dz
    if tca < 0.0:
        return None
    d2 = lx * lx + ly * ly + lz * lz - tca * tca
    r2 = float(radius_m) * float(radius_m)
    if d2 > r2:
        return None
    thc = math.sqrt(max(0.0, r2 - d2))
    t0 = tca - thc
    t1 = tca + thc
    if t0 >= 0.0:
        return t0
    if t1 >= 0.0:
        return t1
    return None


def _ensure_material(stage, session, mat_path: str, rgb: Tuple[float, float, float], opacity: float = 0.92):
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
        emissive = Gf.Vec3f(rgb[0] * 2.2, rgb[1] * 2.2, rgb[2] * 2.2)
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(diffuse)
        shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(emissive)
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(1.0)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(float(opacity))
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _define_proto_sphere(
    stage,
    path: str,
    rgb: Tuple[float, float, float],
    material,
    radius_m: float,
):
    from pxr import Gf, UsdGeom, UsdShade

    sphere = UsdGeom.Sphere.Define(stage, path)
    sphere.CreateRadiusAttr().Set(float(radius_m))
    sphere.GetDisplayColorAttr().Set([Gf.Vec3f(*rgb)])
    UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim()).Bind(material)


class NavigationGraphOverlayService:
    """Draw every navigation_graph node (PointInstancer spheres) and connection lines."""

    def __init__(self) -> None:
        self._feature_enabled = False
        self._pending_recompute = False
        self._last_key: Optional[Tuple] = None
        self._pick_index: List[Tuple[str, Tuple[float, float, float], dict]] = []
        self._node_slot: Dict[str, Tuple[str, int]] = {}
        self._recompute_after: Optional[float] = None

    def is_feature_enabled(self) -> bool:
        return self._feature_enabled

    def set_feature_enabled(self, enabled: bool) -> None:
        en = bool(enabled)
        self._feature_enabled = en
        if not en:
            self._pick_index = []
            self._node_slot = {}
            self._recompute_after = None
            self._last_key = None
            self._pending_recompute = False
            self._strip_usd()
            try:
                from younite.payload_orchestrator_core_extension import hide, Priority

                hide(_OVERLAY_ROOT, Priority.LOW, source=_PAYLOAD_ORCH_SOURCE)
            except Exception:
                pass
        else:
            ok = self.recompute()
            if not ok:
                self._pending_recompute = True
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("navigationGraphStatus", {"visible": en})
        except Exception:
            pass

    def on_stage_ready(self) -> None:
        if not self._feature_enabled:
            return
        if self._pending_recompute or self._last_key is None:
            self.recompute()

    def pick_node_on_view_ray(self, ndc_x: float, ndc_y: float) -> Optional[str]:
        """Exact ray–sphere hit along the click ray (same sphere sizes as drawn)."""
        if not self._feature_enabled or not self._pick_index:
            return None
        try:
            import omni.kit.viewport.utility as vp_util
            from pxr import Gf
        except Exception:
            return None
        viewport = vp_util.get_active_viewport()
        if not viewport:
            return None
        viewport_api = viewport.viewport_api if hasattr(viewport, "viewport_api") else viewport
        ndc_to_world = viewport_api.ndc_to_world
        p_near = ndc_to_world.Transform(Gf.Vec3d(float(ndc_x), float(ndc_y), 0.0))
        p_far = ndc_to_world.Transform(Gf.Vec3d(float(ndc_x), float(ndc_y), 1.0))
        direction = p_far - p_near
        direction.Normalize()
        origin = (float(p_near[0]), float(p_near[1]), float(p_near[2]))
        ray_dir = (float(direction[0]), float(direction[1]), float(direction[2]))

        best_t: Optional[float] = None
        best_nid: Optional[str] = None
        for nid, pos, node in self._pick_index:
            kind = str(node.get("kind") or "bowl")
            radius = _KIND_RADIUS_M.get(kind, _KIND_RADIUS_M["bowl"])
            t = _ray_sphere_intersect_t(origin, ray_dir, pos, radius)
            if t is None:
                continue
            if best_t is None or t < best_t:
                best_t = t
                best_nid = nid
        return best_nid

    def invalidate(self) -> None:
        """Force the next recompute to rebuild edges/markers."""
        self._last_key = None

    def schedule_debounced_recompute(self, delay_s: float = 0.35) -> None:
        self._recompute_after = time.monotonic() + float(delay_s)

    def tick_debounced_recompute(self) -> None:
        if not self._feature_enabled or self._recompute_after is None:
            return
        if time.monotonic() < self._recompute_after:
            return
        self._recompute_after = None
        self._last_key = None
        self.recompute()

    def update_node_position(self, node_id: str, pos: Tuple[float, float, float]) -> bool:
        """Move one instancer marker immediately (edges refresh via debounced recompute)."""
        if not self._feature_enabled:
            return False
        slot = self._node_slot.get(str(node_id))
        if slot is None:
            return False
        kind, idx = slot
        lifted = (float(pos[0]), float(pos[1]) + _Y_LIFT_M, float(pos[2]))
        updated = False
        for i, (nid, _old, node) in enumerate(self._pick_index):
            if nid == str(node_id):
                self._pick_index[i] = (nid, lifted, node)
                updated = True
                break
        if not updated:
            return False
        try:
            import omni.usd
            from pxr import Gf, UsdGeom
        except Exception:
            return False
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        inst_path = f"{_OVERLAY_ROOT}/Markers_{kind}"
        prim = stage.GetPrimAtPath(inst_path)
        if not prim or not prim.IsValid():
            return False
        instancer = UsdGeom.PointInstancer(prim)
        positions = list(instancer.GetPositionsAttr().Get() or [])
        if idx < 0 or idx >= len(positions):
            return False
        positions[idx] = Gf.Vec3f(*lifted)
        instancer.GetPositionsAttr().Set(positions)
        return True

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
        t0 = time.perf_counter()
        nodes = _load_graph_nodes()
        if not nodes:
            print("[NAV_GRAPH_OVERLAY] No nodes to draw")
            self._pending_recompute = True
            return False

        selected_id = None
        selected_edge: Optional[Tuple[str, str]] = None
        graph_revision = 0
        try:
            from .navigation_graph_service import get_navigation_graph_service

            svc = get_navigation_graph_service()
            selected_id = svc.selected_id()
            graph_revision = svc.graph_revision()
            if selected_id and svc.selected_conn_target():
                selected_edge = (selected_id, svc.selected_conn_target())
        except Exception:
            pass

        key = (_OVERLAY_ALG_VERSION, len(nodes), graph_revision, selected_id, selected_edge)
        if key == self._last_key:
            self._pending_recompute = False
            return True

        try:
            import omni.usd
            from pxr import Gf, Usd, UsdGeom
        except Exception as exc:
            print(f"[NAV_GRAPH_OVERLAY] pxr unavailable: {exc}")
            self._pending_recompute = True
            return False

        stage = omni.usd.get_context().get_stage()
        if not stage:
            print("[NAV_GRAPH_OVERLAY] No stage — will retry when stage opens")
            self._pending_recompute = True
            return False
        session = stage.GetSessionLayer()
        if not session:
            print("[NAV_GRAPH_OVERLAY] No session layer — will retry")
            self._pending_recompute = True
            return False

        pos_by_id: Dict[str, Tuple[float, float, float]] = {}
        by_kind: Dict[str, List] = {k: [] for k in _KIND_COLORS}
        pick_index: List[Tuple[str, Tuple[float, float, float], dict]] = []
        kind_of: Dict[str, str] = {}
        node_slot: Dict[str, Tuple[str, int]] = {}
        kind_counters: Dict[str, int] = {k: 0 for k in _KIND_COLORS}

        for node in nodes:
            nid = str(node.get("id") or "")
            raw = node.get("pos")
            kind = str(node.get("kind") or "bowl")
            if kind not in _KIND_COLORS:
                kind = "bowl"
            if not nid or not raw or len(raw) < 3:
                continue
            x, y, z = float(raw[0]), float(raw[1]) + _Y_LIFT_M, float(raw[2])
            pos_by_id[nid] = (x, y, z)
            kind_of[nid] = kind
            node_slot[nid] = (kind, kind_counters[kind])
            kind_counters[kind] += 1
            by_kind[kind].append(Gf.Vec3f(x, y, z))
            pick_index.append((nid, (x, y, z), node))

        hub_points: List = []
        hub_counts: List[int] = []
        hub_widths: List[float] = []
        stair_points: List = []
        stair_counts: List[int] = []
        stair_widths: List[float] = []
        bowl_points: List = []
        bowl_counts: List[int] = []
        bowl_widths: List[float] = []
        transfer_points: List = []
        transfer_counts: List[int] = []
        transfer_widths: List[float] = []
        wheelchair_points: List = []
        wheelchair_counts: List[int] = []
        wheelchair_widths: List[float] = []
        highlight_points: List = []
        highlight_counts: List[int] = []
        drawn = 0
        seen_edges: set[Tuple[str, str]] = set()

        for node in nodes:
            nid = str(node.get("id") or "")
            if nid not in pos_by_id:
                continue
            pa = pos_by_id[nid]
            ka = kind_of.get(nid, "bowl")
            for conn in node.get("connections") or []:
                target = str(conn.get("id") or "")
                if not target or target not in pos_by_id:
                    continue
                edge_key = tuple(sorted((nid, target)))
                if edge_key in seen_edges:
                    continue
                seen_edges.add(edge_key)
                pb = pos_by_id[target]
                kb = kind_of.get(target, "bowl")
                ctype = str(conn.get("type") or "walk")
                seg = (Gf.Vec3f(*pa), Gf.Vec3f(*pb))
                if selected_edge and edge_key == tuple(sorted(selected_edge)):
                    highlight_points.extend(seg)
                    highlight_counts.append(2)
                elif ctype == "stair":
                    stair_points.extend(seg)
                    stair_counts.append(2)
                    stair_widths.extend([_STAIR_EDGE_WIDTH_M, _STAIR_EDGE_WIDTH_M])
                elif ctype == "transfer":
                    transfer_points.extend(seg)
                    transfer_counts.append(2)
                    transfer_widths.extend([_EDGE_WIDTH_M, _EDGE_WIDTH_M])
                elif ctype == "wheelchair":
                    wheelchair_points.extend(seg)
                    wheelchair_counts.append(2)
                    wheelchair_widths.extend([_EDGE_WIDTH_M, _EDGE_WIDTH_M])
                elif ka == "bowl" and kb == "bowl":
                    bowl_points.extend(seg)
                    bowl_counts.append(2)
                    bowl_widths.extend([_ROW_EDGE_WIDTH_M, _ROW_EDGE_WIDTH_M])
                else:
                    hub_points.extend(seg)
                    hub_counts.append(2)
                    hub_widths.extend([_EDGE_WIDTH_M, _EDGE_WIDTH_M])
                drawn += 1

        with Usd.EditContext(stage, session):
            existing = stage.GetPrimAtPath(_OVERLAY_ROOT)
            if existing and existing.IsValid():
                stage.RemovePrim(_OVERLAY_ROOT)
            UsdGeom.Xform.Define(stage, _OVERLAY_ROOT)

            for kind, positions in by_kind.items():
                if not positions:
                    continue
                rgb = _KIND_COLORS[kind]
                radius = _KIND_RADIUS_M[kind]
                mat = _ensure_material(
                    stage,
                    session,
                    f"{_OVERLAY_ROOT}/Mat_{kind}",
                    rgb,
                    opacity=0.92 if kind == "bowl" else 0.98,
                )
                proto = f"{_OVERLAY_ROOT}/Prototypes/{kind}"
                _define_proto_sphere(stage, proto, rgb, mat, radius)
                inst_path = f"{_OVERLAY_ROOT}/Markers_{kind}"
                instancer = UsdGeom.PointInstancer.Define(stage, inst_path)
                instancer.CreatePositionsAttr(positions)
                instancer.CreateProtoIndicesAttr([0] * len(positions))
                instancer.CreatePrototypesRel().SetTargets([proto])

            def _write_curves(path: str, points, counts, widths, rgb):
                if not counts:
                    return
                curves = UsdGeom.BasisCurves.Define(stage, path)
                curves.CreateTypeAttr("linear")
                curves.CreateCurveVertexCountsAttr(counts)
                curves.CreatePointsAttr(points)
                curves.CreateWidthsAttr(widths)
                curves.SetWidthsInterpolation(UsdGeom.Tokens.vertex)
                color = Gf.Vec3f(*rgb)
                curves.GetDisplayColorAttr().Set([color])
                curves.CreateDisplayOpacityAttr().Set([0.95])

            _write_curves(f"{_CURVES_PATH}/Hub", hub_points, hub_counts, hub_widths, _EDGE_COLORS["walk"])
            _write_curves(f"{_CURVES_PATH}/Stair", stair_points, stair_counts, stair_widths, _EDGE_COLORS["stair"])
            _write_curves(f"{_CURVES_PATH}/Bowl", bowl_points, bowl_counts, bowl_widths, _EDGE_COLORS["bowl_walk"])
            _write_curves(
                f"{_CURVES_PATH}/Transfer",
                transfer_points,
                transfer_counts,
                transfer_widths,
                _EDGE_COLORS["transfer"],
            )
            _write_curves(
                f"{_CURVES_PATH}/Wheelchair",
                wheelchair_points,
                wheelchair_counts,
                wheelchair_widths,
                _EDGE_COLORS["wheelchair"],
            )
            if highlight_counts:
                flat = [_EDGE_WIDTH_M * 2.5] * len(highlight_points)
                _write_curves(_HIGHLIGHT_CURVES_PATH, highlight_points, highlight_counts, flat, (1.0, 0.95, 0.15))

        self._pick_index = pick_index
        self._node_slot = node_slot
        self._last_key = key
        self._pending_recompute = False

        try:
            from younite.payload_orchestrator_core_extension import show_hide, Priority

            show_hide(_OVERLAY_ROOT, True, Priority.MEDIUM, source=_PAYLOAD_ORCH_SOURCE)
        except Exception as exc:
            print(f"[NAV_GRAPH_OVERLAY] show_hide failed: {exc}")

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        marker_total = sum(len(v) for v in by_kind.values())
        print(
            f"[NAV_GRAPH_OVERLAY] rebuilt in {elapsed_ms:.1f}ms — "
            f"{marker_total} markers, {drawn} edges"
        )
        return True


_OVERLAY: Optional[NavigationGraphOverlayService] = None


def get_navigation_graph_overlay() -> NavigationGraphOverlayService:
    global _OVERLAY
    if _OVERLAY is None:
        _OVERLAY = NavigationGraphOverlayService()
    return _OVERLAY
