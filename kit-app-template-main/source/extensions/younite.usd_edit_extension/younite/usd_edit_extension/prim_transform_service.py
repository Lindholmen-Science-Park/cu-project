"""
Prim transform service: select a prim and nudge its translate / rotate
via the session layer.  Edits can be saved to the shared edit sublayer.
"""

from .edit_layer_manager import EditLayerManager, _get_stage
from .stage_units import metres_to_stage

TRANSFORM_DOTS_ROOT = "/World/TransformEditDots"
PROTO_PIVOT_PATH = f"{TRANSFORM_DOTS_ROOT}/Prototypes/PivotDot"
MAT_PIVOT_PATH = f"{TRANSFORM_DOTS_ROOT}/Prototypes/PivotMat"
INSTANCER_PATH = f"{TRANSFORM_DOTS_ROOT}/Instancer"

DOT_RADIUS_M = 0.08
COLOR_PIVOT = (0.3, 0.75, 1.0)

# xformOp types we recognise for rotation
_ROTATE_OP_TYPES = None  # lazy-populated


def _make_dot_material(stage, mat_path, color):
    from pxr import UsdShade, Sdf, Gf

    mat = UsdShade.Material.Define(stage, mat_path)
    shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color))
    shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.9)
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.4)
    shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _world_pivot(prim) -> tuple:
    from pxr import UsdGeom

    cache = UsdGeom.XformCache()
    m = cache.GetLocalToWorldTransform(prim)
    t = m.ExtractTranslation()
    return float(t[0]), float(t[1]), float(t[2])


def _rotate_op_types():
    global _ROTATE_OP_TYPES
    if _ROTATE_OP_TYPES is None:
        from pxr import UsdGeom
        _ROTATE_OP_TYPES = {
            UsdGeom.XformOp.TypeRotateXYZ,
            UsdGeom.XformOp.TypeRotateYXZ,
            UsdGeom.XformOp.TypeRotateZYX,
            UsdGeom.XformOp.TypeRotateXZY,
            UsdGeom.XformOp.TypeRotateYZX,
            UsdGeom.XformOp.TypeRotateZXY,
        }
    return _ROTATE_OP_TYPES


