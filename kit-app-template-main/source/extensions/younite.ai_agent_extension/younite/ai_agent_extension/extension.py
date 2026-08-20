import omni.ext


class AiAgentExtension(omni.ext.IExt):
    """Thin extension entry-point for the AI agent chat service.

    Subscribes to ``ai.agent.request`` (Events 2.0) and delegates to
    :class:`AgentService`.  Also handles ``avatarPrim.hide`` /
    ``avatarPrim.show`` to toggle the NPC prim visibility when
    the chat overlay opens/closes.
    """

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._svc = None
        # Per-anchor hide depth — overlay + chat can both hide the same NPC.
        self._hidden_avatar_refs: dict[str, int] = {}
        self._resync_sub = None

        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            ed = carb.eventdispatcher.get_eventdispatcher()

            # -- ai.agent.request -------------------------------------------------
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("ai.agent.request"),
                    "ai.agent.request",
                )
            except Exception:
                pass

            def _on_request(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                text = str(payload.get("text") or payload.get("message") or "")
                avatar_id = str(payload.get("avatarId") or payload.get("avatar_id") or "default")
                language = str(payload.get("language") or "").strip() or None

                # Resolve player geolocation (main thread — safe for USD queries)
                lat, lon = None, None
                try:
                    from younite.usd_viewer_player_core_extension import extension as _pc
                    _inst = getattr(_pc, "_instance", None)
                    pls = _inst.get_player_location_service() if _inst else None
                    if pls:
                        geo = pls.get_player_geo_position()
                        if geo:
                            lat, lon = round(geo[0], 6), round(geo[1], 6)
                            print(f"[ai_agent] player geolocation: lat={lat}, lon={lon}")
                except Exception:
                    pass

                if self._svc and text:
                    try:
                        self._svc.process_request(text, avatar_id, language=language, latitude=lat, longitude=lon)
                    except Exception as exc:
                        print(f"[ai_agent] process_request failed: {exc}")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.ai_agent_extension/ai.agent.request",
                    event_name="ai.agent.request",
                    on_event=_on_request,
                    order=0,
                )
            )

            # -- ai.agent.setLanguage ----------------------------------------------
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("ai.agent.setLanguage"),
                    "ai.agent.setLanguage",
                )
            except Exception:
                pass

            def _on_set_language(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                lang = str(payload.get("language") or "").strip()
                if self._svc and lang:
                    self._svc.set_language(lang)

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.ai_agent_extension/ai.agent.setLanguage",
                    event_name="ai.agent.setLanguage",
                    on_event=_on_set_language,
                    order=0,
                )
            )

            # -- avatarPrim.hide / avatarPrim.show --------------------------------
            for evt_name in ("avatarPrim.hide", "avatarPrim.show"):
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(evt_name), evt_name,
                    )
                except Exception:
                    pass

            def _on_avatar_hide(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                prim_path = str(payload.get("primPath") or "").strip()
                if prim_path:
                    self._set_avatar_visible(prim_path, False)

            def _on_avatar_show(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                prim_path = str(payload.get("primPath") or "").strip()
                if prim_path:
                    self._set_avatar_visible(prim_path, True)

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.ai_agent_extension/avatarPrim.hide",
                    event_name="avatarPrim.hide",
                    on_event=_on_avatar_hide,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.ai_agent_extension/avatarPrim.show",
                    event_name="avatarPrim.show",
                    on_event=_on_avatar_show,
                    order=0,
                )
            )

            # -- ui.ready: restore hidden avatar when a (new) client connects ------
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("ui.ready"), "ui.ready",
                )
            except Exception:
                pass

            def _on_ui_ready(_evt):
                # Force-visible any anchor with zero refs (stuck after a missed show).
                for prim_path, count in list(self._hidden_avatar_refs.items()):
                    if count <= 0:
                        self._sync_force_avatar_visible(prim_path)

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.ai_agent_extension/ui.ready",
                    event_name="ui.ready",
                    on_event=_on_ui_ready,
                    order=0,
                )
            )

            # -- WebRTC connect / disconnect (session grace timer) ----------------
            def _on_webrtc_connected(_evt):
                if self._svc:
                    self._svc.on_client_connected()

            def _on_webrtc_disconnected(_evt):
                if self._svc:
                    self._svc.on_client_disconnected()

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.ai_agent_extension/webrtc_connected",
                    event_name="omni.kit.livestream@connected",
                    on_event=_on_webrtc_connected,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.ai_agent_extension/webrtc_disconnected",
                    event_name="omni.kit.livestream@disconnected",
                    on_event=_on_webrtc_disconnected,
                    order=0,
                )
            )

        except Exception as exc:
            print(f"[ai_agent] subscribe failed: {exc}")

        try:
            from .agent_service import AgentService
            self._svc = AgentService()
        except Exception as exc:
            self._svc = None
            print(f"[ai_agent] AgentService init failed: {exc}")

    @staticmethod
    def _avatar_visibility_path_candidates(prim_path: str) -> list[str]:
        """Root + payload-mount paths (matches interactions NPC attach/show)."""
        root = str(prim_path or "").strip().rstrip("/")
        if not root:
            return []
        ordered: list[str] = [root]
        mount_path = f"{root}/AvatarModel"
        ordered.append(mount_path)
        for child in ("World", "root"):
            ordered.append(f"{mount_path}/{child}")
        seen: set[str] = set()
        out: list[str] = []
        for path in ordered:
            if path not in seen:
                seen.add(path)
                out.append(path)
        return out

    def _resolve_avatar_visibility_paths(self, prim_path: str) -> list[str]:
        candidates = self._avatar_visibility_path_candidates(prim_path)
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return candidates[:1]
            valid = [
                p
                for p in candidates
                if stage.GetPrimAtPath(p) and stage.GetPrimAtPath(p).IsValid()
            ]
            return valid or candidates[:1]
        except Exception:
            return candidates[:1]

    def _set_avatar_visible(self, prim_path: str, visible: bool):
        root = str(prim_path or "").strip().rstrip("/")
        if not root:
            return

        if visible:
            count = self._hidden_avatar_refs.get(root, 0)
            if count <= 0:
                self._apply_avatar_visible(root, True)
                return
            count -= 1
            if count > 0:
                self._hidden_avatar_refs[root] = count
                return
            self._hidden_avatar_refs.pop(root, None)
            self._apply_avatar_visible(root, True)
            return

        count = self._hidden_avatar_refs.get(root, 0) + 1
        self._hidden_avatar_refs[root] = count
        if count > 1:
            return
        self._apply_avatar_visible(root, False)

    def _show_avatar_visibility_paths(self, prim_path: str) -> list[str]:
        """Load/show anchor + mount first; only queue composed payload children."""
        root = str(prim_path or "").strip().rstrip("/")
        if not root:
            return []
        mount = f"{root}/AvatarModel"
        ordered: list[str] = []
        seen: set[str] = set()

        def _add(path: str) -> None:
            if path in seen:
                return
            seen.add(path)
            ordered.append(path)

        _add(root)
        _add(mount)

        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if stage:
                for path in self._avatar_visibility_path_candidates(prim_path):
                    if path in seen:
                        continue
                    prim = stage.GetPrimAtPath(path)
                    if prim and prim.IsValid():
                        _add(path)
        except Exception:
            pass
        return ordered

    def _apply_avatar_visible(self, prim_path: str, visible: bool):
        try:
            from younite.payload_orchestrator_core_extension import (
                Priority,
                hide,
                load_prim,
                show,
            )

            # Queue anchor + mount first; skip .../World|root until payload composes
            # (avoids PayloadOrchestrator "Prim not found" on first chat open/close).
            paths = (
                self._show_avatar_visibility_paths(prim_path)
                if visible
                else self._resolve_avatar_visibility_paths(prim_path)
                or self._avatar_visibility_path_candidates(prim_path)[:1]
            )
            if not paths:
                return

            if visible:
                for path in paths:
                    load_prim(path, Priority.HIGH, source="ai_agent_chat")
                for path in paths:
                    show(path, Priority.HIGH, source="ai_agent_chat")
                self._sync_force_avatar_visible(prim_path)
                self._schedule_avatar_visible_resync(prim_path)
            else:
                for path in paths:
                    hide(path, Priority.HIGH, source="ai_agent_chat")
        except Exception as exc:
            print(f"[ai_agent] avatar visibility failed: {exc}")

    @staticmethod
    def _sync_force_avatar_visible(prim_path: str, payload_mount: str = "AvatarModel") -> None:
        """Synchronous MakeVisible on every payload candidate (mesh safety net)."""
        try:
            import omni.usd
            from pxr import UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            root = str(prim_path or "").strip().rstrip("/")
            mount = str(payload_mount or "AvatarModel").strip() or "AvatarModel"
            mount_path = f"{root}/{mount}"
            candidates = [root, mount_path, f"{mount_path}/World", f"{mount_path}/root"]
            seen: set[str] = set()
            for path in candidates:
                if path in seen:
                    continue
                seen.add(path)
                prim = stage.GetPrimAtPath(path)
                if not prim or not prim.IsValid():
                    continue
                try:
                    prim.Load()
                except Exception:
                    pass
                img = UsdGeom.Imageable(prim)
                if img:
                    img.MakeVisible()
        except Exception as exc:
            print(f"[ai_agent] sync MakeVisible failed for {prim_path}: {exc}")

    def _schedule_avatar_visible_resync(self, prim_path: str) -> None:
        """Payload roots can appear a frame after parent show — resync once."""
        pending = getattr(self, "_avatar_resync_pending", None)
        if pending is None:
            pending = set()
            self._avatar_resync_pending = pending
        pending.add(str(prim_path or "").strip().rstrip("/"))
        if self._resync_sub is not None:
            return

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_update(_evt):
                batch = list(getattr(self, "_avatar_resync_pending", set()) or [])
                self._avatar_resync_pending = set()
                self._resync_sub = None
                for anchor in batch:
                    self._sync_force_avatar_visible(anchor)

            self._resync_sub = ed.observe_event(
                observer_name="younite.ai_agent_extension/avatar_resync",
                event_name=kit_app.GLOBAL_EVENT_UPDATE,
                on_event=_on_update,
                order=0,
            )
        except Exception as exc:
            print(f"[ai_agent] avatar resync schedule failed: {exc}")

    def on_shutdown(self):
        for prim_path in list(getattr(self, "_hidden_avatar_refs", {}).keys()):
            self._hidden_avatar_refs.pop(prim_path, None)
            self._apply_avatar_visible(prim_path, True)
        self._resync_sub = None
        if self._svc:
            try:
                self._svc.shutdown()
            except Exception:
                pass
        if getattr(self, "_subs", None) is not None:
            self._subs.clear()
        self._svc = None
