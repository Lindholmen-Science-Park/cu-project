import carb
import carb.eventdispatcher
from .stage_readiness import stage_readiness


class MessagingRouter:
    """Central Events 2.0 router that dispatches incoming app messages to services.

    This keeps message wiring out of controllers/managers and centralizes all
    event subscriptions and handler mapping in one place.
    """

    def __init__(self, *, fog_service=None, camera_service=None, weather_service=None, ai_service=None, stage_manager=None, extension_instance=None, pick_request_service=None, geo_data_service=None):
        self._subscriptions = []
        self._fog_service = fog_service
        self._camera_service = camera_service
        self._weather_service = weather_service
        self._ai_service = ai_service
        self._stage_manager = stage_manager
        self._extension_instance = extension_instance  # Store extension instance for movement speed control
        self._pick_request_service = pick_request_service
        self._geo_data_service = geo_data_service

        # Queue sky-control requests that arrive before the stage is ready
        self._pending_sky_controls = []
        self._sky_flush_subscription = None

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
        }

        for event_name, handler in handlers.items():
            try:
                # Ensure alias is registered for string event names
                try:
                    import omni.kit.app as _kit_app
                    type_id = carb.events.type_from_string(event_name)
                    _kit_app.register_event_alias(type_id, event_name)
                    carb.log_info(f"✓ Registered event alias: {event_name}")
                except Exception as e:
                    carb.log_warn(f"Could not register event alias for {event_name}: {e}")
                observer = ed.observe_event(
                    observer_name=f"younite.usd_viewer_messaging_extension/router/{event_name}",
                    event_name=event_name,
                    on_event=handler,
                    order=0,
                )
                self._subscriptions.append(observer)
                carb.log_info(f"✓ Subscribed to event: {event_name}")
            except Exception as e:
                carb.log_error(f"Failed to subscribe to {event_name}: {e}")

    def _on_ui_ready(self, event: carb.events.IEvent):
        """
        Web UI indicates it connected and is ready to receive scene status.
        If initialization already completed, immediately broadcast scene.loaded so the UI can hide overlays.
        """
        print(f"[ROUTER] ✓ Received ui.ready event: {getattr(event, 'payload', {})}")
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
                    payload = {"scene": scene_path, "success": True}
                    ed.dispatch_event("scene.loaded", payload)
                    print(f"[ROUTER] ✓ Dispatched scene.loaded event (ui.ready response): {payload}")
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
        try:
            if self._sky_flush_subscription is not None:
                return
            import omni.kit.app as _kit_app
            import asyncio
            
            # Use async periodic check instead of deprecated update event stream
            async def _periodic_flush():
                while True:
                    await asyncio.sleep(0.1)  # Check every 100ms
                    try:
                        if self._is_stage_ready():
                            self._try_flush_pending_sky_controls()
                            if not self._pending_sky_controls:
                                # Stop checking once flushed
                                self._sky_flush_subscription = None
                                break
                    except Exception:
                        pass
            
            # Start async task
            asyncio.ensure_future(_periodic_flush())
            self._sky_flush_subscription = True  # Mark as active (using async)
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
            # Extract payload - WebRTC extension might wrap the message
            raw_payload = getattr(event, 'payload', None)
            
            # Extract inner payload if wrapped
            if isinstance(raw_payload, dict):
                if 'event_type' in raw_payload and 'payload' in raw_payload:
                    payload = raw_payload['payload']
                    # quiet: wrapper extraction
                else:
                    payload = raw_payload
            else:
                payload = raw_payload or {}
            
            if not self._fog_service:
                return
            
            enabled = bool(payload.get("enabled", True)) if isinstance(payload, dict) else True
            intensity = float(payload.get("intensity", 1.0)) if isinstance(payload, dict) else 1.0
            # quiet: apply fog
            # Prefer simple fog when available; fall back to RTX fog underneath
            self._fog_service.set_fog(enabled=enabled, intensity=intensity, mode="auto")
        except Exception as e:
            import traceback
            traceback.print_exc()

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
                carb.log_warn("[AI] CameraService not available; cannot teleport to spawnpoint")
                return
            raw_payload = getattr(event, 'payload', None) or {}
            # Normalize wrapped payloads from WebRTC/AppStreamer
            payload = raw_payload
            if isinstance(raw_payload, dict) and 'event_type' in raw_payload and 'payload' in raw_payload:
                payload = raw_payload.get('payload', {}) or {}
            if not isinstance(payload, dict):
                payload = {}
            # Resolve spawnpoint name from spawnpointName or poiId
            name = str(payload.get("spawnpointName") or "").strip()
            poi_id = str(payload.get("poiId") or "").strip()
            if not name and poi_id:
                name = f"spawnpoint_{poi_id}"
            if not name:
                carb.log_warn("[AI] teleportToSpawnpoint/chat.moveToSpawnpoint missing spawnpointName/poiId")
                return
            ok = self._camera_service.move_player_to_spawnpoint(name, apply_gravity=None)
            if ok:
                carb.log_info(f"[AI] ✓ Teleported to spawnpoint via router: {name}")
            else:
                carb.log_warn(f"[AI] ⚠️ Teleport to '{name}' failed via router (spawnpoint not found or CCT unavailable)")
        except Exception as e:
            carb.log_error(f"[AI] spawnpoint teleport router error: {e}")

    def _on_switch_scene(self, event: carb.events.IEvent):
        """Handle scene switch requests from the web UI."""
        print(f"[ROUTER] ✓ Received switchScene event: {getattr(event, 'payload', {})}")
        try:
            raw_payload = getattr(event, 'payload', None)
            # Normalize payload (support full wrapper and filtered message formats)
            payload = raw_payload
            if isinstance(raw_payload, dict):
                if 'event_type' in raw_payload and 'payload' in raw_payload:
                    payload = raw_payload.get('payload', {})
                else:
                    payload = {k: v for k, v in raw_payload.items() if not str(k).startswith('_') and k != 'event_type'}
            else:
                payload = raw_payload or {}

            target = None
            if isinstance(payload, dict):
                target = payload.get('path') or payload.get('url') or payload.get('scene') or payload.get('name')

            if not isinstance(target, str) or not target:
                carb.log_warn("[SCENE] switchScene missing 'path'/'url'/'scene'")
                return

            if self._extension_instance and hasattr(self._extension_instance, 'switch_scene'):
                self._extension_instance.switch_scene(target)
            else:
                carb.log_warn("[SCENE] extension_instance missing switch_scene()")
        except Exception as e:
            carb.log_error(f"[SCENE] switchScene handler error: {e}")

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
        print(f"[ROUTER] ✓ Received skyControlRequest event: {getattr(event, 'payload', {})}")
        try:
            raw_payload = getattr(event, 'payload', None)
            
            # Extract and normalize payload here so stage_manager receives correct format
            payload = raw_payload
            if isinstance(raw_payload, dict):
                # Check if it's the messaging extension format with _Sender, _Event, etc.
                # Filter out internal messaging extension fields
                filtered_payload = {}
                for key, value in raw_payload.items():
                    if not key.startswith('_') and key != 'event_type':
                        filtered_payload[key] = value
                
                if filtered_payload:
                    # Use filtered payload (timeOfDay, dayOfYear, etc.)
                    payload = filtered_payload
                elif 'event_type' in raw_payload and 'payload' in raw_payload:
                    # Full message wrapper: extract inner payload
                    payload = raw_payload['payload']
                else:
                    # Already the inner payload or empty - use as-is
                    payload = raw_payload
            
            # quiet sky control logging
            # Defer if stage isn't ready yet
            if not self._is_stage_ready():
                try:
                    self._pending_sky_controls.append(payload if isinstance(payload, dict) else {})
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

            if not self._stage_manager:
                print("[SKY] ⚠️ Stage manager not available for sky control")
                return
            # Route to stage_manager's _on_sky_control method
            self._stage_manager._on_sky_control(wrapped_event)
        except Exception as e:
            print(f"[SKY] ❌ Sky control error: {e}")
            import traceback
            traceback.print_exc()

    def _on_movement_speed_change(self, event: carb.events.IEvent):
        try:
            # Extract payload - WebRTC extension might wrap the message
            raw_payload = getattr(event, 'payload', None)

            # Normalize payload (support full wrapper and filtered message formats)
            payload = raw_payload
            if isinstance(raw_payload, dict):
                # Prefer explicit inner payload
                if 'event_type' in raw_payload and 'payload' in raw_payload:
                    payload = raw_payload.get('payload', {})
                else:
                    # Filter out internal fields (e.g., _Sender, _Event)
                    filtered = {k: v for k, v in raw_payload.items() if not str(k).startswith('_') and k != 'event_type'}
                    payload = filtered or raw_payload
            else:
                payload = raw_payload or {}

            # Get speed from payload (support aliases)
            speed_value = 1.0
            if isinstance(payload, dict):
                # Accept either 'speed' or 'multiplier'
                val = payload.get('speed', payload.get('multiplier', 1.0))
                try:
                    speed_value = float(val)
                except Exception:
                    speed_value = 1.0
            print(f"[SPEED] Movement speed change: {speed_value}x")

            # Forward to extension to set CCT speed
            if self._extension_instance and hasattr(self._extension_instance, 'set_movement_speed'):
                try:
                    success = self._extension_instance.set_movement_speed(speed_value)
                    # Emit a lightweight response for UI/diagnostics
                    try:
                        ed = carb.eventdispatcher.get_eventdispatcher()
                        ed.dispatch_event("movementSpeedChangeResponse", {
                            "result": "success" if success else "error",
                            "speed": speed_value
                        })
                    except Exception:
                        pass
                    if not success:
                        print(f"[SPEED] ⚠️ Failed to set movement speed to {speed_value}x")
                except Exception as e:
                    print(f"[SPEED] ❌ Error setting movement speed: {e}")
                    import traceback
                    traceback.print_exc()
            else:
                print("[SPEED] ⚠️ Extension instance not available for movement speed control")
        except Exception as e:
            print(f"[SPEED] ❌ Movement speed change error: {e}")
            import traceback
            traceback.print_exc()

    def _on_ai_chat_request(self, event: carb.events.IEvent):
        try:
            # Extract payload - WebRTC or AppStreamer might wrap the message
            raw_payload = getattr(event, 'payload', None)

            # Normalize payload (support full wrapper and filtered message formats)
            payload = raw_payload
            if isinstance(raw_payload, dict):
                # Prefer explicit inner payload if present
                if 'event_type' in raw_payload and 'payload' in raw_payload:
                    payload = raw_payload.get('payload', {})
                else:
                    # Filter out internal fields (e.g., _Sender, _Event)
                    filtered = {k: v for k, v in raw_payload.items() if not str(k).startswith('_') and k != 'event_type'}
                    payload = filtered or raw_payload
            else:
                payload = raw_payload or {}

            # Extract chat fields
            text = ""
            session_id = "default"
            if isinstance(payload, dict):
                text = str(payload.get('text', '')).strip()
                session_id = str(payload.get('sessionId') or 'default')

            # Streamer-visible log mirroring movement speed style
            print(f"[CHAT] AI chat request: {text} (session: {session_id})")
            # Forward to AI service if available (no separate extension dependency)
            try:
                if self._ai_service and hasattr(self._ai_service, 'process_chat_request'):
                    self._ai_service.process_chat_request(text, session_id)
                else:
                    print("[CHAT] ⚠️ AI service not available to handle chat request")
            except Exception as e:
                print(f"[CHAT] ❌ Failed to forward to AI service: {e}")
                import traceback
                traceback.print_exc()
        except Exception as e:
            print(f"[CHAT] ❌ AI chat request handler error: {e}")
            import traceback
            traceback.print_exc()

    def _on_pick_request(self, event: carb.events.IEvent):
        """Handle coordinate picking request from web viewer"""
        try:
            # Extract payload
            raw_payload = getattr(event, 'payload', None)
            
            # Normalize payload (support full wrapper and filtered message formats)
            payload = raw_payload
            if isinstance(raw_payload, dict):
                # Prefer explicit inner payload if present
                if 'event_type' in raw_payload and 'payload' in raw_payload:
                    payload = raw_payload.get('payload', {})
                else:
                    # Filter out internal fields (e.g., _Sender, _Event)
                    filtered = {k: v for k, v in raw_payload.items() if not str(k).startswith('_') and k != 'event_type'}
                    payload = filtered or raw_payload
            else:
                payload = raw_payload or {}
            
            # Forward to pick request service if available
            if self._pick_request_service:
                try:
                    carb.log_info(f"[ROUTER] 📍 Forwarding pickRequest to service: {payload}")
                    self._pick_request_service.handle_pick_request(payload)
                except Exception as e:
                    carb.log_error(f"[ROUTER] ❌ Error forwarding pickRequest: {e}")
                    import traceback
                    traceback.print_exc()
            else:
                carb.log_warn(f"[ROUTER] ⚠️ Pick request service not available")
        except Exception as e:
            carb.log_error(f"[ROUTER] ❌ Pick request handler error: {e}")
            import traceback
            traceback.print_exc()

    def _on_marker_placement_toggle(self, event: carb.events.IEvent):
        """Handle marker placement toggle request from web viewer"""
        try:
            # Extract payload
            raw_payload = getattr(event, 'payload', None)
            
            # Normalize payload (support full wrapper and filtered message formats)
            payload = raw_payload
            if isinstance(raw_payload, dict):
                # Prefer explicit inner payload if present
                if 'event_type' in raw_payload and 'payload' in raw_payload:
                    payload = raw_payload.get('payload', {})
                else:
                    # Filter out internal fields (e.g., _Sender, _Event)
                    filtered = {k: v for k, v in raw_payload.items() if not str(k).startswith('_') and k != 'event_type'}
                    payload = filtered or raw_payload
            else:
                payload = raw_payload or {}
            
            # Extract enabled state (default to toggle if not specified)
            enabled = payload.get('enabled')
            if enabled is None:
                # If no explicit enabled value, toggle current state
                if self._pick_request_service:
                    current_state = self._pick_request_service.is_marker_placement_enabled()
                    enabled = not current_state
                else:
                    enabled = True  # Default to enabled if service not available
            
            # Forward to pick request service if available
            if self._pick_request_service:
                try:
                    self._pick_request_service.set_marker_placement_enabled(enabled)
                    carb.log_info(f"[ROUTER] ✓ Marker placement {'enabled' if enabled else 'disabled'}")
                except Exception as e:
                    carb.log_error(f"[ROUTER] ❌ Error toggling marker placement: {e}")
                    import traceback
                    traceback.print_exc()
            else:
                carb.log_warn(f"[ROUTER] ⚠️ Pick request service not available for marker placement toggle")
        except Exception as e:
            carb.log_error(f"[ROUTER] ❌ Marker placement toggle handler error: {e}")
            import traceback
            traceback.print_exc()

    def _on_poi_markers_toggle(self, event: carb.events.IEvent):
        """Handle POI markers visibility toggle request from web viewer"""
        try:
            # Extract payload
            raw_payload = getattr(event, 'payload', None)
            
            # Normalize payload (support full wrapper and filtered message formats)
            payload = raw_payload
            if isinstance(raw_payload, dict):
                # Prefer explicit inner payload if present
                if 'event_type' in raw_payload and 'payload' in raw_payload:
                    payload = raw_payload.get('payload', {})
                else:
                    # Filter out internal fields (e.g., _Sender, _Event)
                    filtered = {k: v for k, v in raw_payload.items() if not str(k).startswith('_') and k != 'event_type'}
                    payload = filtered or raw_payload
            else:
                payload = raw_payload or {}
            
            # Extract enabled state (default to True if not specified)
            enabled = payload.get('enabled', True)
            if not isinstance(enabled, bool):
                enabled = bool(enabled)
            
            # Forward to geo data service if available
            if self._geo_data_service:
                try:
                    self._geo_data_service.set_poi_markers_visible(enabled)
                    carb.log_info(f"[ROUTER] ✓ POI markers {'visible' if enabled else 'hidden'}")
                except Exception as e:
                    carb.log_error(f"[ROUTER] ❌ Error toggling POI markers: {e}")
                    import traceback
                    traceback.print_exc()
            else:
                carb.log_warn(f"[ROUTER] ⚠️ Geo data service not available for POI markers toggle")
        except Exception as e:
            carb.log_error(f"[ROUTER] ❌ POI markers toggle handler error: {e}")
            import traceback
            traceback.print_exc()

    def on_shutdown(self):
        for sub in self._subscriptions:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subscriptions.clear()


