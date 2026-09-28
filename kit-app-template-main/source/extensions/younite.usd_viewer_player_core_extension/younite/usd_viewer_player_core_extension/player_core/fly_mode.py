from __future__ import annotations

from typing import Any

FLY_MODE_SETTING = "/younite/player/flyMode"


def is_fly_mode_enabled() -> bool:
    """Carb flag so other extensions (e.g. player click) can skip walks."""
    try:
        import carb.settings

        return bool(carb.settings.get_settings().get(FLY_MODE_SETTING))
    except Exception:
        return False


def teleport_cct(cct: Any, player_path: str, x: float, y: float, z: float) -> None:
    """Move the PhysX capsule to match a USD translate (ignores collision)."""
    if not cct:
        return
    path = str(player_path)
    try:
        if hasattr(cct, "teleport"):
            cct.teleport(path, x, y, z)
            return
    except Exception:
        pass
    try:
        if not hasattr(cct, "set_position"):
            return
        try:
            import carb

            cct.set_position(path, carb.Double3(x, y, z))
        except Exception:
            cct.set_position(path, x, y, z)
    except Exception:
        pass


class FlyModeController:
    """Dev noclip: camera-relative USD fly, no NavMesh / wall collision.

    Owns the toggle, CCT gravity/collision pause, and web/world-state ack.
    Per-frame motion lives in ``FirstPersonFlyMover``.
    """

    def __init__(self, host: Any):
        self._h = host
        self._sub = None

    def start(self) -> None:
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            kit_app.register_event_alias(
                carb.events.type_from_string("playerFlyModeSet"),
                "playerFlyModeSet",
            )
            ed = carb.eventdispatcher.get_eventdispatcher()
            self._sub = ed.observe_event(
                observer_name="younite.usd_viewer_player_core_extension/playerFlyModeSet",
                event_name="playerFlyModeSet",
                on_event=self._on_set,
                order=0,
            )
        except Exception as exc:
            print(f"[player_core] fly mode subscribe failed: {exc}")
            self._sub = None

    def stop(self) -> None:
        self._sub = None

    def _on_set(self, evt) -> None:
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            pl = normalize_event_payload(getattr(evt, "payload", None) or {})
            if "enabled" not in pl:
                return
            self.set_enabled(bool(pl.get("enabled")))
        except Exception as exc:
            print(f"[player_core] playerFlyModeSet handler failed: {exc}")

    def set_enabled(self, enabled: bool) -> None:
        h = self._h
        en = bool(enabled)
        was = bool(getattr(h, "_player_fly_mode", False))
        h._player_fly_mode = en
        try:
            settings = getattr(h, "_settings", None)
            if settings:
                settings.set(FLY_MODE_SETTING, en)
        except Exception:
            pass
        if en and not was:
            self._stop_auto_move()
            self._set_cct_gravity(False)
            self._set_cct_collision(False)
        elif was and not en:
            self._set_cct_collision(True)
            self._set_cct_gravity(True)
            self._sync_cct_to_player_usd()
        self._push_status()
        print(f"[player_core] fly mode={'on' if en else 'off'}")

    def _stop_auto_move(self) -> None:
        try:
            pcm = getattr(self._h, "_point_click_mover", None)
            if pcm and hasattr(pcm, "is_active") and pcm.is_active():
                pcm.stop()
        except Exception:
            pass

    def _push_status(self) -> None:
        enabled = bool(getattr(self._h, "_player_fly_mode", False))
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("playerFlyModeStatus", {"enabled": enabled})
        except Exception:
            pass
        try:
            from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
                get_world_state_sync_service,
            )

            wss = get_world_state_sync_service()
            if wss:
                wss.set("playerFlyMode", enabled)
        except Exception:
            pass

    def _cct(self) -> tuple[Any, str]:
        h = self._h
        cct = getattr(h, "_nv_cct_interface", None)
        path = getattr(h, "_player_character_path", None) or "/World/PlayerCharacter"
        return cct, str(path)

    def _call_cct(self, names: tuple[str, ...], enabled: bool, fallback: str) -> None:
        cct, path = self._cct()
        if not cct:
            return
        for method in names:
            if hasattr(cct, method):
                try:
                    getattr(cct, method)(path)
                    return
                except Exception:
                    pass
        if hasattr(cct, fallback):
            try:
                getattr(cct, fallback)(path, bool(enabled))
            except Exception:
                pass

    def _set_cct_gravity(self, enabled: bool) -> None:
        on, off = ("enable_gravity",), ("disable_gravity",)
        self._call_cct(on if enabled else off, enabled, "set_gravity_enabled")

    def _set_cct_collision(self, enabled: bool) -> None:
        on, off = ("enable_collision",), ("disable_collision",)
        self._call_cct(on if enabled else off, enabled, "set_collision_enabled")

    def _sync_cct_to_player_usd(self) -> None:
        cct, path = self._cct()
        if not cct:
            return
        try:
            import omni.usd as _omni_usd
            from pxr import Usd, UsdGeom

            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return
            prim = stage.GetPrimAtPath(path)
            if not prim or not prim.IsValid():
                return
            m = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            t = m.ExtractTranslation() if hasattr(m, "ExtractTranslation") else None
            if t is None:
                return
            teleport_cct(cct, path, float(t[0]), float(t[1]), float(t[2]))
        except Exception:
            pass
