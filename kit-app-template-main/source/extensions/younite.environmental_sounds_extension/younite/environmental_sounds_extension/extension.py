from typing import Optional

import omni.ext


class EnvironmentalSoundsExtension(omni.ext.IExt):
    """Publishes anchor catalog (v3) and periodic LOS audibility to the browser.

    Discovers ``environmental_sound_node_<groupId>_<suffix>`` Xforms, loads per-group
    loop files from CMS ``environmentalSound`` rows on the selected event (LOS tuning from
    ``environmental_sounds.json``), dispatches ``environmentalSoundsStatus``, then raycasts
    anchor → listener on an interval for ``environmentalSoundAudibility``.
    """

    EVENT_PUBLISH = "environmentalSoundsStatus"
    EVENT_REQUEST = "environmentalSounds.request"
    EVENT_AUDIBILITY = "environmentalSoundAudibility"
    EVENT_COVERAGE_VIZ = "showEnvironmentalSoundCoverageRequest"

    _CATALOG_RETRY_SEC = 2.0

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._last_config: Optional[dict] = None
        self._last_audibility: Optional[dict] = None
        self._last_publish_signature: Optional[str] = None
        self._audibility_accum_s = 0.0
        self._catalog_retry_accum_s = 0.0
        # True once CMS has no environmentalSound groups. The 2s catalog poll cannot
        # grow groups; cmsEnvironmentalSoundsChanged republishes on the next event.
        self._catalog_retry_paused = False
        self._check_interval_s = 5.0
        self._last_now_playing_log_sig: Optional[tuple] = None
        self._player_ready = False
        self._coverage_viz_visible = False

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import register_outbound_events

            register_outbound_events([self.EVENT_PUBLISH, self.EVENT_AUDIBILITY])

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _alias(name: str) -> None:
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass

            def _observe(name: str, handler, order: int = 0):
                _alias(name)
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.environmental_sounds_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=order,
                    )
                )

            _observe("omni.usd@stage_event", self._on_stage_event)
            _observe("younite.player.ready", self._on_player_ready)
            _observe("younite.stage.preSceneLoaded", self._on_pre_scene_loaded)
            _observe("scene.loaded", self._on_scene_loaded)
            _observe("ui.ready", self._on_ui_ready)
            _observe("younite.player.teleported", self._on_player_teleported)
            _observe("cameraHeightChange", self._on_camera_height_change, order=1)
            _observe("cmsEnvironmentalSoundsChanged", self._on_cms_environmental_sounds_changed)
            _observe(self.EVENT_REQUEST, self._on_request)
            _observe(self.EVENT_COVERAGE_VIZ, self._on_coverage_viz_request)
            _observe(kit_app.GLOBAL_EVENT_UPDATE, self._on_update)

            print("[environmental_sounds] extension started (LOS audibility)")
        except Exception as e:
            print(f"[environmental_sounds] startup failed: {e}")

    def on_shutdown(self):
        try:
            from .zone_coverage_viz import strip_overlay

            strip_overlay()
        except Exception:
            pass
        self._coverage_viz_visible = False
        if getattr(self, "_subs", None) is not None:
            self._subs.clear()

    def _catalog_signature(self, config: Optional[dict]) -> str:
        if not config or not config.get("enabled"):
            return "disabled"
        zones = config.get("zones") or []
        anchor_count = sum(len(z.get("anchors") or []) for z in zones if isinstance(z, dict))
        return f"{len(zones)}:{anchor_count}"

    def _publish(self, reason: str) -> None:
        try:
            from .anchor_catalog import build_zone_catalog, get_current_stage, log_published_catalog
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            stage = get_current_stage()
            if not stage:
                print(f"[environmental_sounds] publish skipped — no stage (reason={reason})")
                return

            config = build_zone_catalog(stage)
            self._last_config = config
            self._sync_catalog_retry_pause()
            if config:
                self._check_interval_s = float(config.get("checkIntervalSec", 5.0))

            dispatch_to_events2(self.EVENT_PUBLISH, {"config": config})

            signature = self._catalog_signature(config)
            if signature != self._last_publish_signature:
                self._last_publish_signature = signature
                log_published_catalog(config, reason)

            enabled = bool(config and config.get("enabled"))
            if enabled and self._player_ready:
                self._run_audibility_check(log=(reason == "player.ready"))
            if self._coverage_viz_visible and enabled:
                try:
                    from .zone_coverage_viz import build_overlay

                    build_overlay(config)
                except Exception as viz_err:
                    print(f"[environmental_sounds] coverage viz refresh failed: {viz_err}")
        except Exception as e:
            print(f"[environmental_sounds] publish failed ({reason}): {e}")

    def _get_player_position(self):
        try:
            from younite.usd_viewer_player_core_extension import extension as _pc

            inst = getattr(_pc, "_instance", None)
            if not inst:
                return None

            player_path = getattr(inst, "_player_character_path", None) or "/World/PlayerCharacter"
            import omni.usd
            from pxr import Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if stage:
                prim = stage.GetPrimAtPath(player_path)
                if prim and prim.IsValid():
                    cache = UsdGeom.XformCache(Usd.TimeCode.Default())
                    m = cache.GetLocalToWorldTransform(prim)
                    t = m.ExtractTranslation()
                    return (float(t[0]), float(t[1]), float(t[2]))

            pls = inst.get_player_location_service()
            if pls:
                pos = pls.get_player_world_position()
                if pos and len(pos) >= 3:
                    return pos
        except Exception as e:
            print(f"[environmental_sounds] player position lookup failed: {e}")
        return None

    def _run_audibility_check(
        self,
        *,
        log: bool = False,
        instant_cutoff: bool = False,
        force_redispatch: bool = False,
    ) -> None:
        config = self._last_config
        if not config or not config.get("enabled"):
            return

        pos = self._get_player_position()
        if not pos or len(pos) < 3:
            if log:
                print("[environmental_sounds] audibility skipped — player position unavailable")
            return

        try:
            from .zone_audibility import evaluate_zone_audibility
            from .zone_presence import log_now_playing, now_playing_log_signature
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            groups = evaluate_zone_audibility(config, pos)
            changed = groups != self._last_audibility
            if changed or instant_cutoff or force_redispatch:
                self._last_audibility = groups
                dispatch_to_events2(
                    self.EVENT_AUDIBILITY,
                    {
                        "groups": groups,
                        "playerPos": [float(pos[0]), float(pos[1]), float(pos[2])],
                        "instantCutoff": bool(instant_cutoff),
                    },
                )

            sig = now_playing_log_signature(groups, player_pos=pos)
            if sig != self._last_now_playing_log_sig:
                self._last_now_playing_log_sig = sig
                log_now_playing(groups, player_pos=pos)
        except Exception as e:
            print(f"[environmental_sounds] audibility check failed: {e}")

    def _sync_catalog_retry_pause(self) -> None:
        """Pause catalog polls when the selected event has no environmentalSound rows."""
        try:
            from younite.cms_extension.cms_environmental_sounds_registry import (
                get_cms_environmental_sound_groups,
            )

            self._catalog_retry_paused = not bool(get_cms_environmental_sound_groups())
        except Exception:
            self._catalog_retry_paused = False

    def _on_update(self, event) -> None:
        dt = self._read_dt(event)

        if self._catalog_retry_paused:
            return

        if not self._last_config or not self._last_config.get("enabled") or not self._player_ready:
            self._catalog_retry_accum_s += dt
            if self._catalog_retry_accum_s >= self._CATALOG_RETRY_SEC:
                self._catalog_retry_accum_s = 0.0
                try:
                    from .anchor_catalog import get_current_stage

                    if get_current_stage() and self._player_ready:
                        self._publish("catalog.retry")
                except Exception:
                    pass
            return

        self._audibility_accum_s += dt
        if self._audibility_accum_s >= self._check_interval_s:
            self._audibility_accum_s = 0.0
            self._run_audibility_check()

    @staticmethod
    def _read_dt(event) -> float:
        try:
            payload = getattr(event, "payload", None) or {}
            if isinstance(payload, dict):
                dt = float(payload.get("dt", 0.0))
            else:
                dt = 0.0
        except (TypeError, ValueError):
            dt = 0.0
        if dt <= 0.0:
            dt = 1.0 / 60.0
        return dt

    def _on_stage_event(self, event) -> None:
        try:
            from omni.usd import StageEventType

            et = int(getattr(event, "type", 0))
            if et == int(StageEventType.OPENED):
                self._player_ready = False
                self._catalog_retry_paused = False
                self._last_audibility = None
                self._last_now_playing_log_sig = None
                self._last_publish_signature = None
                self._coverage_viz_visible = False
                try:
                    from .zone_coverage_viz import strip_overlay

                    strip_overlay()
                except Exception:
                    pass
                self._publish("stage.opened")
        except Exception as e:
            print(f"[environmental_sounds] stage event failed: {e}")

    def _on_player_ready(self, event) -> None:
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            if bool(payload.get("success", True)):
                self._player_ready = True
                self._publish("player.ready")
        except Exception as e:
            print(f"[environmental_sounds] player.ready handler failed: {e}")

    def _stage_fully_initialized(self) -> bool:
        try:
            from younite.usd_viewer_stage_core_extension.stage_readiness import stage_readiness

            return stage_readiness.is_initialized()
        except Exception:
            return False

    def _redispatch_audibility_if_ready(self) -> None:
        """Re-push current zone gains after browser reconnect (catalog unchanged)."""
        if not self._player_ready or not self._stage_fully_initialized():
            return
        config = self._last_config
        if not config or not config.get("enabled"):
            return
        self._run_audibility_check(force_redispatch=True)

    def _on_pre_scene_loaded(self, _event) -> None:
        """Initial audibility while the loading overlay is still visible."""
        self._redispatch_audibility_if_ready()

    def _on_ui_ready(self, _event) -> None:
        """Re-push audibility after browser refresh/reconnect (web resets gain state)."""
        self._redispatch_audibility_if_ready()

    def _on_scene_loaded(self, _event) -> None:
        """Startup complete — web may have reset zone gains during loading."""
        self._redispatch_audibility_if_ready()

    def _on_player_teleported(self, _event) -> None:
        if not self._player_ready:
            return
        self._run_audibility_check(instant_cutoff=True)

    def _on_camera_height_change(self, _event) -> None:
        if not self._player_ready:
            return
        self._run_audibility_check()

    def _on_cms_environmental_sounds_changed(self, _event) -> None:
        """CMS event selection changed — rebuild catalog (CMS-only loop files)."""
        self._catalog_retry_paused = False
        self._last_audibility = None
        self._last_now_playing_log_sig = None
        self._last_publish_signature = None
        self._publish("cms.event.changed")
        if self._player_ready:
            self._run_audibility_check(instant_cutoff=True)

    def _on_request(self, _event) -> None:
        if not self._player_ready:
            return
        if self._last_config and self._last_config.get("enabled"):
            self._redispatch_audibility_if_ready()
            return
        self._publish("request")

    def _on_coverage_viz_request(self, event) -> None:
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            from .zone_coverage_viz import set_coverage_visible

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            visible = bool(payload.get("visible", False))
            self._coverage_viz_visible = visible
            catalog = self._last_config
            if visible and (not catalog or not catalog.get("enabled")):
                self._publish("coverage.viz")
                catalog = self._last_config
            set_coverage_visible(visible, catalog)
        except Exception as e:
            print(f"[environmental_sounds] coverage viz request failed: {e}")
