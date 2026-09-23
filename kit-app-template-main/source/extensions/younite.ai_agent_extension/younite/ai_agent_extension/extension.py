import omni.ext


# USDZ packs recompose a few frames after parent show; one-shot resync misses them.
_AVATAR_SHOW_RESYNC_FRAMES = 15


def _horizontal_look_yaw_deg(snap: dict):
    """World yaw (degrees) of the first-person look on the XZ plane.

    Camera yaw lives on the camera child; the body is usually identity.
    Pitch is dropped. ``None`` when the horizontal forward is degenerate.
    """
    import math
    from pxr import Gf

    def _deg(key: str) -> float:
        try:
            return float(snap.get(key) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    body_rot = (
        Gf.Rotation(Gf.Vec3d.XAxis(), _deg("bodyRotX"))
        * Gf.Rotation(Gf.Vec3d.YAxis(), _deg("bodyRotY"))
        * Gf.Rotation(Gf.Vec3d.ZAxis(), _deg("bodyRotZ"))
    )
    cam_rot = (
        Gf.Rotation(Gf.Vec3d.XAxis(), _deg("camRotX"))
        * Gf.Rotation(Gf.Vec3d.YAxis(), _deg("camRotY"))
    )
    fwd = (cam_rot * body_rot).TransformDir(Gf.Vec3d(0.0, 0.0, -1.0))
    fwd_x = float(fwd[0])
    fwd_z = float(fwd[2])
    if math.hypot(fwd_x, fwd_z) <= 1e-6:
        return None
    return math.degrees(math.atan2(-fwd_x, -fwd_z))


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
        self._avatar_resync_pending: dict[str, int] = {}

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

                # Resolve player pose (main thread — safe for USD queries).
                # WGS84 lat/lon plus stage XYZ in the same space as CMS placement.position.
                lat, lon = None, None
                player_position = None
                player_rotation = None
                try:
                    from younite.usd_viewer_player_core_extension import extension as _pc
                    _inst = getattr(_pc, "_instance", None)
                    pls = _inst.get_player_location_service() if _inst else None
                    if pls:
                        try:
                            geo = pls.get_player_geo_position()
                            if geo:
                                lat, lon = round(geo[0], 6), round(geo[1], 6)
                                print(f"[ai_agent] player geolocation: lat={lat}, lon={lon}")
                        except Exception:
                            pass
                        world = pls.get_player_world_position()
                        if world and len(world) >= 3:
                            player_position = [
                                round(float(world[0]), 3),
                                round(float(world[1]), 3),
                                round(float(world[2]), 3),
                            ]
                            print(f"[ai_agent] player position: {player_position}")
                        snap = pls.get_fp_pose_snapshot()
                        if isinstance(snap, dict):
                            yaw = _horizontal_look_yaw_deg(snap)
                            if yaw is not None:
                                player_rotation = [0.0, round(float(yaw), 3), 0.0]
                                print(f"[ai_agent] player rotation: {player_rotation}")
                except Exception:
                    pass

                app_context = payload.get("appContext")
                if isinstance(app_context, str):
                    try:
                        import json
                        app_context = json.loads(app_context)
                    except Exception:
                        app_context = None
                if not isinstance(app_context, dict):
                    app_context = None

                if self._svc and text:
                    try:
                        self._svc.process_request(
                            text, avatar_id, language=language,
                            latitude=lat, longitude=lon,
                            player_position=player_position,
                            player_rotation=player_rotation,
                            app_context=app_context,
                        )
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
        """Root + payload-mount paths, plus live USDZ children (not always World/root)."""
        root = str(prim_path or "").strip().rstrip("/")
        if not root:
            return []
        ordered: list[str] = [root]
        mount_path = f"{root}/AvatarModel"
        ordered.append(mount_path)
        for child in ("World", "root", "world"):
            ordered.append(f"{mount_path}/{child}")
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if stage:
                for base in (mount_path, f"{mount_path}/World", f"{mount_path}/world"):
                    prim = stage.GetPrimAtPath(base)
                    if not prim or not prim.IsValid():
                        continue
                    for child in prim.GetChildren():
                        ordered.append(str(child.GetPath()))
        except Exception:
            pass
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
            # Desired state, not a stack: one show restores even if hide was re-sent.
            self._hidden_avatar_refs.pop(root, None)
            self._apply_avatar_visible(root, True)
            return

        if self._hidden_avatar_refs.get(root, 0) >= 1:
            self._hidden_avatar_refs[root] = 1
            return
        self._hidden_avatar_refs[root] = 1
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
                # Hide authors visibility on the edit target (root layer). Event
                # switches delete the session prim, so a later show finds nothing
                # and the invisible opinion is still there when Saga is recreated.
                self._strip_dangling_visibility_opinions(prim_path)
                for path in paths:
                    load_prim(path, Priority.HIGH, source="ai_agent_chat")
                for path in paths:
                    show(path, Priority.HIGH, source="ai_agent_chat")
                self._sync_force_avatar_visible(prim_path)
                self._keep_pick_collider_invisible(prim_path)
                self._schedule_avatar_visible_resync(prim_path)
            else:
                for path in paths:
                    hide(path, Priority.HIGH, source="ai_agent_chat")
        except Exception as exc:
            print(f"[ai_agent] avatar visibility failed: {exc}")

    def _strip_dangling_visibility_opinions(self, prim_path: str) -> None:
        """Remove chat-hide visibility overs that outlive a deleted CMS prim."""
        try:
            import omni.usd
            from pxr import Sdf

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            layers = []
            for layer in (
                stage.GetRootLayer(),
                stage.GetSessionLayer(),
                stage.GetEditTarget().GetLayer(),
            ):
                if layer is not None and layer not in layers:
                    layers.append(layer)
            for layer in layers:
                for path in self._avatar_visibility_path_candidates(prim_path):
                    spec = layer.GetPrimAtPath(Sdf.Path(path))
                    if spec is not None:
                        self._strip_visibility_spec(spec)
        except Exception as exc:
            print(f"[ai_agent] visibility opinion clear failed: {exc}")

    @staticmethod
    def _strip_visibility_spec(spec) -> None:
        from pxr import Sdf

        if spec.name == "Collider":
            return
        prop = spec.properties.get("visibility")
        if prop is not None:
            try:
                spec.RemoveProperty(prop)
            except Exception:
                pass
        for child in list(spec.nameChildren.values()):
            if child.name == "Collider":
                continue
            AiAgentExtension._strip_visibility_spec(child)
        parent = spec.nameParent
        if (
            parent is not None
            and spec.specifier == Sdf.SpecifierOver
            and not spec.properties
            and not spec.nameChildren
            and spec.name in parent.nameChildren
        ):
            del parent.nameChildren[spec.name]

    @staticmethod
    def _keep_pick_collider_invisible(prim_path: str) -> None:
        """Body pick cube under the NPC anchor stays invisible across chat show."""
        try:
            import omni.usd
            from pxr import Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            root = str(prim_path or "").strip().rstrip("/")
            if not root:
                return
            collider = stage.GetPrimAtPath(f"{root}/Collider")
            if not collider or not collider.IsValid():
                return
            session = stage.GetSessionLayer()
            target = Usd.EditTarget(session) if session is not None else stage.GetEditTarget()
            with Usd.EditContext(stage, target):
                UsdGeom.Imageable(collider).MakeInvisible()
        except Exception as exc:
            print(f"[ai_agent] pick collider hide failed: {exc}")

    @staticmethod
    def _sync_force_avatar_visible(prim_path: str, payload_mount: str = "AvatarModel") -> None:
        """Synchronous Load + MakeVisible on the full NPC subtree (USDZ inner roots)."""
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            root = str(prim_path or "").strip().rstrip("/")
            mount = str(payload_mount or "AvatarModel").strip() or "AvatarModel"
            walked = False
            try:
                from younite.interactions_extension.services.kit_services.subtree_visibility import (
                    make_subtree_visible,
                )

                for path in (root, f"{root}/{mount}"):
                    prim = stage.GetPrimAtPath(path)
                    if prim and prim.IsValid():
                        make_subtree_visible(prim)
                        walked = True
            except Exception:
                walked = False
            if walked:
                return

            from pxr import UsdGeom

            candidates = [root, f"{root}/{mount}", f"{root}/{mount}/World", f"{root}/{mount}/root"]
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
        """USDZ payload children appear a few frames after parent show — walk again."""
        root = str(prim_path or "").strip().rstrip("/")
        if not root:
            return
        pending = getattr(self, "_avatar_resync_pending", None)
        if pending is None:
            pending = {}
            self._avatar_resync_pending = pending
        pending[root] = _AVATAR_SHOW_RESYNC_FRAMES
        if self._resync_sub is not None:
            return

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_update(_evt):
                batch = getattr(self, "_avatar_resync_pending", None)
                if not batch:
                    self._resync_sub = None
                    return
                finished: list[str] = []
                for anchor, frames_left in list(batch.items()):
                    self._sync_force_avatar_visible(anchor)
                    self._keep_pick_collider_invisible(anchor)
                    left = int(frames_left) - 1
                    if left <= 0:
                        finished.append(anchor)
                    else:
                        batch[anchor] = left
                for anchor in finished:
                    batch.pop(anchor, None)
                if not batch:
                    try:
                        sub = self._resync_sub
                        if sub is not None:
                            sub.reset()
                    except Exception:
                        pass
                    self._resync_sub = None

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
