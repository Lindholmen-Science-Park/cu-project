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
            _observe("mapMarkerDirectionsStart", self._on_map_marker_directions_start)
            _observe("seatDirectionsStart", self._on_seat_directions_start)
            _observe("seatTeleportFromBirdEye", self._on_seat_teleport_from_bird_eye)
            _observe("seatTeleportFromBirdEyeCheck", self._on_seat_teleport_from_bird_eye_check)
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

    async def _await_navmesh_route_settled(
        self,
        route_id: str,
        timeout_sec: float = 20.0,
    ) -> bool:
        """Wait for the next `navmeshRouteWaypoints` for `route_id` to settle.

        Used by the bird-eye → first-person directions flow to keep the black
        view-transition overlay up until the requested route is actually
        drawable (or has failed). Returning here unblocks the fade-in: success
        means the user fades into a scene with the route already visible;
        failure (and timeout) still unblocks so the user is never stuck on a
        black screen — the matching `navmeshRouteError` / inline panel error
        will surface the failure once they land in first-person.

        Returns True on a `success: true` waypoint event, False otherwise.
        Transient `recalculating` / `stopped` payloads are ignored.
        """
        try:
            import carb.eventdispatcher as _ed
            import omni.kit.app as kit_app
            import carb
        except Exception:
            return False

        loop = asyncio.get_event_loop()
        future: asyncio.Future = loop.create_future()
        sub_holder: list = []

        def _on_waypoints(evt):
            try:
                from younite.messaging_core_extension.message_utils import normalize_event_payload
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                rid = str(payload.get("routeId") or payload.get("route_id") or "")
                if rid != route_id:
                    return
                success = bool(payload.get("success", True))
                err = str(payload.get("error") or "")
                if not success and err in ("stopped", "recalculating"):
                    return
                if not future.done():
                    loop.call_soon_threadsafe(future.set_result, success)
            except Exception:
                pass

        try:
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("navmeshRouteWaypoints"),
                    "navmeshRouteWaypoints",
                )
            except Exception:
                pass
            ed = _ed.get_eventdispatcher()
            sub = ed.observe_event(
                observer_name=f"younite.usd_viewer_stage_core_extension/await_route_{route_id}",
                event_name="navmeshRouteWaypoints",
                on_event=_on_waypoints,
                order=0,
            )
            sub_holder.append(sub)
        except Exception:
            return False

        try:
            return await asyncio.wait_for(future, timeout=timeout_sec)
        except asyncio.TimeoutError:
            print(
                f"[feature_commands] await_navmesh_route_settled timeout after "
                f"{timeout_sec:.1f}s for route '{route_id}'"
            )
            return False
        finally:
            sub_holder.clear()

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

    async def _async_first_person_enter(
        self,
        spawn_point: str,
        *,
        dispatch_ready: bool = True,
        start_pose: "tuple[float, float, float, float] | None" = None,
    ) -> bool:
        """Apply FP view + LOD, wait for navmesh (first time), then teleport. Serialized for chat triple-events.

        When ``dispatch_ready`` is False the caller is responsible for firing
        ``viewTransitionReady`` itself — used by the bird-eye → first-person
        directions flows so the black overlay stays up until the route they
        kick off has actually been calculated (see
        ``_await_navmesh_route_settled``). Returns True on success, False on
        failure (in which case the failure event was already dispatched here
        so the overlay never gets stuck).

        Teleport precedence (one path through the same
        ``TeleportService._apply_transform_to_player`` machinery so Foyer /
        seat / restroom all behave identically — translate, body rotation,
        camera reset to identity and movement-controller reset all match):

          1. ``start_pose`` ``(x, y, z, body_yaw_deg)``: arbitrary world pose.
             Used when the destination has no authored ``PlayerSpawnPoint_*``
             — restrooms / quiet zones / pin-anywhere — and the caller has
             already computed the body yaw (typically facing the route's
             other endpoint so the dashed path leads forward, not behind
             the player).
          2. ``spawn_point`` (named): authored spawn-point teleport (Foyer /
             other map-marker POIs).
          3. stored FP: "back to previous location" — restores the captured
             first-person pose if neither of the above is provided.
        """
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

                if start_pose is not None:
                    ts = getattr(cam, "_teleport_service", None)
                    if ts:
                        ts.teleport_to_pose(
                            float(start_pose[0]),
                            float(start_pose[1]),
                            float(start_pose[2]),
                            body_yaw_deg=float(start_pose[3]),
                        )
                    else:
                        cam.move_player_to_spawnpoint("PlayerSpawnPoint_01", apply_gravity=None)
                else:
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

                if dispatch_ready:
                    self._dispatch_view_transition_ready(
                        "firstPerson", True, "", spawn_point=spawn_point or ""
                    )
                return True
            except Exception as e:
                # Always dispatch on exception so the web overlay never hangs,
                # even when the caller asked us to defer the ready signal.
                self._dispatch_view_transition_ready(
                    "firstPerson", False, str(e), spawn_point=spawn_point or ""
                )
                return False

    # ------------------------------------------------------------------
    # Map-marker directions: teleport to start point, then auto-route to end
    # ------------------------------------------------------------------
    #
    # Sequencing wrapper around existing pieces. The directions panel sends one
    # event with the resolved start spawnpoint and end target; this handler
    # serialises:
    #   1. (optional) capture stored FP position before teleport overwrites it
    #      — this is what "Current position" means when the user has swapped
    #      the inputs and chose to navigate back to where they were.
    #   2. enter first-person view (uses _async_first_person_enter, which
    #      handles LOD switch, navmesh prep, and view-transition signalling).
    #      An empty start_spawn falls back to stored FP state, mirroring the
    #      "back to previous location" button.
    #   3. fire navmeshRouteCalculate so the route is drawn in 3D. We do NOT
    #      flip auto-move on — the user starts walking themselves (manual
    #      controls or by tapping the path) once they are in first-person.

    def _on_map_marker_directions_start(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            route_id = str(payload.get("routeId") or "poi_nav").strip() or "poi_nav"
            start_spawn = str(payload.get("startSpawnPoint") or "").strip()
            endpoint_path = str(payload.get("endpointPath") or "").strip()
            end_use_stored_fp = bool(payload.get("endUseStoredFp"))

            # Bird-eye "pin anywhere" flow: start and/or end are world
            # positions instead of spawn points / POI prims. Either or both
            # may be set. Accepts [x, y, z] lists or {x, y, z} dicts.
            def _coerce_vec(raw) -> "list[float] | None":
                if raw is None:
                    return None
                try:
                    if isinstance(raw, dict):
                        return [float(raw.get("x")), float(raw.get("y")), float(raw.get("z"))]
                    if isinstance(raw, (list, tuple)) and len(raw) >= 3:
                        return [float(raw[0]), float(raw[1]), float(raw[2])]
                except (TypeError, ValueError):
                    return None
                return None

            start_pos = _coerce_vec(payload.get("startPos"))
            end_pos_explicit = _coerce_vec(payload.get("endPos"))
            # Optional: resolve start position from a USD prim's xform (used
            # by the navmesh-POI swap flow — restrooms / quiet zones have
            # no `PlayerSpawnPoint_*` so they can't go through `start_spawn`,
            # but they have a `primPath` we can teleport to like the
            # pin-anywhere `start_pos` override).
            start_endpoint_path = str(payload.get("startEndpointPath") or "").strip()

            # Outside-navmesh pin: the caller ships the OSM bridge polyline
            # (entrance waypoint → pinned click, anchored at click). When
            # present we skip the navmesh route calc entirely and drive the
            # existing PointClickAutoMover with a synthetic waypoints event
            # — it already walks any polyline, so no new service needed.
            osm_coords_raw = payload.get("osmCoords")
            osm_coords: "list[list[float]] | None" = None
            if isinstance(osm_coords_raw, (list, tuple)):
                parsed: "list[list[float]]" = []
                for item in osm_coords_raw:
                    v = _coerce_vec(item)
                    if v is not None:
                        parsed.append(v)
                if len(parsed) >= 2:
                    osm_coords = parsed

            if not endpoint_path and not end_use_stored_fp and not end_pos_explicit and osm_coords is None:
                return

            asyncio.ensure_future(
                self._async_map_marker_directions_start(
                    route_id,
                    start_spawn,
                    endpoint_path,
                    end_use_stored_fp,
                    start_pos,
                    end_pos_explicit,
                    osm_coords,
                    start_endpoint_path,
                )
            )
        except Exception:
            pass

    async def _async_map_marker_directions_start(
        self,
        route_id: str,
        start_spawn: str,
        endpoint_path: str,
        end_use_stored_fp: bool,
        start_pos: "list[float] | None" = None,
        end_pos_explicit: "list[float] | None" = None,
        osm_coords: "list[list[float]] | None" = None,
        start_endpoint_path: str = "",
    ) -> None:
        try:
            if self._world_state:
                try:
                    self._world_state.set("cameraViewType", "firstPerson")
                except Exception:
                    pass

            # Resolve the route's end position. Precedence:
            #   1. explicit `endPos` (pin-anywhere flow)
            #   2. stored FP (swap cases)
            #   3. `endpointPath` (classic POI flow)
            end_pos = list(end_pos_explicit) if end_pos_explicit is not None else None
            if end_pos is None and end_use_stored_fp:
                stored = self._read_stored_fp_state()
                if stored:
                    pos = stored.get("pos") or (0.0, 0.0, 0.0)
                    end_pos = [float(pos[0]), float(pos[1]), float(pos[2])]

            # Navmesh-POI swap: resolve start position from a USD prim's
            # xform when the caller passed `startEndpointPath` instead of
            # explicit `startPos`. Restrooms / quiet zones use this — they
            # have no `PlayerSpawnPoint_*` so they can't go through the
            # `start_spawn` named-spawn path. Resolved BEFORE the FP-enter
            # so we can fold it into `start_pose` below, and the
            # FP-enter's own `_STREAM_SETTLE_FRAMES` settle renders the
            # camera at the final POI pose — fade-in fades into the
            # destination view, no intermediate spawn-at-last-location
            # flash, no follow-up override teleport.
            if start_endpoint_path and start_pos is None:
                try:
                    import omni.usd
                    from pxr import UsdGeom

                    stage = omni.usd.get_context().get_stage()
                    if stage:
                        prim = stage.GetPrimAtPath(start_endpoint_path)
                        if prim and prim.IsValid():
                            xformable = UsdGeom.Xformable(prim)
                            world_mtx = xformable.ComputeLocalToWorldTransform(0)
                            pos = world_mtx.ExtractTranslation()
                            start_pos = [float(pos[0]), float(pos[1]), float(pos[2])]
                except Exception as exc:
                    print(f"[feature_commands] startEndpointPath resolve failed: {exc}")

            # Build the unified `start_pose` (x, y, z, body_yaw_deg) for the
            # FP-enter teleport. This is the single code path through
            # `TeleportService.teleport_to_pose` — same machinery as
            # `teleport_to_spawn_point` (sets translate, body yaw, resets
            # camera to identity, fixes xform op order, resets the movement
            # controller) so Foyer / seat / restroom / pin all land in
            # exactly the same player+camera state shape, only the data
            # (position + body yaw) differs.
            #
            # Body yaw faces the route's other endpoint so the dashed path
            # leads forward, not behind the player. World yaw of 0 = facing
            # -Z; rotating around +Y is +yaw; `atan2(-dx, -dz)` is the world
            # yaw whose forward (-Z rotated by yaw) points from start
            # toward target. Falls back to 0 when no destination is known
            # yet (e.g. forward-direction, no swap) — that case still has a
            # valid body rotation (identity) which the post-teleport route
            # calc and user input will refine.
            start_pose: "tuple[float, float, float, float] | None" = None
            if start_pos is not None:
                # Pick the facing target. Priority:
                #   1. route destination (`end_pos`) — POI / pin swaps
                #   2. next OSM waypoint — outside-navmesh pin walk
                # Falls back to identity if neither is known.
                face_target: "list[float] | None" = None
                if end_pos is not None:
                    face_target = end_pos
                elif osm_coords and len(osm_coords) >= 2:
                    face_target = osm_coords[-1]
                body_yaw = 0.0
                if face_target is not None:
                    try:
                        import math
                        dx = float(face_target[0]) - float(start_pos[0])
                        dz = float(face_target[2]) - float(start_pos[2])
                        if dx * dx + dz * dz >= 1e-12:
                            body_yaw = math.degrees(math.atan2(-dx, -dz))
                    except Exception as exc:
                        print(f"[feature_commands] body yaw resolve failed: {exc}")
                start_pose = (
                    float(start_pos[0]),
                    float(start_pos[1]),
                    float(start_pos[2]),
                    float(body_yaw),
                )

            # Defer the `viewTransitionReady` signal — the black overlay must
            # stay up until the route below has actually been calculated, so
            # the user fades into a scene with the path visible (no flicker
            # of an empty FAB / no-op play button while waypoints are still
            # being generated). On failure we still dispatch ready below so
            # the user never gets stuck on a black screen.
            fp_ok = await self._async_first_person_enter(
                start_spawn,
                dispatch_ready=False,
                start_pose=start_pose,
            )
            if not fp_ok:
                return

            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            # Outside-navmesh pin: skip navmesh routing and feed the OSM
            # bridge polyline directly to the auto-mover via a synthetic
            # `navmeshRouteWaypoints` event. The player has just landed at
            # the entrance (via FP-enter + the `start_pos` teleport above)
            # so the first OSM point ≈ player position and the walk
            # begins immediately. The auto-mover already handles arrival
            # + completion. We intentionally do NOT send `endPos` /
            # `endpointPath` in `navigationStateSet` — the orchestrator
            # would then try to compute a navmesh route to the pin
            # (which is outside the navmesh) and spam errors. Without
            # those fields, `_apply_state` is a no-op but still forwards
            # `autoMove` / `routeId` to the auto-mover.
            if osm_coords:
                try:
                    dispatch_to_events2("navigationStateSet", {
                        "movementMode": "pointClick",
                        "autoMove": True,
                        "routeId": route_id,
                    })
                    dispatch_to_events2("navmeshRouteWaypoints", {
                        "routeId": route_id,
                        "success": True,
                        "points": osm_coords,
                    })
                except Exception as exc:
                    print(f"[feature_commands] osm auto-move start failed: {exc}")
                self._dispatch_view_transition_ready(
                    "firstPerson", True, "", spawn_point=start_spawn or "",
                )
                return

            if not endpoint_path and not end_pos:
                self._dispatch_view_transition_ready("firstPerson", True, "", spawn_point=start_spawn or "")
                return

            route_payload = {
                "routeId": route_id,
                "startpointPath": "/World/PlayerCharacter",
                "drawPath": True,
                "enablePeriodicRecalc": True,
                "startUseGround": True,
            }
            if endpoint_path:
                route_payload["endpointPath"] = endpoint_path
            else:
                route_payload["endPos"] = end_pos
            dispatch_to_events2("navmeshRouteCalculate", route_payload)

            await self._await_navmesh_route_settled(route_id)
            self._dispatch_view_transition_ready(
                "firstPerson", True, "", spawn_point=start_spawn or "",
            )
        except Exception as exc:
            print(f"[feature_commands] map-marker directions start failed: {exc}")
            self._dispatch_view_transition_ready(
                "firstPerson", False, str(exc), spawn_point=start_spawn or "",
            )

    # ------------------------------------------------------------------
    # Seat directions: bird-eye seat navigation flow
    # ------------------------------------------------------------------
    #
    # The seat-navigation widget reuses the same `MapMarkerDirectionsPanel`
    # UI as POI directions when triggered from bird-eye view (see
    # `SeatNavigateWidget.handleGo`). This handler is the seat-equivalent of
    # `_on_map_marker_directions_start`:
    #
    #   not swapped (current → seat): enter FP at stored FP, route to seat pos
    #   swapped     (seat → current): teleport to seat,    route to stored FP
    #
    # Both cases use `poi_nav` so the POI auto-move pill takes over once the
    # user is in first-person — same UX as the Foyer flow. The resolved end
    # position is echoed back via `seatDirectionsResolved` so the web side
    # can recalculate against the correct point on play / pause.

    def _on_seat_directions_start(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            route_id = str(payload.get("routeId") or "poi_nav").strip() or "poi_nav"
            route_key = str(payload.get("routeKey") or "").strip()
            seat = payload.get("seat") or {}
            section = str(seat.get("section") or "").strip().upper()
            row = str(seat.get("row") or "").strip().upper()
            seat_num = str(seat.get("seat") or "").strip()
            if not (section and row and seat_num):
                return
            seat_id = f"{section}-{row}-{seat_num}"
            start_is_seat = bool(payload.get("startIsSeat"))
            end_use_stored_fp = bool(payload.get("endUseStoredFp"))

            asyncio.ensure_future(
                self._async_seat_directions_start(
                    route_id, route_key, seat_id, start_is_seat, end_use_stored_fp,
                )
            )
        except Exception:
            pass

    async def _async_seat_directions_start(
        self,
        route_id: str,
        route_key: str,
        seat_id: str,
        start_is_seat: bool,
        end_use_stored_fp: bool,
    ) -> None:
        try:
            from younite.navmesh_route_extension.services.kit_services.seat_lookup import (
                get_seat_position,
            )
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            seat_pos = get_seat_position(seat_id)
            if not seat_pos:
                print(f"[feature_commands] seat directions: seat '{seat_id}' not found")
                return

            if self._world_state:
                try:
                    self._world_state.set("cameraViewType", "firstPerson")
                except Exception:
                    pass

            # Capture stored FP BEFORE _async_first_person_enter wipes it —
            # we need it both as the route destination in the swap case AND
            # as the "player start" reference for waypoint-router (both
            # branches). Without this the player ends up at the stored FP but
            # the waypoint call below runs with no reference and falls back
            # to a shortcut route that cuts through walls.
            stored_fp_pos = None
            stored = self._read_stored_fp_state()
            if stored:
                pos = stored.get("pos") or (0.0, 0.0, 0.0)
                stored_fp_pos = [float(pos[0]), float(pos[1]), float(pos[2])]
            end_pos = list(stored_fp_pos) if (end_use_stored_fp and stored_fp_pos) else None

            # Both branches first enter first-person at the player's stored
            # FP location (handles view + LOD + navmesh prep). The
            # `viewTransitionReady` dispatch is deferred until AFTER the
            # route is calculated below — the black overlay must stay up
            # until waypoints exist, otherwise the user fades into the
            # scene before the route spheres are drawn and sees an empty
            # FAB / no-op play button while Kit is still pathfinding.
            # For the swap case we then immediately delegate to the existing
            # `seatTeleport` handler, which moves the player to the seat with
            # the proper face-arena yaw — same path the seat widget uses in
            # first-person, so behaviour matches exactly.
            fp_ok = await self._async_first_person_enter("", dispatch_ready=False)
            if not fp_ok:
                return

            if start_is_seat:
                # Swap case: teleport to the seat first, then re-highlight.
                # The `seatTeleport` handler in `younite.navmesh_route_extension`
                # unhighlights the seat after a teleport (correct for the
                # "I arrived at my seat" UX), but for swap directions the
                # seat is the *origin* of the route — the player walks
                # AWAY from it — so it must stay green throughout the
                # seat_nav route. Awaiting a couple of frames lets the
                # async seatTeleport handler complete its unhighlight call
                # before we re-apply ours.
                self._dispatch_seat_teleport(seat_id)
                try:
                    import omni.kit.app as kit_app
                    for _ in range(3):
                        await kit_app.get_app().next_update_async()
                except Exception:
                    pass

            # Highlight the destination (or origin, in swap mode) seat for
            # the duration of the seat_nav route. Mirrors the first-person
            # seat navigation flow (`_on_seat_navigate` highlights on the
            # incoming request). Must run AFTER `_async_first_person_enter`
            # because the bird-eye LOD deactivates
            # `/World/Skandinavium/seats_instanced/SeatInstancer` — writing
            # protoIndices on an inactive prim wouldn't take. The matching
            # `seatNavigate { action: 'stop' }` (sent on arrival / dismiss
            # in navigationHandlers.ts) clears the highlight later.
            try:
                from younite.navmesh_route_extension.services.kit_services import seat_highlight
                seat_highlight.highlight_seat(seat_id)
            except Exception as e:
                print(f"[feature_commands] seat directions seat highlight failed: {e}")

            target_pos = end_pos if start_is_seat else [
                float(seat_pos[0]), float(seat_pos[1]), float(seat_pos[2])
            ]
            if not target_pos:
                return

            # Compute section-aware corridor waypoints so the bird-eye seat
            # directions route follows the same corridor (entrance → ring →
            # staircase → section) as first-person seat navigation. Without
            # this the engine picks the shortest straight-line NavMesh path,
            # which for upper-section seats cuts through walls and stadium
            # geometry.
            #
            # `plan_route` is directional (outside-approacher → seat). For the
            # swap case the player is at the seat, so we reverse the list to
            # get: seat → section branch → staircase → ring → entrance → FP.
            # Either way the FP position is the "outside" anchor — `plan_route`
            # uses it only to pick the nearest entrance/ring waypoint, which
            # is identical in either direction.
            via_points_payload = None
            try:
                section_letter = seat_id.split("-", 1)[0].strip().upper() if seat_id else ""
                if section_letter and stored_fp_pos:
                    from younite.navmesh_route_extension.services.kit_services import waypoint_router
                    fp_ref = (
                        float(stored_fp_pos[0]),
                        float(stored_fp_pos[1]),
                        float(stored_fp_pos[2]),
                    )
                    seat_ref = (
                        float(seat_pos[0]),
                        float(seat_pos[1]),
                        float(seat_pos[2]),
                    )
                    forward = waypoint_router.plan_route(fp_ref, seat_ref, section_letter) or []
                    if forward:
                        via_list = list(reversed(forward)) if start_is_seat else list(forward)
                        via_points_payload = [list(v) for v in via_list]
                        print(
                            f"[feature_commands] seat directions waypoints: "
                            f"{len(via_list)} via-points "
                            f"(section={section_letter}, swap={start_is_seat})"
                        )
                    else:
                        print(
                            f"[feature_commands] seat directions: plan_route returned no "
                            f"waypoints (section={section_letter})"
                        )
                else:
                    print(
                        f"[feature_commands] seat directions: skipping waypoints "
                        f"(section='{section_letter}', stored_fp={bool(stored_fp_pos)})"
                    )
            except Exception as exc:
                print(f"[feature_commands] seat directions waypoint plan failed: {exc}")

            route_payload = {
                "routeId": route_id,
                "startpointPath": "/World/PlayerCharacter",
                "endPos": target_pos,
                "drawPath": True,
                "enablePeriodicRecalc": True,
                "startUseGround": True,
            }
            if via_points_payload:
                route_payload["viaPoints"] = via_points_payload
            dispatch_to_events2("navmeshRouteCalculate", route_payload)

            # Echo resolved destination so the web can wire up the seat
            # overlay — `kind='seat'` + `seatKey` lets the listener route
            # the response into seat state (`activeSeatRouteId` +
            # `lastSeatPositionRef`) instead of POI state, which would
            # otherwise label the overlay as "Find toilets" by default.
            try:
                dispatch_to_events2(
                    "seatDirectionsResolved",
                    {
                        "kind": "seat",
                        "routeKey": route_key,
                        "seatKey": seat_id,
                        "endPos": target_pos,
                    },
                )
            except Exception:
                pass

            # Hold the black view-transition overlay until waypoints have
            # been generated (or the route has failed). This guarantees the
            # user fades into a scene that already has the route spheres
            # drawn — no flicker of an empty FAB / no-op play button.
            await self._await_navmesh_route_settled(route_id)
            self._dispatch_view_transition_ready("firstPerson", True, "", spawn_point="")
        except Exception as exc:
            print(f"[feature_commands] seat directions start failed: {exc}")
            self._dispatch_view_transition_ready("firstPerson", False, str(exc), spawn_point="")

    # ------------------------------------------------------------------
    # Seat teleport (from bird-eye): switch to FP, then delegate to seatTeleport
    # ------------------------------------------------------------------
    #
    # The plain `seatTeleport` event (handled in `younite.navmesh_route_extension`)
    # only moves the player — calling it from bird-eye leaves the camera in
    # the overhead view with the light-LOD stadium. This handler first
    # switches to first-person (view + LOD + navmesh prep) and then
    # dispatches the regular `seatTeleport` so the proven face-arena yaw +
    # seat-highlight cleanup logic runs unchanged.

    def _on_seat_teleport_from_bird_eye_check(self, event):
        """Synchronous preflight: validate the requested seat without changing
        any state, and echo the result back via `seatTeleportFromBirdEyeCheckResult`.

        The web client awaits this response before starting the fade-to-black
        view transition — otherwise an invalid seat would leave the user stuck
        on a black "Entering first person…" overlay forever.
        """
        try:
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
                dispatch_to_events2,
            )
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            section = str(payload.get("section") or "").strip().upper()
            row = str(payload.get("row") or "").strip().upper()
            seat_num = str(payload.get("seat") or "").strip()
            request_id = str(payload.get("requestId") or "")
            seat_id = f"{section}-{row}-{seat_num}" if (section and row and seat_num) else ""

            def _respond(ok: bool, error: str = "") -> None:
                try:
                    dispatch_to_events2(
                        "seatTeleportFromBirdEyeCheckResult",
                        {
                            "requestId": request_id,
                            "ok": bool(ok),
                            "error": error,
                            "seatNumber": seat_id,
                        },
                    )
                except Exception:
                    pass

            if not seat_id:
                _respond(False, "invalid_input")
                return

            from younite.navmesh_route_extension.services.kit_services.seat_lookup import (
                get_seat_position,
                is_seat_available,
            )
            if not get_seat_position(seat_id):
                _respond(False, "not_found")
                return
            if is_seat_available(seat_id) is False:
                _respond(False, "not_available")
                return
            _respond(True)
        except Exception as exc:
            print(f"[feature_commands] seat teleport preflight failed: {exc}")

    def _on_seat_teleport_from_bird_eye(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            section = str(payload.get("section") or "").strip().upper()
            row = str(payload.get("row") or "").strip().upper()
            seat_num = str(payload.get("seat") or "").strip()
            if not (section and row and seat_num):
                return
            seat_id = f"{section}-{row}-{seat_num}"
            asyncio.ensure_future(self._async_seat_teleport_from_bird_eye(seat_id))
        except Exception:
            pass

    async def _async_seat_teleport_from_bird_eye(self, seat_id: str) -> None:
        try:
            from younite.navmesh_route_extension.services.kit_services.seat_lookup import (
                get_seat_position,
            )

            # Validate up front — pointless to fade out and switch view if
            # the seat doesn't exist.
            if not get_seat_position(seat_id):
                print(f"[feature_commands] seat teleport (bird-eye): seat '{seat_id}' not found")
                return

            if self._world_state:
                try:
                    self._world_state.set("cameraViewType", "firstPerson")
                except Exception:
                    pass

            await self._async_first_person_enter("")
            self._dispatch_seat_teleport(seat_id)
        except Exception as exc:
            print(f"[feature_commands] seat teleport (bird-eye) failed: {exc}")

    def _dispatch_seat_teleport(self, seat_id: str) -> None:
        """Trigger the regular `seatTeleport` Events 2.0 handler.

        Avoids duplicating the face-arena yaw + seat-highlight cleanup logic
        that already lives in `younite.navmesh_route_extension`.
        """
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2
            parts = seat_id.split("-", 2)
            if len(parts) != 3:
                return
            section, row, seat_num = parts
            dispatch_to_events2("seatTeleport", {
                "section": section,
                "row": row,
                "seat": seat_num,
            })
        except Exception as exc:
            print(f"[feature_commands] seat teleport dispatch failed: {exc}")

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


