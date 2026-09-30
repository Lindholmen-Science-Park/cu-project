from __future__ import annotations

import time
from typing import Any, Optional

import carb
import carb.eventdispatcher

_HUD_INTERVAL_S = 1.0
# Ignore Kit's huge first-hitch ``dt`` in averages (startup / bake).
_DT_STAT_CAP_S = 0.5
# Drop only a real stall (alt-tab, resize hitch). 0.5 s is still one
# polyline step at 2 FPS — a tighter cap makes a 10 FPS scene walk slower
# than main, which applied the whole frame dt.
_MAX_MOVEMENT_DT_S = 0.5
_FALLBACK_MOVEMENT_DT_S = 1.0 / 60.0


class MovementClock:
    """Real-time step for USD-translate movement (point-and-click auto-move).

    Kit's ``payload["dt"]`` matches wall clock while the renderer is healthy.
    A streaming resolution reconnect can leave it a small fraction of the gap
    since the previous update, so the same 1.4 m/s walk starts crawling in
    either direction of a resize. Step from time since the last callback.
    The first sample still uses the payload (no prior stamp).
    """

    def __init__(self) -> None:
        self._last: Optional[float] = None

    def reset(self) -> None:
        self._last = None

    def step(self, payload_dt: float) -> float:
        now = time.perf_counter()
        prev = self._last
        self._last = now
        if prev is None:
            dt = float(payload_dt) if payload_dt > 0.0 else _FALLBACK_MOVEMENT_DT_S
        else:
            dt = now - prev
            if dt <= 0.0:
                dt = 0.0
        if dt > _MAX_MOVEMENT_DT_S:
            return _MAX_MOVEMENT_DT_S
        return dt


