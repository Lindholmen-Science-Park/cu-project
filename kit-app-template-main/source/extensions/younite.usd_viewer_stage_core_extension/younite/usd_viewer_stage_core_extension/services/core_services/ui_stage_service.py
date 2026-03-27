import asyncio
import time


class UiStageService:
    """
    Always-on UI/stage commands that must work even before appReady:
    - ui.ready: re-emit scene.loaded if already initialized
    - getChildrenRequest: stage tree browsing in the web UI

    Also embeds a **streaming watchdog**: when an incompatible browser poisons
    the NVST streaming session, this service detects the failure pattern and
    recovers by restarting the livestream extensions.  See _check_streaming_health().
    """

    # ── streaming watchdog tunables ─────────────────────────────────────
    _WD_THRESHOLD = 5
    _WD_WINDOW_SEC = 30.0
    _WD_COOLDOWN_SEC = 60.0
    _WD_MAX_RESETS = 3
    _WD_NO_CLIENT_TIMEOUT_SEC = 120.0
    _WD_DISABLE_SETTLE_FRAMES = 60
    _WD_ENABLE_SETTLE_FRAMES = 30

    _LIVESTREAM_EXTS_DISABLE = [
        "omni.kit.livestream.app",
        "omni.services.livestream.webrtc",
        "omni.kit.livestream.webrtc",
    ]
    _LIVESTREAM_EXTS_ENABLE = list(reversed(_LIVESTREAM_EXTS_DISABLE))

    def __init__(self, *, stage_manager, stage_readiness, track_task_cb=None):
        self._stage_manager = stage_manager
        self._stage_readiness = stage_readiness
        self._track_task = track_task_cb or (lambda t: t)
        self._subs = []

        # watchdog state
        self._wd_ui_ready_times: list = []
        self._wd_reset_count = 0
        self._wd_last_reset_time = 0.0
        self._wd_resetting = False
        self._wd_no_client_reset_done = False
        self._wd_initialized_time = 0.0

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
            _observe("getChildrenRequest", self._on_get_children)

            # Per-frame update for the no-client timeout watchdog check
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.usd_viewer_stage_core_extension/wd_update",
                    event_name=kit_app.GLOBAL_EVENT_UPDATE,
                    on_event=self._wd_on_update,
                    order=0,
                )
            )
        except Exception:
            pass

    def stop(self):
        self._subs.clear()

    # ── core handlers ───────────────────────────────────────────────────

    def _on_ui_ready(self, _event):
        """Respond to client (re-request scene status / late connect): send current loading phase, then scene.loaded if ready."""
        try:
            import carb.eventdispatcher as _ed
            import omni.kit.app as kit_app
            import carb as _carb

            ed = _ed.get_eventdispatcher()

            # Mark client as connected so high-frequency outbound events are gated
            try:
                _carb.settings.get_settings().set("/younite/client/connected", True)
            except Exception:
                pass

            # Always send current loading phase so client shows correct step (e.g. connected during setup)
            try:
                from younite.usd_viewer_stage_core_extension.stage_loading_phase import stage_loading_phase
                phase = stage_loading_phase.get_phase()
                message = stage_loading_phase.get_message()
                payload = {"phase": phase, "message": message}
                kit_app.register_event_alias(
                    __import__("carb").events.type_from_string("loading.phase"), "loading.phase"
                )
                ed.dispatch_event("loading.phase", payload)
                print(f"[ui_stage] ui.ready received — dispatched loading.phase: {phase}")
            except Exception:
                pass

            # Streaming watchdog: track ui.ready frequency after initialization
            self._check_streaming_health()

            # If already initialized, send scene.loaded so client can leave loading overlay
            if not self._stage_readiness.is_initialized():
                print("[ui_stage] ui.ready received — stage not yet initialized, skipping scene.loaded")
                return
            import omni.usd as _omni_usd

            stage = _omni_usd.get_context().get_stage()
            scene_path = ""
            if stage:
                root = stage.GetRootLayer()
                scene_path = getattr(root, "identifier", "") or ""
            current_vt = str(_carb.settings.get_settings().get("/younite/camera/viewType") or "firstPerson")
            ed.dispatch_event("scene.loaded", {"scene": scene_path, "success": True, "viewType": current_vt})
            print(f"[ui_stage] ui.ready received — dispatched scene.loaded (viewType={current_vt})")
        except Exception:
            pass

    def _on_get_children(self, event):
        try:
            if not self._stage_manager:
                return
            payload = getattr(event, "payload", None) or {}
            prim_path = payload.get("prim_path", "/")
            filters = payload.get("filters")
            children = self._stage_manager.get_children(prim_path=prim_path, filters=filters)
            import carb.eventdispatcher as _ed

            _ed.get_eventdispatcher().dispatch_event("getChildrenResponse", {"prim_path": prim_path, "children": children})
        except Exception:
            pass

    # ── streaming watchdog ──────────────────────────────────────────────
    #
    # Detects poisoned NVST streaming sessions (e.g. incompatible browser
    # handshake failure) and recovers by restarting the livestream extensions.
    #
    # Detection:
    #   1. ui.ready frequency — after Kit is fully initialized, the web client
    #      should send 1-2 ui.ready messages then settle.  If _WD_THRESHOLD+
    #      arrive within _WD_WINDOW_SEC, the data channel partially works but
    #      video never starts → poisoned session.
    #   2. No-client timeout — Kit ready for _WD_NO_CLIENT_TIMEOUT_SEC with
    #      /younite/client/connected still False → preemptive reset (even the
    #      data channel may not connect).
    #
    # Recovery: disable livestream extensions, wait for port release, re-enable.
    # The web client's existing retry + handleUnexpectedStop reconnects automatically.

    def _check_streaming_health(self):
        """Called from _on_ui_ready.  Counts post-initialization ui.ready frequency."""
        if self._wd_resetting:
            return
        if not self._stage_readiness.is_initialized():
            return

        now = time.monotonic()

        # Record the moment we first see an initialized state (for no-client timeout)
        if self._wd_initialized_time == 0.0:
            self._wd_initialized_time = now
            self._wd_ui_ready_times.clear()
            self._wd_no_client_reset_done = False
            print("[ui_stage] streaming watchdog active — monitoring ui.ready frequency")

        self._wd_ui_ready_times.append(now)
        cutoff = now - self._WD_WINDOW_SEC
        self._wd_ui_ready_times = [t for t in self._wd_ui_ready_times if t >= cutoff]

        count = len(self._wd_ui_ready_times)
        if count < self._WD_THRESHOLD:
            return

        if not self._wd_can_reset():
            if count == self._WD_THRESHOLD and self._wd_reset_count >= self._WD_MAX_RESETS:
                print(
                    f"[ui_stage] streaming watchdog: {count} ui.ready in {self._WD_WINDOW_SEC}s "
                    f"but max resets ({self._WD_MAX_RESETS}) reached — restart Kit to recover"
                )
            return

        print(
            f"[ui_stage] streaming watchdog: {count} ui.ready in {self._WD_WINDOW_SEC}s "
            f"after scene.loaded — triggering streaming reset "
            f"#{self._wd_reset_count + 1}/{self._WD_MAX_RESETS}"
        )
        self._wd_trigger_reset()

    def _wd_on_update(self, _event):
        """No-client timeout: Kit ready but no one ever connected → preemptive reset."""
        if self._wd_resetting or self._wd_no_client_reset_done:
            return
        if not self._stage_readiness.is_initialized():
            return
        if self._wd_initialized_time == 0.0:
            self._wd_initialized_time = time.monotonic()

        try:
            import carb
            connected = carb.settings.get_settings().get("/younite/client/connected")
            if connected:
                self._wd_no_client_reset_done = True
                return
        except Exception:
            return

        elapsed = time.monotonic() - self._wd_initialized_time
        if elapsed < self._WD_NO_CLIENT_TIMEOUT_SEC:
            return

        self._wd_no_client_reset_done = True
        if not self._wd_can_reset():
            return

        print(
            f"[ui_stage] streaming watchdog: no client connected {self._WD_NO_CLIENT_TIMEOUT_SEC:.0f}s "
            f"after scene.loaded — preemptive streaming reset "
            f"#{self._wd_reset_count + 1}/{self._WD_MAX_RESETS}"
        )
        self._wd_trigger_reset()

    def _wd_can_reset(self) -> bool:
        if self._wd_reset_count >= self._WD_MAX_RESETS:
            return False
        if (time.monotonic() - self._wd_last_reset_time) < self._WD_COOLDOWN_SEC:
            return False
        return True

    def _wd_trigger_reset(self):
        self._wd_resetting = True
        self._wd_ui_ready_times.clear()
        self._track_task(asyncio.ensure_future(self._wd_reset_streaming()))

    async def _wd_reset_streaming(self):
        try:
            import omni.kit.app as kit_app
            import carb

            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()

            print("[ui_stage] === STREAMING RESET START ===")
            print("[ui_stage] Disabling livestream extensions...")
            for ext_name in self._LIVESTREAM_EXTS_DISABLE:
                try:
                    ext_mgr.set_extension_enabled(ext_name, False)
                    print(f"[ui_stage]   disabled {ext_name}")
                except Exception as e:
                    print(f"[ui_stage]   warning: {ext_name}: {e}")

            try:
                carb.settings.get_settings().set("/younite/client/connected", False)
            except Exception:
                pass

            print(
                f"[ui_stage] Waiting {self._WD_DISABLE_SETTLE_FRAMES} frames "
                f"for port release and cleanup..."
            )
            for _ in range(self._WD_DISABLE_SETTLE_FRAMES):
                await app.next_update_async()

            print("[ui_stage] Re-enabling livestream extensions...")
            for ext_name in self._LIVESTREAM_EXTS_ENABLE:
                try:
                    ext_mgr.set_extension_enabled(ext_name, True)
                    print(f"[ui_stage]   enabled {ext_name}")
                except Exception as e:
                    print(f"[ui_stage]   warning: {ext_name}: {e}")

            print(
                f"[ui_stage] Waiting {self._WD_ENABLE_SETTLE_FRAMES} frames "
                f"for streaming initialization..."
            )
            for _ in range(self._WD_ENABLE_SETTLE_FRAMES):
                await app.next_update_async()

            self._wd_reset_count += 1
            self._wd_last_reset_time = time.monotonic()
            self._wd_resetting = False

            print(
                f"[ui_stage] === STREAMING RESET #{self._wd_reset_count} COMPLETE === "
                f"Ready for new connections."
            )

        except Exception as e:
            print(f"[ui_stage] streaming reset failed: {e}")
            self._wd_resetting = False

