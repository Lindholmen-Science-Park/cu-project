import asyncio
import time


class FeatureCommandsService:
    """Stage-owned feature command handlers (fog/camera/reset/teleport/speed/physics)."""

    _VIEW_TRANSITION_GEOMETRY_DEADLINE_SEC = 90.0

    def __init__(self, *, settings, fog, camera, stage_manager):
        self._settings = settings
        self._fog = fog
        self._camera = camera
        self._stage_manager = stage_manager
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
        except Exception:
            pass

    def _on_camera_view_switch(self, event):
        try:
            if not self._camera:
                return
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            view_type = str(payload.get("viewType", "firstPerson")).strip()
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
        await kit_app.get_app().next_update_async()

        self._dispatch_view_transition_ready(
            view_type,
            bool(ok),
            "" if ok else "camera switch failed",
            spawn_point=spawn_point or "",
        )

    async def _async_first_person_enter(self, spawn_point: str) -> None:
        """Apply FP view + LOD, wait for navmesh (first time), then teleport. Serialized for chat triple-events."""
        import carb.eventdispatcher as _ed

        from ...first_person_navmesh_bridge import await_first_person_navmesh_prepare
        from .view_transition_readiness import await_stadium_lod_for_view_type

        cam = self._camera
        ed = _ed.get_eventdispatcher()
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
                target = spawn_point or "PlayerSpawnPoint_01"
                cam.move_player_to_spawnpoint(target, apply_gravity=None)

                import omni.kit.app as kit_app
                await kit_app.get_app().next_update_async()

                ed.dispatch_event("cameraViewSwitchResponse", {"result": "success", "error": ""})
                self._dispatch_view_transition_ready(
                    "firstPerson", True, "", spawn_point=target
                )
            except Exception as e:
                err = str(e)
                ed.dispatch_event("cameraViewSwitchResponse", {"result": "error", "error": err})
                self._dispatch_view_transition_ready(
                    "firstPerson", False, err, spawn_point=spawn_point or ""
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
            try:
                import carb.eventdispatcher as _ed
                _ed.get_eventdispatcher().dispatch_event("physicsControlResponse", {"result": "success", "action": action})
            except Exception:
                pass
        except Exception:
            pass


