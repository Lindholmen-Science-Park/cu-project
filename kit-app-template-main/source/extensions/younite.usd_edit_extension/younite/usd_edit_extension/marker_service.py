"""
Marker service: create, visualise, select and nudge leaf Xform marker prims.

Markers are empty UsdGeom.Xform prims used as location/reference points
(e.g. spawn points, exit points, restroom markers).  New markers are written
directly to a chosen sublayer; position nudges go either to the shared edit
sublayer (usd_edits.usda) or back to the marker's original/defining layer.
"""

import os

from .edit_layer_manager import EditLayerManager, _get_stage

MARKER_DOTS_ROOT = "/World/MarkerEditDots"
DIRECTION_LINE_PATH = "/World/MarkerDirectionLine"
PROTO_NORMAL_PATH = f"{MARKER_DOTS_ROOT}/Prototypes/NormalDot"
PROTO_SELECTED_PATH = f"{MARKER_DOTS_ROOT}/Prototypes/SelectedDot"
MATERIAL_NORMAL_PATH = f"{MARKER_DOTS_ROOT}/Prototypes/NormalMat"
MATERIAL_SELECTED_PATH = f"{MARKER_DOTS_ROOT}/Prototypes/SelectedMat"
INSTANCER_PATH = f"{MARKER_DOTS_ROOT}/Instancer"

DOT_RADIUS_NORMAL = 5.0
DOT_RADIUS_SELECTED = 7.0
COLOR_NORMAL = (0.2, 0.9, 0.3)
COLOR_SELECTED = (1.0, 0.2, 0.2)
DIRECTION_LINE_LENGTH = 250.0  # 2.5 m
DIRECTION_LINE_WIDTH = 4.0
DIRECTION_LINE_COLOR = (1.0, 0.85, 0.0)  # gold/yellow


def _make_dot_material(stage, mat_path, color):
    from pxr import UsdShade, Sdf, Gf

    mat = UsdShade.Material.Define(stage, mat_path)
    shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color))
    shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.85)
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.4)
    shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


