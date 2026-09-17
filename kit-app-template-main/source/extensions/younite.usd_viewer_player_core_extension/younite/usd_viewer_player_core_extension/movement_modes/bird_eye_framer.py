from __future__ import annotations

import time
from typing import Any, Optional


class BirdEyeFramer:
    """Cinematic camera tilt for the bird-eye view.

    When a bottom sheet opens, the web may send a focus target on
    ``birdEyeFrameTarget`` (world / prim / spawn / seat). Kit eases pan and
    tilt together so the subject rides to screen center in one motion
    (an instant pan then tilt reads as separate steps). After the
    animation completes, the lock is released so drag-pan stays free.

    On dismiss (sheet cancel), pitch **and** the pre-click player XZ are
    animated back. Get-directions re-frame keeps that home so a later
    cancel still returns to the click view. View-type switch / teleport
    snaps pitch only (teleport owns the player pose).
    """

    # Negative = tilt camera further DOWN. The sign is flipped relative to a
    # naive right-hand-rule guess because the parent player body's combined
    # XYZ rotation (≈ 159°, -45°, 180° at the bird-eye spawn) inverts the
    # effective direction of a positive rotation on the camera's local X axis.
    #
    # Magnitude tuning: more tilt-down pulls the player marker further UP
    # on screen toward center (good for clearing the panel), but past ~20°
    # it starts to feel like a top-down map and you lose the cinematic
    # bird-eye perspective. ~15° puts the player marker just above the
    # bottom-sheet top edge while keeping the original framing feel.
    TILT_DELTA_DEG: float = -15.0
    ANIM_DURATION_S: float = 0.70

    def __init__(self, host: Any):
        self._h = host

        self._original_pitch_deg: Optional[float] = None

        self._anim_from_deg: Optional[float] = None
        self._anim_to_deg: Optional[float] = None
        self._anim_start_t: Optional[float] = None
        self._lock_world: Optional[tuple[float, float, float]] = None
        self._home_player_xyz: Optional[tuple[float, float, float]] = None
        self._restore_from_xyz: Optional[tuple[float, float, float]] = None
        self._restore_to_xyz: Optional[tuple[float, float, float]] = None

        self._framed: bool = False

    def is_framed(self) -> bool:
        return self._framed

    def is_animating(self) -> bool:
        return self._anim_start_t is not None

    def _camera_path(self) -> Optional[str]:
        h = self._h
        try:
            return getattr(h, "_camera_path", None) or (
                f"{getattr(h, '_player_character_path', '/World/PlayerCharacter')}/first_person_camera"
            )
        except Exception:
            return None

    def _read_pitch_deg(self) -> Optional[float]:
        try:
            import omni.usd
            from pxr import UsdGeom

            cam_path = self._camera_path()
            if not cam_path:
                return None
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return None
            cam_prim = stage.GetPrimAtPath(str(cam_path))
            if not (cam_prim and cam_prim.IsValid()):
                return None
            cam_xf = UsdGeom.Xformable(cam_prim)
            rot_op = cam_xf.GetRotateXYZOp()
            if rot_op:
                rot = rot_op.Get()
                if rot is not None:
                    return float(rot[0])
            return 0.0
        except Exception:
            return None

    def _write_pitch_deg(self, pitch_deg: float) -> bool:
        try:
            import omni.usd
            from pxr import UsdGeom, Gf

            cam_path = self._camera_path()
            if not cam_path:
                return False
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return False
            cam_prim = stage.GetPrimAtPath(str(cam_path))
            if not (cam_prim and cam_prim.IsValid()):
                return False
            cam_xf = UsdGeom.Xformable(cam_prim)
            rot_op = cam_xf.GetRotateXYZOp()
            if not rot_op:
                rot_op = cam_xf.AddRotateXYZOp()
            # Preserve Y/Z so we don't clobber any active bird-eye yaw
            # written by ``BirdEyeYawService`` (which owns the Z component).
            cur = rot_op.Get()
            y = float(cur[1]) if cur is not None else 0.0
            z = float(cur[2]) if cur is not None else 0.0
            rot_op.Set(Gf.Vec3d(float(pitch_deg), y, z))
            return True
        except Exception:
            return False

    def _player_prim_translate_op(self):
        try:
            import omni.usd
            from pxr import UsdGeom

            h = self._h
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return None, None
            player_path = getattr(h, "_player_character_path", None) or "/World/PlayerCharacter"
            player_prim = stage.GetPrimAtPath(str(player_path))
            if not (player_prim and player_prim.IsValid()):
                return None, None
            xform = UsdGeom.Xformable(player_prim)
            tr_op = xform.GetTranslateOp()
            if not tr_op:
                tr_op = xform.AddTranslateOp()
            return xform, tr_op
        except Exception:
            return None, None

    def _read_player_xyz(self) -> Optional[tuple[float, float, float]]:
        try:
            _xf, tr_op = self._player_prim_translate_op()
            if not tr_op:
                return None
            cur = tr_op.Get()
            if not cur:
                return (0.0, 0.0, 0.0)
            return (float(cur[0]), float(cur[1]), float(cur[2]))
        except Exception:
            return None

    def _write_player_xyz(self, xyz: tuple[float, float, float]) -> None:
        try:
            from pxr import Gf

            _xf, tr_op = self._player_prim_translate_op()
            if not tr_op:
                return
            tr_op.Set(Gf.Vec3d(float(xyz[0]), float(xyz[1]), float(xyz[2])))
            try:
                self._h._manual_movement.reset()
            except Exception:
                pass
        except Exception:
            pass

    def _keep_lock_in_view(self) -> None:
        w = self._lock_world
        if w is None:
            return
        try:
            self._h._bird_eye_pan_focus_world(float(w[0]), float(w[1]), float(w[2]))
        except Exception:
            pass

    def _blend_lock_to_center(self, ease: float) -> None:
        """Ease player XZ from the pre-click home toward a centered lock.

        Full pan-focus then lerp back toward home so pan and tilt share one
        curve. Instant pan-focus at t=0 is what made click framing feel like
        separate steps.
        """
        if self._lock_world is None:
            return
        t = max(0.0, min(1.0, float(ease)))
        if t <= 1e-4:
            return
        self._keep_lock_in_view()
        home = self._home_player_xyz
        if home is None or t >= 1.0 - 1e-4:
            return
        centered = self._read_player_xyz()
        if centered is None:
            return
        hx, hy, hz = home
        cx, cy, cz = centered
        self._write_player_xyz((
            hx + (cx - hx) * t,
            hy + (cy - hy) * t,
            hz + (cz - hz) * t,
        ))

    def frame(self, lock_world: Optional[tuple] = None) -> bool:
        """Ease pan and tilt together so the subject rides to screen center."""
        h = self._h
        try:
            view_type = str(getattr(h, "_camera_view_type", "firstPerson") or "firstPerson")
        except Exception:
            view_type = "firstPerson"
        if view_type != "birdEye":
            return False

        cur = self._read_pitch_deg()
        if cur is None:
            return False

        if self._restore_to_xyz is not None:
            self._restore_from_xyz = None
            self._restore_to_xyz = None
            self._anim_from_deg = None
            self._anim_to_deg = None
            self._anim_start_t = None
        elif self._home_player_xyz is None:
            self._home_player_xyz = self._read_player_xyz()

        self._lock_world = None
        if lock_world is not None and len(lock_world) >= 3:
            try:
                self._lock_world = (float(lock_world[0]), float(lock_world[1]), float(lock_world[2]))
            except (TypeError, ValueError):
                self._lock_world = None

        if self._original_pitch_deg is None:
            self._original_pitch_deg = float(cur)

        already = (
            self._framed
            and self._home_player_xyz is not None
            and self._anim_start_t is None
        )
        target_pitch = float(self._original_pitch_deg) + float(self.TILT_DELTA_DEG)
        if already and abs(float(cur) - target_pitch) < 0.75:
            # POI sheet → Directions (or a second frameTarget): do not ease
            # from home again — that walks the camera back to the click view.
            if self._lock_world is not None:
                self._keep_lock_in_view()
            self._lock_world = None
            return True

        self._anim_from_deg = float(cur)
        self._anim_to_deg = target_pitch
        self._anim_start_t = time.monotonic()
        self._framed = True
        return True

    def restore(self) -> bool:
        """Animate pitch and map XZ back to the pre-click view. No-op if we never framed."""
        self._lock_world = None
        if self._original_pitch_deg is None:
            self._framed = False
            self._home_player_xyz = None
            self._restore_from_xyz = None
            self._restore_to_xyz = None
            return False
        cur = self._read_pitch_deg()
        if cur is None:
            self.snap_restore()
            return False
        self._restore_from_xyz = self._read_player_xyz()
        self._restore_to_xyz = self._home_player_xyz
        self._anim_from_deg = float(cur)
        self._anim_to_deg = float(self._original_pitch_deg)
        self._anim_start_t = time.monotonic()
        return True

    def snap_restore(self) -> None:
        """Immediately reset pitch (used on teleport / view switch). Leave XZ to the switch."""
        self._lock_world = None
        self._home_player_xyz = None
        self._restore_from_xyz = None
        self._restore_to_xyz = None
        if self._original_pitch_deg is not None:
            self._write_pitch_deg(float(self._original_pitch_deg))
        self._original_pitch_deg = None
        self._anim_from_deg = None
        self._anim_to_deg = None
        self._anim_start_t = None
        self._framed = False

    def update(self, dt: float) -> None:
        if (
            self._anim_start_t is None
            or self._anim_from_deg is None
            or self._anim_to_deg is None
        ):
            return
        try:
            now = time.monotonic()
            elapsed = now - self._anim_start_t
            tt = max(0.0, min(1.0, elapsed / float(self.ANIM_DURATION_S)))
            ease = tt * tt * tt * (tt * (tt * 6.0 - 15.0) + 10.0)
            cur = self._anim_from_deg + (self._anim_to_deg - self._anim_from_deg) * ease
            self._write_pitch_deg(cur)
            if self._lock_world is not None:
                self._blend_lock_to_center(ease)
            elif (
                self._restore_from_xyz is not None
                and self._restore_to_xyz is not None
            ):
                fx, fy, fz = self._restore_from_xyz
                tx, ty, tz = self._restore_to_xyz
                self._write_player_xyz((
                    fx + (tx - fx) * ease,
                    fy + (ty - fy) * ease,
                    fz + (tz - fz) * ease,
                ))
            if tt >= 1.0:
                finished_to = self._anim_to_deg
                restoring = (
                    self._original_pitch_deg is not None
                    and abs(finished_to - float(self._original_pitch_deg)) < 1e-3
                )
                if restoring and self._restore_to_xyz is not None:
                    self._write_player_xyz(self._restore_to_xyz)
                self._anim_from_deg = None
                self._anim_to_deg = None
                self._anim_start_t = None
                self._lock_world = None
                self._restore_from_xyz = None
                self._restore_to_xyz = None
                if restoring:
                    self._original_pitch_deg = None
                    self._home_player_xyz = None
                    self._framed = False
        except Exception:
            self._anim_from_deg = None
            self._anim_to_deg = None
            self._anim_start_t = None
            self._lock_world = None
            self._restore_from_xyz = None
            self._restore_to_xyz = None
