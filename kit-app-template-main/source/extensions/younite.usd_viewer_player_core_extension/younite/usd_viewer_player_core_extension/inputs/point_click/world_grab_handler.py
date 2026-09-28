from __future__ import annotations

import math
from typing import Any, Callable, List, Optional, Tuple

from .ease_helpers import apply_exponential_coast


Vec3 = Tuple[float, float, float]

_PLAYER_PATH_SUBSTR = "/World/PlayerCharacter"
_PHYSX_RAY_MAX_M = 2000.0
_EMBEDDED_HIT_M = 0.05
_CONTINUE_ALONG_RAY_M = 0.15
_FP_SKY_DIST_M = 80.0
_PLANE_T_MIN = 0.05
_PLANE_T_MAX = 8000.0
_GRAZE_Y = 1e-5
# Bird-eye: player prim is the camera rig (~160 m), not terrain.
# SkySphere is ~100 m from the camera — ignore those hits.
_BE_MIN_BELOW_CAM_M = 20.0
_BE_MIN_HIT_DIST_M = 120.0
_BE_DEFAULT_ALTITUDE_M = 155.0
_BE_HORIZON_M = 400.0


def _sep_m(a, b) -> float:
    dx = float(b[0]) - float(a[0])
    dy = float(b[1]) - float(a[1])
    dz = float(b[2]) - float(a[2])
    return (dx * dx + dy * dy + dz * dz) ** 0.5


def _along(origin, direction, t: float) -> Vec3:
    return (
        float(origin[0]) + float(direction[0]) * t,
        float(origin[1]) + float(direction[1]) * t,
        float(origin[2]) + float(direction[2]) * t,
    )