class MarkerService:
    def __init__(self, layer_mgr: EditLayerManager):
        self._layer_mgr = layer_mgr
        self._armed_sublayer = None
        self._armed_name = None
        self._show_active = False
        self._leaf_markers = []
        self._selected_index = None
        self._selected_prim_path = None
        self._edited_marker_paths: set = set()

    # ── Sublayer listing ─────────────────────────────────────────────

    def list_active_sublayers(self) -> list:
        from pxr import Sdf

        stage = _get_stage()
        if not stage:
            return []

        root_layer = stage.GetRootLayer()
        result = []
        for sub_path in root_layer.subLayerPaths:
            resolved = root_layer.ComputeAbsolutePath(sub_path)
            layer = Sdf.Layer.Find(resolved)
            if not layer:
                continue
            display = os.path.basename(layer.identifier)
            if display.endswith(".usda") or display.endswith(".usd"):
                display = display.rsplit(".", 1)[0]
            result.append({
                "identifier": layer.identifier,
                "displayName": display,
            })
        return result

    # ── Placement arming ─────────────────────────────────────────────

    def arm_placement(self, sublayer_identifier: str, marker_name: str):
        self._armed_sublayer = sublayer_identifier
        self._armed_name = marker_name
        print(f"[usd_edit:marker] Armed placement: name={marker_name} layer={sublayer_identifier}")

    @property
    def is_armed(self) -> bool:
        return self._armed_sublayer is not None and self._armed_name is not None

    def disarm(self):
        self._armed_sublayer = None
        self._armed_name = None

    # ── Create marker ────────────────────────────────────────────────

    def create_marker_at(self, wx: float, wy: float, wz: float) -> dict:
        from pxr import Usd, UsdGeom, Gf, Sdf

        if not self.is_armed:
            return {"error": "placement not armed"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        layer = Sdf.Layer.Find(self._armed_sublayer)
        if not layer:
            resolved = stage.GetRootLayer().ComputeAbsolutePath(self._armed_sublayer)
            layer = Sdf.Layer.Find(resolved)
        if not layer:
            return {"error": f"sublayer not found: {self._armed_sublayer}"}

        name = self._armed_name.strip().replace(" ", "_")
        if not name:
            return {"error": "empty marker name"}

        prim_path = f"/World/{name}"
        existing = stage.GetPrimAtPath(prim_path)
        if existing and existing.IsValid():
            return {"error": f"prim already exists: {prim_path}"}

        with Usd.EditContext(stage, Usd.EditTarget(layer)):
            world_prim = stage.GetPrimAtPath("/World")
            if not world_prim or not world_prim.IsValid():
                world_prim = stage.OverridePrim("/World")

            xform = UsdGeom.Xform.Define(stage, prim_path)
            xform.AddTranslateOp().Set(Gf.Vec3d(wx, wy, wz))
            xform.AddRotateXYZOp().Set(Gf.Vec3d(0, 0, 0))
            xform.AddScaleOp().Set(Gf.Vec3d(1, 1, 1))

        layer.Save()

        sublayer_name = os.path.basename(layer.identifier)
        print(f"[usd_edit:marker] Created marker '{name}' at ({wx:.1f}, {wy:.1f}, {wz:.1f}) in {sublayer_name}")

        self.disarm()

        if self._show_active:
            self._refresh_dots()

        return {
            "primPath": prim_path,
            "x": float(wx),
            "y": float(wy),
            "z": float(wz),
            "sublayer": sublayer_name,
        }

    # ── Layer detection ─────────────────────────────────────────────

    @staticmethod
    def _find_defining_layer(prim):
        """Return the strongest layer that has a def/over spec for *prim*."""
        from pxr import Sdf

        for spec in prim.GetPrimStack():
            layer = spec.layer
            if layer and not layer.anonymous:
                return layer
        return None

    @staticmethod
    def _layer_display_name(layer) -> str:
        if not layer:
            return ""
        name = os.path.basename(layer.identifier)
        if name.endswith(".usda") or name.endswith(".usd"):
            name = name.rsplit(".", 1)[0]
        return name

    # ── Leaf marker scanning ─────────────────────────────────────────

    def find_leaf_markers(self) -> list:
        from pxr import UsdGeom, Gf

        stage = _get_stage()
        if not stage:
            return []

        world = stage.GetPrimAtPath("/World")
        if not world or not world.IsValid():
            return []

        markers = []
        for child in world.GetChildren():
            if not child.IsA(UsdGeom.Xform):
                continue
            if child.IsA(UsdGeom.Mesh) or child.IsA(UsdGeom.Camera):
                continue
            if len(child.GetChildren()) > 0:
                continue

            xformable = UsdGeom.Xformable(child)
            translate = Gf.Vec3d(0, 0, 0)
            rotate = Gf.Vec3d(0, 0, 0)
            for op in xformable.GetOrderedXformOps():
                op_type = op.GetOpType()
                val = op.Get()
                if val is None:
                    continue
                if op_type == UsdGeom.XformOp.TypeTranslate:
                    translate = Gf.Vec3d(val)
                elif op_type == UsdGeom.XformOp.TypeRotateXYZ:
                    rotate = Gf.Vec3d(val)

            defining_layer = self._find_defining_layer(child)
            markers.append({
                "primPath": str(child.GetPath()),
                "name": child.GetName(),
                "x": float(translate[0]),
                "y": float(translate[1]),
                "z": float(translate[2]),
                "rotX": float(rotate[0]),
                "rotY": float(rotate[1]),
                "rotZ": float(rotate[2]),
                "layerIdentifier": defining_layer.identifier if defining_layer else "",
                "layerDisplayName": self._layer_display_name(defining_layer),
            })

        self._leaf_markers = markers
        return markers

    # ── Show/hide dots ───────────────────────────────────────────────

    def show_markers(self, visible: bool) -> list:
        self._show_active = visible
        if visible:
            markers = self.find_leaf_markers()
            self._create_dot_instancer(markers)
            return markers
        else:
            self._clear_direction_line()
            self._remove_dots()
            self._selected_index = None
            self._selected_prim_path = None
            self._leaf_markers = []
            return []

    def _refresh_dots(self):
        if self._show_active:
            markers = self.find_leaf_markers()
            self._create_dot_instancer(markers)

    # ── Select nearest marker ────────────────────────────────────────

    def select_nearest_marker(self, wx: float, wy: float, wz: float) -> dict:
        from pxr import Gf

        if not self._leaf_markers:
            return {"error": "no markers visible"}

        hit = Gf.Vec3d(wx, wy, wz)
        best_dist = float("inf")
        best_idx = 0

        for i, m in enumerate(self._leaf_markers):
            pos = Gf.Vec3d(m["x"], m["y"], m["z"])
            d = (pos - hit).GetLength()
            if d < best_dist:
                best_dist = d
                best_idx = i

        self._selected_index = best_idx
        self._selected_prim_path = self._leaf_markers[best_idx]["primPath"]
        self._update_highlight(best_idx)
        self._show_direction_line(self._selected_prim_path)

        m = self._leaf_markers[best_idx]
        print(f"[usd_edit:marker] Selected marker '{m['name']}' (dist={best_dist:.1f}) layer={m.get('layerDisplayName','?')}")
        return self._marker_response(m)

    def _marker_response(self, m: dict) -> dict:
        return {
            "primPath": m["primPath"],
            "primName": m["name"],
            "x": m["x"],
            "y": m["y"],
            "z": m["z"],
            "rotX": m.get("rotX", 0),
            "rotY": m.get("rotY", 0),
            "rotZ": m.get("rotZ", 0),
            "layerIdentifier": m.get("layerIdentifier", ""),
            "layerDisplayName": m.get("layerDisplayName", ""),
        }

    # ── Nudge marker translate ───────────────────────────────────────

    def nudge_marker_translate(self, dx: float, dy: float, dz: float, edit_original: bool = False) -> dict:
        from pxr import Usd, UsdGeom, Gf, Sdf

        if self._selected_prim_path is None or self._selected_index is None:
            return {"error": "no marker selected"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(self._selected_prim_path)
        if not prim or not prim.IsValid():
            return {"error": "marker prim gone"}

        xformable = UsdGeom.Xformable(prim)
        current = Gf.Vec3d(0, 0, 0)
        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                val = op.Get()
                if val is not None:
                    current = Gf.Vec3d(val)
                break

        new_pos = current + Gf.Vec3d(dx, dy, dz)

        if edit_original:
            defining_layer = self._find_defining_layer(prim)
            if not defining_layer:
                return {"error": "cannot determine defining layer"}
            target_layer = defining_layer
        else:
            target_layer = self._layer_mgr.ensure_edit_layer()
            if not target_layer:
                return {"error": "cannot create edit layer"}

        with Usd.EditContext(stage, Usd.EditTarget(target_layer)):
            attr = prim.GetAttribute("xformOp:translate")
            if attr and attr.IsValid():
                attr.Set(new_pos)
            else:
                xf = UsdGeom.Xformable(prim)
                op = xf.AddTranslateOp()
                op.Set(new_pos)

        if edit_original:
            target_layer.Save()
        else:
            self._edited_marker_paths.add(self._selected_prim_path)

        idx = self._selected_index
        if 0 <= idx < len(self._leaf_markers):
            self._leaf_markers[idx]["x"] = float(new_pos[0])
            self._leaf_markers[idx]["y"] = float(new_pos[1])
            self._leaf_markers[idx]["z"] = float(new_pos[2])

        self._update_dot_positions()
        if self._selected_prim_path:
            self._show_direction_line(self._selected_prim_path)

        return self._marker_response(self._leaf_markers[idx])

    # ── Nudge marker rotate ──────────────────────────────────────────

    def nudge_marker_rotate(self, dx: float, dy: float, dz: float, edit_original: bool = False) -> dict:
        from pxr import Usd, UsdGeom, Gf

        if self._selected_prim_path is None or self._selected_index is None:
            return {"error": "no marker selected"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(self._selected_prim_path)
        if not prim or not prim.IsValid():
            return {"error": "marker prim gone"}

        xformable = UsdGeom.Xformable(prim)
        current = Gf.Vec3d(0, 0, 0)
        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
                val = op.Get()
                if val is not None:
                    current = Gf.Vec3d(val)
                break

        new_rot = current + Gf.Vec3d(dx, dy, dz)

        if edit_original:
            defining_layer = self._find_defining_layer(prim)
            if not defining_layer:
                return {"error": "cannot determine defining layer"}
            target_layer = defining_layer
        else:
            target_layer = self._layer_mgr.ensure_edit_layer()
            if not target_layer:
                return {"error": "cannot create edit layer"}

        with Usd.EditContext(stage, Usd.EditTarget(target_layer)):
            attr = prim.GetAttribute("xformOp:rotateXYZ")
            if attr and attr.IsValid():
                attr.Set(new_rot)
            else:
                xf = UsdGeom.Xformable(prim)
                op = xf.AddRotateXYZOp()
                op.Set(new_rot)

        if edit_original:
            target_layer.Save()
        else:
            self._edited_marker_paths.add(self._selected_prim_path)

        idx = self._selected_index
        if 0 <= idx < len(self._leaf_markers):
            self._leaf_markers[idx]["rotX"] = float(new_rot[0])
            self._leaf_markers[idx]["rotY"] = float(new_rot[1])
            self._leaf_markers[idx]["rotZ"] = float(new_rot[2])

        if self._selected_prim_path:
            self._show_direction_line(self._selected_prim_path)

        return self._marker_response(self._leaf_markers[idx])

    # ── Remove marker ────────────────────────────────────────────────

    def remove_marker(self) -> dict:
        """Delete the currently selected marker from its defining layer."""
        from pxr import Sdf

        if self._selected_prim_path is None or self._selected_index is None:
            return {"error": "no marker selected"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(self._selected_prim_path)
        if not prim or not prim.IsValid():
            return {"error": "marker prim gone"}

        defining_layer = self._find_defining_layer(prim)
        if not defining_layer:
            return {"error": "cannot determine defining layer"}

        prim_path = self._selected_prim_path
        prim_name = prim.GetName()
        layer_name = self._layer_display_name(defining_layer)

        sdf_path = Sdf.Path(prim_path)
        parent_path = sdf_path.GetParentPath()
        parent_spec = defining_layer.GetPrimAtPath(parent_path)
        if parent_spec:
            child_name = sdf_path.name
            parent_spec.RemoveNameChild(child_name)
        else:
            return {"error": f"parent spec not found in {layer_name}"}

        defining_layer.Save()

        edit_layer = self._layer_mgr.edit_layer
        if edit_layer:
            edit_spec = edit_layer.GetPrimAtPath(sdf_path)
            if edit_spec:
                edit_parent = edit_layer.GetPrimAtPath(parent_path)
                if edit_parent:
                    edit_parent.RemoveNameChild(sdf_path.name)

        self._edited_marker_paths.discard(prim_path)

        self._clear_direction_line()
        self._selected_index = None
        self._selected_prim_path = None

        print(f"[usd_edit:marker] Removed marker '{prim_name}' from {layer_name}")

        if self._show_active:
            self._refresh_dots()

        return {
            "primPath": prim_path,
            "primName": prim_name,
            "layerDisplayName": layer_name,
        }

    # ── Save / Reset ─────────────────────────────────────────────────

    def save_edits(self) -> int:
        if not self._edited_marker_paths:
            return 0
        self._layer_mgr.save_layer()
        count = len(self._edited_marker_paths)
        self._edited_marker_paths.clear()
        return count

    def reset_session(self) -> int:
        from pxr import Usd, Sdf

        if not self._edited_marker_paths:
            return 0

        stage = _get_stage()
        if not stage:
            return 0

        edit_layer = self._layer_mgr.edit_layer
        if not edit_layer:
            return 0

        reset = 0
        for prim_path in list(self._edited_marker_paths):
            sdf_path = Sdf.Path(prim_path)
            prim_spec = edit_layer.GetPrimAtPath(sdf_path)
            if prim_spec:
                translate_path = sdf_path.AppendProperty("xformOp:translate")
                if edit_layer.GetPropertyAtPath(translate_path):
                    edit_layer.GetPrimAtPath(sdf_path).RemoveProperty(
                        Sdf.Path("xformOp:translate")
                    )
                    reset += 1

        self._edited_marker_paths.clear()

        if self._show_active:
            self._refresh_dots()

        return reset

    # ── Exit / cleanup ───────────────────────────────────────────────

    def exit_mode(self):
        was_active = self._show_active or self.is_armed
        self._clear_direction_line()
        self._remove_dots()
        self._show_active = False
        self._selected_index = None
        self._selected_prim_path = None
        self._leaf_markers = []
        self.disarm()
        if was_active:
            print("[usd_edit:marker] Exited marker mode")

    # ── PointInstancer helpers ───────────────────────────────────────

    def _create_dot_instancer(self, markers: list):
        from pxr import Usd, UsdGeom, UsdShade, Vt, Gf

        stage = _get_stage()
        if not stage:
            return

        self._remove_dots()

        if not markers:
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            UsdGeom.Xform.Define(stage, MARKER_DOTS_ROOT)

            sphere_normal = UsdGeom.Sphere.Define(stage, PROTO_NORMAL_PATH)
            sphere_normal.GetRadiusAttr().Set(DOT_RADIUS_NORMAL)
            sphere_normal.GetDisplayColorAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*COLOR_NORMAL)]))
            mat_normal = _make_dot_material(stage, MATERIAL_NORMAL_PATH, COLOR_NORMAL)
            UsdShade.MaterialBindingAPI.Apply(sphere_normal.GetPrim()).Bind(mat_normal)

            sphere_selected = UsdGeom.Sphere.Define(stage, PROTO_SELECTED_PATH)
            sphere_selected.GetRadiusAttr().Set(DOT_RADIUS_SELECTED)
            sphere_selected.GetDisplayColorAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*COLOR_SELECTED)]))
            mat_selected = _make_dot_material(stage, MATERIAL_SELECTED_PATH, COLOR_SELECTED)
            UsdShade.MaterialBindingAPI.Apply(sphere_selected.GetPrim()).Bind(mat_selected)

            instancer = UsdGeom.PointInstancer.Define(stage, INSTANCER_PATH)
            instancer.CreatePrototypesRel().SetTargets([PROTO_NORMAL_PATH, PROTO_SELECTED_PATH])

            positions = Vt.Vec3fArray([
                Gf.Vec3f(float(m["x"]), float(m["y"]), float(m["z"]))
                for m in markers
            ])
            indices = Vt.IntArray([0] * len(markers))
            if self._selected_index is not None and 0 <= self._selected_index < len(markers):
                indices[self._selected_index] = 1
            scales = Vt.Vec3fArray([Gf.Vec3f(1, 1, 1)] * len(markers))

            instancer.GetPositionsAttr().Set(positions)
            instancer.GetProtoIndicesAttr().Set(indices)
            instancer.GetScalesAttr().Set(scales)

    def _remove_dots(self):
        from pxr import Usd, UsdGeom, Vt

        stage = _get_stage()
        if not stage:
            return

        try:
            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, Usd.EditTarget(session)):
                root_prim = stage.GetPrimAtPath(MARKER_DOTS_ROOT)
                if root_prim and root_prim.IsValid():
                    UsdGeom.Imageable(root_prim).MakeInvisible()

                prim = stage.GetPrimAtPath(INSTANCER_PATH)
                if prim and prim.IsValid():
                    UsdGeom.Imageable(prim).MakeInvisible()
                    inst = UsdGeom.PointInstancer(prim)
                    inst.GetPositionsAttr().Set(Vt.Vec3fArray())
                    inst.GetProtoIndicesAttr().Set(Vt.IntArray())
                    inst.GetScalesAttr().Set(Vt.Vec3fArray())
                stage.RemovePrim(MARKER_DOTS_ROOT)
        except Exception as e:
            print(f"[usd_edit:marker] dot cleanup error: {e}")

    def _update_highlight(self, selected_idx: int):
        from pxr import Usd, UsdGeom, Vt

        stage = _get_stage()
        if not stage or not self._leaf_markers:
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            prim = stage.GetPrimAtPath(INSTANCER_PATH)
            if not prim or not prim.IsValid():
                return
            inst = UsdGeom.PointInstancer(prim)
            indices = [0] * len(self._leaf_markers)
            if 0 <= selected_idx < len(indices):
                indices[selected_idx] = 1
            inst.GetProtoIndicesAttr().Set(Vt.IntArray(indices))

    def _update_dot_positions(self):
        from pxr import Usd, UsdGeom, Vt, Gf

        stage = _get_stage()
        if not stage or not self._leaf_markers:
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            prim = stage.GetPrimAtPath(INSTANCER_PATH)
            if not prim or not prim.IsValid():
                return
            inst = UsdGeom.PointInstancer(prim)
            positions = Vt.Vec3fArray([
                Gf.Vec3f(float(m["x"]), float(m["y"]), float(m["z"]))
                for m in self._leaf_markers
            ])
            inst.GetPositionsAttr().Set(positions)

    # ── Direction line helpers ────────────────────────────────────────

    def _show_direction_line(self, prim_path: str):
        """Draw a BasisCurves arrow from the marker in its forward direction."""
        import math
        from pxr import Usd, UsdGeom, Gf, Vt

        stage = _get_stage()
        if not stage:
            return

        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return

        xformable = UsdGeom.Xformable(prim)
        translate = Gf.Vec3d(0, 0, 0)
        rotate = Gf.Vec3d(0, 0, 0)

        for op in xformable.GetOrderedXformOps():
            op_type = op.GetOpType()
            val = op.Get()
            if val is None:
                continue
            if op_type == UsdGeom.XformOp.TypeTranslate:
                translate = Gf.Vec3d(val)
            elif op_type == UsdGeom.XformOp.TypeRotateXYZ:
                rotate = Gf.Vec3d(val)

        rx = math.radians(rotate[0])
        ry = math.radians(rotate[1])
        rz = math.radians(rotate[2])

        # USD default forward is -Z; apply rotateXYZ (X then Y then Z)
        # Forward vector after rotation:
        fwd_x = -math.sin(ry) * math.cos(rx)
        fwd_y = math.sin(rx)
        fwd_z = -math.cos(ry) * math.cos(rx)

        length = DIRECTION_LINE_LENGTH
        start = Gf.Vec3f(float(translate[0]), float(translate[1]), float(translate[2]))
        end = Gf.Vec3f(
            float(translate[0] + fwd_x * length),
            float(translate[1] + fwd_y * length),
            float(translate[2] + fwd_z * length),
        )

        # Arrowhead: two short segments angled inward
        head_len = length * 0.18
        head_spread = head_len * 0.45
        fwd_norm = math.sqrt(fwd_x ** 2 + fwd_z ** 2) or 1.0
        perp_x = -fwd_z / fwd_norm
        perp_z = fwd_x / fwd_norm
        back_x = -fwd_x
        back_z = -fwd_z
        back_norm = math.sqrt(back_x ** 2 + back_z ** 2) or 1.0
        back_x /= back_norm
        back_z /= back_norm

        arrow_l = Gf.Vec3f(
            float(end[0] + back_x * head_len + perp_x * head_spread),
            float(end[1]),
            float(end[2] + back_z * head_len + perp_z * head_spread),
        )
        arrow_r = Gf.Vec3f(
            float(end[0] + back_x * head_len - perp_x * head_spread),
            float(end[1]),
            float(end[2] + back_z * head_len - perp_z * head_spread),
        )

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            curves = UsdGeom.BasisCurves.Define(stage, DIRECTION_LINE_PATH)
            curves.CreateTypeAttr("linear")
            # Three curves: main shaft + two arrowhead wings
            curves.CreateCurveVertexCountsAttr([2, 2, 2])
            curves.CreatePointsAttr([start, end, end, arrow_l, end, arrow_r])
            curves.CreateWidthsAttr([DIRECTION_LINE_WIDTH] * 6)
            curves.GetDisplayColorAttr().Set([Gf.Vec3f(*DIRECTION_LINE_COLOR)])

    def _clear_direction_line(self):
        from pxr import Usd, UsdGeom

        stage = _get_stage()
        if not stage:
            return

        prim = stage.GetPrimAtPath(DIRECTION_LINE_PATH)
        if prim and prim.IsValid():
            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, Usd.EditTarget(session)):
                UsdGeom.Imageable(prim).MakeInvisible()
                stage.RemovePrim(DIRECTION_LINE_PATH)
