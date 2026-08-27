"""Per-frame update loop (GLOBAL_EVENT_UPDATE) and small helpers."""
from __future__ import annotations


class _UpdateHandler:
    """Base supplying tick/update subscription and frame helpers."""

    # Settle margin (ms) after every coin payload reports loaded, before the
    # distance cull is allowed to hide far coins. Lets Hydra populate each coin
    # at least once so a later show/hide toggles a prim it already knows about —
    # this is what removes the cold-start "coin never appears" race.
    _COIN_CULL_SETTLE_MS = 750
    # Pills / near-hide / spatial enter do not need Kit-frame rate. ~10 Hz
    # matches projectables; at walk speed that is ~14 cm between checks.
    _PROXIMITY_INTERVAL_MS = 100

    def _start_update_loop(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._update_sub = ed.observe_event(
                observer_name="younite.interactions_extension/update",
                event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update,
                order=100,
            )
        except Exception as e:
            self._update_sub = None
            print(f"[interactions] update loop start failed: {e}")

    def _on_update(self, _e=None):
        reloaded_this_frame = False
        try:
            from younite.cms_extension.cms_api.runtime_manifest import (
                clear_config_reload_pending,
                peek_config_reload_pending,
            )

            if peek_config_reload_pending():
                try:
                    import omni.usd

                    stage = omni.usd.get_context().get_stage()
                    ready = bool(
                        stage
                        and self._config_loader._stage_ready_for_config_reload(stage)
                    )
                except Exception:
                    ready = False
                if ready and self._try_reload_config(force=True):
                    clear_config_reload_pending()
                    reloaded_this_frame = True
                    try:
                        self._defer_cms_manifest_notify()
                    except Exception as exc:
                        print(f"[interactions] after CMS manifest apply failed: {exc}")
        except Exception:
            pass
        try:
            self._rotation.tick()
        except Exception:
            pass
        try:
            if getattr(self, "_avatar_animation", None):
                self._avatar_animation.bootstrap_idle_loops()
                self._avatar_animation.tick()
        except Exception:
            pass
        try:
            if self._marker_service:
                _player_pos = self._get_player_world_pos()
                _mpu = 0.01
                try:
                    import omni.usd

                    _ctx = omni.usd.get_context()
                    _stage = _ctx.get_stage() if _ctx else None
                    if _stage:
                        _mpu = self._usd_helpers.get_stage_meters_per_unit(_stage)
                except Exception:
                    pass
                self._marker_service.update(
                    player_pos=_player_pos, meters_per_unit=_mpu
                )
        except Exception:
            pass
        try:
            if self._approach_service:
                self._approach_service.update()
        except Exception:
            pass

        # Keep NPC/icon proximity live during auto-move. The early return below
        # skips spatial triggers and projectables, but nearest-entity tracking
        # must still run (throttled) so leave-zone clears npcNearestUpdate
        # (greeting bubble + onboarding welcome dismiss on the web).
        now_ms = self._now_ms()
        prox_due = self._proximity_due(now_ms)
        if prox_due:
            try:
                self._nearest_npc.update(self._npc_registry)
                if getattr(self, "_avatar_animation", None):
                    self._avatar_animation.on_nearest_npc(
                        self._nearest_npc.nearest_id,
                        self._npc_registry,
                    )
            except Exception:
                pass
            try:
                import omni.usd

                _ctx = omni.usd.get_context()
                self._maybe_arm_coin_cull(now_ms, _ctx.get_stage() if _ctx else None)
            except Exception:
                pass
            try:
                self._nearest_icon.update(self._icon_registry)
            except Exception:
                pass
            try:
                import omni.usd

                _ctx = omni.usd.get_context()
                _stage = _ctx.get_stage() if _ctx else None
                _mpu = self._usd_helpers.get_stage_meters_per_unit(_stage) if _stage else 0.01
                _near_cull = getattr(self, "_proximity_near_cull", None)
                if _near_cull is not None:
                    # Near hide (1.2 m) must not wait for coin distance-cull arming —
                    # rich-media icons need hide as soon as the scene is ready.
                    _near_cull.set_armed(
                        getattr(self, "_coin_cull_scene_ready", False),
                        marker_service=self._marker_service,
                    )
                    _near_cull.update(
                        icon_registry=self._icon_registry,
                        npc_registry=self._npc_registry,
                        player_pos=self._get_player_world_pos(),
                        stage=_stage,
                        meters_per_unit=_mpu,
                        marker_service=self._marker_service,
                        coin_poi_max_visible_m=50.0,
                        is_avatar_chat_hidden=self._is_avatar_chat_hidden,
                    )
                    _pick_debug = getattr(self, "_cms_pick_collider_debug", None)
                    if _pick_debug is not None and _pick_debug.visible:
                        _hidden = frozenset(_near_cull.near_hidden_paths)
                        if _hidden != getattr(self, "_pick_debug_last_hidden", None):
                            self._pick_debug_last_hidden = _hidden
                            _pick_debug.sync(near_hidden=_hidden)
            except Exception:
                pass

        if self._auto_move_active and not getattr(self, "_auto_move_preserve_overlays", False):
            return

        if prox_due:
            try:
                if self._spatial_service:
                    self._spatial_service.update()
            except Exception:
                pass

        if not self._enabled_range:
            return
        try:
            import carb.settings

            if not carb.settings.get_settings().get("/younite/client/connected"):
                return
        except Exception:
            pass

        try:
            import omni.usd
            import omni.kit.viewport.utility as vp_util

            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage() if usd_context else None
            viewport = vp_util.get_active_viewport()
            viewport_api = viewport.viewport_api if viewport and hasattr(viewport, "viewport_api") else viewport
        except Exception:
            return

        if not reloaded_this_frame:
            try:
                from younite.cms_extension.cms_api.runtime_manifest import peek_config_reload_pending as _peek_pending

                if not _peek_pending():
                    result = self._config_loader.maybe_reload(
                        now_ms=now_ms,
                        stage=stage,
                        media_content_theme=self._read_media_content_theme(),
                    )
                    if result is not None:
                        self._apply_loaded_config(result)
            except Exception as exc:
                print(f"[interactions] periodic config reload failed: {exc}")

        try:
            self._projectables_loop.tick(
                now_ms=now_ms,
                stage=stage,
                viewport_api=viewport_api,
                usd_context=usd_context,
                projectable_points=self._projectable_points,
                near_hidden_paths=(
                    getattr(self._proximity_near_cull, "near_hidden_paths", None)
                    if getattr(self, "_proximity_near_cull", None) is not None
                    else None
                ),
            )
        except Exception:
            pass

    def _maybe_arm_coin_cull(self, now_ms: int, stage) -> None:
        """Arm the coin distance cull once every coin payload has loaded + settled.

        Until armed, :class:`NearestEntityTracker` skips its coin visibility
        block so all coins stay authored-visible (and therefore get populated by
        Hydra). The settle clock only starts once *every* ``coinPoi`` payload
        reports loaded, so a slow cold-start load simply defers the first hide
        instead of racing it.
        """
        tracker = getattr(self, "_nearest_icon", None)
        if tracker is None or getattr(self, "_coin_cull_armed", False):
            return
        if stage is None:
            return
        # Gate on the scene-ready milestone, not USD IsLoaded(): a payload reports
        # loaded as soon as it is *composed* (during loading_assets), which is long
        # before Hydra *populates* it on the GPU. scene.loaded only fires after the
        # stage_core Hydra/instancer + instanced-geometry frame-waits, so by then
        # every coin has been drawn at least once and a later hide/show is safe.
        if not getattr(self, "_coin_cull_scene_ready", False):
            self._coin_cull_loaded_since_ms = 0
            return
        total, loaded = self._coin_payload_load_status(stage)
        if total == 0 or loaded < total:
            self._coin_cull_loaded_since_ms = 0
            return
        if not getattr(self, "_coin_cull_loaded_since_ms", 0):
            self._coin_cull_loaded_since_ms = now_ms
            return
        if now_ms - self._coin_cull_loaded_since_ms >= self._COIN_CULL_SETTLE_MS:
            self._coin_cull_armed = True
            try:
                tracker.set_coin_cull_armed(True)
            except Exception:
                pass
            print(f"[interactions] coin cull armed ({total} coins loaded)")

    def _try_arm_coin_cull_now(self) -> None:
        """Arm coin distance cull during preSceneLoaded (loading overlay still up)."""
        tracker = getattr(self, "_nearest_icon", None)
        if tracker is None or getattr(self, "_coin_cull_armed", False):
            return
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            stage = None
        if stage is None:
            return
        total, loaded = self._coin_payload_load_status(stage)
        if total == 0:
            return
        if loaded < total:
            print(
                f"[interactions] coin cull deferred — payloads {loaded}/{total} "
                f"(will arm on update loop)"
            )
            return
        self._coin_cull_armed = True
        try:
            tracker.set_coin_cull_armed(True)
        except Exception:
            pass
        print(f"[interactions] coin cull armed ({total} coins loaded)")

    def _coin_payload_load_status(self, stage):
        """``(total, loaded)`` count of ``coinPoi`` ``CoinModel`` payloads."""
        total = 0
        loaded = 0
        registry = getattr(self, "_icon_registry", None) or {}
        for entry in registry.values():
            cfg = entry.get("icon_config") if isinstance(entry, dict) else None
            if not isinstance(cfg, dict) or cfg.get("mediaType") != "coinPoi":
                continue
            prim_path = entry.get("prim_path")
            if not prim_path:
                continue
            total += 1
            try:
                model_prim = stage.GetPrimAtPath(f"{prim_path}/CoinModel")
                if model_prim and model_prim.IsValid() and model_prim.IsLoaded():
                    loaded += 1
            except Exception:
                pass
        return total, loaded

    def _disarm_coin_cull(self) -> None:
        """Re-defer the cull so the settle window re-runs (stage open / reload)."""
        self._coin_cull_armed = False
        self._coin_cull_loaded_since_ms = 0
        tracker = getattr(self, "_nearest_icon", None)
        if tracker is not None:
            try:
                tracker.set_coin_cull_armed(False)
            except Exception:
                pass

    def _clear_interaction_state(self) -> None:
        try:
            self._nearest_npc.clear_and_dispatch()
            self._nearest_icon.clear_and_dispatch()
            self._projectables_loop.clear_sent()
        except Exception:
            pass
        self._last_proximity_ms = 0

    def _proximity_due(self, now_ms: int) -> bool:
        """True about every ``_PROXIMITY_INTERVAL_MS``; first call always runs."""
        last = int(getattr(self, "_last_proximity_ms", 0) or 0)
        if last and (int(now_ms) - last) < int(self._PROXIMITY_INTERVAL_MS):
            return False
        self._last_proximity_ms = int(now_ms)
        return True

    def _refresh_nearest_proximity(self) -> None:
        """Push current NPC/icon proximity to the web (client resync)."""
        try:
            self._nearest_npc.refresh_dispatch(self._npc_registry)
            self._nearest_icon.refresh_dispatch(self._icon_registry)
        except Exception:
            pass
        self._last_proximity_ms = self._now_ms()

    def _sync_proximity_after_world_ready(self) -> None:
        """Re-evaluate proximity when the player may already be inside a zone.

        Startup spawn (e.g. PlayerSpawnPoint_01 near Saga) often places the
        player inside an NPC radius before config/client/player pose are all
        ready. The per-frame tracker only dispatches on *change*, so a missed
        first delivery must be recovered with an explicit resync.
        """
        self._refresh_nearest_proximity()
        try:
            if self._spatial_service:
                self._spatial_service.update()
        except Exception:
            pass

    def _resync_proximity_near_cull(self) -> None:
        """Re-apply near hide after chat/overlay restore showed prims."""
        near_cull = getattr(self, "_proximity_near_cull", None)
        if near_cull is None:
            return
        try:
            import omni.usd

            ctx = omni.usd.get_context()
            stage = ctx.get_stage() if ctx else None
            if not stage:
                return
            mpu = self._usd_helpers.get_stage_meters_per_unit(stage)
            near_cull.resync(
                icon_registry=self._icon_registry,
                npc_registry=self._npc_registry,
                player_pos=self._get_player_world_pos(),
                stage=stage,
                meters_per_unit=mpu,
                marker_service=self._marker_service,
                coin_poi_max_visible_m=50.0,
                is_avatar_chat_hidden=self._is_avatar_chat_hidden,
            )
        except Exception:
            pass

    def _is_avatar_chat_hidden(self, anchor_path: str) -> bool:
        path = str(anchor_path or "").strip().rstrip("/")
        if not path:
            return False
        refs = getattr(self, "_avatar_chat_hide_refs", None) or {}
        return int(refs.get(path, 0)) > 0

    def _schedule_near_cull_resync(self, *, frames: int = 3) -> None:
        """Beat deferred chat ``MakeVisible`` resyncs with a short follow-up pass."""
        self._near_cull_resync_frames = max(int(frames), 1)
        if getattr(self, "_near_cull_resync_sub", None) is not None:
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_follow_up(_evt) -> None:
                remaining = int(getattr(self, "_near_cull_resync_frames", 0) or 0)
                if remaining <= 0:
                    self._near_cull_resync_sub = None
                    return
                remaining -= 1
                self._near_cull_resync_frames = remaining
                self._resync_proximity_near_cull()
                if remaining <= 0:
                    self._near_cull_resync_sub = None

            self._near_cull_resync_sub = ed.observe_event(
                observer_name="younite.interactions_extension/near_cull_resync",
                event_name=kit_app.GLOBAL_EVENT_UPDATE,
                on_event=_on_follow_up,
                order=150,
            )
        except Exception:
            self._near_cull_resync_sub = None

    def _refresh_pick_collider_bounds_now(self) -> int:
        paths = list(getattr(self, "_pick_bounds_refresh_paths", None) or [])
        if not paths:
            return 0
        try:
            import omni.usd

            from ..config_loader.session_collider import (
                refresh_cms_pick_collider_bounds_for_placements,
            )

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return 0
            n = refresh_cms_pick_collider_bounds_for_placements(stage, paths)
            if n:
                print(f"[interactions] cms pick collider bounds refreshed: {n}")
                self._sync_cms_pick_collider_debug_overlay()
            return n
        except Exception:
            return 0

    def _schedule_pick_collider_bounds_refresh(
        self, placement_paths, *, frames: int = 4, on_complete=None
    ) -> None:
        """Re-fit pick cubes after CMS icon payloads finish loading."""
        paths = [str(p).strip() for p in (placement_paths or []) if str(p).strip()]
        if not paths:
            if on_complete is not None:
                try:
                    on_complete()
                except Exception:
                    pass
            return
        self._pick_bounds_refresh_paths = paths
        self._pick_bounds_refresh_frames = max(int(frames), 1)
        if on_complete is not None:
            pending = getattr(self, "_pick_bounds_refresh_on_complete", None)
            if pending is None:
                self._pick_bounds_refresh_on_complete = [on_complete]
            elif on_complete not in pending:
                pending.append(on_complete)
        if getattr(self, "_pick_bounds_refresh_sub", None) is not None:
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_deferred(_evt) -> None:
                remaining = int(getattr(self, "_pick_bounds_refresh_frames", 0) or 0)
                if remaining <= 0:
                    self._pick_bounds_refresh_sub = None
                    return
                remaining -= 1
                self._pick_bounds_refresh_frames = remaining
                if remaining <= 0:
                    self._refresh_pick_collider_bounds_now()
                    callbacks = getattr(self, "_pick_bounds_refresh_on_complete", None) or []
                    self._pick_bounds_refresh_on_complete = None
                    for cb in callbacks:
                        try:
                            cb()
                        except Exception:
                            pass
                    self._pick_bounds_refresh_sub = None

            self._pick_bounds_refresh_sub = ed.observe_event(
                observer_name="younite.interactions_extension/pick_bounds_refresh",
                event_name=kit_app.GLOBAL_EVENT_UPDATE,
                on_event=_on_deferred,
                order=151,
            )
        except Exception:
            self._pick_bounds_refresh_sub = None
            if on_complete is not None:
                try:
                    on_complete()
                except Exception:
                    pass

    def _flush_projectables_now(self) -> None:
        """Republish projectable overlays immediately (e.g. after auto-move ends)."""
        try:
            import omni.usd
            import omni.kit.viewport.utility as vp_util

            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage() if usd_context else None
            viewport = vp_util.get_active_viewport()
            viewport_api = (
                viewport.viewport_api if viewport and hasattr(viewport, "viewport_api") else viewport
            )
            if not stage or not viewport_api:
                return
            self._projectables_loop.force_tick(
                now_ms=self._now_ms(),
                stage=stage,
                viewport_api=viewport_api,
                usd_context=usd_context,
                projectable_points=self._projectable_points,
                near_hidden_paths=(
                    getattr(self._proximity_near_cull, "near_hidden_paths", None)
                    if getattr(self, "_proximity_near_cull", None) is not None
                    else None
                ),
            )
        except Exception:
            pass

    def _get_player_world_pos(self):
        pls = getattr(self, "_player_location_service", None)
        if pls is None:
            try:
                from younite.usd_viewer_player_core_extension import extension as _player_core_mod

                inst = getattr(_player_core_mod, "_instance", None)
                if inst is not None:
                    pls = inst.get_player_location_service()
                    self._player_location_service = pls
            except Exception:
                pls = None
        return pls.get_player_world_position() if pls else None

    @staticmethod
    def _now_ms() -> int:
        try:
            import time

            return int(time.time() * 1000)
        except Exception:
            return 0

    @staticmethod
    def _read_media_content_theme() -> str:
        try:
            import carb.settings as cs

            v = cs.get_settings().get("/younite/media/contentTheme")
            if v:
                return str(v).strip() or "horseshow"
        except Exception:
            pass
        return "horseshow"
