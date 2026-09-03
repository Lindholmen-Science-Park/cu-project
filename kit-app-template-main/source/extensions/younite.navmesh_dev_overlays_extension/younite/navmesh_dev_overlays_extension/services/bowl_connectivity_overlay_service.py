"""Dev-only bowl connectivity overlay — stair / row-end / vomitory nodes + edge curves.

Loads ``bowl_connectivity.json`` from ``younite.navmesh_route_extension`` config and
authors session-layer PointInstancers (coloured markers) plus hairline BasisCurves for
``row``, ``branch``, and ``stair_riser`` edges.
"""

from __future__ import annotations

import json
import os
import time
from typing import Dict, List, Optional, Tuple

_PAYLOAD_ORCH_SOURCE = "younite.navmesh_dev_overlays"
_OVERLAY_ROOT = "/World/BowlConnectivityOverlay"
_INSTANCER_PATH = f"{_OVERLAY_ROOT}/Markers"
_SEAT_INSTANCER_PATH = f"{_OVERLAY_ROOT}/SeatMarkers"
_PROTO_SEAT = f"{_OVERLAY_ROOT}/Prototypes/Seat"
_PROTO_STAIR = f"{_OVERLAY_ROOT}/Prototypes/Stair"
_PROTO_ROW_END = f"{_OVERLAY_ROOT}/Prototypes/RowEnd"
_PROTO_VOMITORY = f"{_OVERLAY_ROOT}/Prototypes/Vomitory"
_PROTO_MACRO = f"{_OVERLAY_ROOT}/Prototypes/MacroStair"
_CURVES_PATH = f"{_OVERLAY_ROOT}/Edges"
_Y_LIFT_CM = 0.08
_MARKER_RADIUS_CM = 0.28
_SEAT_RADIUS_CM = 0.12
_MACRO_RADIUS_CM = 0.55
_EDGE_WIDTH_CM = 0.009
_ROW_EDGE_WIDTH_CM = 0.0055
_OVERLAY_ALG_VERSION = 45
_IDENTIFY_MAX_PERP_CM = 1.20
_LABEL_ROW_MIN = 6
_LABEL_ROW_MAX = 11

# proto index → node type (main instancer; seats use separate instancer)
_PROTO_STAIR_IDX = 0
_PROTO_ROW_END_IDX = 1
_PROTO_VOMITORY_IDX = 2
_PROTO_MACRO_IDX = 3

_TYPE_TO_PROTO = {
    "stair": _PROTO_STAIR_IDX,
    "row_end": _PROTO_ROW_END_IDX,
    "vomitory_join": _PROTO_VOMITORY_IDX,
    "macro_stair": _PROTO_MACRO_IDX,
}

_COLORS = {
    "seat": (0.72, 0.88, 0.72),
    "stair": (0.15, 0.72, 0.92),
    "row_end": (0.95, 0.85, 0.20),
    "vomitory_join": (0.78, 0.32, 0.95),
    "macro_stair": (0.96, 0.52, 0.10),
    "edge_row": (0.82, 0.82, 0.82),
    "edge_branch": (0.55, 0.90, 0.75),
    "edge_riser": (0.35, 0.55, 0.95),
}

_DRAWABLE_TYPES = frozenset({"stair", "row_end"})
_DRAWABLE_EDGE_TYPES = frozenset({"stair_riser", "branch", "row"})


def _connectivity_json_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    extensions_dir = os.path.normpath(os.path.join(here, "..", "..", "..", ".."))
    return os.path.join(
        extensions_dir,
        "younite.navmesh_route_extension",
        "config",
        "bowl_connectivity.json",
    )


def _load_graph() -> Optional[dict]:
    path = _connectivity_json_path()
    if not os.path.isfile(path):
        print(f"[BOWL_CONNECTIVITY] Missing {path} — run build_bowl_connectivity.py")
        return None
    try:
        with open(path, encoding="utf-8") as f:
            graph = json.load(f)
    except Exception as exc:
        print(f"[BOWL_CONNECTIVITY] Failed to load {path}: {exc}")
        return None
    try:
        from younite.navmesh_route_extension.bowl_connectivity_overrides import apply_overrides

        apply_overrides(graph)
    except Exception as exc:
        print(f"[BOWL_CONNECTIVITY] overrides not applied: {exc}")
    return graph


