from __future__ import annotations

import math
from typing import Any, Callable, List, Optional, Tuple

from .ease_helpers import smootherstep01

Vec3 = Tuple[float, float, float]

# Fixed step per nudge swipe (stage units ≈ cm).
STEP_CM = 15.0
SLIDE_DURATION_S = 0.22
NAVMESH_TOLERANCE_CM = 50.0
NUDGE_SNAP_TOLERANCE_CM = 22.0
_SEGMENT_SAMPLE_SPACING_CM = 50.0


class PositionNudgeHandler:
    """
    Idle point-and-click fine position adjust: small forward/back steps along
    the live camera look axis (XZ), snapped and validated on the active NavMesh.
    Each step eases smoothly; chained nudges retarget from the current slide pose.
    """

    def __init__(
        self,
        *,
        get_stage: Callable[[], Any],
        get_player_path: Callable[[], str],
        get_camera_path: Callable[[], Optional[str]],
        get_auto_mover: Callable[[], Any],
        get_view_type: Callable[[], str],
        get_movement_mode: Callable[[], str],
        step_cm: float = STEP_CM,
    ):
        self._get_stage = get_stage
        self._get_player_path = get_player_path
        self._get_camera_path = get_camera_path
        self._get_auto_mover = get_auto_mover
        self._get_view_type = get_view_type
        self._get_movement_mode = get_movement_mode
        self._step_cm = float(step_cm)
        self._subs: List[object] = []
        self._slide_active = False
        self._slide_start: Vec3 = (0.0, 0.0, 0.0)
        self._slide_end: Vec3 = (0.0, 0.0, 0.0)
        self._slide_elapsed = 0.0
        self._slide_duration = float(SLIDE_DURATION_S)
        self._player_tr_op = None

    def is_sliding(self) -> bool:
        return bool(self._slide_active)

    def start(self) -> None:
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _register_alias(name: str) -> None:
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(name),
                        name,
                    )
                except Exception:
                    pass

            _register_alias("playerPositionNudge")

            def _on_nudge(evt):
                try:
                    from younite.messaging_core_extension.message_utils import normalize_event_payload

                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    direction = int(payload.get("direction", 0))
                    self._apply_nudge(direction)
                except Exception:
                    pass

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.usd_viewer_player_core_extension/playerPositionNudge",
                    event_name="playerPositionNudge",
                    on_event=_on_nudge,
                    order=0,
                )
            )
        except Exception as e:
            print(f"[player_core] playerPositionNudge subscription failed: {e}")
            self._subs = []

    def stop(self) -> None:
        self._subs = []
        self._slide_active = False
        self._player_tr_op = None

    def tick(self, dt: float) -> None:
        if not self._slide_active or self._player_tr_op is None:
            return
        try:
            from pxr import Gf

            dt = max(float(dt or 0.0), 1.0 / 240.0)
            self._slide_elapsed += dt
            t_raw = min(1.0, self._slide_elapsed / max(self._slide_duration, 1e-6))
            t = smootherstep01(t_raw)
            sx, sy, sz = self._slide_start
            ex, ey, ez = self._slide_end
            pos = Gf.Vec3d(
                sx + (ex - sx) * t,
                sy + (ey - sy) * t,
                sz + (ez - sz) * t,
            )
            self._player_tr_op.Set(pos)
            if t_raw >= 1.0 - 1e-6:
                self._player_tr_op.Set(Gf.Vec3d(ex, ey, ez))
                self._slide_active = False
        except Exception:
            self._slide_active = False

    def _active_navmesh(self):
        try:
            from younite.navmesh_route_extension.navmesh_route_bridge import (
                get_navmesh_mode_cache_for_dev,
            )

            cache = get_navmesh_mode_cache_for_dev()
            if cache is not None:
                nm = cache.get_active_navmesh()
                if nm is not None:
                    return nm
        except Exception:
            pass
        try:
            import omni.anim.navigation.core as nav_mod

            inav = nav_mod.acquire_interface()
            return inav.get_navmesh() if inav else None
        except Exception:
            return None

    def _nearest_navmesh_point(self, pos: Vec3) -> Optional[Vec3]:
        navmesh = self._active_navmesh()
        if navmesh is None:
            return None
        try:
            import carb

            result = navmesh.query_closest_point(
                target=carb.Float3(float(pos[0]), float(pos[1]), float(pos[2]))
            )
            if result is None:
                return None
            cp, _ = result
            return (float(cp.x), float(cp.y), float(cp.z))
        except Exception:
            return None

    def _is_segment_on_navmesh(self, a: Vec3, b: Vec3) -> bool:
        navmesh = self._active_navmesh()
        if navmesh is None:
            return False

        import carb

        dx = b[0] - a[0]
        dz = b[2] - a[2]
        length_xz = math.sqrt(dx * dx + dz * dz)
        if length_xz <= _SEGMENT_SAMPLE_SPACING_CM:
            return True

        steps = max(2, int(length_xz / _SEGMENT_SAMPLE_SPACING_CM))
        tol2 = NAVMESH_TOLERANCE_CM * NAVMESH_TOLERANCE_CM
        for i in range(1, steps):
            t = i / float(steps)
            sx = a[0] + dx * t
            sy = a[1] + (b[1] - a[1]) * t
            sz = a[2] + dz * t
            try:
                result = navmesh.query_closest_point(target=carb.Float3(sx, sy, sz))
            except Exception:
                return True
            if result is None:
                return False
            cp, _ = result
            cdx = float(cp.x) - sx
            cdz = float(cp.z) - sz
            if (cdx * cdx + cdz * cdz) > tol2:
                return False
        return True

    def _can_nudge(self) -> bool:
        try:
            if str(self._get_movement_mode() or "") != "pointClick":
                return False
        except Exception:
            return False
        try:
            if str(self._get_view_type() or "") != "firstPerson":
                return False
        except Exception:
            return False
        try:
            am = self._get_auto_mover()
            if am is None:
                return True
            if hasattr(am, "should_block_manual_input") and am.should_block_manual_input():
                return False
            if hasattr(am, "is_active") and am.is_active():
                return False
        except Exception:
            return False
        return True

    def _slide_blend_t(self) -> float:
        if not self._slide_active:
            return 1.0
        t_raw = min(1.0, self._slide_elapsed / max(self._slide_duration, 1e-6))
        return smootherstep01(t_raw)

    def _current_player_pos(self, stage, player_prim) -> Optional[Vec3]:
        if self._slide_active:
            t = self._slide_blend_t()
            sx, sy, sz = self._slide_start
            ex, ey, ez = self._slide_end
            return (
                sx + (ex - sx) * t,
                sy + (ey - sy) * t,
                sz + (ez - sz) * t,
            )
        try:
            from pxr import Gf, Usd, UsdGeom

            xf = UsdGeom.Xformable(player_prim)
            m = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            pos = (
                m.ExtractTranslation()
                if hasattr(m, "ExtractTranslation")
                else Gf.Vec3d(m[3][0], m[3][1], m[3][2])
            )
            return (float(pos[0]), float(pos[1]), float(pos[2]))
        except Exception:
            return None

    @staticmethod
    def _camera_forward_xz(stage, camera_path: str) -> Optional[Tuple[float, float]]:
        """World XZ unit forward from the live first-person camera (-Z look axis)."""
        try:
            from pxr import Gf, Usd, UsdGeom

            cam_prim = stage.GetPrimAtPath(str(camera_path))
            if not (cam_prim and cam_prim.IsValid()):
                return None
            cam_xf = UsdGeom.Xformable(cam_prim)
            world_xf = cam_xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            forward = world_xf.TransformDir(Gf.Vec3d(0.0, 0.0, -1.0))
            fx, fz = float(forward[0]), float(forward[2])
            mag = math.hypot(fx, fz)
            if mag < 1e-6:
                return None
            return fx / mag, fz / mag
        except Exception:
            return None

    def _begin_slide(self, start: Vec3, end: Vec3, tr_op) -> None:
        from pxr import Gf

        self._slide_start = start
        self._slide_end = end
        self._slide_elapsed = 0.0
        self._slide_active = True
        self._player_tr_op = tr_op
        tr_op.Set(Gf.Vec3d(float(start[0]), float(start[1]), float(start[2])))

    def _apply_nudge(self, direction: int) -> bool:
        if direction not in (1, -1):
            return False
        if not self._can_nudge():
            return False

        try:
            stage = self._get_stage()
            if not stage:
                return False

            from pxr import UsdGeom

            player_path = self._get_player_path() or "/World/PlayerCharacter"
            player_prim = stage.GetPrimAtPath(str(player_path))
            if not (player_prim and player_prim.IsValid()):
                return False

            xf = UsdGeom.Xformable(player_prim)
            cur = self._current_player_pos(stage, player_prim)
            if cur is None:
                return False

            start_snap = self._nearest_navmesh_point(cur)
            if start_snap is None:
                return False

            cam_path = self._get_camera_path()
            if not cam_path:
                return False
            forward_xz = self._camera_forward_xz(stage, cam_path)
            if forward_xz is None:
                return False
            fwd_x, fwd_z = forward_xz

            step = self._step_cm * float(direction)
            target_x = cur[0] + fwd_x * step
            target_z = cur[2] + fwd_z * step

            snapped = self._nearest_navmesh_point((target_x, cur[1], target_z))
            if snapped is None:
                return False

            dx = snapped[0] - target_x
            dz = snapped[2] - target_z
            snap_tol = NUDGE_SNAP_TOLERANCE_CM
            if (dx * dx + dz * dz) > (snap_tol * snap_tol):
                return False

            if not self._is_segment_on_navmesh(start_snap, snapped):
                return False

            tr_op = xf.GetTranslateOp()
            if not tr_op:
                tr_op = xf.AddTranslateOp()

            self._begin_slide(cur, snapped, tr_op)
            return True
        except Exception as e:
            print(f"[player_core] playerPositionNudge failed: {e}")
            return False
