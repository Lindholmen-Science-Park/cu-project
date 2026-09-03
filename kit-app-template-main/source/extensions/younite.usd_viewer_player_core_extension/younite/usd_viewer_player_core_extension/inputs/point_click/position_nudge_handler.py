from __future__ import annotations

import math
from typing import Any, Callable, List, Optional, Tuple

Vec3 = Tuple[float, float, float]

# Stage units are metres (`main_scene` metersPerUnit = 1).
NAVMESH_TOLERANCE_M = 0.50
NUDGE_SNAP_TOLERANCE_M = 0.22
_SEGMENT_SAMPLE_SPACING_M = 0.50
# Hitch cap only — normal swipe packets are a few centimetres per tick.
_MAX_APPLY_M = 0.15
_MIN_APPLY_M = 0.0005


class PositionNudgeHandler:
    """
    Idle point-and-click fine position adjust: continuous forward/back along
    the live camera look axis (XZ) while the user swipes, NavMesh-validated.
    Web sends ``deltaCm`` (metres; legacy name) per pointer move; ``tick`` applies it.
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
    ):
        self._get_stage = get_stage
        self._get_player_path = get_player_path
        self._get_camera_path = get_camera_path
        self._get_auto_mover = get_auto_mover
        self._get_view_type = get_view_type
        self._get_movement_mode = get_movement_mode
        self._subs: List[object] = []
        self._pending_m = 0.0
        self._player_tr_op = None

    def is_sliding(self) -> bool:
        return abs(self._pending_m) >= _MIN_APPLY_M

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
                    if "deltaCm" in payload:
                        # Payload name is legacy; value is metres (web `NUDGE_M_PER_PX`).
                        self._pending_m += float(payload.get("deltaCm") or 0.0)
                        return
                    # Legacy quantized payload — treat as a one-shot offset.
                    direction = int(payload.get("direction", 0))
                    if direction in (1, -1):
                        self._pending_m += NUDGE_SNAP_TOLERANCE_M * float(direction)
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
        self._pending_m = 0.0
        self._player_tr_op = None

    def tick(self, dt: float) -> None:
        if abs(self._pending_m) < _MIN_APPLY_M:
            self._pending_m = 0.0
            return
        if not self._can_nudge():
            self._pending_m = 0.0
            return
        step = max(-_MAX_APPLY_M, min(_MAX_APPLY_M, self._pending_m))
        moved = self._try_move_m(step)
        if moved is None:
            self._pending_m = 0.0
            return
        self._pending_m -= step
        if abs(self._pending_m) < _MIN_APPLY_M:
            self._pending_m = 0.0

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
        if length_xz <= _SEGMENT_SAMPLE_SPACING_M:
            return True

        steps = max(2, int(length_xz / _SEGMENT_SAMPLE_SPACING_M))
        tol2 = NAVMESH_TOLERANCE_M * NAVMESH_TOLERANCE_M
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
            cdy = float(cp.y) - sy
            cdz = float(cp.z) - sz
            if (cdx * cdx + cdy * cdy + cdz * cdz) > tol2:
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

    def _current_player_pos(self, player_prim) -> Optional[Vec3]:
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

    def _try_move_m(self, step_m: float) -> Optional[float]:
        if abs(step_m) < _MIN_APPLY_M:
            return 0.0

        try:
            stage = self._get_stage()
            if not stage:
                return None

            from pxr import Gf, UsdGeom

            player_path = self._get_player_path() or "/World/PlayerCharacter"
            player_prim = stage.GetPrimAtPath(str(player_path))
            if not (player_prim and player_prim.IsValid()):
                return None

            xf = UsdGeom.Xformable(player_prim)
            cur = self._current_player_pos(player_prim)
            if cur is None:
                return None

            start_snap = self._nearest_navmesh_point(cur)
            if start_snap is None:
                return None

            cam_path = self._get_camera_path()
            if not cam_path:
                return None
            forward_xz = self._camera_forward_xz(stage, cam_path)
            if forward_xz is None:
                return None
            fwd_x, fwd_z = forward_xz

            target_x = cur[0] + fwd_x * step_m
            target_z = cur[2] + fwd_z * step_m

            snapped = self._nearest_navmesh_point((target_x, cur[1], target_z))
            if snapped is None:
                return None

            dx = snapped[0] - target_x
            dz = snapped[2] - target_z
            snap_tol = NUDGE_SNAP_TOLERANCE_M
            if (dx * dx + dz * dz) > (snap_tol * snap_tol):
                return None
            # Missing upper-floor bake must not drop the player into basement mesh.
            if abs(snapped[1] - start_snap[1]) > snap_tol:
                return None

            if not self._is_segment_on_navmesh(start_snap, snapped):
                return None

            actual = math.hypot(snapped[0] - cur[0], snapped[2] - cur[2])
            if actual < _MIN_APPLY_M:
                return None

            tr_op = self._player_tr_op
            if tr_op is None:
                tr_op = xf.GetTranslateOp()
                if not tr_op:
                    tr_op = xf.AddTranslateOp()
                self._player_tr_op = tr_op

            tr_op.Set(Gf.Vec3d(float(snapped[0]), float(snapped[1]), float(snapped[2])))
            return math.copysign(actual, step_m)
        except Exception as e:
            print(f"[player_core] playerPositionNudge failed: {e}")
            self._player_tr_op = None
            return None