class WorldGrabHandler:
    """
    Google Maps / Google Earth grab: keep the world point under the pointer.

    First-person: rotate the camera so the grab point stays at the live NDC.
    Bird-eye: translate the player in XZ on a ground plane below the camera.
    PhysX hits are used only when they sit on terrain (below the camera, past
    SkySphere range). Sky / empty-background misses grab at 400 m on the ground
    plane so horizon clicks do not pan kilometres per swipe.

    Web sends ``worldGrabStart`` / ``worldGrabMove`` / ``worldGrabEnd`` with NDC.
    Analog ``touchLookDelta`` is not used while this grab is active.
    """

    COAST_DECAY_PER_SEC: float = 12.0
    COAST_STOP_VEL: float = 0.25
    BE_COAST_DECAY_PER_SEC: float = 8.0
    BE_COAST_STOP_VEL: float = 0.04
    FP_ITERS: int = 4

    def __init__(
        self,
        *,
        get_stage: Callable[[], Any],
        get_player_path: Callable[[], str],
        get_camera_path: Callable[[], Optional[str]],
        get_view_type: Callable[[], str],
        get_movement_controller: Callable[[], Any],
    ):
        self._get_stage = get_stage
        self._get_player_path = get_player_path
        self._get_camera_path = get_camera_path
        self._get_view_type = get_view_type
        self._get_movement_controller = get_movement_controller
        self._subs: List[object] = []

        self._grab: Optional[Vec3] = None
        self._ndc: Optional[Tuple[float, float]] = None
        self._dragging: bool = False
        self._coast_ok: bool = True

        self._fp_coast_yaw: float = 0.0
        self._fp_coast_pitch: float = 0.0
        self._fp_coast_armed: bool = False
        self._be_coast_x: float = 0.0
        self._be_coast_z: float = 0.0
        self._be_coast_armed: bool = False
        self._be_ground_y: Optional[float] = None
        self._be_grab_max_t: float = _BE_HORIZON_M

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

            def _payload(evt) -> dict:
                from younite.messaging_core_extension.message_utils import (
                    normalize_event_payload,
                )

                return normalize_event_payload(getattr(evt, "payload", None) or {})

            def _observe(name: str, on_event) -> None:
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.usd_viewer_player_core_extension/{name}",
                        event_name=name,
                        on_event=on_event,
                        order=0,
                    )
                )

            def _on_start(evt) -> None:
                try:
                    pl = _payload(evt)
                    self._begin(float(pl.get("ndcX", 0.0)), float(pl.get("ndcY", 0.0)))
                except Exception:
                    self._clear_grab()

            def _on_move(evt) -> None:
                try:
                    pl = _payload(evt)
                    ndc_x = float(pl.get("ndcX", 0.0))
                    ndc_y = float(pl.get("ndcY", 0.0))
                    if not self._dragging:
                        self._begin(ndc_x, ndc_y)
                    else:
                        self._ndc = (ndc_x, ndc_y)
                except Exception:
                    pass

            def _on_end(evt) -> None:
                coast = True
                try:
                    pl = _payload(evt)
                    if "coast" in pl:
                        coast = bool(pl.get("coast"))
                except Exception:
                    coast = True
                self._end_drag(coast=coast)

            for name in ("worldGrabStart", "worldGrabMove", "worldGrabEnd"):
                _register_alias(name)
            _observe("worldGrabStart", _on_start)
            _observe("worldGrabMove", _on_move)
            _observe("worldGrabEnd", _on_end)
        except Exception as e:
            print(f"[player_core] worldGrab subscription failed: {e}")
            self._subs = []

    def stop(self) -> None:
        self._subs = []
        self._clear_grab()

    def is_dragging(self) -> bool:
        return bool(self._dragging and self._grab is not None)

    def is_active(self) -> bool:
        if self.is_dragging():
            return True
        if self._fp_coast_armed and (
            abs(self._fp_coast_yaw) > self.COAST_STOP_VEL
            or abs(self._fp_coast_pitch) > self.COAST_STOP_VEL
        ):
            return True
        if self._be_coast_armed and (
            abs(self._be_coast_x) > self.BE_COAST_STOP_VEL
            or abs(self._be_coast_z) > self.BE_COAST_STOP_VEL
        ):
            return True
        return False

    def tick(self, dt: float) -> bool:
        """Apply grab or release coast. Returns True when analog look/pan must yield."""
        dt = max(float(dt or 0.0), 1.0 / 240.0)
        if self.is_dragging() and self._ndc is not None:
            self._apply_lock(self._ndc[0], self._ndc[1], dt)
            return True
        if self._fp_coast_armed and not self._is_bird_eye():
            return self._tick_fp_coast(dt)
        if self._be_coast_armed and self._is_bird_eye():
            return self._tick_be_coast(dt)
        return False

    def _begin(self, ndc_x: float, ndc_y: float) -> None:
        self._clear_coast()
        grab = self._resolve_grab_point(ndc_x, ndc_y)
        if grab is None:
            self._clear_grab()
            return
        self._grab = grab
        self._ndc = (ndc_x, ndc_y)
        self._dragging = True

    def _end_drag(self, *, coast: bool) -> None:
        self._dragging = False
        self._ndc = None
        self._coast_ok = bool(coast)
        if not self._coast_ok:
            self._clear_coast()
            self._grab = None
            return
        if self._is_bird_eye():
            self._fp_coast_armed = False
            self._be_coast_armed = (
                abs(self._be_coast_x) > self.BE_COAST_STOP_VEL
                or abs(self._be_coast_z) > self.BE_COAST_STOP_VEL
            )
        else:
            self._be_coast_armed = False
            self._fp_coast_armed = (
                abs(self._fp_coast_yaw) > self.COAST_STOP_VEL
                or abs(self._fp_coast_pitch) > self.COAST_STOP_VEL
            )
        if not (self._fp_coast_armed or self._be_coast_armed):
            self._grab = None

    def _clear_grab(self) -> None:
        self._grab = None
        self._ndc = None
        self._dragging = False
        self._clear_coast()

    def _clear_coast(self) -> None:
        self._fp_coast_yaw = 0.0
        self._fp_coast_pitch = 0.0
        self._fp_coast_armed = False
        self._be_coast_x = 0.0
        self._be_coast_z = 0.0
        self._be_coast_armed = False

    def _is_bird_eye(self) -> bool:
        try:
            return str(self._get_view_type() or "") == "birdEye"
        except Exception:
            return False

    def _apply_lock(self, ndc_x: float, ndc_y: float, dt: float) -> None:
        if self._is_bird_eye():
            self._apply_bird_eye(ndc_x, ndc_y, dt)
        else:
            self._apply_first_person(ndc_x, ndc_y, dt)

    def _apply_bird_eye(self, ndc_x: float, ndc_y: float, dt: float) -> None:
        grab = self._grab
        cam_prim = self._camera_prim()
        if grab is None or cam_prim is None:
            return
        origin, direction = self._ndc_ray(cam_prim, ndc_x, ndc_y)
        if origin is None or direction is None:
            return
        hit = self._intersect_ground_plane(
            origin, direction, float(grab[1]), max_t=self._be_grab_max_t
        )
        if hit is None:
            return
        dx = float(grab[0]) - float(hit[0])
        dz = float(grab[2]) - float(hit[2])
        if not self._translate_player_xz(dx, dz):
            return
        self._be_coast_x = dx / dt
        self._be_coast_z = dz / dt
        self._fp_coast_yaw = 0.0
        self._fp_coast_pitch = 0.0

    def _apply_first_person(self, ndc_x: float, ndc_y: float, dt: float) -> None:
        grab = self._grab
        cam_prim = self._camera_prim()
        mc = self._get_movement_controller()
        if grab is None or cam_prim is None or mc is None:
            return
        try:
            yaw, pitch = mc.get_view_angles()
        except Exception:
            return
        tan_h, tan_v = self._tan_half_fov(cam_prim)
        if tan_h is None or tan_v is None:
            return
        applied_yaw = 0.0
        applied_pitch = 0.0
        pitch_min = float(getattr(mc, "_pitch_min", -89.0))
        pitch_max = float(getattr(mc, "_pitch_max", 89.0))
        for _ in range(self.FP_ITERS):
            cur = self._world_to_ndc(cam_prim, grab)
            if cur is None:
                break
            err_x = float(ndc_x) - cur[0]
            err_y = float(ndc_y) - cur[1]
            if abs(err_x) < 1e-4 and abs(err_y) < 1e-4:
                break
            d_yaw = math.degrees(math.atan(err_x * tan_h))
            d_pitch = math.degrees(math.atan(err_y * tan_v))
            yaw += d_yaw
            pitch = max(pitch_min, min(pitch_max, pitch - d_pitch))
            applied_yaw += d_yaw
            applied_pitch -= d_pitch
            self._write_fp_angles(mc, cam_prim, yaw, pitch)
        self._fp_coast_yaw = applied_yaw / dt
        self._fp_coast_pitch = applied_pitch / dt
        self._be_coast_x = 0.0
        self._be_coast_z = 0.0

    def _tick_fp_coast(self, dt: float) -> bool:
        mc = self._get_movement_controller()
        cam_prim = self._camera_prim()
        if mc is None:
            self._fp_coast_armed = False
            return False
        cy, self._fp_coast_yaw, ay = apply_exponential_coast(
            self._fp_coast_yaw,
            dt,
            decay_per_sec=self.COAST_DECAY_PER_SEC,
            stop_vel=self.COAST_STOP_VEL,
        )
        cp, self._fp_coast_pitch, ap = apply_exponential_coast(
            self._fp_coast_pitch,
            dt,
            decay_per_sec=self.COAST_DECAY_PER_SEC,
            stop_vel=self.COAST_STOP_VEL,
        )
        if not (ay or ap):
            self._fp_coast_armed = False
            self._grab = None
            return False
        try:
            yaw, pitch = mc.get_view_angles()
        except Exception:
            self._fp_coast_armed = False
            return False
        pitch_min = float(getattr(mc, "_pitch_min", -89.0))
        pitch_max = float(getattr(mc, "_pitch_max", 89.0))
        yaw += cy
        pitch = max(pitch_min, min(pitch_max, pitch + cp))
        self._write_fp_angles(mc, cam_prim, yaw, pitch)
        return True

    def _tick_be_coast(self, dt: float) -> bool:
        cx, self._be_coast_x, ax = apply_exponential_coast(
            self._be_coast_x,
            dt,
            decay_per_sec=self.BE_COAST_DECAY_PER_SEC,
            stop_vel=self.BE_COAST_STOP_VEL,
        )
        cz, self._be_coast_z, az = apply_exponential_coast(
            self._be_coast_z,
            dt,
            decay_per_sec=self.BE_COAST_DECAY_PER_SEC,
            stop_vel=self.BE_COAST_STOP_VEL,
        )
        if not (ax or az):
            self._be_coast_armed = False
            self._grab = None
            return False
        self._translate_player_xz(cx, cz)
        return True

    def _resolve_grab_point(self, ndc_x: float, ndc_y: float) -> Optional[Vec3]:
        cam_prim = self._camera_prim()
        if cam_prim is None:
            return None
        origin, direction = self._ndc_ray(cam_prim, ndc_x, ndc_y)
        if origin is None or direction is None:
            return None
        if self._is_bird_eye():
            return self._resolve_bird_eye_grab(origin, direction)
        hit = self._physx_raycast(origin, direction)
        if hit is not None:
            return hit
        return _along(origin, direction, _FP_SKY_DIST_M)

    def _resolve_bird_eye_grab(self, origin, direction) -> Optional[Vec3]:
        hit = self._physx_raycast(origin, direction)
        if hit is not None and self._is_bird_eye_ground_hit(origin, hit):
            plane_y = float(hit[1])
            max_t = _PLANE_T_MAX
            self._be_ground_y = plane_y
        else:
            plane_y = self._bird_eye_plane_y(origin)
            max_t = _BE_HORIZON_M
        self._be_grab_max_t = max_t
        return self._intersect_ground_plane(origin, direction, plane_y, max_t)

    def _bird_eye_plane_y(self, origin) -> float:
        if self._be_ground_y is not None:
            return self._be_ground_y
        down = self._physx_raycast(origin, (0.0, -1.0, 0.0))
        if down is not None and self._is_bird_eye_ground_hit(origin, down):
            self._be_ground_y = float(down[1])
            return self._be_ground_y
        return float(origin[1]) - _BE_DEFAULT_ALTITUDE_M

    @staticmethod
    def _is_bird_eye_ground_hit(origin, hit: Vec3) -> bool:
        if float(hit[1]) > float(origin[1]) - _BE_MIN_BELOW_CAM_M:
            return False
        return _sep_m(origin, hit) >= _BE_MIN_HIT_DIST_M

    def _intersect_ground_plane(
        self, origin, direction, plane_y: float, max_t: float
    ) -> Optional[Vec3]:
        cap = max(float(max_t), _PLANE_T_MIN)
        dy = float(direction[1])
        if abs(dy) < _GRAZE_Y:
            return self._horizon_ground_point(origin, direction, plane_y, _BE_HORIZON_M)
        t = (float(plane_y) - float(origin[1])) / dy
        if t < _PLANE_T_MIN:
            return self._horizon_ground_point(origin, direction, plane_y, _BE_HORIZON_M)
        x, _y, z = _along(origin, direction, min(t, cap))
        return (x, float(plane_y), z)

    @staticmethod
    def _horizon_ground_point(origin, direction, plane_y: float, dist_m: float) -> Optional[Vec3]:
        hx = float(direction[0])
        hz = float(direction[2])
        hlen = math.hypot(hx, hz)
        if hlen < 1e-8:
            return None
        scale = dist_m / hlen
        return (
            float(origin[0]) + hx * scale,
            float(plane_y),
            float(origin[2]) + hz * scale,
        )

    def _camera_prim(self):
        try:
            from pxr import UsdGeom

            stage = self._get_stage()
            path = self._get_camera_path()
            if not stage or not path:
                return None
            prim = stage.GetPrimAtPath(str(path))
            if prim and prim.IsValid() and prim.IsA(UsdGeom.Camera):
                return prim
        except Exception:
            return None
        return None

    def _translate_player_xz(self, dx: float, dz: float) -> bool:
        if abs(dx) < 1e-9 and abs(dz) < 1e-9:
            return True
        try:
            from pxr import UsdGeom, Gf

            stage = self._get_stage()
            path = self._get_player_path()
            if not stage or not path:
                return False
            prim = stage.GetPrimAtPath(str(path))
            if not (prim and prim.IsValid()):
                return False
            xf = UsdGeom.Xformable(prim)
            tr_op = xf.GetTranslateOp() or xf.AddTranslateOp()
            cur = tr_op.Get() if tr_op.Get() else Gf.Vec3d(0.0, 0.0, 0.0)
            tr_op.Set(
                Gf.Vec3d(float(cur[0]) + dx, float(cur[1]), float(cur[2]) + dz)
            )
            return True
        except Exception:
            return False

    @staticmethod
    def _write_fp_angles(mc: Any, cam_prim, yaw: float, pitch: float) -> None:
        try:
            mc.set_view_angles(float(yaw), float(pitch))
        except Exception:
            return
        if cam_prim is None:
            return
        try:
            from pxr import UsdGeom, Gf

            xf = UsdGeom.Xformable(cam_prim)
            rot_op = xf.GetRotateXYZOp()
            if not rot_op:
                rot_op = xf.AddRotateXYZOp()
            rot_op.Set(Gf.Vec3d(float(pitch), float(yaw), 0.0))
        except Exception:
            pass

    @staticmethod
    def _tan_half_fov(cam_prim) -> Tuple[Optional[float], Optional[float]]:
        try:
            from pxr import UsdGeom

            camera = UsdGeom.Camera(cam_prim)
            h_ap = float(camera.GetHorizontalApertureAttr().Get() or 20.955)
            v_ap = float(camera.GetVerticalApertureAttr().Get() or 15.2908)
            focal = float(camera.GetFocalLengthAttr().Get() or 50.0)
            if focal <= 1e-8:
                return None, None
            return (h_ap * 0.5) / focal, (v_ap * 0.5) / focal
        except Exception:
            return None, None

    def _ndc_ray(self, cam_prim, ndc_x: float, ndc_y: float):
        try:
            from pxr import UsdGeom, Gf, Usd

            xf = UsdGeom.Xformable(cam_prim)
            world_m = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            origin = world_m.ExtractTranslation()
            tan_h, tan_v = self._tan_half_fov(cam_prim)
            if tan_h is None or tan_v is None:
                return None, None
            local = Gf.Vec3d(float(ndc_x) * tan_h, float(ndc_y) * tan_v, -1.0)
            if local.GetLength() < 1e-8:
                return None, None
            local.Normalize()
            direction = world_m.TransformDir(local)
            if direction.GetLength() < 1e-8:
                return None, None
            direction.Normalize()
            return origin, direction
        except Exception:
            return None, None

    def _world_to_ndc(self, cam_prim, pos: Vec3) -> Optional[Tuple[float, float]]:
        try:
            from pxr import UsdGeom, Gf, Usd

            xf = UsdGeom.Xformable(cam_prim)
            inv = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default()).GetInverse()
            local = inv.Transform(Gf.Vec3d(float(pos[0]), float(pos[1]), float(pos[2])))
            if float(local[2]) >= -1e-6:
                return None
            tan_h, tan_v = self._tan_half_fov(cam_prim)
            if tan_h is None or tan_v is None or tan_h <= 1e-8 or tan_v <= 1e-8:
                return None
            depth = -float(local[2])
            return float(local[0]) / (depth * tan_h), float(local[1]) / (depth * tan_v)
        except Exception:
            return None

    def _physx_raycast(self, origin, direction) -> Optional[Vec3]:
        try:
            import omni.physx
            import carb._carb as _carb_c

            sqi = omni.physx.get_physx_scene_query_interface()
            if not sqi:
                return None
            ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
            dx, dy, dz = float(direction[0]), float(direction[1]), float(direction[2])
            cur = (ox, oy, oz)
            for _ in range(3):
                hit_result = sqi.raycast_closest(
                    _carb_c.Float3(cur[0], cur[1], cur[2]),
                    _carb_c.Float3(dx, dy, dz),
                    _PHYSX_RAY_MAX_M,
                    True,
                )
                parsed = self._parse_physx_hit(hit_result)
                if parsed is None:
                    return None
                world_pos, meta = parsed
                if self._should_continue_past_hit(cur, world_pos, meta):
                    cur = _along(world_pos, (dx, dy, dz), _CONTINUE_ALONG_RAY_M)
                    continue
                return world_pos
            return None
        except Exception:
            return None

    @staticmethod
    def _parse_physx_hit(hit_result) -> Optional[Tuple[Vec3, dict]]:
        if not hit_result or not hit_result.get("hit", False):
            return None
        pos = hit_result.get("position")
        if pos is None or not hasattr(pos, "__len__") or len(pos) < 3:
            return None
        meta = {}
        for k in (
            "collision",
            "collider",
            "rigidBody",
            "colliderPrimPath",
            "bodyPrimPath",
            "primPath",
            "path",
        ):
            v = hit_result.get(k)
            if isinstance(v, str) and v.strip():
                meta[k] = v.strip()
        return (float(pos[0]), float(pos[1]), float(pos[2])), meta

    @staticmethod
    def _should_continue_past_hit(origin, world_pos: Vec3, meta: dict) -> bool:
        for v in meta.values():
            if isinstance(v, str) and _PLAYER_PATH_SUBSTR in v:
                return True
        try:
            return _sep_m(origin, world_pos) < _EMBEDDED_HIT_M
        except Exception:
            return False
