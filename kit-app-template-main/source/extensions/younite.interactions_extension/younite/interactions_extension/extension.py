"""InteractionsExtension — lifecycle & coordinator for the interactions subsystem.

The heavy lifting is split across focused sibling modules:

* :mod:`.usd_helpers`                — stateless prim/stage helpers
* :mod:`.rotation_service`           — smooth Y-axis prim rotations
* :mod:`.config_loader`              — ``interactions.json`` reload + v1/v2 parsing
* :mod:`.projection_service`         — world-to-screen projection
* :mod:`.spatial_trigger_service`    — proximity / volume trigger evaluation
* :mod:`.nearest_entity_tracker`     — closest-NPC / closest-icon dispatch
* :mod:`.projectables_loop`          — per-frame projectable overlay pipeline
* :mod:`.click_router`               — pick-response → clickable / approach / actions
* :mod:`.action_handler_service`     — onClick action dispatch (3D + web)
* :mod:`.approach_service`           — walk-then-act deferral
* :mod:`.interaction_marker_service` — 3D tetrahedron markers

Kit is the single source of truth: the web receives the current set of
points via ``interactionPointsSync`` and reacts to per-point events. New
interaction types are added by extending :mod:`.config_loader` and
(usually) registering a handler on the web side.
"""
from __future__ import annotations

import omni.ext


