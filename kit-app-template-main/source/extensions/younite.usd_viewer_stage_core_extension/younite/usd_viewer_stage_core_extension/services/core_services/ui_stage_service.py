import time


class UiStageService:
    """
    Always-on UI/stage commands that must work even before appReady:
    - ui.ready: re-emit scene.loaded if already initialized

    Includes a lightweight streaming health monitor that logs diagnostics
    when the ui.ready frequency suggests a poisoned session.  No automatic
    restart is attempted — disabling livestream extensions cascades through
    the full dependency tree (messaging_core → all younite.*) and the
    recovery coroutine is cancelled by its own cascade, leaving the app
    permanently broken.
    """

    # ── streaming health-monitor tunables ────────────────────────────────
    _WD_THRESHOLD = 5
    _WD_WINDOW_SEC = 30.0

    def __init__(self, *, stage_manager, stage_readiness, track_task_cb=None, world_state=None, relight_cb=None):
        self._stage_manager = stage_manager
        self._stage_readiness = stage_readiness
        self._track_task = track_task_cb or (lambda t: t)
        self._world_state = world_state
        # Async: re-bake UsdLux IBL + snap sky dome (remount after the startup bake goes black).
        self._relight_cb = relight_cb
        self._subs = []

        # health-monitor state
        self._wd_ui_ready_times: list = []
        self._wd_warned = False
        self._logged_pre_init_ui_ready = False
        self._logged_pre_ready_ui_ready = False
        self._pending_late_connect_scene_loaded = False
        self._late_join_wait_task = None

    def start(self):
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler, order=0):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                try:
                    self._subs.append(
                        ed.observe_event(
                            observer_name=f"younite.usd_viewer_stage_core_extension/{name}",
                            event_name=name,
                            on_event=handler,
                            order=order,
                        )
                    )
                except Exception:
                    pass

            _observe("ui.ready", self._on_ui_ready)
            _observe("younite.cms.bootstrapReady", self._on_cms_bootstrap_ready)
            _observe("younite.cms.eventSceneReady", self._on_cms_bootstrap_ready)
        except Exception:
            pass

    def stop(self):
        self._subs.clear()
        self._track_task = None
        self._stage_manager = None
        self._stage_readiness = None
        self._pending_late_connect_scene_loaded = False
        try:
            if self._late_join_wait_task is not None:
                self._late_join_wait_task.cancel()
        except Exception:
            pass
        self._late_join_wait_task = None

    # ── core handlers ───────────────────────────────────────────────────

    def _on_ui_ready(self, _event):
        """Respond to client (re-request scene status / late connect): send current loading phase, then scene.loaded if ready."""
        try:
            import carb.eventdispatcher as _ed
            import carb as _carb

            ed = _ed.get_eventdispatcher()

            # Mark client as connected so high-frequency outbound events are gated
            try:
                _carb.settings.get_settings().set("/younite/client/connected", True)
            except Exception:
                pass

            # Streaming watchdog: track ui.ready frequency after initialization
            self._check_streaming_health()

            # Catalog + selection must reach the browser before scene.loaded so
            # useCmsEventSelectionRestore can send cmsEventSelect while the
            # overlay is still up. Do this on every ui.ready, including mid-boot.
            self._push_world_state()

            # If still loading, only report loading.phase — not scene.loaded.
            if not self._stage_readiness.is_initialized():
                self._dispatch_current_loading_phase(ed)
                if not self._logged_pre_init_ui_ready:
                    print(
                        "[ui_stage] ui.ready received — stage not yet initialized, "
                        "skipping scene.loaded (further ui.ready acks suppressed until ready)"
                    )
                    self._logged_pre_init_ui_ready = True
                return

            try:
                from younite.usd_viewer_stage_core_extension.stage_loading_phase import stage_loading_phase

                if not stage_loading_phase.is_ready() and not self._pending_late_connect_scene_loaded:
                    self._dispatch_current_loading_phase(ed)
                    if not self._logged_pre_ready_ui_ready:
                        print(
                            "[ui_stage] ui.ready received — loading phase not ready, "
                            "skipping scene.loaded"
                        )
                        self._logged_pre_ready_ui_ready = True
                    return
            except Exception:
                pass

            # Never send loading.phase:ready before the join restore. That event
            # drops the web overlay, then cmsEventSelect remounts avatars in view.
            if self._hold_for_client_cms_restore():
                already_holding = self._pending_late_connect_scene_loaded
                try:
                    from younite.usd_viewer_stage_core_extension.stage_loading_phase import (
                        PHASE_FINALIZING_WORLD,
                        stage_loading_phase,
                    )

                    stage_loading_phase.set_phase(
                        PHASE_FINALIZING_WORLD,
                        "Loading event content...",
                    )
                except Exception:
                    pass
                self._pending_late_connect_scene_loaded = True
                self._start_late_join_wait()
                if not already_holding:
                    print(
                        "[ui_stage] ui.ready received — holding scene.loaded "
                        "until client CMS restore"
                    )
                return

            self._dispatch_scene_loaded(ed)
        except Exception:
            pass

    def _on_cms_bootstrap_ready(self, _event=None) -> None:
        """Event-scene settle may finish before avatar USDZ compose — the wait task decides."""
        return

    def _dispatch_current_loading_phase(self, ed) -> None:
        try:
            import omni.kit.app as kit_app
            import carb

            from younite.usd_viewer_stage_core_extension.stage_loading_phase import stage_loading_phase

            phase = stage_loading_phase.get_phase()
            message = stage_loading_phase.get_message()
            kit_app.register_event_alias(carb.events.type_from_string("loading.phase"), "loading.phase")
            ed.dispatch_event("loading.phase", {"phase": phase, "message": message})
        except Exception:
            pass

    def _push_world_state(self) -> None:
        if not self._world_state:
            return
        try:
            self._world_state.push_snapshot()
        except Exception:
            pass

    def _hold_for_client_cms_restore(self) -> bool:
        try:
            from younite.cms_extension.extension import get_cms_api_service

            svc = get_cms_api_service()
            if svc is None:
                return False
            held = bool(svc.note_late_join())
            return held or bool(svc.is_bootstrap_pending())
        except Exception:
            return False

    def _start_late_join_wait(self) -> None:
        if self._late_join_wait_task is not None:
            return
        try:
            import asyncio

            import carb.eventdispatcher as _ed
            import omni.kit.app as kit_app

            from younite.cms_extension.extension import get_cms_api_service
            from younite.usd_viewer_stage_core_extension.stage_loading_phase import (
                PHASE_READY,
                stage_loading_phase,
            )

            async def _run() -> None:
                try:
                    svc = get_cms_api_service()
                    if svc is not None:
                        await svc.wait_until_join_restore_composed(kit_app.get_app())
                        if self._relight_cb is not None and svc.join_restore_remounted():
                            print("[ui_stage] late-join restore remounted event content — re-baking lights")
                            await self._relight_cb()
                    ed = _ed.get_eventdispatcher()
                    self._pending_late_connect_scene_loaded = False
                    self._dispatch_scene_loaded(ed)
                    stage_loading_phase.set_phase(PHASE_READY, "Ready")
                except asyncio.CancelledError:
                    return
                except Exception as exc:
                    print(f"[ui_stage] late-join CMS wait failed: {exc}")
                finally:
                    self._late_join_wait_task = None

            self._late_join_wait_task = asyncio.ensure_future(_run())
            if self._track_task:
                self._track_task(self._late_join_wait_task)
        except Exception as exc:
            print(f"[ui_stage] late-join CMS wait schedule failed: {exc}")
            self._late_join_wait_task = None

    def _dispatch_scene_loaded(self, ed) -> None:
        try:
            import omni.usd as _omni_usd
            import carb as _carb

            stage = _omni_usd.get_context().get_stage()
            scene_path = ""
            if stage:
                root = stage.GetRootLayer()
                scene_path = getattr(root, "identifier", "") or ""
            current_vt = str(_carb.settings.get_settings().get("/younite/camera/viewType") or "firstPerson")
            ed.dispatch_event("scene.loaded", {"scene": scene_path, "success": True, "viewType": current_vt})
            print(f"[ui_stage] dispatched scene.loaded (viewType={current_vt})")
        except Exception:
            pass

    # ── streaming health monitor (diagnostic only) ─────────────────────
    #
    # Detects rapid ui.ready frequency that indicates a poisoned NVST
    # session (e.g. incompatible browser where the data channel partially
    # works but video never starts).
    #
    # Recovery is NOT attempted automatically: disabling livestream
    # extensions cascades through the Kit dependency tree (messaging_core
    # depends on livestream.app → all younite.* extensions shut down) and
    # the recovery coroutine is cancelled by its own cascade, leaving the
    # app permanently dead.  Manual Kit restart is the safe recovery path.

    def _check_streaming_health(self):
        """Called from _on_ui_ready.  Logs a warning if ui.ready frequency is abnormal."""
        if not self._stage_readiness.is_initialized():
            return

        now = time.monotonic()
        self._wd_ui_ready_times.append(now)
        cutoff = now - self._WD_WINDOW_SEC
        self._wd_ui_ready_times = [t for t in self._wd_ui_ready_times if t >= cutoff]

        count = len(self._wd_ui_ready_times)
        if count >= self._WD_THRESHOLD and not self._wd_warned:
            self._wd_warned = True
            print(
                f"[ui_stage] streaming health: {count} ui.ready in {self._WD_WINDOW_SEC}s "
                f"— possible poisoned NVST session. Restart Kit to recover."
            )
