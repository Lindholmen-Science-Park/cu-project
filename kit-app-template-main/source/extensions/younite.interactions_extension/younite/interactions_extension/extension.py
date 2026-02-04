from __future__ import annotations

import omni.ext


class InteractionsExtension(omni.ext.IExt):
    """
    Range-based interactions (overlay) + clickables (actions) extension.

    - Range-based interactions: project anchors/world points to screen and publish `uiInteractionBoxesUpdate`
    - Clickables: consume `younite.pick.response` (intent pointClick), match hit primPath to config clickables,
      run actions via ActionHandlerService, else emit `younite.navigation.requestPoint`
    """

    UPDATE_EVENT = "uiInteractionBoxesUpdate"
    WEB_ACTION_EVENT = "interactionTriggered"
    NAV_REQUEST_EVENT = "younite.navigation.requestPoint"

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._update_sub = None

        self._enabled_range = True  # Auto-on when scene has interactions; web can send uiInteractionBoxesToggle(enabled: false) to hide
        self._min_interval_ms = 100
        self._last_sent_ms = 0

        self._settings = None
        try:
            import carb.settings as carb_settings

            self._settings = carb_settings.get_settings()
            self._enabled_range = bool(
                self._settings.get("/exts/younite.interactions_extension/range_overlays_enabled")
            )
            self._min_interval_ms = int(self._settings.get("/exts/younite.interactions_extension/update_interval_ms") or 100)
        except Exception:
            pass

        from .projection_service import ProjectionService
        from .action_handler_service import ActionHandlerService
        from younite.messaging_core_extension.message_utils import register_outbound_events

        self._projection = ProjectionService(name_prefix="iBox_")

        def _dispatch(name: str, payload: dict) -> None:
            try:
                import carb.eventdispatcher

                carb.eventdispatcher.get_eventdispatcher().dispatch_event(name, payload if isinstance(payload, dict) else {})
            except Exception:
                pass

        self._action_handler = ActionHandlerService(dispatch_event=_dispatch, emit_web_event=_dispatch)

        # Config
        self._cfg_mtime = 0
        self._cfg_last_check_ms = 0
        self._cfg_warned_missing = False
        self._raw_cfg = None
        self._last_scene_key = ""
        self._interactions = []  # filtered list
        self._clickables_by_path = {}

        # Ensure outbound events are forwarded to web client
        try:
            register_outbound_events([self.UPDATE_EVENT, self.WEB_ACTION_EVENT])
        except Exception:
            pass

        # Subscribe to picking responses (click routing)
        self._subscribe_events()

        # Start update loop for range-based overlays
        self._start_update_loop()

        try:
            print(f"[interactions] started (rangeOverlays=auto when scene has data, intervalMs={self._min_interval_ms})")
        except Exception:
            pass

    # ----------------------------
    # Config loading + scene filter
    # ----------------------------
    def _get_config_path(self) -> str:
        # Settings override
        try:
            if self._settings:
                p = str(self._settings.get("/exts/younite.interactions_extension/data_file") or "").strip()
                if p:
                    return p
        except Exception:
            pass

        # Default: `<kit_root>/source/data/interactions.json`
        try:
            from pathlib import Path

            here = Path(__file__).resolve()
            probe = here
            for _ in range(12):
                if probe.name.lower() == "source" and (probe / "data" / "interactions.json").exists():
                    return str(probe / "data" / "interactions.json")
                if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data" / "interactions.json").exists():
                    return str(probe / "source" / "data" / "interactions.json")
                if probe.parent == probe:
                    break
                probe = probe.parent
        except Exception:
            pass
        return ""

    @staticmethod
    def _scene_candidates_from_stage(stage) -> set[str]:
        out = set()
        try:
            if not stage:
                return out
            root = stage.GetRootLayer()
            ident = str(getattr(root, "identifier", "") or "").strip()
            if ident:
                out.add(ident)
                # basename without extension
                try:
                    import os

                    base = os.path.basename(ident)
                    if base:
                        out.add(base)
                        if "." in base:
                            out.add(base.rsplit(".", 1)[0])
                except Exception:
                    pass
        except Exception:
            pass
        return out

    def _maybe_reload_config(self, *, now_ms: int, stage=None) -> None:
        try:
            last_check = int(getattr(self, "_cfg_last_check_ms", 0) or 0)
            if (now_ms - last_check) < 1000:
                # Still allow re-filter when scene changes
                pass
            self._cfg_last_check_ms = int(now_ms)
        except Exception:
            self._cfg_last_check_ms = int(now_ms)

        path = self._get_config_path()
        if not path:
            return

        candidates = self._scene_candidates_from_stage(stage)
        scene_key = "|".join(sorted(candidates))

        try:
            import os

            mtime = int(os.path.getmtime(path))
            same_file = int(getattr(self, "_cfg_mtime", 0) or 0) == mtime
            if same_file and scene_key == str(getattr(self, "_last_scene_key", "") or ""):
                return
            self._cfg_mtime = mtime
        except Exception:
            if not self._cfg_warned_missing:
                self._cfg_warned_missing = True
                print(f"[interactions] ⚠️ config missing/unreadable: {path}")
            return

        raw = None
        # Load from disk only when file changed or we have no cached raw config
        if not same_file or self._raw_cfg is None:
            try:
                import json

                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f) or {}
                self._raw_cfg = raw
            except Exception:
                return
        else:
            raw = self._raw_cfg or {}

        def _scene_match(entry: dict) -> bool:
            s = entry.get("scene", None)
            if s is None or str(s).strip() == "":
                return True
            return str(s) in candidates

        interactions = []
        try:
            for it in list(raw.get("interactions") or []):
                if not isinstance(it, dict):
                    continue
                if not _scene_match(it):
                    continue
                _id = str(it.get("id") or "").strip()
                if not _id:
                    continue
                interactions.append(dict(it))
        except Exception:
            interactions = []

        clickables_by_path = {}
        try:
            for c in list(raw.get("clickables") or []):
                if not isinstance(c, dict):
                    continue
                if not _scene_match(c):
                    continue
                prim_path = str(c.get("primPath") or "").strip()
                if not prim_path:
                    continue
                clickables_by_path[prim_path] = dict(c)
        except Exception:
            clickables_by_path = {}

        self._interactions = interactions
        self._clickables_by_path = clickables_by_path
        self._last_scene_key = scene_key
        try:
            print(f"[interactions] loaded config: interactions={len(interactions)}, clickables={len(clickables_by_path)} ({path})")
        except Exception:
            pass

    # ----------------------------
    # Event subscriptions
    # ----------------------------
    def _subscribe_events(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.interactions_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            def _on_pick_response(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                intent = str(payload.get("intent") or "")
                if intent != "pointClick":
                    return

                # Ensure config is loaded and scene-filtered for current stage even if range overlays are disabled.
                try:
                    import omni.usd

                    stage = omni.usd.get_context().get_stage()
                except Exception:
                    stage = None
                try:
                    self._maybe_reload_config(now_ms=int(self._now_ms()), stage=stage)
                except Exception:
                    pass

                hit = payload.get("hit") or {}
                if not isinstance(hit, dict):
                    hit = {}
                prim_path = str(hit.get("primPath") or hit.get("colliderPrimPath") or hit.get("bodyPrimPath") or "").strip()
                by_path = getattr(self, "_clickables_by_path", {}) or {}

                # Match clickables (ancestor walk)
                clickable = None
                if prim_path:
                    probe = prim_path
                    while probe:
                        if probe in by_path:
                            clickable = by_path.get(probe)
                            break
                        if probe == "/":
                            break
                        if "/" not in probe.strip("/"):
                            probe = "/"
                        else:
                            probe = probe.rsplit("/", 1)[0] or "/"

                world = None
                try:
                    w = hit.get("world") if isinstance(hit, dict) else None
                    if isinstance(w, dict):
                        world = (float(w.get("x")), float(w.get("y")), float(w.get("z")))
                except Exception:
                    world = None

                if clickable:
                    interactable_id = str(clickable.get("id") or probe or prim_path or "clickable")
                    actions = []
                    try:
                        actions = list(((clickable.get("actions") or {}).get("onClick") or []))
                    except Exception:
                        actions = []
                    try:
                        wx, wy, wz = world if world else (0, 0, 0)
                        print(f"[interactions] clicked: {interactable_id} at ({wx:.1f}, {wy:.1f}, {wz:.1f})")
                    except Exception:
                        pass
                    self._action_handler.execute_onclick(interactable_id=interactable_id, actions=actions)
                    return

                # Not clickable → navigation request only when web has point-click movement enabled
                allow_nav = bool(payload.get("allowNavigation", False))
                if world is not None and allow_nav:
                    try:
                        import carb.eventdispatcher as _ed

                        _ed.get_eventdispatcher().dispatch_event(
                            self.NAV_REQUEST_EVENT,
                            {"world": {"x": world[0], "y": world[1], "z": world[2]}},
                        )
                    except Exception:
                        pass

            def _on_interaction_boxes_toggle(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._enabled_range = bool(payload.get("enabled", False))

            _observe("younite.pick.response", _on_pick_response)
            _observe("uiInteractionBoxesToggle", _on_interaction_boxes_toggle)
        except Exception as e:
            print(f"[interactions] subscribe failed: {e}")

    # ----------------------------
    # Update loop (range-based overlays)
    # ----------------------------
    def _start_update_loop(self) -> None:
        try:
            import omni.kit.app as kit_app

            app = kit_app.get_app()
            self._update_sub = app.get_update_event_stream().create_subscription_to_pop(
                self._on_update,
                name="InteractionsUpdate",
            )
        except Exception as e:
            self._update_sub = None
            print(f"[interactions] update loop start failed: {e}")

    @staticmethod
    def _now_ms() -> int:
        try:
            import time

            return int(time.time() * 1000)
        except Exception:
            return 0

    @staticmethod
    def _get_stage_meters_per_unit(stage) -> float:
        try:
            mpu = stage.GetMetadata("metersPerUnit")
            mpu = float(mpu) if mpu is not None else 0.01
            return mpu if mpu > 0 else 0.01
        except Exception:
            return 0.01

    @staticmethod
    def _get_player_world_pos(stage):
        try:
            from pxr import UsdGeom
        except Exception:
            return None
        try:
            prim = stage.GetPrimAtPath("/World/PlayerCharacter")
            if not (prim and prim.IsValid()):
                return None
            cache = UsdGeom.XformCache()
            m = cache.GetLocalToWorldTransform(prim)
            if hasattr(m, "ExtractTranslation"):
                t = m.ExtractTranslation()
                return (float(t[0]), float(t[1]), float(t[2]))
            return (float(m[3][0]), float(m[3][1]), float(m[3][2]))
        except Exception:
            return None

    def _on_update(self, _e=None):
        if not getattr(self, "_enabled_range", True):
            return

        now_ms = int(self._now_ms())
        try:
            import omni.usd
            import omni.kit.viewport.utility as vp_util
            import carb.eventdispatcher as ed

            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage() if usd_context else None
            viewport = vp_util.get_active_viewport()
            viewport_api = viewport.viewport_api if viewport and hasattr(viewport, "viewport_api") else viewport

            # Reload config (scene-filtered) as needed
            self._maybe_reload_config(now_ms=now_ms, stage=stage)

            # No interactions for this scene: skip all work (no polling, no projection, no dispatch)
            interactions = list(getattr(self, "_interactions", []) or [])
            if not interactions:
                return
            if not stage or not viewport_api:
                return

            if (now_ms - int(self._last_sent_ms)) < int(self._min_interval_ms):
                return
            self._last_sent_ms = now_ms

            meters_per_unit = self._get_stage_meters_per_unit(stage)
            player_pos = self._get_player_world_pos(stage)

            self._projection.maybe_refresh_cache(stage=stage, now_ms=now_ms)

            items = []
            for cfg in interactions:
                try:
                    _id = str(cfg.get("id") or "").strip()
                    if not _id:
                        continue

                    # Determine world position (USD prim anchor preferred, else coords in cfg)
                    world = None
                    prim_path = self._projection.get_anchor_path(_id)
                    if prim_path:
                        world = self._projection.get_anchor_world(stage, prim_path)
                    if world is None:
                        wc = cfg.get("usdWorldCoordinates", None)
                        if isinstance(wc, (list, tuple)) and len(wc) >= 3:
                            world = (float(wc[0]), float(wc[1]), float(wc[2]))
                            prim_path = f"/VirtualInteractions/{_id}"
                    if world is None:
                        continue

                    # Range gating
                    r = cfg.get("rangeMeters", None)
                    if r is not None and player_pos is not None:
                        dx = float(world[0]) - float(player_pos[0])
                        dy = float(world[1]) - float(player_pos[1])
                        dz = float(world[2]) - float(player_pos[2])
                        dist_units = (dx * dx + dy * dy + dz * dz) ** 0.5
                        dist_m = float(dist_units) * float(meters_per_unit)
                        if dist_m > float(r):
                            continue

                    screen, in_view = self._projection.world_to_screen(world=world, viewport_api=viewport_api, usd_context=usd_context)
                    if not in_view or screen is None:
                        continue

                    ui = cfg.get("ui") if isinstance(cfg.get("ui"), dict) else {}

                    items.append(
                        {
                            "id": _id,
                            "path": prim_path or f"/VirtualInteractions/{_id}",
                            "world": {"x": float(world[0]), "y": float(world[1]), "z": float(world[2])},
                            "screen": {"x": int(screen[0]), "y": int(screen[1])},
                            "inView": True,
                            "ui": dict(ui or {}),
                        }
                    )
                except Exception:
                    continue

            # Viewport resolution for coordinate mapping on web
            res = self._projection._get_viewport_resolution(viewport_api)
            payload = {"timestampMs": now_ms, "viewport": {"width": int(res[0]), "height": int(res[1])} if res else None, "items": items}

            ed.get_eventdispatcher().dispatch_event(self.UPDATE_EVENT, payload)
        except Exception:
            return

    def on_shutdown(self):
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []

        try:
            if getattr(self, "_update_sub", None):
                self._update_sub.unsubscribe()
        except Exception:
            pass
        self._update_sub = None

        self._projection = None
        self._action_handler = None
        self._settings = None

