"""USD vehicle prim pool, handles, and model/cube body authoring."""

from __future__ import annotations

import math
import os
from typing import Any, Dict, List, Optional, Tuple

from .constants import (
    BUS_COLOR,
    BUS_MODEL_RELATIVE_PATH,
    BUS_MODEL_YAW_BIAS_DEG,
    BUS_SCALE_M,
    MODEL_CM_TO_M,
    PAYLOAD_ORCHESTRATOR_SOURCE,
    ROOT,
    TRAM_COLOR,
    TRAM_MODEL_RELATIVE_PATH,
    TRAM_MODEL_SCALE_COMP,
    TRAM_MODEL_YAW_BIAS_DEG,
    TRAM_SCALE_M,
)


class TransitVehicleMixin:
    """Vehicle slot pool and USD prim authoring."""

    def _bearing_to_yaw_deg(self, bearing_deg: float) -> float:
        rad = math.radians(bearing_deg)
        fx = math.sin(rad)
        fz = -math.cos(rad)
        return math.degrees(math.atan2(fx, fz))

    def _resolve_handles_from_prim(self, prim) -> Optional[Dict[str, Any]]:
        from pxr import UsdGeom

        try:
            xf = UsdGeom.Xformable(prim)
            ops = xf.GetOrderedXformOps()
        except Exception:
            return None
        if len(ops) < 2:
            return None
        body_kind = "cube"
        try:
            body = prim.GetStage().GetPrimAtPath(prim.GetPath().AppendChild("body"))
            if body and body.IsValid() and body.GetTypeName() != "Cube":
                body_kind = "model"
        except Exception:
            pass
        return {
            "translate_op": ops[0],
            "rotate_op": ops[1],
            "scale_op": ops[2] if len(ops) >= 3 else None,
            "body_kind": body_kind,
        }

    def _ensure_handles(
        self, stage, vid: str, prim_path: str
    ) -> Optional[Dict[str, Any]]:
        h = self._vehicle_handles.get(vid)
        if h is not None:
            return h
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return None
        h = self._resolve_handles_from_prim(prim)
        if h is not None:
            self._vehicle_handles[vid] = h
        return h

    def _read_pose_from_handles(
        self, handles: Dict[str, Any]
    ) -> Optional[Tuple[float, float, float, float]]:
        try:
            tr = handles["translate_op"].Get()
            if tr is None:
                return None
            x, y, z = float(tr[0]), float(tr[1]), float(tr[2])
            rv = handles["rotate_op"].Get()
            yaw = float(rv) if rv is not None else 0.0
            return (x, y, z, yaw)
        except Exception:
            return None

    def _write_pose(
        self,
        handles: Dict[str, Any],
        xyz: Tuple[float, float, float],
        yaw: float,
    ) -> None:
        from pxr import Gf

        handles["translate_op"].Set(Gf.Vec3d(*xyz))
        handles["rotate_op"].Set(yaw)

    def _resolve_model_asset_path(
        self, stage, env_var_name: str, default_relative_path: str
    ) -> Optional[str]:
        raw = (os.environ.get(env_var_name) or "").strip()
        if raw.lower() in {"0", "off", "false", "none", "cube"}:
            return None
        candidates: List[str] = []
        scene_dir: Optional[str] = None
        try:
            real = stage.GetRootLayer().realPath
            if real:
                scene_dir = os.path.dirname(real)
        except Exception:
            scene_dir = None
        if raw:
            if os.path.isabs(raw):
                candidates.append(raw)
            elif scene_dir:
                candidates.append(os.path.normpath(os.path.join(scene_dir, raw)))
                candidates.append(os.path.normpath(os.path.join(scene_dir, "..", raw)))
        if scene_dir:
            candidates.append(
                os.path.normpath(os.path.join(scene_dir, default_relative_path))
            )
            candidates.append(
                os.path.normpath(os.path.join(scene_dir, "..", default_relative_path))
            )
        for c in candidates:
            try:
                if os.path.isfile(c):
                    return c
            except Exception:
                continue
        return None

    def _resolve_bus_asset_path(self, stage) -> Optional[str]:
        return self._resolve_model_asset_path(
            stage=stage,
            env_var_name="TRANSIT_LIVE_BUS_USD_PATH",
            default_relative_path=BUS_MODEL_RELATIVE_PATH,
        )

    def _resolve_tram_asset_path(self, stage) -> Optional[str]:
        return self._resolve_model_asset_path(
            stage=stage,
            env_var_name="TRANSIT_LIVE_TRAM_USD_PATH",
            default_relative_path=TRAM_MODEL_RELATIVE_PATH,
        )

    def _acquire_slot_for_new_vehicle(
        self,
        stage,
        vid: str,
        xyz: Tuple[float, float, float],
        yaw: float,
        scale_m: Tuple[float, float, float],
        color: Tuple[float, float, float],
        is_tram: bool = False,
    ) -> str:
        from pxr import Gf, UsdGeom
        from younite.payload_orchestrator_core_extension import show

        while self._free_slots:
            slot_path = self._free_slots.pop()
            handles = self._ensure_handles(stage, vid, slot_path)
            if handles is None:
                continue
            if handles.get("body_kind") != "model":
                try:
                    handles["scale_op"].Set(Gf.Vec3f(*scale_m))
                except Exception:
                    pass
                cube_prim = stage.GetPrimAtPath(f"{slot_path}/body")
                if cube_prim and cube_prim.IsValid():
                    try:
                        UsdGeom.Cube(cube_prim).GetDisplayColorAttr().Set(
                            [Gf.Vec3f(*color)]
                        )
                    except Exception:
                        pass
            self._write_pose(handles, xyz, yaw)
            try:
                show(slot_path, source=PAYLOAD_ORCHESTRATOR_SOURCE)
            except Exception:
                pass
            self._vehicle_handles[vid] = handles
            self._known_prim_paths[vid] = slot_path
            return slot_path

        self._slot_counter += 1
        slot_path = f"{ROOT}/v_{self._slot_counter:05d}"
        handles = self._create_vehicle_prim(
            stage, slot_path, xyz, yaw, scale_m, color, is_tram=is_tram
        )
        self._vehicle_handles[vid] = handles
        self._known_prim_paths[vid] = slot_path
        return slot_path

    def _create_vehicle_prim(
        self,
        stage,
        prim_path: str,
        xyz: Tuple[float, float, float],
        yaw: float,
        scale_m: Tuple[float, float, float],
        color: Tuple[float, float, float],
        is_tram: bool = False,
    ) -> Dict[str, Any]:
        from pxr import Gf, Sdf, UsdGeom

        x, y, z = xyz
        sx, sy, sz = scale_m
        xform = UsdGeom.Xform.Define(stage, prim_path)
        xf = UsdGeom.Xformable(xform)
        xf.ClearXformOpOrder()
        translate_op = xf.AddTranslateOp(precision=UsdGeom.XformOp.PrecisionDouble)
        rotate_op = xf.AddRotateYOp(precision=UsdGeom.XformOp.PrecisionDouble)
        scale_op = xf.AddScaleOp(precision=UsdGeom.XformOp.PrecisionFloat)
        translate_op.Set(Gf.Vec3d(x, y, z))
        rotate_op.Set(yaw)

        asset_path = (
            self._resolve_tram_asset_path(stage)
            if is_tram
            else self._resolve_bus_asset_path(stage)
        )
        model_yaw_bias = TRAM_MODEL_YAW_BIAS_DEG if is_tram else BUS_MODEL_YAW_BIAS_DEG
        model_kind = "tram" if is_tram else "bus"
        body_path = f"{prim_path}/body"

        if asset_path:
            scale_op.Set(Gf.Vec3f(1.0, 1.0, 1.0))
            body_xform = UsdGeom.Xform.Define(stage, body_path)
            body_xf = UsdGeom.Xformable(body_xform)
            body_xf.ClearXformOpOrder()
            body_xf.AddRotateYOp(precision=UsdGeom.XformOp.PrecisionDouble).Set(
                model_yaw_bias
            )
            if is_tram:
                body_xf.AddScaleOp(precision=UsdGeom.XformOp.PrecisionFloat).Set(
                    Gf.Vec3f(*TRAM_MODEL_SCALE_COMP)
                )
            body_xf.AddScaleOp(
                UsdGeom.XformOp.PrecisionDouble, opSuffix="unitsResolve"
            ).Set(Gf.Vec3d(MODEL_CM_TO_M, MODEL_CM_TO_M, MODEL_CM_TO_M))
            try:
                body_xform.GetPrim().GetReferences().AddReference(
                    Sdf.Reference(assetPath=asset_path)
                )
            except Exception as exc:
                print(
                    f"[transit_live] {model_kind} asset reference failed ({exc!r}); "
                    "falling back to cube body."
                )
                stage.RemovePrim(body_path)
                asset_path = None

        if not asset_path:
            scale_op.Set(Gf.Vec3f(sx, sy, sz))
            cube = UsdGeom.Cube.Define(stage, body_path)
            cube.CreateSizeAttr(1.0)
            cube.GetDisplayColorAttr().Set([Gf.Vec3f(*color)])

        return {
            "translate_op": translate_op,
            "rotate_op": rotate_op,
            "scale_op": scale_op,
            "body_kind": "model" if asset_path else "cube",
        }

    def _clear_stage_vehicles(self):
        self._stop_update_sub()
        self._prev_target_xz.clear()
        self._last_yaw.clear()
        try:
            import omni.usd
            from younite.payload_orchestrator_core_extension import hide

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            root = stage.GetPrimAtPath(ROOT)
            if root and root.IsValid():
                for child in root.GetChildren():
                    try:
                        p = str(child.GetPath())
                        stage.RemovePrim(p)
                    except Exception:
                        pass
            hide(ROOT, source=PAYLOAD_ORCHESTRATOR_SOURCE)
        except Exception:
            pass
        self._known_prim_paths.clear()
        self._vehicle_handles.clear()
        self._smoothed_yaw.clear()
        self._free_slots.clear()
        self._last_tick_monotonic = None
        self._last_vehicle_count = 0
        self._last_vehicle_dev_list = []
        self._last_apply_monotonic = None
        self._cadence_ema_s = None
