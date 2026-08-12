"""Per-frame blend tweening between transit poll updates."""

from __future__ import annotations

import math
import os
import time
from typing import Any, Dict, List, Tuple

from .math_utils import lerp_xyz, lerp_yaw_deg, segment_at_alpha


class TransitBlendMixin:
    """GLOBAL_EVENT_UPDATE blend subscription and per-frame pose writes."""

    def _ensure_update_sub(self) -> None:
        if self._update_sub is not None:
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._update_sub = ed.observe_event(
                observer_name="younite.open_data_live_extension/update_blend",
                event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update_frame,
                order=0,
            )
        except Exception as e:
            print(f"[transit_live] blend update subscription failed: {e}")
            self._update_sub = None

    def _stop_update_sub(self) -> None:
        self._update_sub = None
        self._blend.clear()

    def _on_update_frame(self, _event=None) -> None:
        if not self._enabled or not self._blend:
            return
        try:
            self._tick_vehicle_blends()
        except Exception:
            pass

    def _blend_duration_s(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_MOVE_BLEND_SEC", "").strip()
        if raw:
            return max(0.12, float(raw))
        if self._cadence_ema_s is not None:
            return max(0.5, min(30.0, float(self._cadence_ema_s) * 0.98))
        return max(3.0, min(14.0, float(self._interval_s) * 0.92))

    def _yaw_smooth_tau_s(self) -> float:
        raw = (os.environ.get("TRANSIT_LIVE_YAW_SMOOTH_TAU_S") or "").strip()
        if not raw:
            return 0.15
        try:
            v = float(raw)
        except (TypeError, ValueError):
            return 0.15
        return max(0.0, min(2.0, v))

    def _blend_max_jump_cm(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_MOVE_BLEND_MAX_JUMP_CM", "").strip()
        if raw:
            return max(0.0, float(raw))
        return 250_000.0

    def _tick_vehicle_blends(self) -> None:
        if not self._blend:
            return
        from pxr import Gf, Sdf
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        now = time.monotonic()
        last_tick = self._last_tick_monotonic
        self._last_tick_monotonic = now
        tau = self._yaw_smooth_tau_s()
        if tau > 0.0 and last_tick is not None:
            dt = now - last_tick
            if dt <= 0.0 or dt > 0.5:
                yaw_alpha = 1.0
            else:
                yaw_alpha = 1.0 - math.exp(-dt / tau)
        else:
            yaw_alpha = 1.0

        pose_writes: List[Tuple[Dict[str, Any], Tuple[float, float, float], float]] = []
        finished: List[str] = []

        for vid, b in self._blend.items():
            prim_path = self._known_prim_paths.get(vid)
            if not prim_path:
                finished.append(vid)
                continue
            handles = self._ensure_handles(stage, vid, prim_path)
            if handles is None:
                finished.append(vid)
                continue
            poly = b.get("poly")
            cum = b.get("cum")
            y0 = float(b["y0"])
            y1 = float(b["y1"])
            t0 = float(b["t0"])
            dur = max(1e-6, float(b["dur"]))
            u = (now - t0) / dur
            sm = 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)
            if isinstance(poly, list) and isinstance(cum, list) and len(poly) >= 2 and len(cum) >= 2:
                hint = int(b.get("seg_idx", 0))
                seg_i, seg_t = segment_at_alpha(cum, sm, hint)
                b["seg_idx"] = seg_i
                ax, ay, az = poly[seg_i]
                bx, by, bz = poly[seg_i + 1]
                xyz = (
                    ax + seg_t * (bx - ax),
                    ay + seg_t * (by - ay),
                    az + seg_t * (bz - az),
                )
                dxs = bx - ax
                dzs = bz - az
                if dxs * dxs + dzs * dzs < 4.0:
                    y_seg = y1
                else:
                    y_seg = math.degrees(math.atan2(dxs, dzs))
                if sm < 0.06:
                    yaw = lerp_yaw_deg(y0, y_seg, sm / 0.06)
                elif sm < 0.9:
                    yaw = y_seg
                else:
                    mix = (sm - 0.9) / 0.1
                    yaw = lerp_yaw_deg(y_seg, y1, mix)
            else:
                p0 = b.get("p0")
                p1 = b.get("p1")
                if (
                    isinstance(p0, tuple)
                    and isinstance(p1, tuple)
                    and len(p0) == 3
                    and len(p1) == 3
                ):
                    xyz = lerp_xyz(p0, p1, sm)
                    yaw = lerp_yaw_deg(y0, y1, sm)
                else:
                    finished.append(vid)
                    continue
            if yaw_alpha < 1.0:
                prev_yaw = self._smoothed_yaw.get(vid)
                if prev_yaw is None:
                    smoothed = yaw
                else:
                    smoothed = lerp_yaw_deg(prev_yaw, yaw, yaw_alpha)
                self._smoothed_yaw[vid] = smoothed
                yaw_to_write = smoothed
            else:
                self._smoothed_yaw[vid] = yaw
                yaw_to_write = yaw
            pose_writes.append((handles, xyz, yaw_to_write))
            if u >= 1.0:
                finished.append(vid)

        if pose_writes:
            with Sdf.ChangeBlock():
                for handles, xyz, yaw in pose_writes:
                    handles["translate_op"].Set(Gf.Vec3d(*xyz))
                    handles["rotate_op"].Set(yaw)

        for vid in finished:
            self._blend.pop(vid, None)
