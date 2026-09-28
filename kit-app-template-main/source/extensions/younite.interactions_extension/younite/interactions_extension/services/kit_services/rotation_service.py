"""Smooth Y-axis rotation service for interactive prims.

Typical use case: rotate an NPC so it faces the player when clicked. The
service maintains a small queue of in-flight rotations advanced once per
update frame by :meth:`tick`.
"""
from __future__ import annotations

from typing import Tuple


class RotationService:
    """Queue and tick smooth Y-axis rotations on USD prims.

    Operates on whichever Y-rotation op the prim carries:
    ``xformOp:rotateXYZ`` (spawn points / CMS placements) is preferred, with
    ``xformOp:orient`` as a fallback when the prim was authored with a quaternion.

    Writes go to the **session layer**. CMS avatar anchors exist only there; a
    root-layer Set is weaker than the session xform and the mesh never turns.
    """

    def __init__(self) -> None:
        self._active: dict = {}

    @staticmethod
    def _find_yaw_op(prim):
        """Return ``("rotateXYZ"|"orient", attr)`` for the prim's facing op, else ``(None, None)``.

        Prefers ``xformOp:rotateXYZ``; ignores ``:spin`` ops (icon spinners).
        """
        from pxr import UsdGeom

        xf = UsdGeom.Xformable(prim)
        orient_attr = None
        for op in xf.GetOrderedXformOps():
            name = str(op.GetOpName())
            if ":spin" in name.lower():
                continue
            op_type = op.GetOpType()
            if op_type == UsdGeom.XformOp.TypeRotateXYZ:
                attr = prim.GetAttribute(name)
                if attr and attr.IsValid():
                    return ("rotateXYZ", attr)
            elif op_type == UsdGeom.XformOp.TypeOrient and orient_attr is None:
                attr = prim.GetAttribute(name)
                if attr and attr.IsValid():
                    orient_attr = attr
        if orient_attr is not None:
            return ("orient", orient_attr)
        return (None, None)

    @staticmethod
    def _read_yaw_rad(kind: str, attr) -> float:
        import math

        val = attr.Get()
        if val is None:
            return 0.0
        if kind == "orient":
            return 2.0 * math.atan2(float(val.GetImaginary()[1]), float(val.GetReal()))
        # rotateXYZ: Euler degrees, yaw is the Y component.
        return math.radians(float(val[1]))

    @staticmethod
    def _write_yaw_rad(kind: str, attr, angle_rad: float) -> None:
        import math
        from pxr import Gf

        if kind == "orient":
            half = angle_rad / 2.0
            attr.Set(Gf.Quatf(math.cos(half), 0, math.sin(half), 0))
            return
        cur = attr.Get()
        deg = math.degrees(angle_rad)
        if cur is None:
            attr.Set(Gf.Vec3d(0.0, deg, 0.0))
        else:
            # Preserve X/Z and the authored precision (double3 / float3).
            attr.Set(type(cur)(float(cur[0]), deg, float(cur[2])))

    @staticmethod
    def _session_edit(stage):
        from pxr import Usd

        session = stage.GetSessionLayer()
        if session is None:
            return None
        return Usd.EditContext(stage, Usd.EditTarget(session))

    def start_rotation_toward(
        self,
        prim_path: str,
        target_pos: Tuple[float, float, float],
        duration: float = 0.6,
        yaw_offset_deg: float = 0.0,
    ) -> None:
        """Queue a smooth Y-axis rotation of ``prim_path`` toward ``target_pos``.

        Overwrites any in-flight rotation on the same prim.
        """
        try:
            import math
            import time
            import omni.usd
            from pxr import Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                return
            kind, attr = self._find_yaw_op(prim)
            if not kind:
                return

            cache = UsdGeom.XformCache(Usd.TimeCode.Default())
            l2w = cache.GetLocalToWorldTransform(prim)
            prim_pos = l2w.ExtractTranslation()

            start_angle = self._read_yaw_rad(kind, attr)

            dx = float(target_pos[0]) - float(prim_pos[0])
            dz = float(target_pos[2]) - float(prim_pos[2])
            end_angle = math.atan2(dx, dz) + math.radians(float(yaw_offset_deg or 0.0))

            diff = end_angle - start_angle
            while diff > math.pi:
                diff -= 2.0 * math.pi
            while diff < -math.pi:
                diff += 2.0 * math.pi

            self._active[prim_path] = {
                "start_angle": start_angle,
                "diff": diff,
                "start_time": time.time(),
                "duration": duration,
            }
        except Exception:
            pass

    def tick(self) -> None:
        """Advance all queued rotations. Called once per update frame."""
        if not self._active:
            return
        try:
            import time
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            now = time.time()
            done: list = []
            session_edit = self._session_edit(stage)
            if session_edit is None:
                return
            with session_edit:
                for prim_path, r in self._active.items():
                    t = min((now - r["start_time"]) / r["duration"], 1.0)
                    t_ease = t * t * (3.0 - 2.0 * t)
                    angle = r["start_angle"] + r["diff"] * t_ease

                    prim = stage.GetPrimAtPath(prim_path)
                    if prim and prim.IsValid():
                        kind, attr = self._find_yaw_op(prim)
                        if kind:
                            self._write_yaw_rad(kind, attr, angle)
                    if t >= 1.0:
                        done.append(prim_path)

            for p in done:
                self._active.pop(p, None)
        except Exception:
            pass

    def clear(self) -> None:
        """Drop all queued rotations."""
        self._active.clear()