class PrimTransformService:
    def __init__(self, layer_mgr: EditLayerManager):
        self._layer_mgr = layer_mgr
        self._active_prim_path = None
        self._current_translate = None
        self._current_rotate = None
        self._has_translate_op = False
        self._has_rotate_op = False
        self._rotate_attr_name = "xformOp:rotateXYZ"
        self._edited_prim_paths: set = set()

    @property
    def active_prim_path(self):
        return self._active_prim_path

    @property
    def has_unsaved_edits(self) -> bool:
        return len(self._edited_prim_paths) > 0

    # ── Selection ────────────────────────────────────────────────────

    def select_prim(self, prim_path: str) -> dict:
        """Select a prim for transform editing. Returns current translate + rotate."""
        from pxr import UsdGeom, Gf

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return {"error": f"prim not found: {prim_path}"}

        xformable = UsdGeom.Xformable(prim)
        if not xformable:
            return {"error": f"prim is not transformable: {prim_path}"}

        translate = Gf.Vec3d(0, 0, 0)
        rotate = Gf.Vec3f(0, 0, 0)
        has_translate = False
        has_rotate = False
        rotate_attr = "xformOp:rotateXYZ"

        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                val = op.Get()
                if val is not None:
                    translate = Gf.Vec3d(val)
                has_translate = True
            elif op.GetOpType() in _rotate_op_types():
                val = op.Get()
                if val is not None:
                    rotate = Gf.Vec3f(val)
                has_rotate = True
                rotate_attr = op.GetOpName()

        self._active_prim_path = prim_path
        self._current_translate = translate
        self._current_rotate = rotate
        self._has_translate_op = has_translate
        self._has_rotate_op = has_rotate
        self._rotate_attr_name = rotate_attr

        print(f"[usd_edit:transform] Selected {prim_path}  "
              f"t=({translate[0]:.1f},{translate[1]:.1f},{translate[2]:.1f})  "
              f"r=({rotate[0]:.1f},{rotate[1]:.1f},{rotate[2]:.1f})")
        self._show_pivot_dot(prim)
        return self._make_result(prim_path, prim.GetName())

    # ── Nudge ────────────────────────────────────────────────────────

    def nudge_translate(self, dx: float, dy: float, dz: float) -> dict:
        """Nudge the selected prim's translate by delta."""
        from pxr import Usd, UsdGeom, Gf

        if not self._active_prim_path:
            return {"error": "no prim selected"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(self._active_prim_path)
        if not prim or not prim.IsValid():
            return {"error": "prim gone"}

        self._current_translate = self._current_translate + Gf.Vec3d(dx, dy, dz)

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            attr = prim.GetAttribute("xformOp:translate")
            if attr and attr.IsValid():
                attr.Set(self._current_translate)
            else:
                xformable = UsdGeom.Xformable(prim)
                op = xformable.AddTranslateOp()
                op.Set(self._current_translate)
                self._has_translate_op = True

        self._edited_prim_paths.add(self._active_prim_path)
        self._update_pivot_dot()
        return self._make_result(self._active_prim_path, prim.GetName())

    def nudge_rotate(self, dx: float, dy: float, dz: float) -> dict:
        """Nudge the selected prim's rotation by delta (degrees)."""
        from pxr import Usd, UsdGeom, Gf

        if not self._active_prim_path:
            return {"error": "no prim selected"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(self._active_prim_path)
        if not prim or not prim.IsValid():
            return {"error": "prim gone"}

        self._current_rotate = Gf.Vec3f(
            float(self._current_rotate[0]) + dx,
            float(self._current_rotate[1]) + dy,
            float(self._current_rotate[2]) + dz,
        )

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            attr = prim.GetAttribute(self._rotate_attr_name)
            if attr and attr.IsValid():
                attr.Set(self._current_rotate)
            else:
                xformable = UsdGeom.Xformable(prim)
                op = xformable.AddRotateXYZOp()
                op.Set(self._current_rotate)
                self._has_rotate_op = True
                self._rotate_attr_name = op.GetOpName()

        self._edited_prim_paths.add(self._active_prim_path)
        return self._make_result(self._active_prim_path, prim.GetName())

    # ── Save / Reset ─────────────────────────────────────────────────

    def save_edits(self) -> int:
        """Copy session-layer xform overrides to the edit sublayer. Returns count."""
        from pxr import Usd

        if not self._edited_prim_paths:
            return 0

        stage = _get_stage()
        if not stage:
            return 0

        edit_layer = self._layer_mgr.ensure_edit_layer()
        if not edit_layer:
            return 0

        session = stage.GetSessionLayer()
        saved = 0
        xform_attrs = ("xformOp:translate", "xformOp:rotateXYZ", "xformOp:rotateYXZ",
                        "xformOp:rotateZYX", "xformOp:rotateXZY", "xformOp:rotateYZX",
                        "xformOp:rotateZXY")

        for prim_path in list(self._edited_prim_paths):
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                continue

            any_saved = False
            for attr_name in xform_attrs:
                attr = prim.GetAttribute(attr_name)
                if not attr or not attr.IsValid():
                    continue
                val = attr.Get()
                if val is None:
                    continue

                with Usd.EditContext(stage, Usd.EditTarget(edit_layer)):
                    attr.Set(val)

                with Usd.EditContext(stage, Usd.EditTarget(session)):
                    prim.RemoveProperty(attr_name)

                any_saved = True

            if any_saved:
                order_attr = prim.GetAttribute("xformOpOrder")
                if order_attr and order_attr.IsValid():
                    order_val = order_attr.Get()
                    if order_val is not None:
                        with Usd.EditContext(stage, Usd.EditTarget(edit_layer)):
                            order_attr.Set(order_val)
                        with Usd.EditContext(stage, Usd.EditTarget(session)):
                            prim.RemoveProperty("xformOpOrder")
                saved += 1

        self._edited_prim_paths.clear()
        return saved

    def reset_session(self) -> int:
        """Clear session-layer xform overrides. Returns count."""
        from pxr import Usd

        if not self._edited_prim_paths:
            return 0

        stage = _get_stage()
        if not stage:
            return 0

        session = stage.GetSessionLayer()
        xform_attrs = ("xformOp:translate", "xformOp:rotateXYZ", "xformOp:rotateYXZ",
                        "xformOp:rotateZYX", "xformOp:rotateXZY", "xformOp:rotateYZX",
                        "xformOp:rotateZXY", "xformOpOrder")
        reset = 0

        for prim_path in list(self._edited_prim_paths):
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                continue
            any_reset = False
            with Usd.EditContext(stage, Usd.EditTarget(session)):
                for attr_name in xform_attrs:
                    if prim.GetAttribute(attr_name).IsValid():
                        prim.RemoveProperty(attr_name)
                        any_reset = True
            if any_reset:
                reset += 1

        self._edited_prim_paths.clear()
        if self._active_prim_path:
            self._update_pivot_dot()
        return reset

    # ── Exit ─────────────────────────────────────────────────────────

    def exit_transform_dots(self):
        """Remove pivot sphere only (tab switch away from Transform)."""
        self._remove_pivot_dot()

    def exit_transform_mode(self):
        was_active = self._active_prim_path is not None
        self._remove_pivot_dot()
        self._active_prim_path = None
        self._current_translate = None
        self._current_rotate = None
        if was_active:
            print("[usd_edit:transform] Exited transform mode")

    # ── Pivot visualization ──────────────────────────────────────────

    def _show_pivot_dot(self, prim):
        from pxr import Usd, UsdGeom, UsdShade, Vt, Gf

        stage = _get_stage()
        if not stage or not prim or not prim.IsValid():
            return

        self._remove_pivot_dot()
        wx, wy, wz = _world_pivot(prim)

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            UsdGeom.Xform.Define(stage, TRANSFORM_DOTS_ROOT)

            sphere = UsdGeom.Sphere.Define(stage, PROTO_PIVOT_PATH)
            sphere.GetRadiusAttr().Set(metres_to_stage(DOT_RADIUS_M, stage))
            sphere.GetDisplayColorAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*COLOR_PIVOT)]))
            mat = _make_dot_material(stage, MAT_PIVOT_PATH, COLOR_PIVOT)
            UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim()).Bind(mat)

            instancer = UsdGeom.PointInstancer.Define(stage, INSTANCER_PATH)
            instancer.CreatePrototypesRel().SetTargets([PROTO_PIVOT_PATH])
            instancer.GetPositionsAttr().Set(Vt.Vec3fArray([Gf.Vec3f(wx, wy, wz)]))
            instancer.GetProtoIndicesAttr().Set(Vt.IntArray([0]))
            instancer.GetScalesAttr().Set(Vt.Vec3fArray([Gf.Vec3f(1.0, 1.0, 1.0)]))

    def _update_pivot_dot(self):
        from pxr import Usd, UsdGeom, Vt, Gf

        if not self._active_prim_path:
            return

        stage = _get_stage()
        if not stage:
            return

        prim = stage.GetPrimAtPath(self._active_prim_path)
        if not prim or not prim.IsValid():
            self._remove_pivot_dot()
            return

        wx, wy, wz = _world_pivot(prim)
        prim_inst = stage.GetPrimAtPath(INSTANCER_PATH)
        if not prim_inst or not prim_inst.IsValid():
            self._show_pivot_dot(prim)
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            inst = UsdGeom.PointInstancer(prim_inst)
            inst.GetPositionsAttr().Set(Vt.Vec3fArray([Gf.Vec3f(wx, wy, wz)]))

    def _remove_pivot_dot(self):
        from pxr import Usd, UsdGeom, Vt

        stage = _get_stage()
        if not stage:
            return

        try:
            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, Usd.EditTarget(session)):
                root_prim = stage.GetPrimAtPath(TRANSFORM_DOTS_ROOT)
                if root_prim and root_prim.IsValid():
                    UsdGeom.Imageable(root_prim).MakeInvisible()

                prim = stage.GetPrimAtPath(INSTANCER_PATH)
                if prim and prim.IsValid():
                    UsdGeom.Imageable(prim).MakeInvisible()
                    inst = UsdGeom.PointInstancer(prim)
                    inst.GetPositionsAttr().Set(Vt.Vec3fArray())
                    inst.GetProtoIndicesAttr().Set(Vt.IntArray())
                    inst.GetScalesAttr().Set(Vt.Vec3fArray())
                stage.RemovePrim(TRANSFORM_DOTS_ROOT)
        except Exception as e:
            print(f"[usd_edit:transform] pivot dot cleanup error: {e}")

    # ── Helpers ──────────────────────────────────────────────────────

    def _make_result(self, prim_path, prim_name):
        return {
            "primPath": prim_path,
            "primName": prim_name,
            "x": float(self._current_translate[0]),
            "y": float(self._current_translate[1]),
            "z": float(self._current_translate[2]),
            "rotX": float(self._current_rotate[0]),
            "rotY": float(self._current_rotate[1]),
            "rotZ": float(self._current_rotate[2]),
        }
