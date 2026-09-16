from __future__ import annotations

import time
from typing import Any, Optional

from younite.usd_viewer_player_core_extension.inputs.point_click.ease_helpers import (
    smootherstep01,
)


class BirdEyeZoomService:
    """Web-driven zoom for the bird-eye view.

    Overrides ``focalLength`` on the player camera's session layer while
    in bird-eye view. Pinch on mobile / scroll wheel on desktop drives
    the zoom level; this service applies the override and restores the
    original focal length when the user leaves bird-eye view.

    Cluster-badge taps may request an eased drive (``animate=True``);
    pinch / wheel still snap. ``update(dt)`` writes the in-flight ease.

    Same session-layer pattern as :class:`ResolutionService`'s portrait
    FOV cap (which edits aperture rather than focalLength, so the two
    coexist without fighting). The framer pitch animation is independent
    too — it edits the camera's local RotateXYZ op, not lens attrs.

    Zoom level convention:
      - ``1.0`` = no zoom (uses authored ``focalLength``)
      - ``> 1.0`` = zoomed in (longer focal length, narrower FOV)
      - clamped to ``[MIN_LEVEL, MAX_LEVEL]``
    """

    MIN_LEVEL: float = 1.0
    MAX_LEVEL: float = 4.0
    ANIM_DURATION_S: float = 1.20
    # Cluster taps jump more than this; pinch/wheel steps stay below it.
    ANIM_JUMP_THRESHOLD: float = 0.45

    def __init__(self, host: Any):
        self._h = host
        self._original_focal: Optional[float] = None
        self._current_level: float = 1.0
        self._cam_path_cache: Optional[str] = None
        self._anim_from: Optional[float] = None
        self._anim_to: Optional[float] = None
        self._anim_start_t: Optional[float] = None
        self._anim_duration_s: float = self.ANIM_DURATION_S
        self._update_sub: Optional[Any] = None

    def _camera_path(self) -> Optional[str]:
        h = self._h
        try:
            return getattr(h, "_camera_path", None) or (
                f"{getattr(h, '_player_character_path', '/World/PlayerCharacter')}/first_person_camera"
            )
        except Exception:
            return None

    def _is_bird_eye(self) -> bool:
        try:
            return str(getattr(self._h, "_camera_view_type", "firstPerson") or "firstPerson") == "birdEye"
        except Exception:
            return False

    def get_zoom_level(self) -> float:
        return float(self._current_level)

    def _clear_anim(self) -> None:
        self._anim_from = None
        self._anim_to = None
        self._anim_start_t = None

    def set_zoom_level(
        self,
        level: float,
        *,
        animate: bool = False,
        duration_s: Optional[float] = None,
    ) -> bool:
        """Apply a new zoom level. No-op when not in bird-eye view.

        Pinch / wheel send small steps (instant). A large jump (cluster tap)
        eases even when the caller omits ``animate`` — the live observer may
        still be the on_startup closure that only passes ``level``.
        """
        if not self._is_bird_eye():
            return False
        try:
            level = max(float(self.MIN_LEVEL), min(float(self.MAX_LEVEL), float(level)))
        except (TypeError, ValueError):
            return False

        jump = abs(level - float(self._current_level))
        try:
            dur = float(self.ANIM_DURATION_S if duration_s is None else duration_s)
        except (TypeError, ValueError):
            dur = float(self.ANIM_DURATION_S)
        should_anim = bool(animate) or (jump >= float(self.ANIM_JUMP_THRESHOLD) and dur > 1e-3)
        if should_anim and jump > 1e-3:
            self._anim_from = float(self._current_level)
            self._anim_to = float(level)
            self._anim_start_t = time.monotonic()
            self._anim_duration_s = dur
            self._ensure_update_sub()
            return True

        self._clear_anim()
        return self._apply_level(level)

    def _ensure_update_sub(self) -> None:
        if self._update_sub is not None:
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._update_sub = ed.observe_event(
                observer_name="younite.usd_viewer_player_core_extension/bird_eye_zoom_drive",
                event_name=kit_app.GLOBAL_EVENT_UPDATE,
                on_event=lambda _e: self.update(0.0),
                order=20,
            )
        except Exception:
            self._update_sub = None

    def update(self, dt: float) -> None:
        """Advance an in-flight cluster-tap zoom drive. Pinch/wheel skip this."""
        if (
            self._anim_start_t is None
            or self._anim_from is None
            or self._anim_to is None
        ):
            return
        if not self._is_bird_eye():
            self._clear_anim()
            return
        try:
            elapsed = time.monotonic() - float(self._anim_start_t)
            dur = max(float(self._anim_duration_s), 1.0 / 240.0)
            tt = max(0.0, min(1.0, elapsed / dur))
            ease = smootherstep01(tt)
            cur = float(self._anim_from) + (float(self._anim_to) - float(self._anim_from)) * ease
            self._apply_level(cur)
            if tt >= 1.0:
                self._clear_anim()
        except Exception:
            self._clear_anim()

    def _apply_level(self, level: float) -> bool:
        try:
            import omni.usd
            from pxr import UsdGeom, Usd

            cam_path = self._camera_path()
            if not cam_path:
                return False
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return False
            cam_prim = stage.GetPrimAtPath(str(cam_path))
            if not (cam_prim and cam_prim.IsValid()):
                return False
            camera = UsdGeom.Camera(cam_prim)

            if self._original_focal is None:
                # Read original from the strongest non-session opinion if
                # possible; fall back to the resolved attr value.
                try:
                    self._original_focal = float(camera.GetFocalLengthAttr().Get() or 18.0)
                except Exception:
                    self._original_focal = 18.0
                self._cam_path_cache = str(cam_path)

            new_focal = float(self._original_focal) * float(level)

            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, Usd.EditTarget(session)):
                if abs(level - 1.0) < 1e-3:
                    camera.GetFocalLengthAttr().Clear()
                else:
                    camera.GetFocalLengthAttr().Set(float(new_focal))
            self._current_level = float(level)
            return True
        except Exception:
            return False

    def snap_restore(self) -> None:
        """Clear any session-layer focal length override (used on view switch)."""
        self._clear_anim()
        self._update_sub = None
        try:
            import omni.usd
            from pxr import UsdGeom, Usd

            cam_path = self._cam_path_cache or self._camera_path()
            if not cam_path:
                return
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            cam_prim = stage.GetPrimAtPath(str(cam_path))
            if not (cam_prim and cam_prim.IsValid()):
                return
            camera = UsdGeom.Camera(cam_prim)
            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, Usd.EditTarget(session)):
                try:
                    camera.GetFocalLengthAttr().Clear()
                except Exception:
                    pass
        except Exception:
            pass
        self._original_focal = None
        self._current_level = 1.0
        self._cam_path_cache = None