def _overrides_mtime_key() -> int:
    try:
        from younite.navmesh_route_extension.bowl_connectivity_overrides import overrides_json_path

        path = overrides_json_path()
        return int(os.path.getmtime(path)) if os.path.isfile(path) else 0
    except Exception:
        return 0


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
        try:
            shader.CreateInput("opacityThreshold", Sdf.ValueTypeNames.Float).Set(0.0)
        except Exception:
            pass
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _define_proto_sphere(
    stage,
    session,
    path: str,
    rgb: Tuple[float, float, float],
    material,
    radius_cm: float = _MARKER_RADIUS_CM,
):
    from pxr import Gf, Usd, UsdGeom, UsdShade

    with Usd.EditContext(stage, session):
        existing = stage.GetPrimAtPath(path)
        if existing and existing.IsValid():
            stage.RemovePrim(path)
        sphere = UsdGeom.Sphere.Define(stage, path)
        sphere.CreateRadiusAttr().Set(float(radius_cm))
        sphere.GetDisplayColorAttr().Set([Gf.Vec3f(*rgb)])
        UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim())
        UsdShade.MaterialBindingAPI(sphere.GetPrim()).Bind(material)


class BowlConnectivityOverlayService:
    """Toggles visibility + rebuilds bowl graph markers from JSON."""

    def __init__(self) -> None:
        self._feature_enabled: bool = False
        self._labels_enabled: bool = False
        self._last_recompute_key: Optional[Tuple[int, int, int, int, int, int]] = None
        self._pick_index: List[Tuple[str, Tuple[float, float, float], dict]] = []

    def is_feature_enabled(self) -> bool:
        return self._feature_enabled

    def is_labels_enabled(self) -> bool:
        return self._labels_enabled

    def set_labels_enabled(self, enabled: bool) -> None:
        if not self._feature_enabled and enabled:
            return
        self._labels_enabled = bool(enabled)
        if self._feature_enabled:
            self._last_recompute_key = None
            self.recompute()

    def identify_from_ndc(self, ndc_x: float, ndc_y: float) -> Optional[Tuple[str, float, dict]]:
        """Pick the bowl node whose screen position best matches the click ray."""
        if not self._feature_enabled or not self._pick_index:
            return None
        try:
            import omni.kit.viewport.utility as vp_util
            from pxr import Gf
        except Exception as exc:
            print(f"[BOWL_CONNECTIVITY] viewport unavailable for ray pick: {exc}")
            return None
        viewport = vp_util.get_active_viewport()
        if not viewport:
            print("[BOWL_CONNECTIVITY] No active viewport for bowl node identify")
            return None
        viewport_api = viewport.viewport_api if hasattr(viewport, "viewport_api") else viewport
        ndc_to_world = viewport_api.ndc_to_world
        p_near = ndc_to_world.Transform(Gf.Vec3d(float(ndc_x), float(ndc_y), 0.0))
        p_far = ndc_to_world.Transform(Gf.Vec3d(float(ndc_x), float(ndc_y), 1.0))
        direction = p_far - p_near
        direction.Normalize()
        origin = (float(p_near[0]), float(p_near[1]), float(p_near[2]))
        ray_dir = (float(direction[0]), float(direction[1]), float(direction[2]))
        try:
            from younite.navmesh_route_extension.bowl_connectivity_overrides import (
                nearest_drawable_node_on_ray,
                short_node_id,
            )
        except Exception:
            return None
        hit = nearest_drawable_node_on_ray(
            self._pick_index,
            origin,
            ray_dir,
            max_perp_cm=_IDENTIFY_MAX_PERP_CM,
        )
        if hit is None:
            return None
        nid, perp, node = hit
        short = short_node_id(nid)
        pos = node.get("pos") or origin
        print(
            f"[BOWL_CONNECTIVITY] RAY PICK NODE  {short}  (full id: {nid})  "
            f"perp={perp:.1f}cm  section={node.get('section')} row={node.get('row')}  "
            f"pos=({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f})"
        )
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(
                "bowlConnectivityNodeIdentified",
                {
                    "id": nid,
                    "shortId": short,
                    "distanceCm": round(perp, 1),
                    "section": node.get("section"),
                    "row": node.get("row"),
                    "pos": pos,
                },
            )
        except Exception:
            pass
        return nid, perp, node

    def _clear_feature_state(self) -> None:
        self._labels_enabled = False
        self._last_recompute_key = None
        self._pick_index = []
        self._strip_usd()
        try:
            from younite.payload_orchestrator_core_extension import hide, Priority

            hide(_OVERLAY_ROOT, Priority.LOW, source=_PAYLOAD_ORCH_SOURCE)
        except Exception:
            pass

    def set_feature_enabled(self, enabled: bool) -> None:
        en = bool(enabled)
        self._feature_enabled = en
        if not en:
            self._labels_enabled = False
            self._clear_feature_state()
        else:
            try:
                from younite.navmesh_route_extension.bowl_connectivity_overrides import (
                    print_transition_stair_catalog,
                )

                graph = _load_graph()
                if graph:
                    print_transition_stair_catalog(graph)
            except Exception as exc:
                print(f"[BOWL_CONNECTIVITY] transition catalog failed: {exc}")
            try:
                from younite.payload_orchestrator_core_extension import show_hide, Priority

                show_hide(_OVERLAY_ROOT, True, Priority.MEDIUM, source=_PAYLOAD_ORCH_SOURCE)
            except Exception as exc:
                print(f"[BOWL_CONNECTIVITY] overlay visibility request failed: {exc}")
            try:
                self.recompute()
            except Exception as exc:
                print(f"[BOWL_CONNECTIVITY] recompute after enable failed: {exc}")
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("bowlConnectivityStatus", {"visible": en})
        except Exception:
            pass
        try:
            from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
                get_world_state_sync_service,
            )

            wss = get_world_state_sync_service()
            if wss:
                wss.set("bowlConnectivityOverlayVisible", en)
        except Exception:
            pass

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
        graph = _load_graph()
        if graph is None:
            return False

        nodes = graph.get("nodes") or []
        edges = graph.get("edges") or []
        drawable = [n for n in nodes if n.get("type") in _DRAWABLE_TYPES]
        seat_nodes = [n for n in nodes if n.get("type") == "seat"]
        key = (
            _OVERLAY_ALG_VERSION,
            len(drawable),
            len(seat_nodes),
            len(edges),
            _overrides_mtime_key(),
            int(self._labels_enabled),
        )
        if key == self._last_recompute_key:
            return True

        try:
            import omni.usd
            from pxr import Gf, Usd, UsdGeom
        except Exception as exc:
            print(f"[BOWL_CONNECTIVITY] pxr unavailable: {exc}")
            return False

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        session = stage.GetSessionLayer()
        if not session:
            return False

        pos_by_id: Dict[str, Tuple[float, float, float]] = {}
        positions: List[Gf.Vec3f] = []
        proto_indices: List[int] = []
        seat_positions: List[Gf.Vec3f] = []
        pick_index: List[Tuple[str, Tuple[float, float, float], dict]] = []

        for node in seat_nodes:
            nid = str(node.get("id") or "")
            raw = node.get("pos")
            if not nid or not raw or len(raw) < 3:
                continue
            x, y, z = float(raw[0]), float(raw[1]) + _Y_LIFT_CM, float(raw[2])
            pos_by_id[nid] = (x, y, z)
            seat_positions.append(Gf.Vec3f(x, y, z))

        for node in drawable:
            nid = str(node.get("id") or "")
            ntype = str(node.get("type") or "")
            raw = node.get("pos")
            if not nid or not raw or len(raw) < 3:
                continue
            x, y, z = float(raw[0]), float(raw[1]), float(raw[2])
            pick_index.append((nid, (x, y, z), node))
            y_lift = y + _Y_LIFT_CM
            x, y, z = float(raw[0]), y_lift, float(raw[2])
            pos_by_id[nid] = (x, y, z)
            proto = _TYPE_TO_PROTO.get(ntype)
            if proto is None:
                continue
            row = node.get("row")
            if (
                self._labels_enabled
                and ntype == "stair"
                and row is not None
                and _LABEL_ROW_MIN <= int(row) <= _LABEL_ROW_MAX
            ):
                proto = _PROTO_ROW_END_IDX
            positions.append(Gf.Vec3f(x, y, z))
            proto_indices.append(proto)

        with Usd.EditContext(stage, session):
            existing = stage.GetPrimAtPath(_OVERLAY_ROOT)
            if existing and existing.IsValid():
                stage.RemovePrim(_OVERLAY_ROOT)
            UsdGeom.Xform.Define(stage, _OVERLAY_ROOT)

            _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatStair", _COLORS["stair"])
            _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatRowEnd", _COLORS["row_end"])
            _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatVomitory", _COLORS["vomitory_join"])
            _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatMacro", _COLORS["macro_stair"])
            _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatSeat", _COLORS["seat"], opacity=0.72)
            mat_stair = _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatStairBind", _COLORS["stair"])
            mat_row = _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatRowEndBind", _COLORS["row_end"])
            mat_vom = _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatVomitoryBind", _COLORS["vomitory_join"])
            mat_macro = _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatMacroBind", _COLORS["macro_stair"])
            mat_seat = _ensure_material(stage, session, f"{_OVERLAY_ROOT}/MatSeatBind", _COLORS["seat"], opacity=0.72)

            _define_proto_sphere(stage, session, _PROTO_STAIR, _COLORS["stair"], mat_stair)
            _define_proto_sphere(stage, session, _PROTO_ROW_END, _COLORS["row_end"], mat_row)
            _define_proto_sphere(stage, session, _PROTO_VOMITORY, _COLORS["vomitory_join"], mat_vom)
            _define_proto_sphere(
                stage, session, _PROTO_MACRO, _COLORS["macro_stair"], mat_macro, _MACRO_RADIUS_CM
            )
            _define_proto_sphere(
                stage, session, _PROTO_SEAT, _COLORS["seat"], mat_seat, _SEAT_RADIUS_CM
            )

            if seat_positions:
                seat_inst = UsdGeom.PointInstancer.Define(stage, _SEAT_INSTANCER_PATH)
                seat_inst.CreatePositionsAttr(seat_positions)
                seat_inst.CreateProtoIndicesAttr([0] * len(seat_positions))
                seat_inst.CreatePrototypesRel().SetTargets([_PROTO_SEAT])

            if positions:
                instancer = UsdGeom.PointInstancer.Define(stage, _INSTANCER_PATH)
                instancer.CreatePositionsAttr(positions)
                instancer.CreateProtoIndicesAttr(proto_indices)
                instancer.CreatePrototypesRel().SetTargets([
                    _PROTO_STAIR,
                    _PROTO_ROW_END,
                    _PROTO_VOMITORY,
                    _PROTO_MACRO,
                ])

            branch_points: List = []
            branch_counts: List[int] = []
            branch_widths: List[float] = []
            riser_points: List = []
            riser_counts: List[int] = []
            riser_widths: List[float] = []
            row_points: List = []
            row_counts: List[int] = []
            row_widths: List[float] = []
            drawn = 0
            for edge in edges:
                etype = str(edge.get("type") or "")
                if etype not in _DRAWABLE_EDGE_TYPES:
                    continue
                a = str(edge.get("from") or "")
                b = str(edge.get("to") or "")
                pa = pos_by_id.get(a)
                pb = pos_by_id.get(b)
                if pa is None or pb is None:
                    continue
                seg = (Gf.Vec3f(*pa), Gf.Vec3f(*pb))
                if etype == "stair_riser":
                    riser_points.extend(seg)
                    riser_counts.append(2)
                    riser_widths.extend([_EDGE_WIDTH_CM, _EDGE_WIDTH_CM])
                elif etype == "row":
                    row_points.extend(seg)
                    row_counts.append(2)
                    row_widths.extend([_ROW_EDGE_WIDTH_CM, _ROW_EDGE_WIDTH_CM])
                else:
                    branch_points.extend(seg)
                    branch_counts.append(2)
                    branch_widths.extend([_EDGE_WIDTH_CM, _EDGE_WIDTH_CM])
                drawn += 1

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
                curves.CreateDisplayOpacityAttr().Set([0.88])

            _write_curves(f"{_CURVES_PATH}/Row", row_points, row_counts, row_widths, _COLORS["edge_row"])
            _write_curves(f"{_CURVES_PATH}/Branch", branch_points, branch_counts, branch_widths, _COLORS["edge_branch"])
            _write_curves(f"{_CURVES_PATH}/Riser", riser_points, riser_counts, riser_widths, _COLORS["edge_riser"])

        self._pick_index = pick_index

        try:
            from younite.payload_orchestrator_core_extension import show_hide, Priority

            show_hide(_OVERLAY_ROOT, True, Priority.MEDIUM, source=_PAYLOAD_ORCH_SOURCE)
        except Exception:
            pass

        self._last_recompute_key = key
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        print(
            f"[BOWL_CONNECTIVITY] overlay rebuilt in {elapsed_ms:.1f}ms — "
            f"{len(seat_positions)} seat + {len(positions)} hub markers, {drawn} edges"
        )
        return True
