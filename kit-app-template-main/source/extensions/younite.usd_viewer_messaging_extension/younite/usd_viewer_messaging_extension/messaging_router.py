import carb
import carb.eventdispatcher
from .stage_readiness import stage_readiness
# Import message_utils functions lazily to avoid import order issues


class MessagingRouter:
    """Central Events 2.0 router that dispatches incoming app messages to services.

    This keeps message wiring out of controllers/managers and centralizes all
    event subscriptions and handler mapping in one place.
    """

    def __init__(self, *, fog_service=None, camera_service=None, weather_service=None, ai_service=None, stage_manager=None, extension_instance=None, pick_request_service=None, geo_data_service=None, navmesh_route_service=None, teleport_service=None):
        self._subscriptions = []
        self._fog_service = fog_service
        self._camera_service = camera_service
        self._weather_service = weather_service
        self._ai_service = ai_service
        self._stage_manager = stage_manager
        self._extension_instance = extension_instance  # Store extension instance for movement speed control
        self._pick_request_service = pick_request_service
        self._geo_data_service = geo_data_service
        self._navmesh_route_service = navmesh_route_service
        self._teleport_service = teleport_service

        # Queue sky-control requests that arrive before the stage is ready
        self._pending_sky_controls = []
        self._sky_flush_task = None

        self._subscribe_events()

    def _subscribe_events(self):
        ed = carb.eventdispatcher.get_eventdispatcher()

        # Map event names to local dispatch methods
        handlers = {
            "ui.ready": self._on_ui_ready,
            "getChildrenRequest": self._on_get_children,
            "fogControlRequest": self._on_fog_control,
            "physicsControlRequest": self._on_physics_control,
            "cameraViewSwitchRequest": self._on_camera_view_switch,
            # Spawnpoint teleport (same path for accepted and direct moves)
            "teleportToSpawnpoint": self._on_spawnpoint_teleport,
            "chat.moveToSpawnpoint": self._on_spawnpoint_teleport,
            "chat.moveAccepted": self._on_spawnpoint_teleport,
            "switchScene": self._on_switch_scene,
            "resetStage": self._on_reset_camera,
            # AI chat (mirror old-method routing like movement speed)
            "ai.chat.request": self._on_ai_chat_request,
            "movementSpeedChange": self._on_movement_speed_change,
            # Optional weather updates from frontend (if present)
            "weatherUpdate": self._on_weather_update,
            # Sky control request (routes to stage_manager._on_sky_control)
            "skyControlRequest": self._on_sky_control,
            # Coordinate picking request
            "pickRequest": self._on_pick_request,
            # Marker placement toggle
            "markerPlacementToggle": self._on_marker_placement_toggle,
            # POI markers toggle
            "poiMarkersToggle": self._on_poi_markers_toggle,
            # NavMesh route calculation
            "navmeshRouteCalculate": self._on_navmesh_route_calculate,
            # AI actions (teleport-to-coordinates)
            "teleportRequest": self._on_teleport_request,
        }

        for event_name, handler in handlers.items():
            try:
                # Ensure alias is registered for string event names
                try:
                    import omni.kit.app as _kit_app
                    type_id = carb.events.type_from_string(event_name)
                    _kit_app.register_event_alias(type_id, event_name)
                except Exception:
                    pass
                observer = ed.observe_event(
                    observer_name=f"younite.usd_viewer_messaging_extension/router/{event_name}",
                    event_name=event_name,
                    on_event=handler,
                    order=0,
                )
                self._subscriptions.append(observer)
            except Exception as e:
                carb.log_error(f"Failed to subscribe to {event_name}: {e}")

    def _on_ui_ready(self, event: carb.events.IEvent):
        """
        Web UI indicates it connected and is ready to receive scene status.
        If initialization already completed, immediately broadcast scene.loaded so the UI can hide overlays.
        """
        try:
            # Prefer extension flag; fall back to central readiness helper
            initialized = False
            try:
                if self._extension_instance and getattr(self._extension_instance, "_initialization_complete", False):
                    initialized = True
                elif stage_readiness.is_initialized():
                    initialized = True
            except Exception:
                initialized = False
            if initialized:
                try:
                    import omni.usd as _omni_usd
                    ed = carb.eventdispatcher.get_eventdispatcher()
                    stage = _omni_usd.get_context().get_stage()
                    scene_path = ""
                    if stage:
                        root = stage.GetRootLayer()
                        scene_path = getattr(root, "identifier", "") or ""
                    # Dispatch Events 2.0 - omni.kit.livestream.messaging will forward to web client
                    ed.dispatch_event("scene.loaded", {"scene": scene_path, "success": True})
                except Exception:
                    pass
        except Exception as e:
            carb.log_warn(f"[ROUTER] ui.ready handler error: {e}")

    # --- Helpers for deferred sky control ---
    def _is_stage_ready(self) -> bool:
        try:
            return bool(stage_readiness.is_stage_ready())
        except Exception:
            return False

    def _ensure_sky_flush_update(self):
        """Ensure sky control flush runs when stage becomes ready"""
        try:
            if self._sky_flush_task is not None:
                return
            import omni.kit.app as app
            import asyncio
            
            async def _periodic_flush():
                while True:
                    await asyncio.sleep(0.1)
                    try:
                        if self._is_stage_ready():
                            self._try_flush_pending_sky_controls()
                            if not self._pending_sky_controls:
                                self._sky_flush_task = None
                                break
                    except Exception:
                        pass
            
            self._sky_flush_task = asyncio.ensure_future(_periodic_flush())
        except Exception:
            pass

    def _try_flush_pending_sky_controls(self):
        if not self._stage_manager or not self._pending_sky_controls:
            return
        # Apply queued requests in arrival order
        pending = self._pending_sky_controls
        self._pending_sky_controls = []
        for payload in pending:
            try:
                class _Evt:
                    def __init__(self, p):
                        self.payload = p
                self._stage_manager._on_sky_control(_Evt(payload))
            except Exception as e:
                carb.log_warn(f"Deferred sky control failed: {e}")

    # --- Dispatchers ---
    def _on_get_children(self, event: carb.events.IEvent):
        try:
            if not self._stage_manager:
                return
            prim_path = event.payload.get("prim_path", "/")
            filters = event.payload.get("filters")
            children = self._stage_manager.get_children(prim_path=prim_path, filters=filters)
            ed = carb.eventdispatcher.get_eventdispatcher()
            ed.dispatch_event("getChildrenResponse", {"prim_path": prim_path, "children": children})
        except Exception as e:
            carb.log_error(f"getChildrenRequest error: {e}")

    def _on_fog_control(self, event: carb.events.IEvent):
        try:
            if not self._fog_service:
                return
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            enabled = bool(payload.get("enabled", True))
            intensity = float(payload.get("intensity", 1.0))
            self._fog_service.set_fog(enabled=enabled, intensity=intensity, mode="auto")
        except Exception:
            pass

    def _on_camera_view_switch(self, event: carb.events.IEvent):
        try:
            if not self._camera_service:
                return
            view_type = event.payload.get("viewType", "firstPerson")
            self._camera_service.switch_camera_view(view_type)
        except Exception as e:
            carb.log_error(f"Camera view switch error: {e}")

    def _on_reset_camera(self, event: carb.events.IEvent):
        try:
            if not self._camera_service:
                return
            self._camera_service.reset_camera()
        except Exception as e:
            carb.log_error(f"Reset camera error: {e}")

    def _on_spawnpoint_teleport(self, event: carb.events.IEvent):
        try:
            if not self._camera_service:
                return
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            name = str(payload.get("spawnpointName") or "").strip()
            poi_id = str(payload.get("poiId") or "").strip()
            if not name and poi_id:
                name = f"spawnpoint_{poi_id}"
            if name:
                self._camera_service.move_player_to_spawnpoint(name, apply_gravity=None)
        except Exception:
            pass

    def _on_switch_scene(self, event: carb.events.IEvent):
        """Handle scene switch requests from the web UI."""
        try:
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            target = payload.get('path') or payload.get('url') or payload.get('scene') or payload.get('name')
            if isinstance(target, str) and target:
                if self._extension_instance and hasattr(self._extension_instance, 'switch_scene'):
                    self._extension_instance.switch_scene(target)
        except Exception:
            pass

    def _on_physics_control(self, event: carb.events.IEvent):
        try:
            # Physics auto-starts with the timeline; treat explicit controls as no-ops
            action = event.payload.get("action", "start")
            ed = carb.eventdispatcher.get_eventdispatcher()
            payload = {"result": "success", "message": f"Physics '{action}' ignored (auto-start enabled)"}
            ed.dispatch_event("physicsControlResponse", payload)
        except Exception as e:
            carb.log_error(f"Physics control error: {e}")

    def _on_weather_update(self, event: carb.events.IEvent):
        try:
            if not self._weather_service:
                return
            self._weather_service.handle_weather(event.payload or {})
        except Exception as e:
            carb.log_error(f"Weather update error: {e}")

    def _on_sky_control(self, event: carb.events.IEvent):
        try:
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            
            # Defer if stage isn't ready yet
            if not self._is_stage_ready():
                try:
                    self._pending_sky_controls.append(payload)
                except Exception:
                    pass
                self._ensure_sky_flush_update()
                return

            # If we have older queued requests, apply them first (preserve order)
            if self._pending_sky_controls:
                self._try_flush_pending_sky_controls()

            # Create a new event-like object with the clean payload
            class PayloadWrapper:
                def __init__(self, p):
                    self.payload = p
            wrapped_event = PayloadWrapper(payload)

            if self._stage_manager:
                self._stage_manager._on_sky_control(wrapped_event)
        except Exception:
            pass

    def _on_movement_speed_change(self, event: carb.events.IEvent):
        try:
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            speed_value = float(payload.get('speed', payload.get('multiplier', 1.0)))
            
            if self._extension_instance and hasattr(self._extension_instance, 'set_movement_speed'):
                try:
                    self._extension_instance.set_movement_speed(speed_value)
                    ed = carb.eventdispatcher.get_eventdispatcher()
                    ed.dispatch_event("movementSpeedChangeResponse", {
                        "result": "success",
                        "speed": speed_value
                    })
                except Exception:
                    pass
        except Exception:
            pass

    def _on_ai_chat_request(self, event: carb.events.IEvent):
        try:
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            text = str(payload.get('text', '')).strip()
            session_id = str(payload.get('sessionId', 'default'))
            
            if text and self._ai_service and hasattr(self._ai_service, 'process_chat_request'):
                self._ai_service.process_chat_request(text, session_id)
        except Exception:
            pass

    def _on_pick_request(self, event: carb.events.IEvent):
        """Handle coordinate picking request from web viewer"""
        try:
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            if self._pick_request_service:
                self._pick_request_service.handle_pick_request(payload)
        except Exception:
            pass

    def _on_marker_placement_toggle(self, event: carb.events.IEvent):
        """Handle marker placement toggle request from web viewer"""
        try:
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            enabled = payload.get('enabled')
            if enabled is None and self._pick_request_service:
                enabled = not self._pick_request_service.is_marker_placement_enabled()
            elif enabled is None:
                enabled = True
            
            if self._pick_request_service:
                self._pick_request_service.set_marker_placement_enabled(enabled)
        except Exception:
            pass

    def _on_poi_markers_toggle(self, event: carb.events.IEvent):
        """Handle POI markers visibility toggle request from web viewer"""
        try:
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            enabled = bool(payload.get('enabled', True))
            if self._geo_data_service:
                self._geo_data_service.set_poi_markers_visible(enabled)
        except Exception:
            pass

    def _on_navmesh_route_calculate(self, event: carb.events.IEvent):
        """Handle NavMesh route calculation request from web viewer"""
        try:
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            
            if not self._navmesh_route_service:
                carb.log_warn("[ROUTER] NavMesh route service not available")
                return
            
            # Get start and end point paths from payload, with defaults
            startpoint_path = payload.get('startpoint_path') or "/World/PlayerCharacter"
            endpoint_path = payload.get('endpoint_path') or "/World/EndPoint_Cube"
            path_prim = payload.get('path_prim')  # Optional, will use service default
            curve_width = payload.get('curve_width')  # Optional, will use service default
            
            # Start the route calculation (will handle periodic updates)
            success = self._navmesh_route_service.start_route_calculation(
                startpoint_path=startpoint_path,
                endpoint_path=endpoint_path,
                path_prim=path_prim,
                curve_width=curve_width
            )
            
            if success:
                carb.log_info(f"[ROUTER] ✅ NavMesh route calculation started: {startpoint_path} -> {endpoint_path}")
            else:
                carb.log_warn(f"[ROUTER] ❌ Failed to start NavMesh route calculation")
        except Exception as e:
            carb.log_error(f"[ROUTER] Error handling navmesh route calculation: {e}")
            import traceback
            traceback.print_exc()

    def _on_teleport_request(self, event: carb.events.IEvent):
        """Handle coordinate teleport request (typically from AI actions)."""
        try:
            if not self._teleport_service:
                return
            from .message_utils import normalize_event_payload
            raw_payload = getattr(event, 'payload', None) or {}
            payload = normalize_event_payload(raw_payload)
            pos = payload.get("position") if isinstance(payload, dict) else None
            if pos and isinstance(pos, dict) and all(k in pos for k in ("x", "y", "z")):
                self._teleport_service.teleport_to_coordinates(
                    float(pos["x"]),
                    float(pos["y"]),
                    float(pos["z"]),
                )
        except Exception:
            pass

    def on_shutdown(self):
        try:
            if self._sky_flush_task is not None:
                try:
                    self._sky_flush_task.cancel()
                except Exception:
                    pass
                self._sky_flush_task = None
        except Exception:
            pass
        for sub in self._subscriptions:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subscriptions.clear()


