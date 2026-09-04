"""Session-layer PointInstancer dots for marker visualization."""

from ..edit_layer_manager import _get_stage
from ..placement_helpers import make_dot_material
from ..stage_units import metres_to_stage
from .constants import (
    COLOR_NORMAL,
    COLOR_SELECTED,
    DOT_RADIUS_NORMAL_M,
    DOT_RADIUS_SELECTED_M,
    INSTANCER_PATH,
    MARKER_DOTS_ROOT,
    MATERIAL_NORMAL_PATH,
    MATERIAL_SELECTED_PATH,
    PROTO_NORMAL_PATH,
    PROTO_SELECTED_PATH,
)


class MarkerDotVisualizer:
    """Green/red sphere dots at marker world positions on the session layer."""

    def create(self, markers: list, selected_index) -> None:
        from pxr import Usd, UsdGeom, UsdShade, Vt, Gf

        stage = _get_stage()
        if not stage:
            return

        self.remove()

        if not markers:
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            UsdGeom.Xform.Define(stage, MARKER_DOTS_ROOT)

            sphere_normal = UsdGeom.Sphere.Define(stage, PROTO_NORMAL_PATH)
            sphere_normal.GetRadiusAttr().Set(metres_to_stage(DOT_RADIUS_NORMAL_M, stage))
            sphere_normal.GetDisplayColorAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*COLOR_NORMAL)]))
            mat_normal = make_dot_material(stage, MATERIAL_NORMAL_PATH, COLOR_NORMAL)
            UsdShade.MaterialBindingAPI.Apply(sphere_normal.GetPrim()).Bind(mat_normal)

            sphere_selected = UsdGeom.Sphere.Define(stage, PROTO_SELECTED_PATH)
            sphere_selected.GetRadiusAttr().Set(metres_to_stage(DOT_RADIUS_SELECTED_M, stage))
            sphere_selected.GetDisplayColorAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*COLOR_SELECTED)]))
            mat_selected = make_dot_material(stage, MATERIAL_SELECTED_PATH, COLOR_SELECTED)
            UsdShade.MaterialBindingAPI.Apply(sphere_selected.GetPrim()).Bind(mat_selected)

            instancer = UsdGeom.PointInstancer.Define(stage, INSTANCER_PATH)
            instancer.CreatePrototypesRel().SetTargets([PROTO_NORMAL_PATH, PROTO_SELECTED_PATH])

            positions = Vt.Vec3fArray([
                Gf.Vec3f(float(m["x"]), float(m["y"]), float(m["z"]))
                for m in markers
            ])
            indices = Vt.IntArray([0] * len(markers))
            if selected_index is not None and 0 <= selected_index < len(markers):
                indices[selected_index] = 1
            scales = Vt.Vec3fArray([Gf.Vec3f(1, 1, 1)] * len(markers))

            instancer.GetPositionsAttr().Set(positions)
            instancer.GetProtoIndicesAttr().Set(indices)
            instancer.GetScalesAttr().Set(scales)

    def remove(self) -> None:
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

    def update_highlight(self, markers: list, selected_idx: int) -> None:
        from pxr import Usd, UsdGeom, Vt

        stage = _get_stage()
        if not stage or not markers:
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            prim = stage.GetPrimAtPath(INSTANCER_PATH)
            if not prim or not prim.IsValid():
                return
            inst = UsdGeom.PointInstancer(prim)
            indices = [0] * len(markers)
            if 0 <= selected_idx < len(indices):
                indices[selected_idx] = 1
            inst.GetProtoIndicesAttr().Set(Vt.IntArray(indices))

    def update_positions(self, markers: list) -> None:
        from pxr import Usd, UsdGeom, Vt, Gf

        stage = _get_stage()
        if not stage or not markers:
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            prim = stage.GetPrimAtPath(INSTANCER_PATH)
            if not prim or not prim.IsValid():
                return
            inst = UsdGeom.PointInstancer(prim)
            positions = Vt.Vec3fArray([
                Gf.Vec3f(float(m["x"]), float(m["y"]), float(m["z"]))
                for m in markers
            ])
            inst.GetPositionsAttr().Set(positions)
