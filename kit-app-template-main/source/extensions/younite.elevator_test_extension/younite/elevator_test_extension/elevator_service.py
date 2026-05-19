"""Smooth eased elevator motion on a translate axis (Composer authoring)."""

from typing import Optional, Tuple

_AXIS_INDEX = {"x": 0, "y": 1, "z": 2}
_POS_EPS = 1e-4


def _ease_in_out_cubic(t: float) -> float:
    """Slow start and slow stop (realistic elevator S-curve)."""
    t = max(0.0, min(1.0, float(t)))
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - pow(-2.0 * t + 2.0, 3.0) / 2.0


class ElevatorService:
    def __init__(
        self,
        prim_path: str = "/World/elevator_edit/elevator_car",
        travel_axis: str = "z",
        floor_low: float = -1.26736,
        floor_high: float = 1.74,
        travel_duration_sec: float = 2.5,
        min_travel_duration_sec: float = 0.35,
    ):
        self._prim_path = prim_path
        axis = str(travel_axis or "z").lower()
        if axis not in _AXIS_INDEX:
            axis = "z"
        self._axis = axis
        self._axis_index = _AXIS_INDEX[axis]
        self._floor_low = float(floor_low)
        self._floor_high = float(floor_high)
        if self._floor_high < self._floor_low:
            self._floor_low, self._floor_high = self._floor_high, self._floor_low
        self._step = self._floor_high - self._floor_low
        self._travel_duration_sec = max(0.1, float(travel_duration_sec))
        self._min_travel_duration_sec = max(0.05, float(min_travel_duration_sec))
        self._anim = None

    @property
    def prim_path(self) -> str:
        return self._prim_path

    @property
    def travel_axis(self) -> str:
        return self._axis

    @property
    def step(self) -> float:
        return self._step

    @property
    def step_y(self) -> float:
        """Backward-compatible alias (panel used ``step_y`` for the old cube)."""
        return self._step

    @step_y.setter
    def step_y(self, value: float) -> None:
        self._step = max(0.01, float(value))

    @property
    def is_moving(self) -> bool:
        return self._anim is not None

    def reset_animation(self) -> None:
        self._anim = None

    def _get_stage(self):
        import omni.usd

        ctx = omni.usd.get_context()
        if not ctx:
            return None
        return ctx.get_stage()

    def _get_translate_op(self, prim):
        from pxr import UsdGeom

        xformable = UsdGeom.Xformable(prim)
        if not xformable:
            return None
        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
                return op
        return None

    def _read_translate(self) -> Tuple[Optional[object], Optional[str]]:
        from pxr import Gf

        stage = self._get_stage()
        if not stage:
            return None, "no stage"

        prim = stage.GetPrimAtPath(self._prim_path)
        if not prim or not prim.IsValid():
            return None, f"prim not found: {self._prim_path}"

        op = self._get_translate_op(prim)
        if not op:
            return None, "prim has no xformOp:translate"

        val = op.Get()
        if val is None:
            val = Gf.Vec3d(0, 0, 0)
        return val, None

    def _axis_value(self, translate) -> float:
        return float(translate[self._axis_index])

    def _duration_for_distance(self, distance: float) -> float:
        if self._step <= 0:
            return self._travel_duration_sec
        scale = abs(distance) / self._step
        return max(
            self._min_travel_duration_sec,
            self._travel_duration_sec * scale,
        )

    def _apply_translate(self, translate) -> Optional[str]:
        from pxr import Usd, UsdGeom

        stage = self._get_stage()
        if not stage:
            return "no stage"

        prim = stage.GetPrimAtPath(self._prim_path)
        if not prim or not prim.IsValid():
            return f"prim not found: {self._prim_path}"

        xformable = UsdGeom.Xformable(prim)
        if not xformable:
            return "prim is not transformable"

        op = self._get_translate_op(prim)
        with Usd.EditContext(stage, stage.GetEditTarget()):
            if op:
                op.Set(translate)
            else:
                xformable.AddTranslateOp().Set(translate)
        return None

    def _current_animated_pos(self) -> Optional[float]:
        if not self._anim:
            translate, err = self._read_translate()
            if err:
                return None
            return self._axis_value(translate)

        anim = self._anim
        t = anim["elapsed"] / anim["duration"] if anim["duration"] > 0 else 1.0
        u = _ease_in_out_cubic(t)
        return anim["start"] + (anim["end"] - anim["start"]) * u

    def get_state(self) -> dict:
        translate, err = self._read_translate()
        if err:
            return {"error": err}

        pos = self._current_animated_pos()
        if pos is None:
            pos = self._axis_value(translate)

        state = {
            "primPath": self._prim_path,
            "travelAxis": self._axis.upper(),
            "x": float(translate[0]),
            "y": float(translate[1]),
            "z": float(translate[2]),
            "position": float(pos),
            "step": self._step,
            "stepY": self._step,
            "floorLow": self._floor_low,
            "floorHigh": self._floor_high,
            "moving": self.is_moving,
        }
        if self._anim:
            state["targetPosition"] = float(self._anim["end"])
            state["targetY"] = float(self._anim["end"])
        floor = self.get_current_floor()
        if floor is not None:
            state["currentFloor"] = floor
        return state

    def get_current_floor(self) -> Optional[int]:
        """0 = lower stop, 1 = upper stop (nearest travel-axis stop)."""
        translate, err = self._read_translate()
        if err:
            return None
        pos = self._current_animated_pos()
        if pos is None:
            pos = self._axis_value(translate)
        pos = float(pos)
        d_low = abs(pos - self._floor_low)
        d_high = abs(pos - self._floor_high)
        # Between floors (cab moving): still pick nearest for door sync.
        if d_low <= d_high:
            return 0
        return 1

    def _target_floor(self, direction: int) -> float:
        """Snap to the configured lower or upper floor Z."""
        return self._floor_high if direction > 0 else self._floor_low

    def _at_floor_limit(self, start: float, direction: int) -> bool:
        if direction > 0:
            return start >= self._floor_high - _POS_EPS
        return start <= self._floor_low + _POS_EPS

    def request_move(self, direction: int) -> dict:
        """Move between the two configured floor heights (eased)."""
        if direction not in (-1, 1):
            return {"error": "direction must be -1 or 1"}

        if self._anim:
            start = self._current_animated_pos()
        else:
            translate, err = self._read_translate()
            if err:
                return {"error": err}
            start = self._axis_value(translate)

        if start is None:
            return {"error": "cannot read elevator position"}

        if self._at_floor_limit(start, direction):
            return {"error": "at travel limit"}

        new_end = self._target_floor(direction)
        if abs(new_end - start) < _POS_EPS:
            return {"error": "at travel limit"}

        self._begin_animation(start, new_end)
        return self.get_state()

    def _begin_animation(self, start: float, end: float) -> None:
        distance = abs(end - start)
        self._anim = {
            "start": float(start),
            "end": float(end),
            "elapsed": 0.0,
            "duration": self._duration_for_distance(distance),
        }
        self._write_axis_pos(start)

    def _write_axis_pos(self, pos: float) -> Optional[str]:
        from pxr import Gf

        translate, err = self._read_translate()
        if err:
            return err
        components = [float(translate[0]), float(translate[1]), float(translate[2])]
        components[self._axis_index] = float(pos)
        return self._apply_translate(Gf.Vec3d(*components))

    def update(self, dt: float) -> bool:
        """Advance animation; returns True when the displayed position changed."""
        if not self._anim:
            return False

        anim = self._anim
        anim["elapsed"] += max(0.0, float(dt))
        duration = anim["duration"]
        if duration <= 0:
            err = self._write_axis_pos(anim["end"])
            self._anim = None
            return err is None

        t = anim["elapsed"] / duration
        if t >= 1.0:
            err = self._write_axis_pos(anim["end"])
            self._anim = None
            return err is None

        pos = anim["start"] + (anim["end"] - anim["start"]) * _ease_in_out_cubic(t)
        err = self._write_axis_pos(pos)
        return err is None

    def move(self, direction: int) -> dict:
        """Backward-compatible alias for ``request_move``."""
        return self.request_move(direction)
