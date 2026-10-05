"""
Session-only location probe for CMS coordinate picking.

Creates a temporary Xform + visual dot + yellow facing arrow on the session
layer. Nothing is written to scene sublayers; ``exit_mode()`` removes all
session opinions.
"""

from .edit_layer_manager import _get_stage
from .placement_helpers import (
    build_placement_clipboard_json,
    clear_facing_direction_line,
    make_dot_material,
    read_local_xform_ops,
    show_facing_direction_line,
)
from .stage_units import metres_to_stage

PROBE_PATH = "/World/CopyLocationCoordinatesProbe"
DOT_PATH = f"{PROBE_PATH}/Dot"
DIRECTION_LINE_PATH = "/World/CopyLocationCoordinatesDirectionLine"
DOT_RADIUS_M = 0.06
DOT_COLOR = (0.3, 0.85, 1.0)


class CopyLocationCoordinatesService:
    def __init__(self):
        self._armed = False
        self._placed = False

    @property
    def is_armed(self) -> bool:
        return self._armed

    def arm_placement(self):
        self._armed = True
        print("[copy_location_coordinates] Armed — click scene to place probe")

    def disarm(self):
        self._armed = False

    def place_at(self, wx: float, wy: float, wz: float) -> dict:
        from pxr import Usd, UsdGeom, Gf

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            world_prim = stage.GetPrimAtPath("/World")
            if not world_prim or not world_prim.IsValid():
                world_prim = stage.OverridePrim("/World")

            prim = stage.GetPrimAtPath(PROBE_PATH)
            if prim and prim.IsValid():
                xformable = UsdGeom.Xformable(prim)
                for op in xformable.GetOrderedXformOps():
                    if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                        op.Set(Gf.Vec3d(wx, wy, wz))
                        break
                else:
                    xformable.AddTranslateOp().Set(Gf.Vec3d(wx, wy, wz))
            else:
                xform = UsdGeom.Xform.Define(stage, PROBE_PATH)
                xform.AddTranslateOp().Set(Gf.Vec3d(wx, wy, wz))
                xform.AddRotateXYZOp().Set(Gf.Vec3d(0, 0, 0))
                xform.AddScaleOp().Set(Gf.Vec3d(1, 1, 1))

        self._placed = True
        self.disarm()
        self._ensure_dot()
        self._refresh_direction_line()

        print(f"[copy_location_coordinates] Placed probe at ({wx:.1f}, {wy:.1f}, {wz:.1f})")
        return self._probe_response()

    def nudge_translate(self, dx: float, dy: float, dz: float) -> dict:
        from pxr import Usd, UsdGeom, Gf

        if not self._placed:
            return {"error": "no probe placed"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(PROBE_PATH)
        if not prim or not prim.IsValid():
            return {"error": "probe prim gone"}

        xformable = UsdGeom.Xformable(prim)
        current = Gf.Vec3d(0, 0, 0)
        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                val = op.Get()
                if val is not None:
                    current = Gf.Vec3d(val)
                break

        new_pos = current + Gf.Vec3d(dx, dy, dz)

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            attr = prim.GetAttribute("xformOp:translate")
            if attr and attr.IsValid():
                attr.Set(new_pos)
            else:
                UsdGeom.Xformable(prim).AddTranslateOp().Set(new_pos)

        self._ensure_dot()
        self._refresh_direction_line()
        return self._probe_response()

    def nudge_rotate(self, dx: float, dy: float, dz: float) -> dict:
        from pxr import Usd, UsdGeom, Gf

        if not self._placed:
            return {"error": "no probe placed"}

        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}

        prim = stage.GetPrimAtPath(PROBE_PATH)
        if not prim or not prim.IsValid():
            return {"error": "probe prim gone"}

        xformable = UsdGeom.Xformable(prim)
        current = Gf.Vec3d(0, 0, 0)
        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
                val = op.Get()
                if val is not None:
                    current = Gf.Vec3d(val)
                break

        new_rot = current + Gf.Vec3d(dx, dy, dz)

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            attr = prim.GetAttribute("xformOp:rotateXYZ")
            if attr and attr.IsValid():
                attr.Set(new_rot)
            else:
                UsdGeom.Xformable(prim).AddRotateXYZOp().Set(new_rot)

        self._refresh_direction_line()
        return self._probe_response()

    def get_world_transform_json(self, include_full_diagnostic: bool = False) -> dict:
        if not self._placed:
            return {"error": "Place a probe on the ground first."}

        stage = _get_stage()
        if not stage:
            return {"error": "No USD stage"}

        prim = stage.GetPrimAtPath(PROBE_PATH)
        if not prim or not prim.IsValid():
            return {"error": "Probe prim is not valid"}

        local = read_local_xform_ops(prim)
        return build_placement_clipboard_json(
            prim,
            include_full_diagnostic=include_full_diagnostic,
            panel_local=local,
            panel_rotation_fallback=(local["rotX"], local["rotY"], local["rotZ"]),
            essential_note_suffix=(
                " Yellow arrow shows facing direction. Session-only probe."
            ),
            geo_error_context="probe position",
            geo_wgs84_stage_height=True,
        )

    def exit_mode(self):
        stage = _get_stage()
        if stage:
            clear_facing_direction_line(stage, DIRECTION_LINE_PATH)
        self._remove_probe()
        self._armed = False
        self._placed = False
        print("[copy_location_coordinates] Exited — session probe removed")

    def _probe_response(self) -> dict:
        stage = _get_stage()
        if not stage:
            return {"error": "no stage"}
        prim = stage.GetPrimAtPath(PROBE_PATH)
        if not prim or not prim.IsValid():
            return {"error": "probe prim gone"}
        data = read_local_xform_ops(prim)
        return {
            "primPath": PROBE_PATH,
            "x": data["x"],
            "y": data["y"],
            "z": data["z"],
            "rotX": data["rotX"],
            "rotY": data["rotY"],
            "rotZ": data["rotZ"],
        }

    def _ensure_dot(self):
        from pxr import Usd, UsdGeom, UsdShade, Vt, Gf

        stage = _get_stage()
        if not stage:
            return

        prim = stage.GetPrimAtPath(PROBE_PATH)
        if not prim or not prim.IsValid():
            return

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            sphere = UsdGeom.Sphere.Define(stage, DOT_PATH)
            sphere.GetRadiusAttr().Set(metres_to_stage(DOT_RADIUS_M, stage))
            sphere.GetDisplayColorAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*DOT_COLOR)]))
            mat_path = f"{DOT_PATH}/Mat"
            mat = make_dot_material(stage, mat_path, DOT_COLOR)
            UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim()).Bind(mat)

            dot_xform = UsdGeom.Xformable(sphere.GetPrim())
            for op in dot_xform.GetOrderedXformOps():
                if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                    op.Set(Gf.Vec3d(0, 0, 0))
                    return
            dot_xform.AddTranslateOp().Set(Gf.Vec3d(0, 0, 0))

    def _refresh_direction_line(self):
        stage = _get_stage()
        if not stage:
            return
        prim = stage.GetPrimAtPath(PROBE_PATH)
        show_facing_direction_line(stage, DIRECTION_LINE_PATH, prim)

    def _remove_probe(self):
        from pxr import Usd, UsdGeom

        stage = _get_stage()
        if not stage:
            return

        try:
            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, Usd.EditTarget(session)):
                for path in (PROBE_PATH, DIRECTION_LINE_PATH):
                    prim = stage.GetPrimAtPath(path)
                    if prim and prim.IsValid():
                        UsdGeom.Imageable(prim).MakeInvisible()
                stage.RemovePrim(PROBE_PATH)
                stage.RemovePrim(DIRECTION_LINE_PATH)
        except Exception as exc:
            print(f"[copy_location_coordinates] cleanup error: {exc}")
