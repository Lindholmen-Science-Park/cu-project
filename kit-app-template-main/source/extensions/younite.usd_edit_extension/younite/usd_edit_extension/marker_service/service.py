"""
Marker service: create, visualise, select and nudge leaf Xform marker prims.

Markers are empty UsdGeom.Xform prims used as location/reference points
(e.g. spawn points, exit points, restroom markers).  New markers are written
directly to a chosen sublayer; position nudges go either to the shared edit
sublayer (usd_edits.usda) or back to the marker's original/defining layer.
"""

import os

from ..edit_layer_manager import EditLayerManager, _get_stage, save_layer_to_disk
from ..placement_helpers import build_placement_clipboard_json
from .direction_line import clear_direction_line, show_direction_line
from .discovery import find_leaf_markers as scan_leaf_markers
from .dot_visualizer import MarkerDotVisualizer
from .icon_group_visibility import IconGroupVisibility
from .layer_utils import (
    find_defining_layer,
    layer_display_name,
    strip_stronger_rotation_opinions,
    world_translation_for_prim,
)
from .rotation_utils import (
    decompose_rotation_to_euler,
    nudge_orient_rotation,
    prim_authored_orient_rotation,
    read_orient_rotation,
    read_panel_rotation_euler,
)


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
        self._dots = MarkerDotVisualizer()
        self._icon_visibility = IconGroupVisibility()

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

        save_layer_to_disk(layer, stage)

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

    # ── Leaf marker scanning ─────────────────────────────────────────

    def find_leaf_markers(self) -> list:
        markers = scan_leaf_markers()
        self._leaf_markers = markers
        return markers

    # ── Show/hide dots ───────────────────────────────────────────────

    def show_markers(self, visible: bool) -> list:
        self._show_active = visible
        if visible:
            markers = self.find_leaf_markers()
            self._dots.create(markers, self._selected_index)
            self._icon_visibility.hide_for_markers(markers)
            return markers
        clear_direction_line()
        self._dots.remove()
        self._icon_visibility.restore_all()
        self._selected_index = None
        self._selected_prim_path = None
        self._leaf_markers = []
        return []

    def _refresh_dots(self):
        if self._show_active:
            markers = self.find_leaf_markers()
            self._dots.create(markers, self._selected_index)
            self._icon_visibility.hide_for_markers(markers)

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
        self._dots.update_highlight(self._leaf_markers, best_idx)
        try:
            show_direction_line(self._selected_prim_path, self._leaf_markers)
        except Exception as exc:
            print(f"[usd_edit:marker] direction line error (selection still applied): {exc}")

        m = self._leaf_markers[best_idx]
        print(f"[usd_edit:marker] Selected marker '{m['name']}' (dist={best_dist:.1f}) layer={m.get('layerDisplayName','?')}")
        return self._marker_response(m)

    @staticmethod
    def _marker_response(m: dict) -> dict:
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
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                val = op.Get()
                if val is not None:
                    current = Gf.Vec3d(val)
                break

        new_pos = current + Gf.Vec3d(dx, dy, dz)

        if edit_original:
            defining_layer = find_defining_layer(prim)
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
            save_layer_to_disk(target_layer, stage)
        else:
            self._edited_marker_paths.add(self._selected_prim_path)

        idx = self._selected_index
        if 0 <= idx < len(self._leaf_markers):
            if self._leaf_markers[idx].get("isNavShortcut") or self._leaf_markers[idx].get("isAvatarAnchor"):
                wx, wy, wz = world_translation_for_prim(prim)
                self._leaf_markers[idx]["x"] = wx
                self._leaf_markers[idx]["y"] = wy
                self._leaf_markers[idx]["z"] = wz
            else:
                self._leaf_markers[idx]["x"] = float(new_pos[0])
                self._leaf_markers[idx]["y"] = float(new_pos[1])
                self._leaf_markers[idx]["z"] = float(new_pos[2])

        self._dots.update_positions(self._leaf_markers)
        if self._selected_prim_path:
            show_direction_line(self._selected_prim_path, self._leaf_markers)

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
            print(f"[usd_edit:marker] nudge_rotate aborted: prim invalid at {self._selected_prim_path}")
            return {"error": "marker prim gone"}

        xformable = UsdGeom.Xformable(prim)
        uses_orient = prim_authored_orient_rotation(prim)

        if edit_original:
            defining_layer = find_defining_layer(prim)
            if not defining_layer:
                return {"error": "cannot determine defining layer"}
            target_layer = defining_layer
        else:
            target_layer = self._layer_mgr.ensure_edit_layer()
            if not target_layer:
                return {"error": "cannot create edit layer"}

        if edit_original:
            strip_stronger_rotation_opinions(prim, target_layer)
            uses_orient = prim_authored_orient_rotation(prim)

        panel_rx = panel_ry = panel_rz = 0.0

        with Usd.EditContext(stage, Usd.EditTarget(target_layer)):
            if uses_orient:
                current_rot = read_orient_rotation(prim)
                nudged_rot = nudge_orient_rotation(current_rot, dx, dy, dz)
                q = nudged_rot.GetQuaternion()
                quat = Gf.Quatf(float(q.GetReal()), Gf.Vec3f(q.GetImaginary()))
                panel_rx, panel_ry, panel_rz = decompose_rotation_to_euler(nudged_rot)
                attr = prim.GetAttribute("xformOp:orient")
                if attr and attr.IsValid():
                    attr.Set(quat)
                else:
                    op = xformable.AddOrientOp()
                    op.Set(quat)
            else:
                rx, ry, rz = read_panel_rotation_euler(prim)
                new_rot = Gf.Vec3d(rx, ry, rz) + Gf.Vec3d(dx, dy, dz)
                panel_rx, panel_ry, panel_rz = float(new_rot[0]), float(new_rot[1]), float(new_rot[2])
                attr = prim.GetAttribute("xformOp:rotateXYZ")
                if attr and attr.IsValid():
                    attr.Set(Gf.Vec3f(new_rot[0], new_rot[1], new_rot[2]))
                else:
                    op = xformable.AddRotateXYZOp()
                    op.Set(Gf.Vec3f(new_rot[0], new_rot[1], new_rot[2]))

        if edit_original:
            save_layer_to_disk(target_layer, stage)
            edit_layer = self._layer_mgr.edit_layer
            if edit_layer:
                try:
                    save_layer_to_disk(edit_layer, stage)
                except Exception:
                    pass
        else:
            self._edited_marker_paths.add(self._selected_prim_path)

        idx = self._selected_index
        if 0 <= idx < len(self._leaf_markers):
            self._leaf_markers[idx]["rotX"] = panel_rx
            self._leaf_markers[idx]["rotY"] = panel_ry
            self._leaf_markers[idx]["rotZ"] = panel_rz

        if self._selected_prim_path:
            show_direction_line(self._selected_prim_path, self._leaf_markers)

        return self._marker_response(self._leaf_markers[idx])

    # ── World transform (clipboard / external APIs) ───────────────────

    def get_selected_marker_world_transform_json(self, include_full_diagnostic: bool = False) -> dict:
        if self._selected_prim_path is None:
            return {
                "error": "No marker selected. Turn on Show Markers and click a marker in the scene.",
            }

        stage = _get_stage()
        if not stage:
            return {"error": "No USD stage"}

        prim = stage.GetPrimAtPath(self._selected_prim_path)
        if not prim or not prim.IsValid():
            return {"error": "Marker prim is not valid"}

        panel_local = None
        panel_rotation_fallback = None
        if (
            self._selected_index is not None
            and 0 <= self._selected_index < len(self._leaf_markers)
        ):
            md = self._leaf_markers[self._selected_index]
            panel_local = {
                "x": float(md["x"]),
                "y": float(md["y"]),
                "z": float(md["z"]),
                "rotX": float(md["rotX"]),
                "rotY": float(md["rotY"]),
                "rotZ": float(md["rotZ"]),
            }
            panel_rotation_fallback = (
                panel_local["rotX"],
                panel_local["rotY"],
                panel_local["rotZ"],
            )

        return build_placement_clipboard_json(
            prim,
            include_full_diagnostic=include_full_diagnostic,
            panel_local=panel_local,
            panel_rotation_fallback=panel_rotation_fallback,
            geo_error_context="marker position",
        )

    # ── Remove marker ────────────────────────────────────────────────

    def remove_marker(self) -> dict:
        from pxr import Sdf

        if self._selected_prim_path is None or self._selected_index is None:
            return {"error": "no marker selected"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(self._selected_prim_path)
        if not prim or not prim.IsValid():
            return {"error": "marker prim gone"}

        defining_layer = find_defining_layer(prim)
        if not defining_layer:
            return {"error": "cannot determine defining layer"}

        prim_path = self._selected_prim_path
        prim_name = prim.GetName()
        layer_name = layer_display_name(defining_layer)

        sdf_path = Sdf.Path(prim_path)
        parent_path = sdf_path.GetParentPath()
        child_name = sdf_path.name

        parent_spec = defining_layer.GetPrimAtPath(parent_path)
        if not parent_spec:
            return {"error": f"parent spec not found in {layer_name}"}

        try:
            del parent_spec.nameChildren[child_name]
        except Exception as exc:
            return {"error": f"could not delete '{child_name}' from {layer_name}: {exc}"}

        save_layer_to_disk(defining_layer, stage)

        edit_layer = self._layer_mgr.edit_layer
        if edit_layer:
            edit_parent = edit_layer.GetPrimAtPath(parent_path)
            if edit_parent and child_name in edit_parent.nameChildren:
                try:
                    del edit_parent.nameChildren[child_name]
                except Exception as exc:
                    print(f"[usd_edit:marker] could not strip override from usd_edits: {exc}")

        self._edited_marker_paths.discard(prim_path)

        clear_direction_line()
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
        from pxr import Sdf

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
        clear_direction_line()
        self._dots.remove()
        self._icon_visibility.restore_all()
        self._show_active = False
        self._selected_index = None
        self._selected_prim_path = None
        self._leaf_markers = []
        self.disarm()
        if was_active:
            print("[usd_edit:marker] Exited marker mode")
