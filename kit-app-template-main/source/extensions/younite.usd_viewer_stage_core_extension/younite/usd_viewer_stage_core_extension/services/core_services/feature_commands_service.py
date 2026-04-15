import asyncio
import time


class FeatureCommandsService:
    """Stage-owned feature command handlers (fog/camera/reset/teleport/speed/physics)."""

    _VIEW_TRANSITION_GEOMETRY_DEADLINE_SEC = 15.0
    _STREAM_SETTLE_FRAMES = 4

    def __init__(self, *, settings, fog, camera, stage_manager, world_state=None):
        self._settings = settings
        self._fog = fog
        self._camera = camera
        self._stage_manager = stage_manager
        self._world_state = world_state
        self._subs = []
        self._fp_enter_lock = asyncio.Lock()

    def start(self):
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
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
                            order=0,
                        )
                    )
                except Exception:
                    pass

            _observe("fogControlRequest", self._on_fog_control)
            _observe("cameraViewSwitchRequest", self._on_camera_view_switch)
            _observe("fixedCameraSwitchRequest", self._on_fixed_camera_switch)
            _observe("fixedCameraExitRequest", self._on_fixed_camera_exit)
            _observe("resetStage", self._on_reset_stage)
            _observe("teleportToSpawnpoint", self._on_spawnpoint_teleport)
            _observe("chat.moveToSpawnpoint", self._on_spawnpoint_teleport)
            _observe("chat.moveAccepted", self._on_spawnpoint_teleport)
            _observe("movementSpeedChange", self._on_movement_speed_change)
            _observe("cameraHeightChange", self._on_camera_height_change)
            _observe("physicsControlRequest", self._on_physics_control_request)
        except Exception:
            pass

    def stop(self):
        self._subs.clear()

    def _dispatch_view_transition_ready(
        self,
        view_type: str,
        success: bool,
        error: str = "",
        *,
        spawn_point: str = "",
    ) -> None:
        try:
            import carb.eventdispatcher as _ed

            ed = _ed.get_eventdispatcher()
            payload = {
                "viewType": view_type,
                "result": "success" if success else "error",
                "error": error or "",
            }
            if spawn_point:
                payload["spawnpointName"] = spawn_point
            ed.dispatch_event("viewTransitionReady", payload)
        except Exception:
            pass

    def _on_fog_control(self, event):
        try:
            if not self._fog:
                return
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            enabled = bool(payload.get("enabled", True))
            intensity = float(payload.get("intensity", 1.0))
            self._fog.set_fog(enabled=enabled, intensity=intensity)
            if self._world_state:
                self._world_state.set_many({"fogEnabled": enabled, "fogIntensity": intensity})
        except Exception:
            pass

    def _capture_fp_state(self):
        """Snapshot the player's first-person state (position + body/camera rotation) from USD."""
        try:
            import omni.usd
            from pxr import Usd, UsdGeom
            from .world_conventions import PLAYER_CHARACTER_PATH, PLAYER_FIRST_PERSON_CAMERA_PATH

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return None
            prim = stage.GetPrimAtPath(PLAYER_CHARACTER_PATH)
            if not prim or not prim.IsValid():
                return None
            cache = UsdGeom.XformCache(Usd.TimeCode.Default())
            m = cache.GetLocalToWorldTransform(prim)
            t = m.ExtractTranslation()
            result = {"x": float(t[0]), "y": float(t[1]), "z": float(t[2])}

            player_xform = UsdGeom.Xformable(prim)
            body_rot_op = player_xform.GetRotateYXZOp() or player_xform.GetRotateXYZOp()
            if body_rot_op:
                br = body_rot_op.Get()
                if br is not None:
                    result["bodyRotX"] = float(br[0])
                    result["bodyRotY"] = float(br[1])
                    result["bodyRotZ"] = float(br[2])

            cam_prim = stage.GetPrimAtPath(PLAYER_FIRST_PERSON_CAMERA_PATH)
            if cam_prim and cam_prim.IsValid():
                cam_xform = UsdGeom.Xformable(cam_prim)
                cam_rot_op = cam_xform.GetRotateXYZOp()
                if cam_rot_op:
                    cr = cam_rot_op.Get()
                    if cr is not None:
                        result["camRotX"] = float(cr[0])
                        result["camRotY"] = float(cr[1])

            return result
        except Exception:
            return None

    def _store_fp_state(self, state):
        """Persist FP state to carb settings (Kit-internal) + position to WorldStateSyncService (web display).

        Pass ``None`` to invalidate (e.g. after the player has returned to first person).
        """
        try:
            import carb
            settings = carb.settings.get_settings()
            if state:
                settings.set("/younite/player/lastFpPosX", float(state["x"]))
                settings.set("/younite/player/lastFpPosY", float(state["y"]))
                settings.set("/younite/player/lastFpPosZ", float(state["z"]))
                settings.set("/younite/player/lastFpPosValid", True)
                settings.set("/younite/player/lastFpBodyRotX", float(state.get("bodyRotX", 0.0)))
                settings.set("/younite/player/lastFpBodyRotY", float(state.get("bodyRotY", 0.0)))
                settings.set("/younite/player/lastFpBodyRotZ", float(state.get("bodyRotZ", 0.0)))
                settings.set("/younite/player/lastFpCamRotX", float(state.get("camRotX", 0.0)))
                settings.set("/younite/player/lastFpCamRotY", float(state.get("camRotY", 0.0)))
            else:
                settings.set("/younite/player/lastFpPosValid", False)
        except Exception:
            pass
        if self._world_state:
            ws_pos = {"x": state["x"], "y": state["y"], "z": state["z"]} if state else None
            self._world_state.set("lastFirstPersonPosition", ws_pos)

    def _on_camera_view_switch(self, event):
        try:
            if not self._camera:
                return
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            view_type = str(payload.get("viewType", "firstPerson")).strip()

            if view_type != "firstPerson":
                fp_state = self._capture_fp_state()
                if fp_state:
                    self._store_fp_state(fp_state)

            if self._world_state:
                self._world_state.set("cameraViewType", view_type)
            if view_type == "firstPerson":
                asyncio.ensure_future(self._async_first_person_enter(""))
            else:
                asyncio.ensure_future(self._async_non_fp_view_switch(view_type, ""))
        except Exception:
            pass

    def _on_fixed_camera_switch(self, event):
        """Switch viewport to a scene camera (watch-only). Payload: cameraPrimPath or cameraId (e.g. camera_vip_entrance)."""
        try:
            if not self._camera:
                return
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            from .world_conventions import WORLD_ROOT_PATH
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            path = str(payload.get("cameraPrimPath") or "").strip()
            if not path:
                camera_id = str(payload.get("cameraId") or "").strip()
                if camera_id:
                    path = f"{WORLD_ROOT_PATH.rstrip('/')}/{camera_id.lstrip('/')}"
            if path:
                self._camera.switch_to_fixed_camera(path)
        except Exception:
            pass

    def _on_fixed_camera_exit(self, event):
        """Restore viewport to player camera and re-enable movement."""
        try:
            if not self._camera:
                return
            self._camera.exit_fixed_camera()
        except Exception:
            pass

    def _on_reset_stage(self, _event):
        try:
            if self._camera:
                if self._camera.is_fixed_camera_active():
                    self._camera.exit_fixed_camera()
                self._camera.reset_camera()
        except Exception:
            pass

    def _on_spawnpoint_teleport(self, event):
        try:
            if not self._camera:
                return
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            name = str(payload.get("spawnpointName") or "").strip()
            poi_id = str(payload.get("poiId") or "").strip()
            if not name and poi_id:
                name = f"spawnpoint_{poi_id}"
            view_type = str(payload.get("viewType") or "firstPerson").strip()
            if self._world_state:
                self._world_state.set("cameraViewType", view_type)
            if view_type == "firstPerson":
                asyncio.ensure_future(self._async_first_person_enter(name))
            else:
                asyncio.ensure_future(self._async_non_fp_view_switch(view_type, name))
        except Exception:
            pass

    async def _async_non_fp_view_switch(self, view_type: str, spawn_point: str) -> None:
        """Switch view (e.g. bird's-eye) + teleport; fade-in only after LOD predicate passes."""
        from .view_transition_readiness import await_view_transition_scene_ready

        try:
            if spawn_point:
                ok = self._camera.switch_camera_view(view_type, spawn_point=spawn_point)
            else:
                ok = self._camera.switch_camera_view(view_type)
        except Exception as e:
            self._dispatch_view_transition_ready(
                view_type, False, str(e), spawn_point=spawn_point or ""
            )
            return

        deadline = time.monotonic() + self._VIEW_TRANSITION_GEOMETRY_DEADLINE_SEC
        await await_view_transition_scene_ready(view_type, deadline=deadline)

        import omni.kit.app as kit_app
        for _ in range(self._STREAM_SETTLE_FRAMES):
            await kit_app.get_app().next_update_async()

        self._dispatch_view_transition_ready(
            view_type,
            bool(ok),
            "" if ok else "camera switch failed",
            spawn_point=spawn_point or "",
        )

    def _read_stored_fp_state(self):
        """Read stored first-person state (position + rotation) from carb settings, if valid."""
        try:
            import carb
            settings = carb.settings.get_settings()
            if settings.get("/younite/player/lastFpPosValid"):
                return {
                    "pos": (
                        float(settings.get("/younite/player/lastFpPosX") or 0),
                        float(settings.get("/younite/player/lastFpPosY") or 0),
                        float(settings.get("/younite/player/lastFpPosZ") or 0),
                    ),
                    "bodyRotX": float(settings.get("/younite/player/lastFpBodyRotX") or 0),
                    "bodyRotY": float(settings.get("/younite/player/lastFpBodyRotY") or 0),
                    "bodyRotZ": float(settings.get("/younite/player/lastFpBodyRotZ") or 0),
                    "camRotX": float(settings.get("/younite/player/lastFpCamRotX") or 0),
                    "camRotY": float(settings.get("/younite/player/lastFpCamRotY") or 0),
                }
        except Exception:
            pass
        return None

    def _restore_fp_rotation(self, stored):
        """Restore player body rotation and camera orientation from stored FP state."""
        try:
            import omni.usd
            from pxr import UsdGeom, Gf
            from .world_conventions import PLAYER_CHARACTER_PATH, PLAYER_FIRST_PERSON_CAMERA_PATH

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            body_rot_x = float(stored.get("bodyRotX", 0.0))
            body_rot_y = float(stored.get("bodyRotY", 0.0))
            body_rot_z = float(stored.get("bodyRotZ", 0.0))
            cam_rot_x = float(stored.get("camRotX", 0.0))
            cam_rot_y = float(stored.get("camRotY", 0.0))

            player_prim = stage.GetPrimAtPath(PLAYER_CHARACTER_PATH)
            if player_prim and player_prim.IsValid():
                px = UsdGeom.Xformable(player_prim)
                rot_op = px.GetRotateYXZOp() or px.GetRotateXYZOp()
                if rot_op:
                    rot_op.Set(Gf.Vec3d(body_rot_x, body_rot_y, body_rot_z))

            cam_prim = stage.GetPrimAtPath(PLAYER_FIRST_PERSON_CAMERA_PATH)
            if cam_prim and cam_prim.IsValid():
                cx = UsdGeom.Xformable(cam_prim)
                cam_rot = cx.GetRotateXYZOp() or cx.AddRotateXYZOp()
                cam_rot.Set(Gf.Vec3d(cam_rot_x, cam_rot_y, 0.0))

            try:
                from younite.messaging_core_extension.message_utils import dispatch_to_events2
                dispatch_to_events2(
                    "younite.player.immediateViewAngles",
                    {"yaw": cam_rot_y, "pitch": cam_rot_x},
                )
            except Exception:
                pass
        except Exception:
            pass

    async def _async_first_person_enter(self, spawn_point: str) -> None:
        """Apply FP view + LOD, wait for navmesh (first time), then teleport. Serialized for chat triple-events."""
        from ...first_person_navmesh_bridge import await_first_person_navmesh_prepare
        from .view_transition_readiness import await_stadium_lod_for_view_type

        cam = self._camera
        async with self._fp_enter_lock:
            try:
                lod_deadline = time.monotonic() + self._VIEW_TRANSITION_GEOMETRY_DEADLINE_SEC
                cam._apply_view_type("firstPerson")
                lod_ok = await await_stadium_lod_for_view_type(
                    "firstPerson", deadline=lod_deadline
                )
                if not lod_ok:
                    print(
                        "[feature_commands] deadline waiting for full stadium LOD before navmesh bake"
                    )
                await await_first_person_navmesh_prepare()

                stored = None if spawn_point else self._read_stored_fp_state()
                if stored:
                    pos = stored["pos"]
                    ts = getattr(cam, "_teleport_service", None)
                    if ts:
                        ts.teleport_to_coordinates(pos[0], pos[1], pos[2])
                    else:
                        cam.move_player_to_spawnpoint("PlayerSpawnPoint_01", apply_gravity=None)
                    self._restore_fp_rotation(stored)
                else:
                    target = spawn_point or "PlayerSpawnPoint_01"
                    cam.move_player_to_spawnpoint(target, apply_gravity=None)

                self._store_fp_state(None)

                import omni.kit.app as kit_app
                for _ in range(self._STREAM_SETTLE_FRAMES):
                    await kit_app.get_app().next_update_async()

                self._dispatch_view_transition_ready(
                    "firstPerson", True, "", spawn_point=spawn_point or ""
                )
            except Exception as e:
                self._dispatch_view_transition_ready(
                    "firstPerson", False, str(e), spawn_point=spawn_point or ""
                )

    def _on_movement_speed_change(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            speed_value = float(payload.get("speed", payload.get("multiplier", 1.0)))

            try:
                if self._settings:
                    self._settings.set("/younite/player/movementSpeedMultiplier", float(speed_value))
            except Exception:
                pass

            if self._world_state:
                self._world_state.set("movementSpeed", speed_value)

            try:
                import carb.eventdispatcher as _ed
                _ed.get_eventdispatcher().dispatch_event(
                    "movementSpeedChangeResponse",
                    {"result": "success", "speed": speed_value},
                )
            except Exception:
                pass
        except Exception:
            pass

    def _on_camera_height_change(self, event):
        try:
            # Only apply in first-person view
            try:
                view_type = self._settings.get("/younite/camera/viewType") if self._settings else None
                if view_type and str(view_type).strip() != "firstPerson":
                    return
            except Exception:
                pass

            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            height_cm = float(payload.get("height", 125))

            from pxr import Gf
            import omni.usd
            from .world_conventions import PLAYER_FIRST_PERSON_CAMERA_PATH

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            cam_prim = stage.GetPrimAtPath(PLAYER_FIRST_PERSON_CAMERA_PATH)
            if not cam_prim or not cam_prim.IsValid():
                return

            from pxr import UsdGeom
            cam_xf = UsdGeom.Xformable(cam_prim)
            translate_op = cam_xf.GetTranslateOp()
            if translate_op:
                cur = translate_op.Get()
                translate_op.Set(Gf.Vec3d(float(cur[0]), float(height_cm), float(cur[2])))

            if self._world_state:
                self._world_state.set("cameraHeight", height_cm)

            try:
                import carb.eventdispatcher as _ed
                _ed.get_eventdispatcher().dispatch_event(
                    "cameraHeightChangeResponse",
                    {"result": "success", "height": height_cm},
                )
            except Exception:
                pass
        except Exception:
            pass

    def _on_physics_control_request(self, event):
        """
        Web UI toggle for physics/timeline.
        Payload: { action: "start" | "stop" }
        """
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            action = str(payload.get("action") or "").strip().lower()
            import omni.timeline
            tl = omni.timeline.get_timeline_interface()
            if not tl:
                return
            if action == "stop":
                try:
                    tl.stop()
                except Exception:
                    pass
            else:
                try:
                    tl.play()
                except Exception:
                    pass
            try:
                if self._settings:
                    self._settings.set("/app/runLoops/mainLoop/simulationEnabled", action != "stop")
            except Exception:
                pass
            if self._world_state:
                self._world_state.set("physicsState", "enabled" if action != "stop" else "disabled")
            try:
                import carb.eventdispatcher as _ed
                _ed.get_eventdispatcher().dispatch_event("physicsControlResponse", {"result": "success", "action": action})
            except Exception:
                pass
        except Exception:
            pass