class _FpsWindow:
    """Periodic Kit-sim FPS from wall clock vs movement ``dt`` (HUD only)."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._t0 = time.perf_counter()
        self._frames = 0
        self._dt_sum = 0.0
        self._stat_n = 0

    def note(self, payload_dt: float) -> None:
        self._frames += 1
        if 0.0 < payload_dt <= _DT_STAT_CAP_S:
            self._dt_sum += payload_dt
            self._stat_n += 1
        elapsed = time.perf_counter() - self._t0
        if elapsed < _HUD_INTERVAL_S or self._frames <= 0:
            return
        fps = self._frames / elapsed
        n = self._stat_n or 1
        dt_avg_ms = (self._dt_sum / n) * 1000.0 if self._stat_n else 0.0
        dt_ratio = (self._dt_sum / elapsed) if elapsed > 1e-6 and self._stat_n else 0.0
        self._dispatch_hud(fps, dt_avg_ms, dt_ratio)
        self.reset()

    @staticmethod
    def _dispatch_hud(fps: float, dt_avg_ms: float, dt_ratio: float) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(
                "kitFpsSync",
                {
                    "fps": round(float(fps), 1),
                    "dtAvgMs": round(float(dt_avg_ms), 1),
                    "dtWall": round(float(dt_ratio), 2),
                },
            )
        except Exception:
            pass


class PlayerUpdateLoop:
    """Per-frame update loop (movement + small safety repairs)."""

    def __init__(self, host: Any):
        self._h = host
        self._update_subscription: Optional[Any] = None
        self._fps = _FpsWindow()
        self._clock = MovementClock()

    def start(self) -> None:
        self._clock.reset()
        self._fps.reset()
        try:
            import omni.kit.app
            ed = carb.eventdispatcher.get_eventdispatcher()
            self._update_subscription = ed.observe_event(
                observer_name="younite.usd_viewer_player_core_extension/update_loop",
                event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update,
                order=0,
            )
        except Exception as e:
            print(f"[player_core] Failed to subscribe update loop: {e}")
            self._update_subscription = None

    def stop(self) -> None:
        self._update_subscription = None
        self._clock.reset()
        self._fps.reset()

    def _on_update(self, event) -> None:
        h = self._h

        try:
            jc = getattr(h, "_jump_controller", None)
            if jc:
                jc.on_update()
        except Exception:
            pass

        try:
            dt = 0.0
            try:
                payload = getattr(event, "payload", None) or {}
                if isinstance(payload, dict):
                    dt = float(payload.get("dt", 0.0))
            except Exception:
                dt = 0.0
            payload_dt = dt
            # HUD keeps Kit's payload dt so dt/wall still shows a stalled sim clock.
            # Movers use wall time so a bad payload cannot crawl the auto-move.
            dt = self._clock.step(payload_dt)
            try:
                self._fps.note(payload_dt)
            except Exception:
                pass

            pcm = getattr(h, "_point_click_mover", None)
            # Manual input policy:
            # - Respect navigation state's manual enable/disable.
            # - If a point&click path is running and the user provides manual movement input
            #   (WASD/mobile joystick), manual input cancels the path (interrupt).
            nav = getattr(h, "_nav_orchestrator", None)
            manual_enabled = True
            try:
                if nav and hasattr(nav, "get_manual_input_enabled"):
                    manual_enabled = bool(nav.get_manual_input_enabled())
            except Exception:
                manual_enabled = True

            h._set_manual_input_enabled(manual_enabled)

            try:
                grab = getattr(h, "_world_grab_handler", None)
                if grab and hasattr(grab, "tick"):
                    grab.tick(dt)
            except Exception:
                pass

            mc = getattr(h, "_movement_controller", None)
            if mc:
                mc.update(dt)

            try:
                if getattr(h, "_physx_initialized", False):
                    if h.current_movement_mode() in ("wasd", "mobileJoystick"):
                        pb = getattr(h, "_physx_bootstrap", None)
                        pp = getattr(h, "_player_character_path", None) or "/World/PlayerCharacter"
                        if pb and hasattr(pb, "hold_wasd_eye_height"):
                            pb.hold_wasd_eye_height(str(pp))
            except Exception:
                pass

            # Bird-eye cinematic tilt animation (panel open / close).
            # Runs after the movement controller so its writes to the camera's
            # local RotateXYZ are not stomped by the same-frame look pipeline.
            # The framer never blocks input — manual drag-pan stays free
            # while the tilt animates, by design.
            try:
                framer = getattr(h, "_bird_eye_framer", None)
                if framer:
                    framer.update(dt)
            except Exception:
                pass

            try:
                zoom_svc = getattr(h, "_bird_eye_zoom", None)
                if zoom_svc and hasattr(zoom_svc, "update"):
                    zoom_svc.update(dt)
            except Exception:
                pass

            try:
                yaw_svc = getattr(h, "_bird_eye_yaw", None)
                if yaw_svc and hasattr(yaw_svc, "tick"):
                    yaw_svc.tick(dt)
            except Exception:
                pass

            fly_mode = bool(getattr(h, "_player_fly_mode", False))
            try:
                manual_active = bool(getattr(h, "_manual_move_active", False))
                if pcm and hasattr(pcm, "is_active") and pcm.is_active() and (manual_active or fly_mode):
                    pcm.stop()
                if pcm and (not manual_active) and (not fly_mode):
                    pcm.update(dt)
            except Exception:
                pass

            try:
                nudge = getattr(h, "_position_nudge_handler", None)
                if nudge and hasattr(nudge, "tick") and (not fly_mode):
                    nudge.tick(dt)
            except Exception:
                pass

            # Player location tracking (diagnostics + reuse by other features)
            try:
                pls = getattr(h, "_player_location_service", None)
                if pls:
                    pls.update(dt)
            except Exception:
                pass
        except Exception:
            pass

        # Viewport camera repair (only if viewport camera is invalid/missing).
        # Skip when a fixed (scene) camera is active so we don't override it.
        try:
            fixed_active = False
            try:
                fixed_active = bool(carb.settings.get_settings().get("/younite/camera/fixedCameraActive"))
            except Exception:
                pass
            if not fixed_active:
                import omni.kit.viewport.utility as vp_utils
                import omni.usd as _omni_usd
                from pxr import UsdGeom
                from younite.usd_viewer_stage_core_extension.services.core_services.world_conventions import (
                    PLAYER_CHARACTER_PATH,
                    player_camera_path,
                )

                cam_path = getattr(h, "_camera_path", None) or (
                    player_camera_path(player_path=getattr(h, "_player_character_path", PLAYER_CHARACTER_PATH))
                )
                vp = vp_utils.get_active_viewport()
                if vp and cam_path:
                    stage = _omni_usd.get_context().get_stage()
                    actual = str(vp.camera_path) if getattr(vp, "camera_path", None) else ""
                    actual_prim = stage.GetPrimAtPath(actual) if (stage and actual) else None
                    actual_valid_camera = bool(actual_prim and actual_prim.IsValid() and actual_prim.IsA(UsdGeom.Camera))
                    if not actual_valid_camera:
                        try:
                            vp.camera_path = cam_path
                        except Exception:
                            pass
        except Exception:
            pass

        # CCT is now managed on-demand via mode_change_callback (no legacy polling needed).