class InteractionsExtension(omni.ext.IExt):
    """Unified spatial interactions extension.

    - Proximity / volume triggers: per-frame check, dispatch ``interactionPointTriggered``
    - Projectable overlays: throttled projection to screen coordinates
    - Clickables: consume ``younite.pick.response``, route to ActionHandlerService
    - Kit is the single source of truth; web receives definitions via ``interactionPointsSync``
    """

    UPDATE_EVENT = "uiInteractionBoxesUpdate"
    WEB_ACTION_EVENT = "interactionTriggered"
    NAV_REQUEST_EVENT = "younite.navigation.requestPoint"
    POINT_TRIGGERED_EVENT = "interactionPointTriggered"
    POINTS_SYNC_EVENT = "interactionPointsSync"
    NPC_NEAREST_EVENT = "npcNearestUpdate"
    ICON_NEAREST_EVENT = "iconNearestUpdate"

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs: list = []
        self._update_sub = None
        self._stage_sub = None

        # ---- Settings ----
        self._settings = None
        self._enabled_range = True
        min_interval_ms = 100
        try:
            import carb.settings as carb_settings

            self._settings = carb_settings.get_settings()
            self._enabled_range = bool(
                self._settings.get("/exts/younite.interactions_extension/range_overlays_enabled")
            )
            min_interval_ms = int(self._settings.get("/exts/younite.interactions_extension/update_interval_ms") or 100)
        except Exception:
            pass

        # ---- Services ----
        from .action_handler_service import ActionHandlerService
        from .approach_service import ApproachService
        from .click_router import ClickRouter
        from .config_loader import ConfigLoader
        from .interaction_marker_service import InteractionMarkerService
        from .nearest_entity_tracker import NearestEntityTracker
        from .projectables_loop import ProjectablesLoop
        from .projection_service import ProjectionService
        from .rotation_service import RotationService
        from .spatial_trigger_service import SpatialTriggerService
        from . import usd_helpers
        from younite.messaging_core_extension.message_utils import register_outbound_events

        self._usd_helpers = usd_helpers

        self._projection = ProjectionService()
        self._rotation = RotationService()
        self._config_loader = ConfigLoader(settings=self._settings)
        self._marker_service = InteractionMarkerService()

        def _dispatch(name: str, payload: dict) -> None:
            try:
                import carb.eventdispatcher

                carb.eventdispatcher.get_eventdispatcher().dispatch_event(
                    name, payload if isinstance(payload, dict) else {}
                )
            except Exception:
                pass

        self._action_handler = ActionHandlerService(
            dispatch_event=_dispatch, emit_web_event=_dispatch
        )

        # Player location service from player core
        from younite.usd_viewer_player_core_extension import extension as _player_core_mod

        _instance = getattr(_player_core_mod, "_instance", None)
        self._player_location_service = _instance.get_player_location_service() if _instance else None

        # Spatial trigger service with on-enter dispatch
        self._spatial_service = SpatialTriggerService(
            get_player_position=self._get_player_world_pos,
        )
        self._spatial_service.on_enter(self._on_trigger_entered)

        # Approach service
        def _safe_mpu():
            try:
                import omni.usd

                stage = omni.usd.get_context().get_stage()
                return usd_helpers.get_stage_meters_per_unit(stage) if stage else 0.01
            except Exception:
                return 0.01

        self._approach_service = ApproachService(
            get_player_pos=self._get_player_world_pos,
            get_meters_per_unit=_safe_mpu,
        )

        # Nearest-entity trackers (NPCs + icons)
        self._nearest_npc = NearestEntityTracker(
            event_name=self.NPC_NEAREST_EVENT,
            payload_key="npcConfig",
            registry_cfg_field="npc_config",
            get_player_pos=self._get_player_world_pos,
        )
        self._nearest_icon = NearestEntityTracker(
            event_name=self.ICON_NEAREST_EVENT,
            payload_key="iconConfig",
            registry_cfg_field="icon_config",
            get_player_pos=self._get_player_world_pos,
        )

        # Projectable overlay pipeline
        self._projectables_loop = ProjectablesLoop(
            projection_service=self._projection,
            get_player_pos=self._get_player_world_pos,
            update_event_name=self.UPDATE_EVENT,
            min_interval_ms=min_interval_ms,
        )

        # Click / pick-response router
        self._click_router = ClickRouter(
            action_handler=self._action_handler,
            approach_service=self._approach_service,
            marker_service=self._marker_service,
            rotation_service=self._rotation,
            get_player_pos=self._get_player_world_pos,
            get_click_points_by_path=lambda: self._click_points_by_path,
        )

        # ---- Interaction state (populated by ConfigLoader) ----
        self._all_points: list = []
        self._projectable_points: list = []
        self._click_points_by_path: dict = {}
        self._npc_registry: dict = {}
        self._icon_registry: dict = {}

        # Auto-move suppression: skip proximity/nearest/projectables while navigating
        self._auto_move_active: bool = False

        # ---- Outbound event registration ----
        try:
            register_outbound_events([
                self.UPDATE_EVENT,
                self.WEB_ACTION_EVENT,
                self.POINTS_SYNC_EVENT,
                self.POINT_TRIGGERED_EVENT,
                self.NPC_NEAREST_EVENT,
                self.ICON_NEAREST_EVENT,
            ])
        except Exception:
            pass

        # ---- Subscriptions ----
        self._subscribe_events()
        self._subscribe_stage_events()
        self._start_update_loop()

        try:
            print(f"[interactions] started (intervalMs={min_interval_ms})")
        except Exception:
            pass

    def on_shutdown(self):
        self._stage_sub = None
        self._subs.clear()
        self._update_sub = None

        def _safe(label: str, fn) -> None:
            try:
                fn()
            except Exception as e:
                print(f"[interactions] shutdown {label}: {e}")

        if getattr(self, "_marker_service", None):
            _safe("markers", self._marker_service.destroy)
        self._marker_service = None

        if getattr(self, "_approach_service", None):
            _safe("approach", self._approach_service.shutdown)
        self._approach_service = None

        if getattr(self, "_spatial_service", None):
            _safe("spatial", self._spatial_service.clear_all)
        self._spatial_service = None

        if getattr(self, "_rotation", None):
            _safe("rotation", self._rotation.clear)
        self._rotation = None

        self._projection = None
        self._action_handler = None
        self._player_location_service = None
        self._click_router = None
        self._projectables_loop = None
        self._nearest_npc = None
        self._nearest_icon = None
        self._config_loader = None
        self._settings = None

    # ------------------------------------------------------------------
    # Config application
    # ------------------------------------------------------------------

    def _force_reload_config(self) -> None:
        """Check the config file now (bypassing the loader's 1 s throttle window).

        Used by the click router: the player may have saved the JSON
        milliseconds before clicking — pick that up before resolving.
        """
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            stage = None
        try:
            result = self._config_loader.maybe_reload(
                now_ms=self._now_ms(),
                stage=stage,
                media_content_theme=self._read_media_content_theme(),
                force=True,
            )
        except Exception:
            result = None
        if result is not None:
            self._apply_loaded_config(result)

    def _apply_loaded_config(self, cfg) -> None:
        """Push a freshly-parsed :class:`LoadedConfig` to the live services."""
        self._all_points = cfg.all_points
        self._projectable_points = cfg.projectable_points
        self._click_points_by_path = cfg.click_points_by_path
        self._npc_registry = cfg.npc_registry
        self._icon_registry = cfg.icon_registry

        self._nearest_npc.reset()
        self._nearest_icon.reset()

        if self._spatial_service:
            self._spatial_service.clear_all()
            self._spatial_service.meters_per_unit = cfg.meters_per_unit

        for spec in cfg.spatial_triggers:
            self._spatial_service.add_trigger(
                trigger_id=spec.trigger_id,
                position=spec.position,
                trigger_type=spec.trigger_type,
                radius=spec.radius,
                radius_meters=spec.radius_meters,
                xz_only=spec.xz_only,
                one_shot=spec.one_shot,
                activation=spec.activation,
                behaviors=spec.behaviors,
                bounds=spec.bounds,
                active=spec.active,
            )

        if cfg.npc_marker_paths:
            try:
                self._marker_service.create_markers(cfg.npc_marker_paths, mode="npc")
            except Exception as e:
                print(f"[interactions] NPC marker error: {e}")
        if cfg.icon_marker_paths:
            try:
                self._marker_service.create_markers(cfg.icon_marker_paths, mode="icon")
            except Exception as e:
                print(f"[interactions] Icon marker error: {e}")

        self._sync_to_web()

    def _sync_to_web(self) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(self.POINTS_SYNC_EVENT, {"points": self._all_points})
            print(f"[interactions] synced {len(self._all_points)} points to web")
        except Exception as e:
            print(f"[interactions] sync failed: {e}")

    # ------------------------------------------------------------------
    # Spatial trigger callback
    # ------------------------------------------------------------------

    def _on_trigger_entered(self, trigger) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(self.POINT_TRIGGERED_EVENT, {
                "pointId": trigger.trigger_id,
                "triggerType": trigger.trigger_type,
                "behaviors": trigger.behaviors,
            })
            print(
                f"[interactions] Triggered: {trigger.trigger_id} "
                f"(type={trigger.trigger_type}, behaviors={len(trigger.behaviors)})"
            )
        except Exception as e:
            print(f"[interactions] trigger dispatch failed: {e}")

    # ------------------------------------------------------------------
    # Event subscriptions (Events 2.0)
    # ------------------------------------------------------------------

    def _subscribe_events(self) -> None:
        """Wire all web ↔ Kit events to their bound handler methods below."""
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler, order=0):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.interactions_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=order,
                    )
                )

            _observe("younite.pick.response", self._on_pick_response)
            _observe("uiInteractionBoxesToggle", self._on_interaction_boxes_toggle)
            _observe("npcMarkers.hide", self._on_markers_hide)
            _observe("npcMarkers.show", self._on_markers_show)
            _observe("interactionPointActivate", self._on_activate_trigger)
            _observe("interactionPointDeactivate", self._on_deactivate_trigger)
            _observe("navigationStateSet", self._on_navigation_state)
            _observe("autoMoveStatus", self._on_auto_move_status)
            _observe("navmeshRouteWaypoints", self._on_waypoints, order=10)
            _observe("devMediaRegistryRequest", self._on_dev_media_registry_request)
            _observe("devLocaleJsonWrite", self._on_dev_locale_json_write)
            # Re-parse interactions.json after composition so NPC session-layer attaches
            # (payload + child PlayerSpawnPoint_*) succeed even when the first parse
            # ran before /World/<Avatar> was present.
            _observe("scene.loaded", self._on_scene_loaded_retry_config)
        except Exception as e:
            print(f"[interactions] subscribe failed: {e}")

    def _subscribe_stage_events(self) -> None:
        try:
            import carb.eventdispatcher

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._stage_sub = ed.observe_event(
                observer_name="younite.interactions_extension/stage_events",
                event_name="omni.usd@stage_event",
                on_event=self._on_stage_event,
                order=0,
            )
        except Exception:
            self._stage_sub = None

    # ------------------------------------------------------------------
    # Event handlers (registered in _subscribe_events / _subscribe_stage_events)
    # ------------------------------------------------------------------

    def _payload(self, evt) -> dict:
        """Normalize a carb event payload into a plain Python dict."""
        from younite.messaging_core_extension.message_utils import normalize_event_payload
        return normalize_event_payload(getattr(evt, "payload", None) or {})

    def _on_scene_loaded_retry_config(self, _evt=None) -> None:
        """One-shot re-parse after stage composition so NPC session attaches happen.

        ``ConfigLoader.reset()`` clears the mtime/scene-key cache so the next
        ``maybe_reload`` actually re-parses — without this, the same-file guard
        would skip the call. Click-time ``_force_reload_config`` keeps its cheap
        throttle-bypass-only semantics so per-click reloads don't stall the frame.
        """
        try:
            if self._config_loader is not None:
                self._config_loader.reset()
            self._force_reload_config()
        except Exception:
            pass

    def _on_pick_response(self, evt) -> None:
        """Viewport pick result — delegate to the click router."""
        self._click_router.handle_pick_response(self._payload(evt))

    def _on_interaction_boxes_toggle(self, evt) -> None:
        """Enable/disable projectable-overlay emission from the web UI."""
        self._enabled_range = bool(self._payload(evt).get("enabled", False))

    def _on_markers_hide(self, _evt) -> None:
        try:
            self._marker_service.hide()
        except Exception:
            pass

    def _on_markers_show(self, _evt) -> None:
        try:
            self._marker_service.show()
        except Exception:
            pass

    def _on_activate_trigger(self, evt) -> None:
        """Web-requested activation of an on-demand spatial trigger."""
        payload = self._payload(evt)
        point_id = str(payload.get("pointId") or payload.get("id") or "")
        if not point_id or not self._spatial_service:
            return
        if self._spatial_service.activate(point_id):
            print(f"[interactions] Activated: {point_id}")
        else:
            print(f"[interactions] Activate failed (not found): {point_id}")

    def _on_deactivate_trigger(self, evt) -> None:
        """Web-requested deactivation of an on-demand spatial trigger."""
        payload = self._payload(evt)
        point_id = str(payload.get("pointId") or payload.get("id") or "")
        if not point_id or not self._spatial_service:
            return
        if self._spatial_service.deactivate(point_id):
            print(f"[interactions] Deactivated: {point_id}")

    def _on_navigation_state(self, evt) -> None:
        """Enter/exit auto-move mode; suppresses proximity + projectables while active."""
        payload = self._payload(evt)
        if "autoMove" not in payload:
            return
        entering = bool(payload.get("autoMove"))
        if entering and not self._auto_move_active:
            self._auto_move_active = True
            self._clear_interaction_state()
        elif not entering and self._auto_move_active:
            self._auto_move_active = False

    def _on_auto_move_status(self, evt) -> None:
        """Fallback exit path for auto-move (covers missed navigationStateSet events)."""
        if not bool(self._payload(evt).get("active", False)) and self._auto_move_active:
            self._auto_move_active = False

    def _on_waypoints(self, evt) -> None:
        """Refine a trigger position to the navmesh endpoint of the matching route."""
        payload = self._payload(evt)
        route_id = str(payload.get("routeId") or payload.get("route_id") or "")
        if not route_id or not self._spatial_service:
            return
        if not bool(payload.get("success", True)):
            return
        points = payload.get("points") or []
        if not points:
            return
        last = points[-1]
        if not isinstance(last, (list, tuple)) or len(last) < 3:
            return
        new_pos = (float(last[0]), float(last[1]), float(last[2]))
        if self._spatial_service.update_position(route_id, new_pos):
            print(
                f"[interactions] {route_id} refined to navmesh endpoint "
                f"({new_pos[0]:.1f}, {new_pos[1]:.1f}, {new_pos[2]:.1f})"
            )

    def _on_stage_event(self, e) -> None:
        """Stage event bridge — only reacts to OPENED."""
        try:
            from omni.usd import StageEventType
            if int(getattr(e, "type", 0)) == int(StageEventType.OPENED):
                self._on_stage_opened()
        except Exception:
            pass

    def _on_stage_opened(self) -> None:
        """Reset all derived state on a fresh stage open; config reloads on next tick."""
        if self._spatial_service:
            self._spatial_service.clear_all()
        self._all_points = []
        self._projectable_points = []
        self._click_points_by_path = {}
        self._npc_registry = {}
        self._icon_registry = {}
        self._nearest_npc.reset()
        self._nearest_icon.reset()
        self._projectables_loop.reset()
        self._config_loader.reset()
        print("[interactions] Stage opened - all state cleared, config will reload")

    # ------------------------------------------------------------------
    # Update loop
    # ------------------------------------------------------------------

    def _start_update_loop(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._update_sub = ed.observe_event(
                observer_name="younite.interactions_extension/update",
                event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update,
                order=0,
            )
        except Exception as e:
            self._update_sub = None
            print(f"[interactions] update loop start failed: {e}")

    def _on_update(self, _e=None):
        # Always tick: rotations, markers, approaches.
        try:
            self._rotation.tick()
        except Exception:
            pass
        try:
            if self._marker_service:
                self._marker_service.update()
        except Exception:
            pass
        try:
            if self._approach_service:
                self._approach_service.update()
        except Exception:
            pass

        # Suppress all interaction processing while auto-move is active.
        if self._auto_move_active:
            return

        # Spatial triggers: every frame, no throttle.
        try:
            if self._spatial_service:
                self._spatial_service.update()
        except Exception:
            pass

        # Nearest NPC/icon proximity: dispatches only on change.
        try:
            self._nearest_npc.update(self._npc_registry)
        except Exception:
            pass
        try:
            self._nearest_icon.update(self._icon_registry)
        except Exception:
            pass

        # Projectable overlays: throttled; skip when no web client is connected
        # to avoid flooding the NVST data channel with failed sends.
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

        now_ms = self._now_ms()

        # Config reload: cheap pre-check once per second.
        try:
            result = self._config_loader.maybe_reload(
                now_ms=now_ms,
                stage=stage,
                media_content_theme=self._read_media_content_theme(),
            )
            if result is not None:
                self._apply_loaded_config(result)
        except Exception:
            pass

        try:
            self._projectables_loop.tick(
                now_ms=now_ms,
                stage=stage,
                viewport_api=viewport_api,
                usd_context=usd_context,
                projectable_points=self._projectable_points,
            )
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _clear_interaction_state(self) -> None:
        """Clear nearest NPC/icon and projectable overlays when auto-move starts."""
        try:
            self._nearest_npc.clear_and_dispatch()
            self._nearest_icon.clear_and_dispatch()
            self._projectables_loop.clear_sent()
        except Exception:
            pass

    def _get_player_world_pos(self):
        pls = getattr(self, "_player_location_service", None)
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

    def _on_dev_media_registry_request(self, evt) -> None:
        """Return matching /World Xforms + world positions for dev admin."""
        try:
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
            )

            payload = self._payload(evt)
            patterns = payload.get("patterns")
            if not isinstance(patterns, list) or not patterns:
                patterns = ["video_360_*", "spatial_sound_*"]
            items: list = []
            for pat in patterns:
                pstr = str(pat or "").strip()
                if not pstr:
                    continue
                for prim_path, leaf in self._usd_helpers.find_xforms_by_glob(pstr):
                    pos = self._usd_helpers.resolve_prim_position(prim_path)
                    items.append(
                        {
                            "pattern": pstr,
                            "primPath": prim_path,
                            "primName": leaf,
                            "worldTranslate": [pos[0], pos[1], pos[2]] if pos else None,
                        }
                    )
            dispatch_to_events2("devMediaRegistryResponse", {"items": items})
        except Exception as e:
            try:
                from younite.messaging_core_extension.message_utils import (
                    dispatch_to_events2,
                )

                dispatch_to_events2(
                    "devMediaRegistryResponse",
                    {"items": [], "error": str(e)},
                )
            except Exception:
                pass

    def _on_dev_locale_json_write(self, evt) -> None:
        """Merge interactions.* strings into a locale file (invoked from Media Admin)."""
        try:
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
            )

            payload = self._payload(evt)
            locale = str(payload.get("locale") or "").strip().lower()
            patch = payload.get("patch") or {}
            inter = patch.get("interactions") if isinstance(patch, dict) else None
            if not locale or not isinstance(inter, dict):
                dispatch_to_events2(
                    "devLocaleJsonWriteResult",
                    {"ok": False, "error": "locale and patch.interactions required"},
                )
                return

            from .dev_locale_io import resolve_interactions_config_path, write_locale_patch

            cfg_path = resolve_interactions_config_path(self._settings)
            if not cfg_path:
                dispatch_to_events2(
                    "devLocaleJsonWriteResult",
                    {"ok": False, "error": "interactions.json path not resolved"},
                )
                return

            ok, msg = write_locale_patch(
                interactions_path=cfg_path,
                locale=locale,
                patch_interactions=inter,
            )
            dispatch_to_events2(
                "devLocaleJsonWriteResult",
                {"ok": ok, "message": msg},
            )
        except Exception as e:
            try:
                from younite.messaging_core_extension.message_utils import (
                    dispatch_to_events2,
                )

                dispatch_to_events2(
                    "devLocaleJsonWriteResult",
                    {"ok": False, "error": str(e)},
                )
            except Exception:
                pass
