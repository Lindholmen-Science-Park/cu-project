"""Carb / USD stage Events 2.0 subscriptions and handler methods."""
from __future__ import annotations


class _InteractionEventHandler:
    """Base supplying pick, marker, trigger, dev, and stage event handlers."""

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

    def _subscribe_events(self) -> None:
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
            _observe("devCmsPickCollidersShow", self._on_dev_cms_pick_colliders_show)
            _observe("devCmsMarkersShow", self._on_dev_cms_markers_show)
            _observe("uiInteractionBoxesToggle", self._on_interaction_boxes_toggle)
            _observe("npcMarkers.hide", self._on_markers_hide)
            _observe("npcMarkers.show", self._on_markers_show)
            _observe("cmsIcons.hideOthers", self._on_cms_icons_hide_others)
            _observe("cmsIcons.restore", self._on_cms_icons_restore)
            _observe("avatarPrim.hide", self._on_avatar_prim_hide_near_cull, order=0)
            _observe("avatarPrim.show", self._on_avatar_prim_show_near_cull, order=50)
            _observe("interactionPointActivate", self._on_activate_trigger)
            _observe("interactionPointDeactivate", self._on_deactivate_trigger)
            _observe("navigationStateSet", self._on_navigation_state)
            _observe("autoMoveStatus", self._on_auto_move_status)
            _observe("navmeshRouteWaypoints", self._on_waypoints, order=10)
            _observe("devAvatarAnimationPlay", self._on_dev_avatar_animation_play)
            _observe("younite.stage.preLights", self._on_pre_lights)
            _observe("younite.stage.preSceneLoaded", self._on_pre_scene_loaded)
            _observe("scene.loaded", self._on_scene_loaded_retry_config)
            _observe("younite.player.ready", self._on_proximity_resync)
            _observe("ui.ready", self._on_proximity_resync)
            _observe("npcProximityRefreshRequest", self._on_proximity_resync)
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

    def _payload(self, evt) -> dict:
        from younite.messaging_core_extension.message_utils import normalize_event_payload
        return normalize_event_payload(getattr(evt, "payload", None) or {})

    def _apply_pending_cms_config(self) -> bool:
        """Attach CMS avatar/placement payloads. Return True if a reload ran."""
        try:
            from younite.cms_extension.cms_api.runtime_manifest import (
                clear_config_reload_pending,
                peek_config_reload_pending,
            )

            already = bool(getattr(self._config_loader, "_applied_nonempty", False))
            if not peek_config_reload_pending() and already:
                return False
            if self._try_reload_config(force=True):
                clear_config_reload_pending()
                return True
        except Exception:
            pass
        return False

    def _on_pre_lights(self, _evt=None) -> None:
        """Mount CMS avatars before the startup UsdLux IBL bake."""
        self._apply_pending_cms_config()

    def _on_pre_scene_loaded(self, _evt=None) -> None:
        self._finalize_world_for_scene_loaded()

    def _on_scene_loaded_retry_config(self, _evt=None) -> None:
        # Late ui.ready reconnect only — heavy work runs on preSceneLoaded.
        if getattr(self, "_world_finalized", False):
            return
        self._finalize_world_for_scene_loaded()

    def _finalize_world_for_scene_loaded(self) -> None:
        if getattr(self, "_world_finalized", False):
            return
        self._world_finalized = True
        self._coin_cull_scene_ready = True
        try:
            from younite.cms_extension.cms_api.runtime_manifest import (
                peek_config_reload_pending,
            )

            cms_pending = peek_config_reload_pending()
            if self._apply_pending_cms_config():
                if cms_pending:
                    self._defer_cms_manifest_notify()
            elif cms_pending:
                try:
                    self._defer_cms_manifest_notify()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            self._try_arm_coin_cull_now()
        except Exception:
            pass
        try:
            self._sync_proximity_after_world_ready()
        except Exception:
            pass

    def _on_proximity_resync(self, _evt=None) -> None:
        try:
            self._sync_proximity_after_world_ready()
        except Exception:
            pass

    def _on_pick_response(self, evt) -> None:
        self._click_router.handle_pick_response(self._payload(evt))

    def _on_dev_cms_pick_colliders_show(self, evt) -> None:
        visible = bool(self._payload(evt).get("visible", False))
        debug = getattr(self, "_cms_pick_collider_debug", None)
        if debug is None:
            print("[interactions:cms_pick_debug] toggle ignored — service unavailable")
            return
        debug.set_visible(visible)

    def _on_dev_cms_markers_show(self, evt) -> None:
        visible = bool(self._payload(evt).get("visible", False))
        debug = getattr(self, "_cms_marker_debug", None)
        if debug is None:
            print("[interactions:cms_marker_debug] toggle ignored — service unavailable")
            return
        debug.set_visible(visible)

    def _on_interaction_boxes_toggle(self, evt) -> None:
        self._enabled_range = bool(self._payload(evt).get("enabled", False))

    def _on_markers_hide(self, evt) -> None:
        payload = self._payload(evt)
        prim_path = str(payload.get("primPath") or "").strip()
        try:
            if prim_path:
                self._marker_service.hide_for_prim(prim_path)
            else:
                self._marker_service.hide()
        except Exception:
            pass

    def _on_markers_show(self, evt) -> None:
        payload = self._payload(evt)
        prim_path = str(payload.get("primPath") or "").strip()
        try:
            if prim_path:
                self._marker_service.show_for_prim(prim_path)
            else:
                self._marker_service.show()
        except Exception:
            pass

    def _on_cms_icons_hide_others(self, evt) -> None:
        payload = self._payload(evt)
        except_path = str(payload.get("exceptPrimPath") or "").strip()
        _log = "[interactions:cms_icon_overlay]"
        try:
            import carb

            npc_registry = getattr(self, "_npc_registry", None) or {}
            npc_entries: list[tuple[str, str]] = []
            for npc_id, entry in npc_registry.items():
                if not isinstance(entry, dict):
                    continue
                prim_path = str(entry.get("prim_path") or "").strip()
                if not prim_path:
                    carb.log_warn(f"{_log} hide: npc {npc_id} has no prim_path")
                    continue
                cfg = entry.get("npc_config") if isinstance(entry.get("npc_config"), dict) else {}
                mount = str(cfg.get("avatarPayloadMount") or "AvatarModel").strip() or "AvatarModel"
                npc_entries.append((prim_path, mount))

            self._npc_immersive_visibility.hide_npcs(npc_entries)

            self._cms_icon_visibility.hide_others(
                except_path,
                icon_registry=getattr(self, "_icon_registry", None) or {},
            )
            if self._nearest_icon:
                self._nearest_icon.set_overlay_suppress(True)
            if getattr(self, "_proximity_near_cull", None):
                self._proximity_near_cull.set_overlay_suppress(
                    True, marker_service=self._marker_service
                )
            carb.log_info(
                f"{_log} hide_others done: "
                f"{len(npc_entries)} NPC(s), except={except_path or '(none)'}"
            )
        except Exception as exc:
            import carb
            carb.log_warn(f"{_log} hide_others failed: {exc}")

    def _on_cms_icons_restore(self, _evt) -> None:
        _log = "[interactions:cms_icon_overlay]"
        try:
            import carb

            npc_entries = list(self._npc_immersive_visibility.peek_hidden())
            if not npc_entries:
                for _npc_id, entry in (getattr(self, "_npc_registry", None) or {}).items():
                    if not isinstance(entry, dict):
                        continue
                    prim_path = str(entry.get("prim_path") or "").strip()
                    if not prim_path:
                        continue
                    cfg = entry.get("npc_config") if isinstance(entry.get("npc_config"), dict) else {}
                    mount = str(cfg.get("avatarPayloadMount") or "AvatarModel").strip() or "AvatarModel"
                    npc_entries.append((prim_path, mount))
                if npc_entries:
                    carb.log_warn(
                        f"{_log} restore: using npc_registry fallback ({len(npc_entries)} NPC(s))"
                    )

            self._cms_icon_visibility.restore_all()
            self._npc_immersive_visibility.restore_npcs(npc_entries)
            if self._nearest_icon:
                self._nearest_icon.set_overlay_suppress(False)
            if getattr(self, "_proximity_near_cull", None):
                self._proximity_near_cull.set_overlay_suppress(False)
            self._resync_proximity_near_cull()
            self._schedule_near_cull_resync(frames=3)
        except Exception as exc:
            import carb
            carb.log_warn(f"{_log} restore failed: {exc}")

    def _on_avatar_prim_hide_near_cull(self, evt) -> None:
        payload = self._payload(evt)
        path = str(payload.get("primPath") or "").strip().rstrip("/")
        if not path:
            return
        refs = getattr(self, "_avatar_chat_hide_refs", None) or {}
        refs[path] = int(refs.get(path, 0)) + 1
        self._avatar_chat_hide_refs = refs

    def _on_avatar_prim_show_near_cull(self, _evt) -> None:
        payload = self._payload(_evt)
        path = str(payload.get("primPath") or "").strip().rstrip("/")
        if path:
            refs = getattr(self, "_avatar_chat_hide_refs", None) or {}
            count = int(refs.get(path, 0))
            if count > 1:
                refs[path] = count - 1
            else:
                refs.pop(path, None)
            self._avatar_chat_hide_refs = refs
        self._resync_proximity_near_cull()
        self._schedule_near_cull_resync(frames=4)

    def _on_activate_trigger(self, evt) -> None:
        payload = self._payload(evt)
        point_id = str(payload.get("pointId") or payload.get("id") or "")
        if not point_id or not self._spatial_service:
            return
        if self._spatial_service.activate(point_id):
            print(f"[interactions] Activated: {point_id}")
        else:
            print(f"[interactions] Activate failed (not found): {point_id}")

    def _on_deactivate_trigger(self, evt) -> None:
        payload = self._payload(evt)
        point_id = str(payload.get("pointId") or payload.get("id") or "")
        if not point_id or not self._spatial_service:
            return
        if self._spatial_service.deactivate(point_id):
            print(f"[interactions] Deactivated: {point_id}")

    def _on_navigation_state(self, evt) -> None:
        payload = self._payload(evt)
        if "preserveOverlays" in payload:
            self._auto_move_preserve_overlays = bool(payload.get("preserveOverlays"))
        if "autoMove" not in payload:
            return
        entering = bool(payload.get("autoMove"))
        if entering and not self._auto_move_active:
            self._auto_move_active = True
            if not self._auto_move_preserve_overlays:
                self._clear_interaction_state()
        elif not entering and self._auto_move_active:
            self._auto_move_active = False
            self._auto_move_preserve_overlays = False
            self._on_auto_move_ended()

    def _on_auto_move_status(self, evt) -> None:
        if not bool(self._payload(evt).get("active", False)) and self._auto_move_active:
            self._auto_move_active = False
            self._auto_move_preserve_overlays = False
            self._on_auto_move_ended()

    def _on_auto_move_ended(self) -> None:
        """Restore NPC pointers and proximity after navigation auto-move stops."""
        try:
            self._refresh_nearest_proximity()
            self._flush_projectables_now()
        except Exception:
            pass

    def _on_waypoints(self, evt) -> None:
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
        try:
            from omni.usd import StageEventType
            if int(getattr(e, "type", 0)) == int(StageEventType.OPENED):
                self._on_stage_opened()
        except Exception:
            pass

    def _on_stage_opened(self) -> None:
        if self._spatial_service:
            self._spatial_service.clear_all()
        self._all_points = []
        self._projectable_points = []
        self._click_points_by_path = {}
        self._npc_registry = {}
        self._icon_registry = {}
        self._nearest_npc.reset()
        self._nearest_icon.reset()
        # New stage → wait for preSceneLoaded before culling coins again.
        self._world_finalized = False
        self._coin_cull_scene_ready = False
        try:
            self._disarm_coin_cull()
        except Exception:
            pass
        self._projectables_loop.reset()
        self._config_loader.reset()
        print("[interactions] Stage opened - all state cleared, config will reload")

    def _on_dev_avatar_animation_play(self, evt) -> None:
        try:
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
            )
            from ..avatar_animation_service import resolve_avatar_anchor_path

            payload = self._payload(evt)
            avatar_id = str(payload.get("avatarId") or payload.get("avatar_id") or "saga")
            clip_id = str(payload.get("clipId") or payload.get("clip_id") or "idle")
            loop = bool(payload.get("loop", False))

            anchor = resolve_avatar_anchor_path(avatar_id, getattr(self, "_npc_registry", None))
            svc = getattr(self, "_avatar_animation", None)
            if not anchor or svc is None:
                dispatch_to_events2(
                    "devAvatarAnimationPlayResult",
                    {"ok": False, "error": "avatar anchor or animation service unavailable"},
                )
                return

            ok, message = svc.play_for_avatar(
                avatar_anchor_path=anchor,
                clip_id=clip_id,
                loop=loop,
            )
            dispatch_to_events2(
                "devAvatarAnimationPlayResult",
                {
                    "ok": ok,
                    "message": message,
                    "avatarId": avatar_id,
                    "clipId": clip_id,
                    "loop": loop,
                    "anchorPath": anchor,
                },
            )
        except Exception as e:
            try:
                from younite.messaging_core_extension.message_utils import (
                    dispatch_to_events2,
                )

                dispatch_to_events2(
                    "devAvatarAnimationPlayResult",
                    {"ok": False, "error": str(e)},
                )
            except Exception:
                pass
