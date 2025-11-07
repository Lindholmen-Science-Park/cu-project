# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
# property and proprietary rights in and to this material, related
# documentation and any modifications thereto. Any use, reproduction,
# disclosure or distribution of this material and related documentation
# without an express license agreement from NVIDIA CORPORATION or
# its affiliates is strictly prohibited.

from .stage_loading import LoadingManager
from .stage_management import StageManager
from .movement_controller import ModernMovementController
from .messaging_router import MessagingRouter
from .services.fog_service import FogService
from .services.camera_service import CameraService
from .services.weather_service import WeatherService
from .stage_readiness import stage_readiness
import omni.ext
import carb
import omni.kit.app as kit_app


# Any class derived from `omni.ext.IExt` in top level module (defined in
# `python.modules` of `extension.toml`) will be instantiated when extension
# gets enabled and `on_startup(ext_id)` will be called. Later when extension
# gets disabled on_shutdown() is called.
class Extension(omni.ext.IExt):
    """This extension manages creating the loading and stage
    messaging managers with modern Events 2.0 system and carb.input"""
    def on_startup(self):
        """This is called every time the extension is activated."""
        print("=== MODERN MESSAGING EXTENSION STARTING UP (Events 2.0 + carb.input) ===")
        
        # Allow legacy messaging extension when present (used to route UI messages in local mode)
        # Movement remains on carb.input; custom UI uses messaging extension data-channel routing.

        # Initialize retry flag for timeline start
        self._retry_timeline_start = False
        self._verify_timeline_retry = 0  # Counter for verifying timeline actually started
        self._physx_import_retry_count = 0
        self._physx_import_retry_max = 60  # Retry for ~1 second at 60fps
        
        # Initialize NVIDIA controls flag
        self._nvidia_controls_active = False
        self._nvidia_input_bound = False
        
        # Movement speed multiplier (1.0 = normal speed)
        self._movement_speed_multiplier = 1.0

        # Initialize raycast interface for coordinate picking
        self._raycast_interface = None
        try:
            import omni.kit.raycast.query as rcq
            self._raycast_interface = rcq.acquire_raycast_query_interface()
            print("✓ Raycast interface initialized for coordinate picking")
        except Exception as e:
            print(f"⚠️ Failed to initialize raycast interface: {e}")

        # Stage loading state tracking for proper initialization sequence
        self._stage_opened = False
        self._assets_loaded = False
        self._timeline_started = False
        self._initialization_in_progress = False
        self._initialization_complete = False  # Track if initialization has completed successfully

        # Initialize managers
        self._loading_manager: LoadingManager = LoadingManager()
        self._stage_manager: StageManager = StageManager()

        # Create our modern movement controller (desktop/mobile-friendly, no pointer lock required)
        try:
            self._movement_controller = ModernMovementController(self._on_movement_update)
        except Exception as e:
            print(f"Could not create ModernMovementController: {e}")

        # DO NOT start timeline immediately - wait for stage and assets to load first
        # Timeline will be started in _initialize_after_loading() after everything is ready

        # Set up stage change watcher to detect when stage is loaded
        self._setup_stage_watcher()
        
        # Check if stage is already loaded (in case we're starting after stage is open)
        import omni.usd
        usd_context = omni.usd.get_context()
        if usd_context.get_stage():
            # Stage already exists - trigger initialization check
            # Note: We'll wait for proper stage events (OPENED + ASSETS_LOADED) before initializing
            # This is handled by the stage watcher, so we don't need to trigger it here
            pass

        # Optional manual trigger for NVIDIA setup (debug only)
        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if stage and not getattr(self, '_physx_initialized', False):
                # Initialize PhysX/CCT for collisions + camera, but we will drive movement ourselves
                self._try_setup_nvidia_controls("/PlayerCharacter")
        except Exception:
            pass

        # Initialize services and central messaging router
        try:
            self._fog_service = FogService()
            # Create callback to reset movement controller rotation state
            def reset_movement_rotation():
                if hasattr(self, '_movement_controller') and self._movement_controller:
                    self._movement_controller.reset_rotation_state()
            self._camera_service = CameraService(self._stage_manager, movement_controller_reset_callback=reset_movement_rotation)
            self._weather_service = WeatherService()
            # Register legacy messaging outbound event types so AppStreamer forwards them
            # Legacy messaging registration removed (using modern Events 2.0 bridge only)
            try:
                from .services.ai_service import AIService
                self._ai_service = AIService()
            except Exception as _e:
                self._ai_service = None
                print(f"[AI] ⚠️ Failed to initialize AI service: {_e}")
            self._router = MessagingRouter(
                fog_service=self._fog_service,
                camera_service=self._camera_service,
                weather_service=self._weather_service,
                ai_service=self._ai_service,
                stage_manager=self._stage_manager,
                extension_instance=self,  # Pass extension instance for movement speed control
            )
            print("Messaging router and services initialized")
            
            # Bridge important outbound Events 2.0 -> WebRTC data channel (customEvent)
            try:
                self._setup_outbound_bridge()
            except Exception as _e:
                print(f"[MSG] ⚠️ Failed to set up outbound bridge: {_e}")

            # The legacy messaging extension may start AFTER our extension.
            # Schedule a deferred registration so, if it's present, it can forward our events.
            try:
                self._schedule_legacy_outbound_registration()
            except Exception:
                pass

            # CRITICAL: Set up direct WebRTC data channel message handler
            # The omni.kit.livestream.messaging extension is disabled, so we need to handle messages ourselves
            self._setup_webrtc_message_handler()
            
            # Debug: Add catch-all observer for incoming WebRTC messages to verify event dispatch
            try:
                import carb.eventdispatcher
                ed = carb.eventdispatcher.get_eventdispatcher()
                
                # Try to observe all events - catch everything
                def _debug_all_events(event):
                    try:
                        event_type = getattr(event, 'type_id', None)
                        payload = getattr(event, 'payload', None)
                        # Try to get event name if possible
                        try:
                            event_name_str = str(event_type) if event_type else "unknown"
                        except:
                            event_name_str = "unknown"
                        
                        # Log if payload exists or if it matches our expected event names
                        if payload is not None:
                            payload_str = str(payload)
                            if any(keyword in payload_str.lower() for keyword in ['sky', 'fog', 'speed', 'event_type', 'timeofday', 'dayofyear']):
                                print(f"[DEBUG] 🔍 Event received - type_id: {event_type}, payload: {payload}")
                        # Also try to log events by name pattern matching
                        event_str = str(event_type) if event_type else ""
                        if any(name in event_str.lower() for name in ['sky', 'fog', 'speed', 'control', 'request']):
                            print(f"[DEBUG] 🔍 Event by pattern - type_id: {event_type}, payload: {payload}")
                    except Exception as e:
                        pass  # Silently ignore errors in debug handler
                
                # Subscribe to a very broad pattern - but Events 2.0 doesn't support wildcards
                # So we need to subscribe to specific events OR find the WebRTC message dispatcher
                # quiet
                
                # Try to subscribe to the WebRTC data channel message event directly
                # The WebRTC extension might dispatch messages under a specific event name
                webrtc_event_names = [
                    "omni.kit.livestream.webrtc@message",
                    "omni.kit.streamclient.webrtc@message", 
                    "webrtc@message",
                    "dataChannelMessage",
                    "customMessage",
                ]
                
                for webrtc_event in webrtc_event_names:
                    try:
                        observer = ed.observe_event(
                            observer_name=f"younite.usd_viewer_messaging_extension/debug/{webrtc_event}",
                            event_name=webrtc_event,
                            on_event=_debug_all_events,
                            order=0,
                        )
                        # quiet
                    except Exception as e:
                        pass  # Event doesn't exist, that's okay
                
                # quiet
            except Exception as debug_e:
                print(f"[DEBUG] Could not set up debug observers: {debug_e}")
                import traceback
                traceback.print_exc()
                
        except Exception as e:
            print(f"Failed to initialize router/services: {e}")
        
        # Subscribe to AI action events (e.g., teleportRequest)
        try:
            import carb.eventdispatcher as _ed
            ed = _ed.get_eventdispatcher()
            import omni.kit.app as _kit_app
            _kit_app.register_event_alias(carb.events.type_from_string("teleportRequest"), "teleportRequest")

            def _on_teleport(evt):
                try:
                    payload = getattr(evt, 'payload', {}) or {}
                    pos = payload.get('position')
                    name = payload.get('location_name')
                    # Prefer coordinates if provided
                    if pos and all(k in pos for k in ('x','y','z')):
                        self._teleport_to(float(pos['x']), float(pos['y']), float(pos['z']))
                        print(f"[AI] ✓ Teleported to coordinates: {pos}")
                    else:
                        # TODO: geocode location_name to coordinates; for now, ignore
                        print(f"[AI] ⚠️ location_name provided but no coords: {name}")
                except Exception as e:
                    print(f"[AI] ❌ teleport handler error: {e}")

            ed.observe_event(
                observer_name="younite.usd_viewer_messaging_extension/ai/teleportRequest",
                event_name="teleportRequest",
                on_event=_on_teleport,
                order=0,
            )
        except Exception as e:
            print(f"[AI] Could not subscribe to teleportRequest: {e}")
    
    def _setup_outbound_bridge(self):
        """Forward select local Events 2.0 messages to the web UI via the data channel.

        We wrap messages as { event_type, payload } and emit them using the same
        bridging logic as AIService._emit, which dispatches both a customEvent
        (messageRecipient=client) and a playerInteractionEvent for compatibility.
        """
        import json as _json
        ed = carb.eventdispatcher.get_eventdispatcher()

        # Events that the web UI expects to receive
        event_names = [
            # Stage loading/status
            "openedStageResult",
            "updateProgressAmount",
            "updateProgressActivity",
            "loadingStateResponse",
            # Stage/scene queries
            "getChildrenResponse",
            "makePrimsPickableResponse",
            # Camera and physics responses
            "resetStageResponse",
            "cameraViewSwitchResponse",
            "physicsControlResponse",
            # Coordinate picking
            "pickResult",
            # AI chat - handled directly by AIService._emit; don't bridge to avoid duplicates
        ]

        def _forward(evt, name: str):
            try:
                payload = getattr(evt, 'payload', {}) or {}
                # Avoid duplicating ai.chat.response which AIService already bridges
                if name == "ai.chat.response":
                    return
                if hasattr(self, "_ai_service") and self._ai_service:
                    # Reuse AIService bridge logic
                    try:
                        self._ai_service._emit(name, payload)
                        return
                    except Exception:
                        pass
                # Fallback: minimal direct bridge
                try:
                    wrapper = {"event_type": name, "payload": payload}
                    custom_payload = {
                        "messageType": "json",
                        "messageRecipient": "client",
                        "data": _json.dumps(wrapper),
                    }
                    # Events commonly bridged to the web UI
                    ed.dispatch_event("customEvent", custom_payload)
                    ed.dispatch_event("playerInteractionEvent", wrapper)
                    # Also dispatch via streamclient/livestream customMessage variants used by different builds
                    try:
                        import omni.kit.app as _kit_app
                        for alias in (
                            "omni.kit.streamclient.webrtc@customMessage",
                            "omni.services.streamclient.webrtc@customMessage",
                            "omni.kit.livestream.webrtc@customMessage",
                            "omni.kit.livestream.app@customMessage",
                        ):
                            try:
                                _kit_app.register_event_alias(carb.events.type_from_string(alias), alias)
                            except Exception:
                                pass
                            ed.dispatch_event(alias, custom_payload)
                        # And send message variants some builds expect
                        for msg_alias in (
                            "omni.kit.streamclient.webrtc@message",
                            "omni.services.streamclient.webrtc@message",
                            "omni.kit.livestream.webrtc@message",
                            "omni.kit.livestream.app@message",
                            "omni.kit.livestream.app@primaryStream@message",
                            "dataChannelMessage",
                        ):
                            try:
                                _kit_app.register_event_alias(carb.events.type_from_string(msg_alias), msg_alias)
                            except Exception:
                                pass
                            # For @message variants, forward the same custom payload
                            ed.dispatch_event(msg_alias, custom_payload)
                    except Exception:
                        pass
                except Exception as _e:
                    print(f"[MSG] Outbound bridge fallback failed for {name}: {_e}")
            except Exception as e:
                print(f"[MSG] Outbound bridge error for {name}: {e}")

        for _name in event_names:
            try:
                ed.observe_event(
                    observer_name=f"younite.usd_viewer_messaging_extension/bridge/{_name}",
                    event_name=_name,
                    on_event=lambda evt, n=_name: _forward(evt, n),
                    order=0,
                )
                # print(f"[MSG] Bridging outbound event: {_name}")
            except Exception as e:
                print(f"[MSG] Could not observe outbound event {_name}: {e}")

    def _schedule_legacy_outbound_registration(self):
        """Retry registering legacy outbound events for several seconds after startup.

        Some builds initialize omni.kit.livestream.messaging after our extension. We poll a few times
        on the update loop and register when available, then stop polling.
        """
        try:
            import carb.settings
            import omni.kit.app as _kit_app
            app = _kit_app.get_app()

            ed = carb.eventdispatcher.get_eventdispatcher()

            retries_left = 600  # ~10 seconds at 60fps

            # Register only the single channel we use to forward to the browser
            _legacy_outbound = [
                "customEvent",
            ]

            def _try_register(_evt_list):
                try:
                    import omni.kit.livestream.messaging as _legacy_messaging
                except Exception:
                    return False
                _register = getattr(_legacy_messaging, "register_event_type_to_send", None)
                if not callable(_register):
                    return False
                ok_any = False
                for _evt in _evt_list:
                    try:
                        _register(_evt)
                        ok_any = True
                    except Exception:
                        pass
                if ok_any:
                    print("[MSG] Legacy outbound registration completed")
                return ok_any

            def _on_update(_evt):
                nonlocal retries_left
                if retries_left <= 0:
                    try:
                        sub.unsubscribe()
                    except Exception:
                        pass
                    return
                retries_left -= 1
                if _try_register(_legacy_outbound):
                    try:
                        sub.unsubscribe()
                    except Exception:
                        pass

            sub = app.get_update_event_stream().create_subscription_to_pop(
                _on_update, name="younite.messaging/register_legacy_outbound"
            )
        except Exception:
            pass

    def _setup_webrtc_message_handler(self):
        """Set up handler for WebRTC data channel messages
        Note: With omni.kit.livestream.messaging enabled, messages are automatically routed to Events 2.0
        and picked up by MessagingRouter. This handler serves as a backup for direct API access.
        Movement (WASD) uses carb.input automatic forwarding, not data channel."""
        try:
            import carb.eventdispatcher
            import json
            ed = carb.eventdispatcher.get_eventdispatcher()
            
            def _parse_and_dispatch_message(message_str_or_dict, source="unknown"):
                """Parse JSON message and dispatch as Events 2.0"""
                print(f"[WEBRTC] 🔍 _parse_and_dispatch_message called from {source} with: {type(message_str_or_dict)}, value: {str(message_str_or_dict)[:200]}")
                try:
                    # Parse JSON string if it's a string
                    if isinstance(message_str_or_dict, str):
                        try:
                            message = json.loads(message_str_or_dict)
                        except:
                            print(f"[WEBRTC] ⚠️ Failed to parse message JSON from {source}: {message_str_or_dict[:100]}")
                            return
                    elif isinstance(message_str_or_dict, dict):
                        message = message_str_or_dict
                    else:
                        print(f"[WEBRTC] ⚠️ Unknown message format from {source}: {type(message_str_or_dict)}")
                        return
                    
                    # Extract event_type and inner payload with robust fallbacks
                    # Accept common key variants and envelopes
                    event_type = (
                        message.get('event_type')
                        or message.get('type')
                        or message.get('event')
                    )
                    inner_payload = (
                        message.get('payload', {})
                        if isinstance(message, dict) else {}
                    )
                    if not inner_payload and isinstance(message, dict):
                        inner_payload = (
                            message.get('data', {})
                            or message.get('value', {})
                        )
                    # If `data` is a JSON string envelope, parse it and extract actual event
                    try:
                        if isinstance(message, dict) and message.get('data') is not None:
                            inner_raw_any = message.get('data')
                            inner_raw_str = str(inner_raw_any)
                            if inner_raw_str.strip().startswith('{'):
                                inner_msg = json.loads(inner_raw_str)
                                if isinstance(inner_msg, dict):
                                    event_type = inner_msg.get('event_type') or inner_msg.get('type') or event_type
                                    inner_payload = inner_msg.get('payload', inner_payload)
                    except Exception:
                        pass
                    # Unwrap common envelope { event_type: 'ui_interaction', payload: { event_type, payload } }
                    if (event_type in ('ui_interaction', 'customEvent', 'message')
                        and isinstance(inner_payload, dict)
                        and 'event_type' in inner_payload
                        and 'payload' in inner_payload):
                        event_type = inner_payload.get('event_type')
                        inner_payload = inner_payload.get('payload', {})
                    
                    if not event_type:
                        print(f"[WEBRTC] ⚠️ Message missing event_type from {source}: {message}")
                        return
                    
                    print(f"[WEBRTC] 📨 Received message from {source}: {event_type}, payload: {inner_payload}")
                    print(f"[WEBRTC] 📦 Full message structure: {message}")
                    
                    # Special logging for pickRequest
                    if event_type == 'pickRequest':
                        print(f"[WEBRTC] 🎯 PICK REQUEST DETECTED! ndcX={inner_payload.get('ndcX')}, ndcY={inner_payload.get('ndcY')}")
                    
                    # Special logging for ai.chat.request
                    if event_type == 'ai.chat.request':
                        print(f"[WEBRTC] 🎯 AI Chat Request detected! Text: {inner_payload.get('text', 'N/A')}, SessionId: {inner_payload.get('sessionId', 'N/A')}")
                    
                    # Handle known commands directly via the same ingestion path as movement input
                    # (No alternate routes; keep behavior consistent and single-pathed)
                    try:
                        if event_type == 'movementSpeedChange':
                            try:
                                val = inner_payload.get('speed', inner_payload.get('multiplier', 1.0)) if isinstance(inner_payload, dict) else 1.0
                                spd = float(val)
                            except Exception:
                                spd = 1.0
                            try:
                                ok = self.set_movement_speed(spd)
                                print(f"[WEBRTC] ✓ Direct speed apply: {spd}x -> {'ok' if ok else 'fail'}")
                            except Exception as e:
                                print(f"[WEBRTC] ❌ Direct speed apply error: {e}")
                        if event_type == 'fogControlRequest' and hasattr(self, '_fog_service') and self._fog_service:
                            try:
                                enabled = bool(inner_payload.get('enabled', True)) if isinstance(inner_payload, dict) else True
                                intensity = float(inner_payload.get('intensity', 1.0)) if isinstance(inner_payload, dict) else 1.0
                                self._fog_service.set_fog(enabled=enabled, intensity=intensity, mode="auto")
                                print(f"[WEBRTC] ✓ Direct fog apply: enabled={enabled}, intensity={intensity}")
                            except Exception as e:
                                print(f"[WEBRTC] ❌ Direct fog apply error: {e}")
                        if event_type == 'skyControlRequest' and hasattr(self, '_router') and self._router:
                            try:
                                class _Evt: pass
                                evt = _Evt()
                                setattr(evt, 'payload', {k: v for k, v in (inner_payload or {}).items()})
                                self._router._on_sky_control(evt)
                                print("[WEBRTC] ✓ Direct sky control forwarded to router")
                            except Exception as e:
                                print(f"[WEBRTC] ❌ Direct sky control error: {e}")
                        if event_type == 'cameraViewSwitchRequest' and hasattr(self, '_camera_service') and self._camera_service:
                            try:
                                view_type = (inner_payload or {}).get('viewType', 'firstPerson')
                                self._camera_service.switch_camera_view(view_type)
                                print(f"[WEBRTC] ✓ Direct camera switch: {view_type}")
                            except Exception as e:
                                print(f"[WEBRTC] ❌ Direct camera switch error: {e}")
                        if event_type == 'physicsControlRequest':
                            try:
                                action = (inner_payload or {}).get('action', 'start')
                                print(f"[WEBRTC] ⚠️ Physics control '{action}' ignored (auto-start enabled)")
                            except Exception:
                                pass
                        if event_type == 'movementInputControl':
                            try:
                                enabled = bool((inner_payload or {}).get('enabled', True))
                                if hasattr(self, '_movement_controller') and self._movement_controller:
                                    self._movement_controller.set_input_enabled(enabled)
                                    print(f"[WEBRTC] ✓ Movement input {'enabled' if enabled else 'disabled'}")
                            except Exception as e:
                                print(f"[WEBRTC] ❌ Movement input control error: {e}")
                        if event_type == 'pickRequest':
                            # Do not handle directly here; dispatch via Events 2.0 and let router call the handler
                            try:
                                print(f"[WEBRTC] 🎯 pickRequest received (will dispatch to Events 2.0): {inner_payload}")
                            except Exception:
                                pass
                        # Do not return; allow Events 2.0 dispatch for observability
                    except Exception:
                        pass

                    # Unknown/custom events: still dispatch via Events 2.0 for extensibility
                    try:
                        # Register event alias if not already registered
                        import omni.kit.app as _kit_app
                        type_id = carb.events.type_from_string(event_type)
                        _kit_app.register_event_alias(type_id, event_type)
                        
                        # Dispatch the event with inner_payload (not the full message)
                        # The AI orchestrator expects payload.text and payload.sessionId
                        print(f"[WEBRTC] 📤 Dispatching Events 2.0: {event_type} with payload: {inner_payload}")
                        ed.dispatch_event(event_type, payload=inner_payload)
                        print(f"[WEBRTC] ✓ Dispatched Events 2.0: {event_type}")
                    except Exception as e:
                        print(f"[WEBRTC] ❌ Failed to dispatch {event_type}: {e}")
                        import traceback
                        traceback.print_exc()
                except Exception as e:
                    print(f"[WEBRTC] ❌ Error parsing/dispatching message from {source}: {e}")
                    import traceback
                    traceback.print_exc()
            
            # (Direct WebRTC API callback omitted in this build)
            
            # Method 2: Try Events 2.0 subscription to WebRTC message events
            # Subscribe to a wide set of possible event names used by the WebRTC stack
            webrtc_message_events = [
                # Primary stream custom events (most likely route)
                "omni.kit.livestream.app@primaryStream@customEvent",
                "omni.kit.livestream.app@primaryStream@message",
                "omni.kit.livestream.app@primaryStream@dataChannelMessage",
                # Livestream/webrtc plugin variations
                "omni.kit.livestream.webrtc@dataChannelMessage",
                "omni.kit.livestream.webrtc@message",
                "omni.kit.livestream.webrtc@customMessage",
                "omni.kit.livestream.app@customEvent",
                "omni.kit.livestream.app@message",
                "omni.kit.livestream.app@dataChannelMessage",
                # Streamclient variations (some builds route via streamclient)
                "omni.kit.streamclient.webrtc@dataChannelMessage",
                "omni.kit.streamclient.webrtc@message",
                "omni.kit.streamclient.webrtc@customMessage",
                # Services streamclient variations (server-side routing)
                "omni.services.streamclient.webrtc@dataChannelMessage",
                "omni.services.streamclient.webrtc@message",
                "omni.services.streamclient.webrtc@customMessage",
                # Generic fallbacks
                "webrtc@dataChannelMessage",
                "dataChannelMessage",
                "customMessage",
                "customEvent",
            ]
            
            # (livestream.app extension callback registration omitted in this build)
            
            def _handle_webrtc_event(event):
                """Handle WebRTC message events from Events 2.0"""
                try:
                    # Log that we received something
                    print(f"[WEBRTC] 🔔 Events 2.0 WebRTC event received: type_id={getattr(event, 'type_id', None)}, payload={getattr(event, 'payload', None)}")
                    
                    payload = getattr(event, 'payload', None)
                    if payload:
                        # Payload might be a string, dict, or wrapped in another structure
                        _parse_and_dispatch_message(payload, source="events_2_0")
                    else:
                        # Try to get the entire event as payload
                        try:
                            event_dict = dict(event) if hasattr(event, '__dict__') else {}
                            if event_dict:
                                print(f"[WEBRTC] 🔔 Event has no payload attribute, trying event dict: {event_dict}")
                                _parse_and_dispatch_message(event_dict, source="events_2_0")
                        except Exception:
                            pass
                except Exception as e:
                    print(f"[WEBRTC] ❌ Error in event handler: {e}")
                    import traceback
                    traceback.print_exc()
            
            subscribed_count = 0
            for event_name in webrtc_message_events:
                try:
                    observer = ed.observe_event(
                        observer_name=f"younite.usd_viewer_messaging_extension/webrtc_handler/{event_name}",
                        event_name=event_name,
                        on_event=_handle_webrtc_event,
                        order=0,
                    )
                    # quiet
                    subscribed_count += 1
                except Exception as e:
                    # quiet
                    pass  # Event doesn't exist, try next one
            
            # quiet summary
                
        except Exception as e:
            print(f"[WEBRTC] ❌ Failed to set up WebRTC message handler: {e}")
            import traceback
            traceback.print_exc()

        # Try to initialize LOD management if available
        self._lod_manager = None
        try:
            # Check if LOD management extension is available
            app = omni.kit.app.get_app()
            if hasattr(app, 'get_extension'):
                lod_ext = app.get_extension("younite.lod_management_extension")
                if lod_ext:
                    self._lod_manager = lod_ext.get_lod_manager()
                    # Quiet by default
        except Exception as e:
            # Quiet by default
            pass

            # Quiet by default
        # Ensure default viewport RMB navigation is enabled (Composer-style) if present
        try:
            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()
            vp_ext_path = ext_mgr.get_extension_path("omni.kit.window.viewport_navigation")
            if vp_ext_path:
                ext_mgr.set_extension_enabled_immediate("omni.kit.window.viewport_navigation", True)
                # Quiet by default
            else:
                # Quiet by default
                pass
        except Exception as e:
            # Quiet by default
            pass
        
        # Ensure streaming/web viewer forwards input to Kit (keyboard/mouse)
        try:
            import carb.settings
            s = carb.settings.get_settings()
            # Route all keyboard input to the main app window
            s.set("/app/window/dockKeyboardInput", True)
            # Common WebRTC client settings
            s.set("/exts/omni.kit.streamclient.webrtc/transferKeyboardEvents", True)
            s.set("/exts/omni.kit.streamclient.webrtc/transferMouseEvents", True)
            s.set("/exts/omni.kit.streamclient.webrtc/enablePointerLock", True)
            s.set("/exts/omni.kit.streamclient.webrtc/captureKeyboard", True)
            # Extra QoL flags (safe if absent)
            s.set("/exts/omni.kit.streamclient.webrtc/consumeAltKey", True)
            s.set("/exts/omni.kit.streamclient.webrtc/relativeMouse", True)
            s.set("/exts/omni.kit.streamclient.webrtc/focusOnClick", True)
            # Apply same settings for the livestream plugin variant (commonly used)
            s.set("/exts/omni.kit.livestream.webrtc/transferKeyboardEvents", True)
            s.set("/exts/omni.kit.livestream.webrtc/transferMouseEvents", True)
            s.set("/exts/omni.kit.livestream.webrtc/captureKeyboard", True)
            s.set("/exts/omni.kit.livestream.webrtc/enablePointerLock", True)
            s.set("/exts/omni.kit.livestream.webrtc/consumeAltKey", True)
            s.set("/exts/omni.kit.livestream.webrtc/relativeMouse", True)
            s.set("/exts/omni.kit.livestream.webrtc/focusOnClick", True)
            # quiet
        except Exception as e:
            # Quiet by default
            pass

        # Best-effort: ensure streaming extensions are enabled if present
        try:
            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()
            for ext_name in ("omni.kit.streamclient.webrtc", "omni.kit.livestream.webrtc"):
                try:
                    if hasattr(ext_mgr, "get_extension_path") and ext_mgr.get_extension_path(ext_name):
                        ext_mgr.set_extension_enabled_immediate(ext_name, True)
                        # Quiet by default
                except Exception:
                    pass
        except Exception:
            pass
    
    def _start_timeline_globally(self):
        """Start timeline globally (runs in background for all systems) - starts automatically from beginning"""
        try:
            # Set simulation settings to ensure physics runs with timeline
            try:
                import carb.settings
                settings = carb.settings.get_settings()
                settings.set("/app/runLoops/mainLoop/simulationEnabled", True)
                print("Simulation enabled for main loop")
            except Exception as e:
                print(f"Could not set simulation settings: {e}")
            
            # Start timeline - try multiple times if needed
            import omni.timeline
            timeline = omni.timeline.get_timeline_interface()
            
            if timeline:
                # Ensure timeline is playing - but don't check immediately (it may take a frame to start)
                if not timeline.is_playing():
                    timeline.play()
                    print("✓ Timeline.play() called - will verify in next frame")
                    # Set flag to verify it actually started
                    self._verify_timeline_retry = 3  # Check for 3 frames
                else:
                    print(f"✓ Timeline already running at {timeline.get_current_time()}s")
                    
                # Don't check immediately - timeline.play() is async and needs a frame to start
                # Verification will happen in _on_update after a few frames
            else:
                # Timeline interface not available yet - try again in update loop
                print("Timeline interface not immediately available - will retry")
                self._retry_timeline_start = True
                
        except Exception as e:
            print(f"Could not start timeline automatically: {e}")
            # Retry in update loop
            self._retry_timeline_start = True
    
    
    def _setup_stage_watcher(self):
        """Set up stage change watcher to detect when stage is loaded"""
        try:
            # Clean up existing subscriptions if any (prevents duplicates if extension is restarted)
            if hasattr(self, '_stage_subscription') and self._stage_subscription:
                try:
                    self._stage_subscription = None
                except Exception:
                    pass
            if hasattr(self, '_update_subscription') and self._update_subscription:
                try:
                    self._update_subscription = None
                except Exception:
                    pass
            
            # Set up stage change callback using Kit's native stage events
            import omni.usd
            usd_context = omni.usd.get_context()
            self._stage_subscription = usd_context.get_stage_event_stream().create_subscription_to_pop(
                self._on_stage_event, name="Stage Event Watcher"
            )
            
            # Set up update loop for fallback timeline start (only if needed)
            import omni.kit.app
            app = omni.kit.app.get_app()
            self._update_subscription = app.get_update_event_stream().create_subscription_to_pop(
                self._on_update, name="Timeline Fallback Check"
            )
            
            print("Stage watcher setup complete - checking if stage is already open")
            
            # Check if stage is already open (might have loaded before we subscribed)
            stage = usd_context.get_stage()
            if stage:
                print("✓ Stage already open when watcher set up")
                self._stage_opened = True
                # Don't force-load - let Kit load payloads naturally to avoid disrupting instancer initialization
                # Wait for ASSETS_LOADED event - don't assume assets are loaded yet
                print("⏳ Waiting for ASSETS_LOADED event before initializing...")
            else:
                print("Stage not open yet - waiting for OPENED event...")
                # Schedule a check after a few frames in case stage opens very quickly
                import asyncio
                asyncio.ensure_future(self._check_stage_after_delay())
            
        except Exception as e:
            print(f"Error setting up stage watcher: {e}")
            import traceback
            traceback.print_exc()
    
    async def _check_stage_after_delay(self):
        """Check if stage opened after a few frames (handles race condition where stage opens right after subscription)"""
        try:
            # Wait a few frames for stage to potentially open
            for _ in range(10):
                await kit_app.get_app().next_update_async()
                import omni.usd
                stage = omni.usd.get_context().get_stage()
                if stage and not self._stage_opened:
                    print("✓ Stage opened after watcher setup (caught by delayed check)")
                    self._stage_opened = True
                    # Don't force-load - let Kit load payloads naturally to avoid disrupting instancer initialization
                    # Wait for ASSETS_LOADED event - don't assume assets are loaded yet
                    print("⏳ Waiting for ASSETS_LOADED event before initializing...")
                    break
        except Exception as e:
            print(f"Error in _check_stage_after_delay: {e}")
    
    def _on_stage_event(self, event):
        """Handle Kit's native stage events - wait for OPENED and ASSETS_LOADED before starting timeline"""
        try:
            import omni.usd
            if event.type == int(omni.usd.StageEventType.OPENED):
                self._stage_opened = True
                try:
                    stage_readiness.mark_opened()
                except Exception:
                    pass
                # Don't force-load - let Kit load payloads naturally to avoid disrupting instancer initialization
                # ASSETS_LOADED event will fire when all payloads are ready
                # Wait for ASSETS_LOADED event - don't start initialization yet
            elif event.type == int(omni.usd.StageEventType.ASSETS_LOADED):
                print("✓ Stage ASSETS_LOADED event received - all payloads are loaded")
                # Guard against duplicate ASSETS_LOADED events (can happen when browser window gains focus)
                if self._assets_loaded and self._initialization_complete:
                    print("⚠️ ASSETS_LOADED event received again after initialization complete - ignoring duplicate")
                    return
                self._assets_loaded = True
                try:
                    stage_readiness.mark_assets_loaded()
                except Exception:
                    pass
                # Wait a bit for Hydra to start processing instancers before initializing
                # This helps prevent instanced materials from being scattered
                import asyncio
                asyncio.ensure_future(self._wait_then_initialize())
            elif event.type == int(omni.usd.StageEventType.CLOSED):
                print("Stage CLOSED event received")
                self._stage_initialized = False
                self._physx_initialized = False
                self._stage_opened = False
                self._assets_loaded = False
                self._timeline_started = False
                self._initialization_in_progress = False
                self._initialization_complete = False  # Reset completion flag when stage closes
                try:
                    stage_readiness.mark_closed()
                except Exception:
                    pass
        except Exception as e:
            print(f"Error in _on_stage_event: {e}")
            import traceback
            traceback.print_exc()
    
    async def _wait_then_initialize(self):
        """Wait a bit after ASSETS_LOADED for Hydra to start processing instancers, then initialize"""
        try:
            # Wait 60 frames (~1 second at 60fps) for Hydra to start processing instancers
            # Instancers (like Black_Oak branch instancers) need time to populate after payloads load
            # This helps prevent instanced materials from being scattered when timeline starts
            print("⏳ Waiting for Hydra to start processing instancers (60 frames)...")
            for _ in range(60):
                await kit_app.get_app().next_update_async()
            print("✓ Hydra should have started processing instancers")
            # Now check if we can start initialization
            self._check_and_start_initialization()
        except Exception as e:
            print(f"Error in _wait_then_initialize: {e}")
            # Fallback: try to initialize anyway
            self._check_and_start_initialization()
    
    def _check_and_start_initialization(self):
        """Check if both OPENED and ASSETS_LOADED events received, then start initialization"""
        # Prevent duplicate initialization if already completed
        if self._initialization_complete:
            print("⚠️ Initialization already completed - skipping duplicate initialization")
            return
        
        if self._initialization_in_progress:
            print("⚠️ Initialization already in progress, skipping")
            return
        
        print(f"Checking initialization readiness: stage_opened={self._stage_opened}, assets_loaded={self._assets_loaded}")
        
        if self._stage_opened and self._assets_loaded:
            # Both events received - start initialization
            print("✓ Both conditions met - starting initialization...")
            import asyncio
            asyncio.ensure_future(self._initialize_after_loading())
        else:
            if not self._stage_opened:
                print("⏳ Waiting for OPENED event...")
            if not self._assets_loaded:
                print("⏳ Waiting for ASSETS_LOADED event...")

    def _force_load_all_payloads(self):
        """Force-load all payloads so city/ground assets are present."""
        try:
            from pxr import Usd, Sdf
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            stage.Load(Sdf.Path.absoluteRootPath)
            rules = Usd.StageLoadRules()
            rules.LoadWithDescendants(Sdf.Path.absoluteRootPath)
            stage.SetLoadRules(rules)
            print("✓ Force-loaded all payloads")
        except Exception as e:
            print(f"Error force-loading payloads: {e}")
    
    def _ensure_terrain_payloads_loaded(self):
        """Ensure terrain payloads are loaded so they can be raycast."""
        try:
            import omni.usd
            from pxr import Sdf
            
            stage = omni.usd.get_context().get_stage()
            if not stage:
                print("⚠️ No stage available for loading terrain payloads")
                return
            
            # Check and load terrain payloads for all city tiles
            terrain_paths = [
                "/main_scene/World/City_tile_01/Root/_0071_CU_DT_8km2_Terrain_Generation",
                "/World/City_tile_01/Root/_0071_CU_DT_8km2_Terrain_Generation",
            ]
            
            loaded_count = 0
            for path in terrain_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    if prim.HasPayload() and not prim.IsLoaded():
                        try:
                            prim.Load()
                            print(f"✓ Loaded terrain payload at {path}")
                            loaded_count += 1
                        except Exception as e:
                            print(f"⚠️ Failed to load terrain payload at {path}: {e}")
                    elif prim.IsLoaded():
                        print(f"✓ Terrain payload already loaded at {path}")
                        loaded_count += 1
                    break
            
            if loaded_count == 0:
                print("⚠️ Could not find terrain to load payloads")
        except Exception as e:
            print(f"⚠️ Error ensuring terrain payloads loaded: {e}")


    def _verify_stage_ready(self):
        """Simple check that main_scene exists - scene is ready when OPENED and ASSETS_LOADED events are received"""
        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if not stage:
                return False
            
            # Check that main_scene exists
            main_scene = stage.GetPrimAtPath("/main_scene")
            if not main_scene or not main_scene.IsValid():
                return False
            
            print("✓ /main_scene found")
            
            # Check for PlayerCharacter (for backward compatibility) or PlayerSpawnPoint
            player_paths = ["/PlayerCharacter", "/World/PlayerCharacter", "/main_scene/PlayerCharacter"]
            for path in player_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    self._player_character_path = path
                    print(f"✓ PlayerCharacter found at {path} (existing, not from spawn point)")
                    break
            
            # If no PlayerCharacter found, check for spawn points (will be created at runtime)
            if not hasattr(self, '_player_character_path') or not self._player_character_path:
                spawn_prim, spawn_path = self._find_player_spawn_point()
                if spawn_prim:
                    print(f"✓ Spawn point found at {spawn_path} (PlayerCharacter will be created at runtime)")
                else:
                    print("⚠️ No PlayerCharacter or spawn point found - will use default")
            
            return True
            
        except Exception as e:
            print(f"Error verifying stage ready: {e}")
            return False

    async def _initialize_after_loading(self):
        """Initialize timeline and physics after stage and assets are fully loaded (OPENED + ASSETS_LOADED events received)"""
        try:
            # Prevent multiple initializations
            if self._initialization_in_progress:
                return
            
            self._initialization_in_progress = True
            
            print("=" * 60)
            print("🚀 Starting initialization - stage is ready (OPENED + ASSETS_LOADED events received)")
            print("=" * 60)
            
            # Verify stage structure is ready
            if not self._verify_stage_ready():
                print("⚠️ Stage structure not ready yet - waiting...")
                # Wait a few frames for prims to be available
                for _ in range(30):
                    await kit_app.get_app().next_update_async()
                    if self._verify_stage_ready():
                        break
            
            # Step 1: Set simulation settings
            try:
                import carb.settings
                settings = carb.settings.get_settings()
                settings.set("/app/runLoops/mainLoop/simulationEnabled", True)
                print("✓ Simulation enabled")
            except Exception as e:
                print(f"⚠️ Could not set simulation settings: {e}")
            
            # Step 1.5: Ensure terrain payloads are loaded for raycasting
            print("⏳ Ensuring terrain payloads are loaded for raycasting...")
            self._ensure_terrain_payloads_loaded()
            
            # Step 1.6: Wait for instanced geometry to fully initialize
            # Instancers (like Black_Oak branches) need time after ASSETS_LOADED for Hydra to populate them
            # This prevents instanced materials from being scattered/floating
            # Increased delay since we removed force-loading - instancers need natural loading sequence
            print("⏳ Waiting for instanced geometry to initialize (Hydra needs time to populate instancers - 120 frames)...")
            for i in range(120):  # Wait 120 frames (~2 seconds at 60fps) for instancers to fully populate
                await kit_app.get_app().next_update_async()
            print("✓ Instanced geometry should be ready")
            
            # Step 2: Start timeline (this is the key - only start after scene is loaded)
            import omni.timeline
            timeline = omni.timeline.get_timeline_interface()
            
            if not timeline:
                print("❌ Timeline interface not available")
                self._initialization_in_progress = False
                return
            
            if timeline.is_playing():
                print(f"✓ Timeline already playing at {timeline.get_current_time()}s")
                self._timeline_started = True
            else:
                timeline.play()
                print("✓ Timeline started")
                
                # Wait a frame for timeline to initialize
                await kit_app.get_app().next_update_async()
                
                if timeline.is_playing():
                    print(f"✓ Timeline is playing at {timeline.get_current_time()}s")
                    self._timeline_started = True
                else:
                    print("⚠️ Timeline didn't start - retrying...")
                    timeline.play()
                    await kit_app.get_app().next_update_async()
                    self._timeline_started = timeline.is_playing()
            
            if not self._timeline_started:
                print("❌ Timeline failed to start")
                self._initialization_in_progress = False
                return
            
            # Step 3: Wait one frame for physics to initialize
            await kit_app.get_app().next_update_async()
            
            # Step 4: Set up player character controller
            print("Setting up player character controller...")
            self._setup_physx_character_controller()
            
            print("=" * 60)
            print("✅ Initialization complete - player ready!")
            print("=" * 60)
            
            self._initialization_in_progress = False
            self._initialization_complete = True  # Mark initialization as complete
            try:
                # Mark timeline started and initialized on the central readiness service
                if not self._timeline_started:
                    # In case it wasn't set above for any reason
                    self._timeline_started = True
                stage_readiness.mark_timeline_started()
                stage_readiness.mark_initialized()
            except Exception:
                pass
            
        except Exception as e:
            print(f"❌ Error in _initialize_after_loading: {e}")
            import traceback
            traceback.print_exc()
            self._initialization_in_progress = False

    def on_shutdown(self):
        """This is called every time the extension is deactivated. It is used to
        clean up the extension state."""
        # Resetting the state.
        if self._loading_manager:
            self._loading_manager.on_shutdown()
            self._loading_manager = None
        if self._stage_manager:
            self._stage_manager.on_shutdown()
            self._stage_manager = None
        if hasattr(self, '_movement_controller') and self._movement_controller:
            self._movement_controller.on_shutdown()
            self._movement_controller = None
        # No custom PhysX controller used
        if hasattr(self, '_update_subscription') and self._update_subscription:
            self._update_subscription = None
        if hasattr(self, '_stage_subscription') and self._stage_subscription:
            self._stage_subscription = None
        if self._lod_manager:
            self._lod_manager = None
        # Router cleanup
        if hasattr(self, '_router') and self._router:
            try:
                self._router.on_shutdown()
            except Exception:
                pass
    
        # Quiet
    
    def get_movement_controller(self):
        """Get the modern movement controller instance"""
        return self._movement_controller
    
    def _setup_basic_camera_movement(self):
        """Set up basic camera movement with PhysX character controller"""
        try:
            # Set up camera movement using the PlayerCharacter
            import omni.kit.viewport.utility as vp_utils
            
            # Try to find the PlayerCharacter
            stage = omni.usd.get_context().get_stage()
            if stage:
                # Try to find PlayerCharacter in different possible paths
                possible_paths = [
                    "/PlayerCharacter",  # Now in mastah.usda
                    "/World/PlayerCharacter",  # Direct path
                    "/main_scene/World/PlayerCharacter",  # Through main_scene reference
                    "/main_scene/PlayerCharacter"  # Alternative path
                ]
                
                player_character = None
                for path in possible_paths:
                    player_character = stage.GetPrimAtPath(path)
                    if player_character:
                        # Quiet
                        # Store the correct path for later use
                        self._player_character_path = path
                        break
                
                if player_character:
                    # Store the correct path for later use
                    self._player_character_path = path
                    
                    # Set up PhysX character controller FIRST
                    # The PhysX controller will handle camera positioning internally
                    self._setup_physx_character_controller()
                    
                    # Set up camera movement
                    self._camera_movement_enabled = True
                    # Quiet
                else:
                    # Quiet
                    self._camera_movement_enabled = False
            else:
                # Quiet
                self._camera_movement_enabled = False
                
        except Exception as e:
            # Quiet
            self._camera_movement_enabled = False
    
    def _setup_camera_positioning(self, player_character_prim):
        """Set up camera positioning at PlayerCharacter location"""
        try:
            import omni.kit.viewport.utility as vp_utils
            from pxr import UsdGeom
            import omni.kit.commands
            
            # Get stage
            stage = omni.usd.get_context().get_stage()
            if not stage:
                carb.log_debug("No stage available for camera positioning")
                return False
            
            # Get the active viewport
            viewport = vp_utils.get_active_viewport()
            if not viewport:
                carb.log_debug("No viewport found, using default perspective camera")
                return False
            
            # Get camera path
            camera_path_obj = viewport.camera_path
            camera_path = str(camera_path_obj) if camera_path_obj else "/OmniverseKit_Persp"
            
            carb.log_debug(f"Positioning camera at PlayerCharacter location, camera: {camera_path}")
            
            # Get PlayerCharacter position
            player_transform = UsdGeom.Xformable(player_character_prim)
            player_position = player_transform.GetTranslateOp().Get()
            
            # Position camera at eye level (1.0m above capsule center)
            eye_level_offset = 100  # 1.0m
            camera_position = [
                player_position[0],
                player_position[1] + eye_level_offset,
                player_position[2]
            ]
            
            carb.log_debug(f"Positioning camera at: {camera_position} (PlayerCharacter at {player_position})")
            
            # Set camera position using USD commands
            try:
                omni.kit.commands.execute(
                    "TransformPrimSRT",
                    path=camera_path,
                    new_translation=camera_position,
                    new_rotation_euler=(0, 0, 0),
                    new_scale=(1, 1, 1)
                )
                carb.log_debug(f"Camera positioned successfully at {camera_position}")
            except Exception as e:
                carb.log_debug(f"Could not position camera via commands: {e}")
                # Try alternative method - set viewport camera directly
                try:
                    camera_prim = stage.GetPrimAtPath(camera_path)
                    if camera_prim:
                        camera_xform = UsdGeom.Xformable(camera_prim)
                        translate_op = camera_xform.GetTranslateOp()
                        if translate_op:
                            translate_op.Set(tuple(camera_position))
                        else:
                            translate_op = camera_xform.CreateTranslateOp()
                            translate_op.Set(tuple(camera_position))
                        carb.log_debug(f"Camera position set directly via USD prim at {camera_position}")
                except Exception as e2:
                    carb.log_debug(f"Alternative camera positioning also failed: {e2}")
            
            # Ensure viewport is using this camera
            try:
                viewport.camera_path = camera_path
                carb.log_debug(f"Viewport camera set to: {camera_path}")
            except Exception as e:
                carb.log_debug(f"Could not set viewport camera path: {e}")
            
            return True
                
        except Exception as e:
            carb.log_debug(f"Error setting up camera positioning: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _find_player_spawn_point(self, preferred_spawn_point: str = "PlayerSpawnPoint_01"):
        """
        Find a PlayerSpawnPoint prim in the stage.
        
        Args:
            preferred_spawn_point: Preferred spawn point name (e.g., "PlayerSpawnPoint_01")
        
        Returns:
            tuple: (spawn_point_prim, spawn_point_path) or (None, None) if not found
        """
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return None, None
            
            # Search paths in order of preference
            search_paths = []
            
            # If preferred spawn point specified, try it first
            if preferred_spawn_point:
                search_paths.extend([
                    f"/{preferred_spawn_point}",
                    f"/main_scene/{preferred_spawn_point}",
                    f"/World/{preferred_spawn_point}"
                ])
            
            # Then try default spawn points
            default_spawn_names = ["PlayerSpawnPoint_01", "PlayerSpawnPoint", "PlayerSpawn"]
            for spawn_name in default_spawn_names:
                if spawn_name not in [preferred_spawn_point]:
                    search_paths.extend([
                        f"/{spawn_name}",
                        f"/main_scene/{spawn_name}",
                        f"/World/{spawn_name}"
                    ])
            
            # Search for spawn point
            for path in search_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    # Check if it's an Xform (spawn point should be Xform)
                    if prim.IsA(UsdGeom.Xform):
                        print(f"✓ Found spawn point at {path}")
                        return prim, path
            
            print("⚠️ No PlayerSpawnPoint found")
            return None, None
            
        except Exception as e:
            print(f"Error finding spawn point: {e}")
            return None, None
    
    def _create_player_character_from_reference(self, spawn_point_prim, spawn_point_path: str):
        """
        Create PlayerCharacter by referencing player_character.usda into the spawn point.
        
        Args:
            spawn_point_prim: The spawn point prim (Xform)
            spawn_point_path: Path to the spawn point
        
        Returns:
            str: Path to created/referenced PlayerCharacter prim, or None if failed
        """
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf
            import os
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                print("❌ No stage available for creating player character")
                return None
            
            # Check if PlayerCharacter already exists
            player_path = "/PlayerCharacter"
            existing_prim = stage.GetPrimAtPath(player_path)
            if existing_prim and existing_prim.IsValid():
                print(f"✓ PlayerCharacter already exists at {player_path}")
                self._player_character_path = player_path
                return player_path
            
            # Get the path to player_character.usda relative to mastah.usda
            # mastah.usda is in source/data/, player_character.usda is in source/data/Player/
            # So relative path is: Player/player_character.usda
            # USD reference format: @path@</primPath> or @path@ if defaultPrim exists
            player_character_usda_path = "Player/player_character.usda"
            
            # Get the stage root layer path to construct absolute path
            root_layer = stage.GetRootLayer()
            root_layer_path = root_layer.identifier
            if root_layer_path:
                # Extract directory from root layer path
                root_dir = os.path.dirname(root_layer_path)
                abs_player_character_path = os.path.join(root_dir, player_character_usda_path).replace("\\", "/")
                
                # Use relative path if possible, otherwise absolute
                # USD prefers relative paths when the referenced file is in the same directory
                if os.path.exists(abs_player_character_path):
                    # Use relative path notation with USD reference format
                    # Since player_character.usda has defaultPrim = "PlayerCharacter", we can reference without prim path
                    ref_path = player_character_usda_path
                else:
                    # Try absolute path
                    ref_path = abs_player_character_path
            else:
                ref_path = player_character_usda_path
            
            # Create PlayerCharacter prim at root
            player_prim = stage.DefinePrim(player_path)
            if not player_prim:
                print(f"❌ Failed to create prim at {player_path}")
                return None
            
            # Add reference to player_character.usda
            # The referenced file defines /PlayerCharacter as a Capsule with defaultPrim, so referencing it
            # will bring in the Capsule definition
            references = player_prim.GetReferences()
            # Reference the file - since player_character.usda has defaultPrim = "PlayerCharacter",
            # we can reference without specifying primPath (USD will use defaultPrim)
            references.AddReference(assetPath=ref_path)
            print(f"✓ Added reference to {ref_path} for PlayerCharacter")
            
            # Force stage to recompose so the reference resolves
            # Note: The camera prim may not be immediately available, but will be available
            # when _try_setup_nvidia_controls runs after this function returns
            stage.Reload()
            print(f"✓ Stage reloaded to resolve reference")
            
            # Get transform from spawn point
            spawn_translate = Gf.Vec3d(0, 0, 0)
            spawn_rotate = Gf.Vec3d(0, 0, 0)
            
            if spawn_point_prim:
                spawn_transform = UsdGeom.Xformable(spawn_point_prim)
                
                # Read translate op
                translate_op = spawn_transform.GetTranslateOp()
                if translate_op:
                    spawn_translate = translate_op.Get()
                
                # Read rotate op (try different rotation op types)
                rotate_op = spawn_transform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    spawn_rotate = rotate_op.Get()
                    # Apply spawn point rotation directly (will be re-applied after CCT init via async callback)
            
            # Apply transform to PlayerCharacter (capsule rotation - camera will inherit it)
            player_xform = UsdGeom.Xformable(player_prim)
            
            # Check which xformOps already exist (from the referenced file)
            # player_character.usda already has xformOp:scale, so we need to check and reuse it
            existing_translate_op = player_xform.GetTranslateOp()
            existing_rotate_op = player_xform.GetRotateXYZOp()
            if not existing_rotate_op:
                existing_rotate_op = player_xform.GetRotateYXZOp()
            existing_scale_op = player_xform.GetScaleOp()
            
            # Get or create translate op
            if existing_translate_op:
                translate_op = existing_translate_op
            else:
                translate_op = player_xform.AddTranslateOp()
            translate_op.Set(spawn_translate)
            
            # Get or create rotate op (this rotates the capsule, camera inherits it)
            if existing_rotate_op:
                rotate_op = existing_rotate_op
            else:
                rotate_op = player_xform.AddRotateXYZOp()
            rotate_op.Set(spawn_rotate)
            
            # Get or create scale op (player_character.usda already has this)
            if existing_scale_op:
                scale_op = existing_scale_op
            else:
                scale_op = player_xform.AddScaleOp()
            scale_op.Set(Gf.Vec3d(1.0, 1.0, 1.0))
            
            # Set xform op order: translate first, then rotate (capsule rotation), then scale
            # This ensures the capsule is rotated correctly, and the camera (as a child) inherits the rotation
            player_xform.SetXformOpOrder([translate_op, rotate_op, scale_op])
            
            # Verify the rotation was applied correctly
            final_rotate = rotate_op.Get()
            
            print(f"✓ Created PlayerCharacter at {player_path} from reference")
            print(f"  Position: ({spawn_translate[0]:.2f}, {spawn_translate[1]:.2f}, {spawn_translate[2]:.2f})")
            print(f"  Rotation applied to capsule: ({final_rotate[0]:.2f}, {final_rotate[1]:.2f}, {final_rotate[2]:.2f})")
            print(f"  Note: Camera (child of capsule) will inherit this rotation")
            
            self._player_character_path = player_path
            return player_path
            
        except Exception as e:
            print(f"❌ Error creating player character from reference: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _apply_spawn_point_rotation_to_capsule(self, player_path: str, spawn_point_prim):
        """
        Apply spawn point rotation to the PlayerCharacter capsule after CCT setup.
        This ensures the capsule faces the correct direction even if CCT resets rotation.
        
        Args:
            player_path: Path to PlayerCharacter prim
            spawn_point_prim: The spawn point prim to read rotation from
        """
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return
            
            player_prim = stage.GetPrimAtPath(player_path)
            if not player_prim or not player_prim.IsValid():
                return
            
            # Read rotation from spawn point
            spawn_rotate = Gf.Vec3d(0, 0, 0)
            if spawn_point_prim:
                spawn_transform = UsdGeom.Xformable(spawn_point_prim)
                rotate_op = spawn_transform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    spawn_rotate = rotate_op.Get()
                    # Apply spawn point rotation directly (CCT will be forced to use this via async callback)
            
            # Apply rotation to PlayerCharacter capsule
            player_xform = UsdGeom.Xformable(player_prim)
            
            # Get or create rotate op
            rotate_op = player_xform.GetRotateXYZOp()
            if not rotate_op:
                # Check if there's a different rotation op type
                existing_rotate = player_xform.GetRotateYXZOp()
                if existing_rotate:
                    rotate_op = existing_rotate
                else:
                    rotate_op = player_xform.AddRotateXYZOp()
            
            # Set the rotation (capsule rotation - camera inherits it)
            rotate_op.Set(spawn_rotate)
            
            # Ensure xformOpOrder includes rotate (translate, rotate, scale order)
            # Get existing ops
            translate_op = player_xform.GetTranslateOp()
            scale_op = player_xform.GetScaleOp()
            # Build order: translate, rotate, scale (this ensures rotation is applied correctly)
            new_order = []
            if translate_op:
                new_order.append(translate_op)
            if rotate_op:
                new_order.append(rotate_op)
            if scale_op:
                new_order.append(scale_op)
            if new_order:
                player_xform.SetXformOpOrder(new_order)
            
            final_rotate = rotate_op.Get()
            print(f"✓ Applied spawn point rotation to capsule: ({final_rotate[0]:.2f}, {final_rotate[1]:.2f}, {final_rotate[2]:.2f})")
            
        except Exception as e:
            print(f"⚠️ Could not apply spawn point rotation: {e}")
    
    async def _apply_rotation_after_cct_init(self, player_path: str, spawn_point_prim):
        """
        Apply spawn point rotation to the PlayerCharacter capsule after CCT initialization.
        This is called asynchronously after enable_first_person to ensure CCT has finished initializing.
        
        Args:
            player_path: Path to PlayerCharacter prim
            spawn_point_prim: The spawn point prim to read rotation from
        """
        try:
            import omni.kit.app as kit_app
            # Wait a few frames to ensure CCT is fully initialized
            for _ in range(3):
                await kit_app.get_app().next_update_async()
            
            # Re-apply the rotation after CCT initialization (CCT resets it during init)
            self._apply_spawn_point_rotation_to_capsule(player_path, spawn_point_prim)
            print(f"✓ Re-applied spawn point rotation after CCT initialization")
            
        except Exception as e:
            print(f"⚠️ Error in async rotation application: {e}")
            import traceback
            traceback.print_exc()
    
    def _setup_physx_character_controller(self):
        """Set up PhysX character controller using NVIDIA's built-in utils.setup_controls()"""
        try:
            # Step 1: Find spawn point or use existing PlayerCharacter
            spawn_point_prim = None
            spawn_point_path = None
            player_path = getattr(self, '_player_character_path', None)
            
            # Check if PlayerCharacter already exists (backward compatibility)
            if player_path:
                import omni.usd as _omni_usd
                stage = _omni_usd.get_context().get_stage()
                if stage:
                    existing_prim = stage.GetPrimAtPath(player_path)
                    if existing_prim and existing_prim.IsValid():
                        print(f"✓ Using existing PlayerCharacter at {player_path}")
                        cct_path = player_path
                    else:
                        # PlayerCharacter path set but doesn't exist - need to create from spawn point
                        player_path = None
            
            # If no existing PlayerCharacter, create from spawn point
            if not player_path:
                # Find spawn point
                spawn_point_prim, spawn_point_path = self._find_player_spawn_point(preferred_spawn_point="PlayerSpawnPoint_01")
                
                if spawn_point_prim and spawn_point_path:
                    # Create PlayerCharacter by referencing player_character.usda
                    player_path = self._create_player_character_from_reference(spawn_point_prim, spawn_point_path)
                    if not player_path:
                        print("❌ Failed to create PlayerCharacter from reference")
                        return
                    cct_path = player_path
                else:
                    # No spawn point found - use default
                    print("⚠️ No spawn point found - using default PlayerCharacter path")
                    cct_path = "/PlayerCharacter"
            else:
                cct_path = player_path
            
            # Step 2: Now set up PhysX CCT with the created/existing PlayerCharacter
            # Try to use NVIDIA's built-in controls first
            # Store spawn point info for async rotation re-application after CCT init
            # (CCT resets rotation during initialization, so we need to re-apply it)
            if spawn_point_prim and spawn_point_path:
                self._pending_spawn_rotation = (spawn_point_prim, cct_path)
            else:
                self._pending_spawn_rotation = None
                
            if self._try_setup_nvidia_controls(cct_path):
                # Quiet: single ready message will be printed by CCT setup
                self._physx_initialized = True
                self._nvidia_controls_active = True
                # Reaffirm default input bindings explicitly (some builds don't auto-bind)
                # Store CharacterController instance for jump functionality (Composer's way)
                try:
                    from omni.physxcct.scripts import utils as nv_utils
                    CC = getattr(nv_utils, "CharacterController", None)
                    bound = False
                    if CC:
                        try:
                            ctrl = CC(cct_path)
                            # Store CharacterController instance for jump calls
                            self._nv_character_controller = ctrl
                            # Initialize control_state by calling setup_controls (required for jump to work)
                            if hasattr(ctrl, 'setup_controls'):
                                try:
                                    # setup_controls() requires a speed parameter (cm/s)
                                    ctrl.setup_controls(500.0)  # Default movement speed in cm/s
                                    print("✓ CharacterController setup_controls() called - control_state initialized")
                                except Exception as e:
                                    print(f"⚠️ setup_controls() failed: {e}")
                            for attr in ("register_inputs", "registerInputs", "bind_inputs"):
                                if hasattr(ctrl, attr):
                                    getattr(ctrl, attr)()
                                    print("✓ Reaffirmed NVIDIA CCT default input bindings")
                                    bound = True
                                    break
                        except Exception as e:
                            print(f"CharacterController input bind failed: {e}")
                    if not bound:
                        im = getattr(nv_utils, "get_input_manager", None)
                        if callable(im):
                            try:
                                mgr = im()
                                if mgr and hasattr(mgr, "register_default_bindings"):
                                    mgr.register_default_bindings()
                                    print("✓ NVIDIA input manager default bindings registered (fallback)")
                                    bound = True
                            except Exception as e:
                                print(f"Input manager fallback failed: {e}")
                    self._nvidia_input_bound = bool(bound)
                except Exception as e:
                    print(f"Post-init input bind attempt failed: {e}")
                return
            
            print("⚠️ NVIDIA CCT controls not available - movement disabled (no fallback)")
            self._physx_initialized = False
                
        except Exception as e:
            print(f"Error setting up PhysX character controller: {e}")
            import traceback
            traceback.print_exc()
            self._physx_initialized = False
    
    def _try_setup_nvidia_controls(self, cct_path: str, speed_m_per_s: float = 5.0) -> bool:
        """
        Use NVIDIA's shipped omni.physxcct.scripts.utils to set up CCT + default input,
        adapting to the API actually present in the user's build.
        """
        try:
            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()
            try:
                ext_mgr.set_extension_enabled_immediate("omni.physx.cct", True)
                # Quiet
            except Exception as e:
                print(f"Could not enable omni.physx.cct: {e}")

            # ---- import the shipped utils module ----
            try:
                from omni.physxcct.scripts import utils as nv_utils
            except Exception as e:
                print(f"ImportError: could not import omni.physxcct.scripts.utils: {e}")
                return False

            # Quiet: do not dump utils members

            # ---- get the PhysX CCT interface from NVIDIA utils ----
            try:
                cct = nv_utils.get_physx_cct_interface()
                if not cct:
                    print("CCT interface is None")
                    return False
            except Exception as e:
                print(f"Could not obtain CCT interface: {e}")
                return False

            cam_path = f"{cct_path}/first_person_camera"

            # ---- activate controller ----
            def _call(method_name, *args):
                """call cct.method_name with graceful fallback to camelCase variants"""
                alts = [
                    method_name,
                    method_name.replace("_", ""),
                    "".join([p.capitalize() for p in method_name.split("_")]),
                ]
                for m in alts:
                    if hasattr(cct, m):
                        return getattr(cct, m)(*args)
                raise AttributeError(f"CCT has no method like '{method_name}' (checked {alts})")

            try:
                _call("activate_cct", cct_path)
            except Exception as e:
                print(f"Failed to activate CCT: {e}")
                return False

            # ---- first-person, local-space, gravity ----
            try:
                _call("enable_first_person", cct_path, cam_path)
            except Exception as e:
                print(f"First-person enable failed (continuing): {e}")
            
            # Apply spawn point rotation after enable_first_person (CCT resets rotation during init)
            # Use async callback to ensure it happens after CCT is fully initialized
            if hasattr(self, '_pending_spawn_rotation') and self._pending_spawn_rotation:
                spawn_point_prim, player_path = self._pending_spawn_rotation
                import asyncio
                asyncio.ensure_future(self._apply_rotation_after_cct_init(player_path, spawn_point_prim))
                # Clear the pending rotation
                self._pending_spawn_rotation = None

            # Ensure the active viewport actually uses our first-person camera and jumps into PlayerCharacter
            try:
                import omni.kit.viewport.utility as vp_utils
                from pxr import UsdGeom, Gf
                import omni.usd as _omni_usd
                
                # First verify camera exists before switching
                stage = _omni_usd.get_context().get_stage()
                camera_prim = None
                if stage:
                    camera_prim = stage.GetPrimAtPath(cam_path)
                    if not camera_prim or not camera_prim.IsValid():
                        print(f"⚠️ Camera not found at {cam_path} - reference may not be resolved yet")
                        print(f"⚠️ Attempting to switch anyway - camera should resolve shortly")
                    else:
                        # Verify it's actually a camera
                        if not camera_prim.IsA(UsdGeom.Camera):
                            print(f"⚠️ Prim at {cam_path} is not a Camera - it's a {camera_prim.GetTypeName()}")
                        else:
                            print(f"✓ Camera verified at {cam_path}")
                
                vp = vp_utils.get_active_viewport()
                if vp:
                    # Switch viewport to first-person camera using set_active_camera (more reliable than camera_path)
                    try:
                        vp.set_active_camera(cam_path)
                        print(f"✓ Viewport switched to first-person camera: {cam_path}")
                    except Exception as e:
                        # Fallback to camera_path if set_active_camera fails
                        try:
                            vp.camera_path = cam_path
                            print(f"✓ Viewport camera_path set to: {cam_path}")
                        except Exception as e2:
                            print(f"⚠️ Failed to set viewport camera: {e}, {e2}")
                            print(f"⚠️ Camera may not be resolved yet - will retry later")
                    
                    # Force viewport refresh
                    try:
                        vp.update()
                    except:
                        pass
                    
                    # Verify camera exists and get PlayerCharacter position for confirmation
                    try:
                        if stage:
                            player_prim = stage.GetPrimAtPath(cct_path)
                            if player_prim and player_prim.IsValid():
                                player_transform = UsdGeom.Xformable(player_prim)
                                player_pos = player_transform.GetTranslateOp().Get() if player_transform.GetTranslateOp() else Gf.Vec3d(0, 0, 0)
                                print(f"✓ Jumped into PlayerCharacter at position: ({player_pos[0]:.2f}, {player_pos[1]:.2f}, {player_pos[2]:.2f})")
                    except Exception as e:
                        print(f"Could not verify camera positioning: {e}")
                    
                    # Expose camera path to our movement controller so Q/E yaw works without pointer lock
                    try:
                        self._camera_path = cam_path
                        if hasattr(self, '_movement_controller') and self._movement_controller:
                            # Minimal shim with camera_path and jump() delegating to extension
                            pc = type('PlayerControllerShim', (), {})()
                            setattr(pc, 'camera_path', cam_path)
                            setattr(pc, 'jump', lambda: self.jump())
                            self._movement_controller.set_player_controller(pc)
                    except Exception as _e0:
                        print(f"Could not link movement controller camera: {_e0}")

                    # Normalize camera local xform so we don't look at sky
                    try:
                        import omni.usd as _omni_usd
                        stage = _omni_usd.get_context().get_stage()
                        cam_prim = stage.GetPrimAtPath(cam_path) if stage else None
                        if cam_prim and cam_prim.IsValid():
                            xform = UsdGeom.Xformable(cam_prim)
                            # Ensure rotate op exists and set to (0,0,0)
                            rot_op = xform.GetRotateXYZOp()
                            if not rot_op:
                                rot_op = xform.AddRotateXYZOp()
                            rot_op.Set(Gf.Vec3d(0.0, 0.0, 0.0))
                            # Ensure translate op exists and set modest eye offset (keeps horizon)
                            tr_op = xform.GetTranslateOp()
                            if not tr_op:
                                tr_op = xform.AddTranslateOp()
                            # Keep existing X/Z, set Y=50cm
                            cur = tr_op.Get()
                            y = 50.0
                            new_t = Gf.Vec3d(cur[0] if cur else 0.0, y, cur[2] if cur else 0.0)
                            tr_op.Set(new_t)
                    except Exception as _e:
                        print(f"Camera xform normalize skipped: {_e}")
                    # Ensure the viewport owns focus and captures input (important for streaming)
                    try:
                        # In streaming there may be no UI window; enable input directly on viewport
                        if hasattr(vp, "set_keyboard_input_enabled"):
                            vp.set_keyboard_input_enabled(True)
                        if hasattr(vp, "set_mouse_input_enabled"):
                            vp.set_mouse_input_enabled(True)
                        if hasattr(vp, "set_mouse_capture"):
                            vp.set_mouse_capture(True)
                    except Exception as _e2:
                        print(f"Viewport capture setup skipped: {_e2}")
            except Exception as e:
                print(f"Could not set viewport camera: {e}")

            try:
                _call("enable_worldspace_move", cct_path, False)
            except Exception as e:
                print(f"World/local space setup failed (continuing): {e}")

            # CRITICAL: Enable gravity explicitly - multiple methods to ensure it works
            gravity_enabled = False
            try:
                _call("enable_gravity", cct_path)
                gravity_enabled = True
                print(f"✓ Gravity enabled for CCT at {cct_path}")
            except Exception as e:
                print(f"⚠️ Gravity enable failed (trying alternate methods): {e}")
            
            # Try alternative gravity enabling methods if first attempt failed
            if not gravity_enabled:
                try:
                    if hasattr(cct, 'set_gravity_enabled'):
                        cct.set_gravity_enabled(cct_path, True)
                        gravity_enabled = True
                        print(f"✓ Gravity enabled via set_gravity_enabled for CCT")
                except Exception as e:
                    print(f"⚠️ Alternative gravity enable failed: {e}")
            
            if not gravity_enabled:
                print("❌ WARNING: Could not enable gravity for CCT - character may float!")

            # Ensure CCT syncs with PlayerCharacter's position after activation
            # The CCT should automatically use the PlayerCharacter prim's position, but we'll
            # explicitly sync it after a short delay to ensure collision geometry is loaded
            try:
                def _sync_cct_position():
                    """Sync CCT position with PlayerCharacter prim after physics initializes"""
                    import omni.usd as _omni_usd
                    stage = _omni_usd.get_context().get_stage()
                    if not stage:
                        return
                    
                    player_prim = stage.GetPrimAtPath(cct_path)
                    if not player_prim or not player_prim.IsValid():
                        return
                    
                    from pxr import UsdGeom, Gf
                    xform = UsdGeom.Xformable(player_prim)
                    translate_op = xform.GetTranslateOp()
                    if not translate_op:
                        translate_op = xform.AddTranslateOp()
                    
                    # Get the current PlayerCharacter position
                    current_pos = translate_op.Get() if translate_op.Get() else Gf.Vec3d(0, 0, 0)
                    
                    # Try to teleport/set position via CCT interface
                    try:
                        if hasattr(cct, 'teleport'):
                            cct.teleport(cct_path, current_pos[0], current_pos[1], current_pos[2])
                            print(f"✓ CCT teleported to PlayerCharacter position: ({current_pos[0]:.2f}, {current_pos[1]:.2f}, {current_pos[2]:.2f})")
                        elif hasattr(cct, 'set_position'):
                            cct.set_position(cct_path, current_pos[0], current_pos[1], current_pos[2])
                            print(f"✓ CCT positioned at PlayerCharacter: ({current_pos[0]:.2f}, {current_pos[1]:.2f}, {current_pos[2]:.2f})")
                        elif hasattr(cct, 'warp'):
                            # Some CCT interfaces use 'warp' for teleportation
                            cct.warp(cct_path, current_pos[0], current_pos[1], current_pos[2])
                            print(f"✓ CCT warped to PlayerCharacter position: ({current_pos[0]:.2f}, {current_pos[1]:.2f}, {current_pos[2]:.2f})")
                    except Exception as e:
                        # If explicit teleport fails, the CCT should still sync with the prim position
                        print(f"CCT explicit positioning not available (CCT will sync with prim): {e}")
                    
                    # Ensure viewport is still using first-person camera after physics syncs
                    try:
                        import omni.kit.viewport.utility as vp_utils
                        vp = vp_utils.get_active_viewport()
                        if vp:
                            cam_path = f"{cct_path}/first_person_camera"
                            if str(vp.camera_path) != cam_path:
                                vp.camera_path = cam_path
                                print(f"✓ Viewport re-switched to first-person camera after physics sync")
                            else:
                                print(f"✓ Viewport confirmed using first-person camera after physics sync")
                    except Exception as e:
                        print(f"Could not verify viewport camera after physics sync: {e}")
                
                # Schedule position sync after physics initializes
                # Use a frame counter to wait a few frames for physics/collision to be ready
                frame_count = [0]
                def _delayed_sync(event):
                    try:
                        frame_count[0] += 1
                        # Wait 3 frames for physics to initialize and collision geometry to load
                        if frame_count[0] >= 3:
                            _sync_cct_position()
                            return False  # Unsubscribe after positioning
                        return True  # Continue waiting
                    except Exception as e:
                        print(f"Error in CCT position sync: {e}")
                        return False
                
                app = kit_app.get_app()
                update_stream = app.get_update_event_stream()
                if update_stream:
                    update_stream.create_subscription_to_push_by_type(
                        carb.events.type_from_string("omni.kit.app.update"),
                        _delayed_sync,
                        name="CCTPositionSync"
                    )
            except Exception as e:
                print(f"Could not schedule CCT position sync: {e}")

            # Cache interface for fallback driving
            try:
                self._nv_cct_interface = cct
                self._player_character_path = cct_path
            except Exception:
                pass

            # ---- Optional: use NVIDIA input manager if available ----
            try:
                im = getattr(nv_utils, "get_input_manager", None)
                reg = getattr(nv_utils, "register_stage_update_node", None)

                if callable(im):
                    input_mgr = im()
                    if input_mgr:
                        CC = getattr(nv_utils, "CharacterController", None)
                        controller = CC(cct_path) if CC else None

                        # Store CharacterController instance for jump functionality (Composer's way)
                        if controller:
                            self._nv_character_controller = controller
                            # Initialize control_state by calling setup_controls (required for jump to work)
                            if hasattr(controller, 'setup_controls'):
                                try:
                                    # setup_controls() requires a speed parameter (cm/s)
                                    controller.setup_controls(500.0)  # Default movement speed in cm/s
                                    print("✓ CharacterController setup_controls() called - control_state initialized")
                                except Exception as e:
                                    print(f"⚠️ setup_controls() failed: {e}")

                        bound = False
                        if controller:
                            for attr in ("register_inputs", "registerInputs", "bind_inputs"):
                                if hasattr(controller, attr):
                                    try:
                                        getattr(controller, attr)()
                                        bound = True
                                        print("✓ NVIDIA CharacterController input registered")
                                        break
                                    except Exception as e:
                                        print(f"CharacterController.{attr} failed: {e}")
                        if not bound and hasattr(input_mgr, "register_default_bindings"):
                            try:
                                input_mgr.register_default_bindings()
                                bound = True
                                print("✓ NVIDIA input manager default bindings registered")
                            except Exception as e:
                                print(f"Input manager default bindings failed: {e}")

                        # Record whether NVIDIA inputs are bound
                        self._nvidia_input_bound = bool(bound)

                        if callable(reg):
                            try:
                                # Some builds require a display_name argument
                                reg("CCT Controls")
                            except TypeError:
                                try:
                                    reg()
                                    print("✓ NVIDIA stage-update node registered (no name)")
                                except Exception as e:
                                    print(f"Stage-update registration failed: {e}")
                else:
                    print("No NVIDIA input manager API exposed in this build (controls will still work via CCT).")
            except Exception as e:
                print(f"NVIDIA input manager wiring failed (continuing): {e}")

            print("✅ NVIDIA default CCT initialized (inputs will be driven by our controller).")
            # Do NOT rely on NVIDIA input bindings; we drive movement ourselves
            self._nvidia_controls_active = False
            return True

        except Exception as e:
            print(f"Error in NVIDIA controls setup: {e}")
            return False
    
    def _on_update(self, event):
        """Keep the timeline running; stage init happens via stage watcher."""
        import omni.timeline
        # Reset jump input on next frame if flag is set (prevents continuous jumping)
        if hasattr(self, '_reset_jump_next_frame') and self._reset_jump_next_frame:
            try:
                control_state = getattr(self, '_jump_control_state', None)
                if control_state:
                    from omni.physxcct.scripts.utils import ControlAction
                    if hasattr(control_state, 'inputs') and isinstance(control_state.inputs, (list, dict)):
                        control_action_up = ControlAction.UP
                        if isinstance(control_state.inputs, list) and len(control_state.inputs) > control_action_up:
                            control_state.inputs[control_action_up] = 0.0
                        elif isinstance(control_state.inputs, dict):
                            control_state.inputs[control_action_up] = 0.0
                self._reset_jump_next_frame = False
                self._jump_control_state = None
            except Exception as reset_error:
                # Non-critical - just prevent the flag from staying set
                self._reset_jump_next_frame = False
                self._jump_control_state = None
        
        # Drive our custom movement controller every frame
        try:
            dt = 0.0
            if hasattr(event, 'dt'):
                dt = float(getattr(event, 'dt', 0.0))
            if dt == 0.0:
                dt = 1.0 / 60.0
            if hasattr(self, '_movement_controller') and self._movement_controller:
                self._movement_controller.update(dt)
        except Exception:
            pass
        
        # Handle timeline start retry (only if not already started via proper initialization)
        if hasattr(self, '_retry_timeline_start') and self._retry_timeline_start and not self._timeline_started:
            try:
                # Only retry if initialization is not in progress
                if not getattr(self, '_initialization_in_progress', False):
                    timeline = omni.timeline.get_timeline_interface()
                    if timeline and not timeline.is_playing():
                        timeline.play()
                        print(f"✓ Timeline.play() called in update loop retry")
                        self._verify_timeline_retry = 3  # Verify after a few frames
                self._retry_timeline_start = False
            except Exception:
                pass
        
        # Verify timeline actually started (after a delay since play() is async)
        if hasattr(self, '_verify_timeline_retry') and self._verify_timeline_retry > 0:
            try:
                timeline = omni.timeline.get_timeline_interface()
                if timeline:
                    if timeline.is_playing():
                        # Success! Timeline is actually playing now
                        current_time = timeline.get_current_time()
                        print(f"✓✓✓ Timeline verified playing at {current_time:.3f}s - physics simulation ACTIVE")
                        
                        # Also verify physics simulation is enabled
                        try:
                            import carb.settings
                            settings = carb.settings.get_settings()
                            sim_enabled = settings.get("/app/runLoops/mainLoop/simulationEnabled")
                            if sim_enabled:
                                print(f"✓✓✓ Physics simulation fully verified and running")
                            else:
                                print("⚠️ Timeline playing but simulation not enabled - enabling now...")
                                settings.set("/app/runLoops/mainLoop/simulationEnabled", True)
                                print("✓ Simulation enabled in settings")
                        except Exception as e:
                            print(f"Could not verify simulation settings: {e}")
                        
                        self._verify_timeline_retry = 0  # Stop checking
                    else:
                        self._verify_timeline_retry -= 1
                        if self._verify_timeline_retry == 0:
                            # Final check failed - timeline didn't start
                            print("❌ CRITICAL: Timeline.play() was called but timeline is still not playing!")
                            print("   Attempting to start again...")
                            timeline.play()
                            self._verify_timeline_retry = 5  # Give it more time
            except Exception as e:
                print(f"Error verifying timeline: {e}")
                self._verify_timeline_retry = 0

        # Ensure viewport is bound to first_person_camera and movement controller knows the camera
        try:
            import omni.kit.viewport.utility as vp_utils
            cam_path = getattr(self, '_camera_path', None) or (
                f"{getattr(self, '_player_character_path', '/PlayerCharacter')}/first_person_camera"
            )
            vp = vp_utils.get_active_viewport()
            if vp and cam_path:
                actual = str(vp.camera_path) if vp.camera_path else ""
                if actual != cam_path:
                    vp.camera_path = cam_path
                    # Quiet: avoid spamming every time this reasserts
                # Link movement controller to camera if not yet linked
                if hasattr(self, '_movement_controller') and self._movement_controller and not hasattr(self._movement_controller, '_player_controller'):
                    pc = type('PlayerControllerShim', (), {})()
                    setattr(pc, 'camera_path', cam_path)
                    setattr(pc, 'jump', lambda: self.jump())
                    self._movement_controller.set_player_controller(pc)
        except Exception:
            pass

        # Late-bind safety: if NVIDIA not active yet but PlayerCharacter exists, try once per 30 frames
        try:
            if not getattr(self, '_nvidia_controls_active', False):
                self._nv_try_counter = getattr(self, '_nv_try_counter', 0) + 1
                if self._nv_try_counter % 30 == 0:
                    import omni.usd as _omni_usd
                    stage = _omni_usd.get_context().get_stage()
                    if stage:
                        for path in ["/PlayerCharacter", "/World/PlayerCharacter", "/main_scene/PlayerCharacter", "/main_scene/World/PlayerCharacter"]:
                            prim = stage.GetPrimAtPath(path)
                            if prim and prim.IsValid():
                                self._player_character_path = path
                                self._setup_physx_character_controller()
                                break
        except Exception:
            pass
    
    def _on_movement_update(self, dt: float, movement_state: dict):
        """Handle movement updates - prefer NVIDIA controls; fallback to direct CCT move if not bound"""
        # Prefer driving the CCT directly using our custom inputs
        cct = getattr(self, '_nv_cct_interface', None)
        if cct is not None:
            self._drive_cct_move_with_local_input(dt, movement_state)
            return

        # No fallback: movement disabled when NVIDIA CCT interface is unavailable
        active_keys = [k for k, v in movement_state.items() if v]
        if active_keys:
            print("Movement disabled - NVIDIA CCT interface not available")
    
    # PhysX movement fallback removed; only NVIDIA CCT path is supported
    
    def get_lod_manager(self):
        """Get the LOD manager instance if available"""
        return self._lod_manager
    
    def set_movement_speed(self, speed_multiplier: float):
        """
        Set movement speed multiplier (1.0 = normal speed, 2.0 = double speed, etc.)
        IMPORTANT: This only affects horizontal movement (WASD), NOT jump velocity.
        Jump is independent and uses the CCT's configured jump velocity.
        """
        try:
            self._movement_speed_multiplier = max(0.1, min(10.0, float(speed_multiplier)))  # Clamp between 0.1x and 10x
            print(f"[SPEED] ✓ Movement speed multiplier set to: {self._movement_speed_multiplier}x (affects WASD only, jump unchanged)")

            # Update CharacterController speed if available (Composer method)
            # NOTE: setup_controls(speed) only affects movement/walk speed, NOT jump velocity.
            # Jump velocity is configured separately on the CCT primitive and is independent.
            character_controller = getattr(self, '_nv_character_controller', None)
            if character_controller and hasattr(character_controller, 'setup_controls'):
                try:
                    # Base speed is 500 cm/s, apply multiplier
                    # This only sets movement speed, jump velocity remains unchanged
                    scaled_speed = 500.0 * self._movement_speed_multiplier
                    character_controller.setup_controls(scaled_speed)
                    print(f"[SPEED] ✓ CharacterController movement speed updated to {scaled_speed} cm/s (jump unaffected)")
                except Exception as e:
                    print(f"[SPEED] ⚠️ Could not update CharacterController speed: {e}")

            # Best-effort: try to inform NVIDIA CCT about speed change, if an API is exposed
            # NOTE: Only call movement speed methods, NOT jump-related methods.
            # Not required for our fallback driver (which already uses the multiplier),
            # but helps when NVIDIA input is active in some builds.
            try:
                cct = getattr(self, '_nv_cct_interface', None)
                cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
                if cct is not None:
                    # Derive a reasonable absolute speed if API requires it (cm/s)
                    # Our fallback uses 500 cm/s as base speed.
                    scaled_speed = 500.0 * self._movement_speed_multiplier

                    # Attempt several likely APIs with graceful fallbacks
                    # IMPORTANT: Only try movement speed methods, NOT jump methods
                    def _try_call(method_name, *args):
                        alts = [
                            method_name,
                            method_name.replace('_', ''),
                            "".join([p.capitalize() for p in method_name.split("_")]),
                        ]
                        for m in alts:
                            if hasattr(cct, m):
                                try:
                                    getattr(cct, m)(str(cct_path), *args)
                                    return True
                                except Exception:
                                    pass
                        return False

                    # Try common naming patterns for MOVEMENT speed only
                    # Do NOT call jump-related methods (set_jump_velocity, etc.)
                    # 1) Direct speed value (movement/walk/run only)
                    if not _try_call('set_move_speed', scaled_speed):
                        if not _try_call('set_walk_speed', scaled_speed):
                            if not _try_call('set_run_speed', scaled_speed):
                                # 2) Multiplier-only APIs (movement speed multiplier only)
                                _try_call('set_speed_multiplier', float(self._movement_speed_multiplier))
            except Exception:
                # Quietly ignore - fallback path already handles multiplier
                pass

            return True
        except Exception as e:
            carb.log_error(f"Error setting movement speed: {e}")
            return False

    def _handle_pick_request(self, payload: dict):
        """
        Handle coordinate picking request from web viewer.
        Converts NDC coordinates to world-space ray, performs raycast, and sends result back.
        """
        try:
            import omni.kit.viewport.utility as vp_util
            import omni.kit.raycast.query as rcq
            from pxr import Gf
            import omni.usd
            
            # Extract NDC coordinates from payload
            ndc_x = float(payload.get('ndcX', 0.0))
            ndc_y = float(payload.get('ndcY', 0.0))
            
            print(f"[PICK] 📍 Received pick request: NDC ({ndc_x:.3f}, {ndc_y:.3f})")
            
            # Get active viewport
            viewport = vp_util.get_active_viewport()
            if not viewport:
                print("[PICK] ❌ No active viewport available")
                self._send_pick_result(None)
                return
            
            # Get viewport API (may be the viewport itself or viewport.viewport_api)
            viewport_api = viewport.viewport_api if hasattr(viewport, 'viewport_api') else viewport
            
            # Convert NDC to world-space ray using viewport's ndc_to_world matrix
            ndc_to_world = viewport_api.ndc_to_world  # Gf.Matrix4d
            
            # Transform near and far points in NDC to world space
            # NDC z=0 is near plane, z=1 is far plane
            p_near = ndc_to_world.Transform(Gf.Vec3d(ndc_x, ndc_y, 0.0))
            p_far = ndc_to_world.Transform(Gf.Vec3d(ndc_x, ndc_y, 1.0))
            
            # Calculate ray direction
            direction = (p_far - p_near)
            direction.Normalize()
            
            print(f"[PICK] 🎯 Ray origin: ({p_near[0]:.3f}, {p_near[1]:.3f}, {p_near[2]:.3f})")
            print(f"[PICK] 🎯 Ray direction: ({direction[0]:.3f}, {direction[1]:.3f}, {direction[2]:.3f})")
            
            # Get stage for diagnostics
            stage = omni.usd.get_context().get_stage()
            
            # DIAGNOSTIC: Check viewport and camera
            print(f"[PICK] 🔍 Viewport diagnostic:")
            try:
                viewport_window = vp_util.get_active_viewport_window()
                if viewport_window:
                    # Try multiple ways to get camera path
                    camera_path = None
                    if hasattr(viewport_window, 'camera_path'):
                        camera_path = viewport_window.camera_path
                    elif hasattr(viewport_api, 'camera_path'):
                        camera_path = viewport_api.camera_path
                    
                    print(f"[PICK]    Active viewport window: {viewport_window}")
                    print(f"[PICK]    Camera path: {camera_path if camera_path else 'unknown'}")
                    
                    # Verify camera exists
                    if camera_path and stage:
                        camera_prim = stage.GetPrimAtPath(camera_path)
                        if camera_prim and camera_prim.IsValid():
                            print(f"[PICK]    ✓ Camera exists and is valid")
                        else:
                            print(f"[PICK]    ⚠️ Camera path exists but prim not found/invalid")
                else:
                    print(f"[PICK]    ⚠️ No active viewport window")
                    
                # Also check viewport_api directly
                if hasattr(viewport_api, 'camera_path'):
                    print(f"[PICK]    Viewport API camera_path: {viewport_api.camera_path}")
            except Exception as e:
                print(f"[PICK]    ⚠️ Error getting viewport window: {e}")
                import traceback
                traceback.print_exc()
            
            # DIAGNOSTIC: Check geometry raycastability
            if stage:
                from pxr import UsdGeom
                
                print(f"[PICK] 🔍 Geometry diagnostic:")
                
                # Check the Cube wall first (user's test object)
                cube_prim = stage.GetPrimAtPath("/Cube")
                if cube_prim and cube_prim.IsValid():
                    from pxr import Usd, UsdGeom, Gf
                    cube_mesh = UsdGeom.Mesh(cube_prim)
                    has_points = cube_mesh.GetPointsAttr().HasValue()
                    
                    # Check visibility more thoroughly
                    imageable = UsdGeom.Imageable(cube_prim)
                    visibility_token = imageable.GetVisibilityAttr().Get() if imageable and imageable.GetVisibilityAttr().HasValue() else "inherited"
                    is_visible = visibility_token != UsdGeom.Tokens.invisible
                    
                    # Get Cube's world transform and bounds
                    bbox_cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), includedPurposes=[UsdGeom.Tokens.default_])
                    world_bound = bbox_cache.ComputeWorldBound(cube_prim)
                    # BBox3d needs ComputeAlignedBox() to get Range3d with GetMin/GetMax
                    cube_center = None
                    cube_size = None
                    if world_bound:
                        aligned_box = world_bound.ComputeAlignedBox()
                        if aligned_box:
                            min_point = aligned_box.GetMin()
                            max_point = aligned_box.GetMax()
                            cube_center = (min_point + max_point) * 0.5
                            cube_size = max_point - min_point
                    
                    # Get Cube's transform
                    xform = UsdGeom.Xformable(cube_prim)
                    transform = xform.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
                    cube_pos = transform.ExtractTranslation()
                    
                    print(f"[PICK]    ✓ Found test wall (Cube) at /Cube")
                    print(f"[PICK]       Has mesh data: {has_points}")
                    print(f"[PICK]       Visibility: {visibility_token} (visible: {is_visible})")
                    print(f"[PICK]       Type: {cube_prim.GetTypeName()}")
                    print(f"[PICK]       World position: ({cube_pos[0]:.2f}, {cube_pos[1]:.2f}, {cube_pos[2]:.2f})")
                    if cube_center and cube_size:
                        print(f"[PICK]       BBox center: ({cube_center[0]:.2f}, {cube_center[1]:.2f}, {cube_center[2]:.2f})")
                        print(f"[PICK]       BBox size: ({cube_size[0]:.2f}, {cube_size[1]:.2f}, {cube_size[2]:.2f})")
                        
                        # Check if ray should intersect Cube (simple distance check)
                        ray_to_cube = cube_center - Gf.Vec3d(p_near)
                        distance_to_cube = ray_to_cube.GetLength()
                        print(f"[PICK]       Distance from ray origin: {distance_to_cube:.2f}")
                    else:
                        print(f"[PICK]       ⚠️ Could not compute bounding box")
                    
                    # Ensure Cube is visible for raycasting
                    if not is_visible:
                        print(f"[PICK]       ⚠️ Cube is invisible - making it visible for raycasting")
                        try:
                            imageable.MakeVisible()
                            print(f"[PICK]       ✓ Made Cube visible")
                        except Exception as e:
                            print(f"[PICK]       ❌ Failed to make visible: {e}")
                else:
                    print(f"[PICK]    ❌ Test wall (Cube) not found at /Cube")
                
                # Search for terrain by traversing the stage
                def find_terrain_prim(prim, path=""):
                    """Recursively search for terrain prim"""
                    if not prim or not prim.IsValid():
                        return None
                    
                    current_path = f"{path}/{prim.GetName()}" if path else f"/{prim.GetName()}"
                    name = prim.GetName()
                    
                    # Check if this is the terrain
                    if "_0071_CU_DT_8km2_Terrain_Generation" in name or "Terrain" in name:
                        return current_path
                    
                    # Search children (limit depth to avoid infinite recursion)
                    if len(current_path.split("/")) < 10:  # Limit depth
                        for child in prim.GetChildren():
                            result = find_terrain_prim(child, current_path)
                            if result:
                                return result
                    return None
                
                # Try to find terrain by searching
                root_prim = stage.GetPrimAtPath("/")
                terrain_path = None
                if root_prim and root_prim.IsValid():
                    # Check main_scene first
                    main_scene = stage.GetPrimAtPath("/main_scene")
                    if main_scene and main_scene.IsValid():
                        terrain_path = find_terrain_prim(main_scene, "/main_scene")
                    if not terrain_path:
                        terrain_path = find_terrain_prim(root_prim, "")
                
                if terrain_path:
                    terrain_prim = stage.GetPrimAtPath(terrain_path)
                    if terrain_prim and terrain_prim.IsValid():
                        is_loaded = terrain_prim.IsLoaded()
                        has_payload = terrain_prim.HasPayload()
                        print(f"[PICK]    ✓ Found terrain at: {terrain_path}")
                        print(f"[PICK]       IsLoaded: {is_loaded}")
                        print(f"[PICK]       HasPayload: {has_payload}")
                        if has_payload and not is_loaded:
                            print(f"[PICK]       ⚠️ WARNING: Terrain has payload but it's NOT loaded!")
                            print(f"[PICK]       💡 Solution: Payloads need to be loaded for raycasting to work")
                            try:
                                terrain_prim.Load()
                                print(f"[PICK]       ✓ Attempted to load terrain payload")
                            except Exception as e:
                                print(f"[PICK]       ❌ Failed to load payload: {e}")
                else:
                    print(f"[PICK]    ⚠️ Could not find terrain by searching stage")
                
                # List some visible mesh prims for debugging
                mesh_count = 0
                def count_meshes(prim, max_depth=5, current_depth=0):
                    nonlocal mesh_count
                    if current_depth >= max_depth or not prim or not prim.IsValid():
                        return
                    if prim.IsA(UsdGeom.Mesh):
                        mesh_count += 1
                        if mesh_count <= 3:  # Only show first 3
                            path = str(prim.GetPath())
                            visibility = prim.GetAttribute("visibility").Get() if prim.GetAttribute("visibility").HasValue() else "inherited"
                            print(f"[PICK]       Mesh found: {path} (visibility: {visibility})")
                    for child in prim.GetChildren():
                        count_meshes(child, max_depth, current_depth + 1)
                
                print(f"[PICK]    Scanning for mesh geometry...")
                count_meshes(root_prim)
                print(f"[PICK]    Total meshes found: {mesh_count}")
            
            # Perform raycast if interface is available
            if not self._raycast_interface:
                print("[PICK] ❌ Raycast interface not available")
                self._send_pick_result(None)
                return
            
            # IMPORTANT: RTX raycast works on the render delegate (Hydra) scene, not the USD scene graph
            # We need to ensure the render delegate has synced before raycasting
            # Try to get all viewports to see which one is actually rendering
            try:
                import omni.kit.viewport.utility as vp_util
                # Try different methods to get viewports
                try:
                    all_viewports = vp_util.get_all_viewports()
                    print(f"[PICK] 🔍 Found {len(all_viewports)} viewport(s) total")
                    for i, vp in enumerate(all_viewports):
                        vp_api = vp.viewport_api if hasattr(vp, 'viewport_api') else vp
                        vp_camera = vp_api.camera_path if hasattr(vp_api, 'camera_path') else "unknown"
                        print(f"[PICK]    Viewport {i}: camera={vp_camera}, active={vp == viewport}")
                except AttributeError:
                    # get_all_viewports might not exist, try alternative
                    print(f"[PICK]    ⚠️ get_all_viewports() not available in this version")
            except Exception as e:
                print(f"[PICK]    ⚠️ Could not list all viewports: {e}")
            
            # Try PhysX scene query FIRST - works on physics colliders (more reliable)
            # PhysX queries work on physics geometry, including static colliders
            physx_hit_position = None
            physx_hit_normal = None
            try:
                import omni.physx
                from pxr import Gf
                try:
                    import carb._carb as _carb_c
                except Exception:
                    _carb_c = None
                
                # Get PhysX scene query interface
                try:
                    sqi = omni.physx.get_physx_scene_query_interface()
                    if sqi:
                        # Perform raycast using PhysX
                        # raycast_closest returns closest hit
                        if _carb_c is not None and hasattr(_carb_c, 'Float3'):
                            origin_f3 = _carb_c.Float3(float(p_near[0]), float(p_near[1]), float(p_near[2]))
                            dir_f3 = _carb_c.Float3(float(direction[0]), float(direction[1]), float(direction[2]))
                            hit_result = sqi.raycast_closest(origin_f3, dir_f3, float(1e6), bool(True))  # bothSides=True
                        else:
                            # Fallback: try tuples if Float3 is unavailable in this build
                            origin_f3 = (float(p_near[0]), float(p_near[1]), float(p_near[2]))
                            dir_f3 = (float(direction[0]), float(direction[1]), float(direction[2]))
                            hit_result = sqi.raycast_closest(origin_f3, dir_f3, float(1e6), bool(True))
                        
                        if hit_result and hit_result.get("hit", False):
                            # Extract hit position
                            hit_pos = hit_result.get("position")
                            if hit_pos:
                                try:
                                    # Try to extract as tuple/list
                                    if isinstance(hit_pos, (list, tuple)) and len(hit_pos) >= 3:
                                        physx_hit_position = (float(hit_pos[0]), float(hit_pos[1]), float(hit_pos[2]))
                                    elif hasattr(hit_pos, '__getitem__'):
                                        # Try accessing as array-like
                                        x = float(hit_pos[0]) if len(hit_pos) > 0 else 0.0
                                        y = float(hit_pos[1]) if len(hit_pos) > 1 else 0.0
                                        z = float(hit_pos[2]) if len(hit_pos) > 2 else 0.0
                                        physx_hit_position = (x, y, z)
                                except (IndexError, TypeError, ValueError):
                                    pass
                            
                            # Extract hit normal if available
                            hit_norm = hit_result.get("normal")
                            if hit_norm:
                                try:
                                    if isinstance(hit_norm, (list, tuple)) and len(hit_norm) >= 3:
                                        physx_hit_normal = (float(hit_norm[0]), float(hit_norm[1]), float(hit_norm[2]))
                                    elif hasattr(hit_norm, '__getitem__'):
                                        x = float(hit_norm[0]) if len(hit_norm) > 0 else 0.0
                                        y = float(hit_norm[1]) if len(hit_norm) > 1 else 0.0
                                        z = float(hit_norm[2]) if len(hit_norm) > 2 else 0.0
                                        physx_hit_normal = (x, y, z)
                                except (IndexError, TypeError, ValueError):
                                    pass
                            
                            if physx_hit_position:
                                print(f"[PICK] ✅ PhysX raycast hit at: ({physx_hit_position[0]:.2f}, {physx_hit_position[1]:.2f}, {physx_hit_position[2]:.2f})")
                except AttributeError as e:
                    print(f"[PICK]    ⚠️ PhysX scene query interface not available: {e}")
                except Exception as e:
                    print(f"[PICK]    ⚠️ PhysX raycast failed: {e}")
            except ImportError:
                print(f"[PICK]    ⚠️ omni.physx not available")
            except Exception as e:
                print(f"[PICK]    ⚠️ PhysX raycast error: {e}")
            
            # If PhysX found a hit, use it (most reliable)
            if physx_hit_position:
                world_pos = physx_hit_position
                item_path = self._create_marker_at_position(world_pos, physx_hit_normal)
                if item_path:
                    print(f"[PICK] ✅ Created marker sphere at: {item_path}")
                self._send_pick_result(world_pos)
                return
            
            # Fallback to RTX raycast if PhysX didn't work
            # RTX raycast queries the render delegate's acceleration structure
            import omni.kit.app as kit_app
            import time
            app = kit_app.get_app()
            
            # Ensure render delegate has processed geometry
            print(f"[PICK] 🔄 Trying RTX raycast (PhysX didn't find hit)...")
            try:
                # Multiple updates to ensure render delegate processes geometry
                for i in range(5):
                    app.update()
                time.sleep(0.05)
            except Exception as e:
                print(f"[PICK]    ⚠️ Could not update app: {e}")
            
            # RTX Raycast - Create and submit ray
            ray = rcq.Ray(
                origin=p_near,
                direction=direction,
                min_t=0.0,
                max_t=1e6  # Large max distance
            )
            
            # Perform raycast query
            seq_id = self._raycast_interface.add_raycast_sequence()
            try:
                self._raycast_interface.set_raycast_sequence_array_size(seq_id, 1)
                self._raycast_interface.submit_ray_to_raycast_sequence(seq_id, ray)
                
                # Poll for result - RTX raycast is asynchronous
                max_wait_time = 0.3  # 300ms timeout (reduced since PhysX is primary)
                poll_interval = 0.01  # 10ms polling interval
                start_time = time.time()
                result = None
                hit = None
                latest_ray = None
                
                # Poll until we get a result or timeout
                while time.time() - start_time < max_wait_time:
                    result, latest_ray, hit = self._raycast_interface.get_latest_result_from_raycast_sequence(seq_id)
                    if result == rcq.Result.SUCCESS:
                        break
                    time.sleep(poll_interval)
                
                # Log detailed result information
                result_str = str(result) if result else "None"
                print(f"[PICK] 🔍 Raycast result: {result_str}")
                if hit:
                    hit_valid = hit.valid if hasattr(hit, 'valid') else "N/A"
                    print(f"[PICK]    Hit valid: {hit_valid}")
                    if hasattr(hit, 'hit_position'):
                        print(f"[PICK]    Hit position: {hit.hit_position}")
                    if hasattr(hit, 'get_target_usd_path'):
                        try:
                            hit_path = hit.get_target_usd_path()
                            print(f"[PICK]    Hit object: {hit_path}")
                        except:
                            pass
                
                # Check result
                # Result.SUCCESS means the query completed successfully
                # hit.valid == True means the ray actually hit geometry
                # hit.valid == False means the ray completed but didn't hit anything (ray went into empty space)
                
                if result == rcq.Result.SUCCESS and hit and hit.valid:
                    hit_position = hit.hit_position  # (x, y, z) tuple in world space
                    hit_normal = hit.normal if hasattr(hit, 'normal') else None
                    hit_path = hit.get_target_usd_path() if hasattr(hit, 'get_target_usd_path') else None
                    
                    world_pos = (hit_position[0], hit_position[1], hit_position[2])
                    
                    print(f"[PICK] ✅ Hit at world coordinates: ({world_pos[0]:.3f}, {world_pos[1]:.3f}, {world_pos[2]:.3f})")
                    if hit_path:
                        print(f"[PICK] ✅ Hit object: {hit_path}")
                    if hit_normal:
                        print(f"[PICK] ✅ Hit normal: ({hit_normal[0]:.3f}, {hit_normal[1]:.3f}, {hit_normal[2]:.3f})")
                    
                    # Always create a marker sphere at the clicked location
                    item_path = self._create_marker_at_position(world_pos, hit_normal)
                    if item_path:
                        print(f"[PICK] ✅ Created marker sphere at: {item_path}")
                    
                    self._send_pick_result(world_pos)
                else:
                    result_str = str(result) if result else "None"
                    valid_str = hit.valid if hit and hasattr(hit, 'valid') else "N/A"
                    
                    # Explain what the values mean
                    if result == rcq.Result.SUCCESS and hit and not hit.valid:
                        print(f"[PICK] ❌ Raycast completed but no geometry hit")
                        print(f"[PICK]    Ray origin: ({p_near[0]:.3f}, {p_near[1]:.3f}, {p_near[2]:.3f})")
                        print(f"[PICK]    Ray direction: ({direction[0]:.3f}, {direction[1]:.3f}, {direction[2]:.3f})")
                        print(f"[PICK]    This means the ray went into empty space (no geometry in its path)")
                        print(f"[PICK]    Possible reasons:")
                        print(f"[PICK]      1. Geometry payloads not loaded (terrain uses payloads)")
                        print(f"[PICK]      2. Geometry not visible in render scene")
                        print(f"[PICK]      3. Wrong viewport (not the one rendering the scene)")
                        print(f"[PICK]      4. Instanced geometry not yet populated by Hydra")
                    else:
                        print(f"[PICK] ❌ No hit found - result: {result_str}, hit.valid: {valid_str}")
                    
                    self._send_pick_result(None)
            finally:
                # Clean up raycast sequence
                try:
                    self._raycast_interface.remove_raycast_sequence(seq_id)
                except Exception:
                    pass
                    
        except Exception as e:
            print(f"[PICK] ❌ Error handling pick request: {e}")
            import traceback
            traceback.print_exc()
            self._send_pick_result(None)
    
    def _create_marker_at_position(self, world_pos, normal=None):
        """
        Create a small marker/sphere at the clicked position.
        
        Args:
            world_pos: Tuple of (x, y, z) world coordinates
            normal: Optional surface normal tuple (x, y, z) for orientation
        
        Returns:
            str: Path to created marker prim, or None if failed
        """
        try:
            import omni.usd
            from pxr import UsdGeom, Gf, Usd
            import omni.kit.commands
            
            stage = omni.usd.get_context().get_stage()
            if not stage:
                print("[PICK] ❌ No stage available for creating marker")
                return None
            
            # Create a unique name for the marker
            import time
            marker_name = f"ClickMarker_{int(time.time() * 1000)}"
            marker_path = f"/ClickMarkers/{marker_name}"
            
            # Create parent Xform if it doesn't exist
            markers_parent = stage.GetPrimAtPath("/ClickMarkers")
            if not markers_parent or not markers_parent.IsValid():
                UsdGeom.Xform.Define(stage, "/ClickMarkers")
                # Make sure parent is visible
                parent_prim = stage.GetPrimAtPath("/ClickMarkers")
                if parent_prim:
                    imageable = UsdGeom.Imageable(parent_prim)
                    imageable.MakeVisible()
            
            # Create a small sphere at the clicked position
            # Using direct USD API for more reliable creation
            try:
                # Define a cube prim
                cube = UsdGeom.Cube.Define(stage, marker_path)
                if not cube:
                    raise Exception("Failed to define cube")

                # Set cube size (100 cm ~ 1m cube)
                cube.GetSizeAttr().Set(100.0)

                # Get the xformable and set position
                xform = UsdGeom.Xformable(cube)
                
                # Clear any existing transform ops and add a translate op
                xform.ClearXformOpOrder()
                translate_op = xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
                translate_op.Set(Gf.Vec3d(world_pos[0], world_pos[1], world_pos[2]))
                
                # Ensure the marker is visible
                imageable = UsdGeom.Imageable(cube)
                imageable.MakeVisible()
                
                # Add a PhysX/Physics collider so PhysX raycasts can hit the cube
                try:
                    from pxr import UsdPhysics
                    prim = stage.GetPrimAtPath(marker_path)
                    if prim and prim.IsValid():
                        UsdPhysics.CollisionAPI.Apply(prim)
                except Exception as _collider_e:
                    # Non-fatal: marker will still be visible even without collider
                    pass
                
                print(f"[PICK] ✅ Created marker cube at {marker_path}")
                print(f"[PICK]    Position: ({world_pos[0]:.2f}, {world_pos[1]:.2f}, {world_pos[2]:.2f})")
                print(f"[PICK]    Size: 100.0 cm")
                return marker_path
                    
            except Exception as e:
                print(f"[PICK] ❌ Error creating marker cube: {e}")
                import traceback
                traceback.print_exc()
                return None
                    
        except Exception as e:
            print(f"[PICK] ❌ Error creating marker: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _send_pick_result(self, world_pos):
        """
        Send pick result back to web viewer via outbound bridge.
        
        Args:
            world_pos: Tuple of (x, y, z) world coordinates, or None if no hit
        """
        try:
            import carb.eventdispatcher
            ed = carb.eventdispatcher.get_eventdispatcher()
            
            if world_pos:
                payload = {
                    "world": {
                        "x": world_pos[0],
                        "y": world_pos[1],
                        "z": world_pos[2]
                    }
                }
            else:
                payload = {"world": None}
            
            # Send via outbound bridge (same mechanism as other messages)
            wrapper = {
                "event_type": "pickResult",
                "payload": payload
            }
            
            # Dispatch via Events 2.0 (will be forwarded to WebRTC by outbound bridge)
            ed.dispatch_event("pickResult", payload=payload)
            print(f"[PICK] 📤 Sent pick result: {payload}")
            
        except Exception as e:
            print(f"[PICK] ❌ Error sending pick result: {e}")
            import traceback
            traceback.print_exc()

    # Provide jump() so ModernMovementController can call it even when NVIDIA controls are active
    def jump(self):
        """
        Trigger jump action using the same method as Composer.
        Uses CharacterController's control_state to set the "up" input action.
        This is the ONLY method - no fallbacks, as this is how Composer does it.
        """
        character_controller = getattr(self, '_nv_character_controller', None)
        if not character_controller:
            print("[JUMP] ❌ CharacterController instance not available")
            return False
        
        # Ensure gravity is enabled (required for jump to work)
        cct = getattr(self, '_nv_cct_interface', None)
        cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
        if cct:
            try:
                if hasattr(cct, 'enable_gravity'):
                    cct.enable_gravity(str(cct_path))
            except Exception as e:
                print(f"[JUMP] ⚠️ Could not enable gravity: {e}")
        
        # Use control_state - this is how Composer handles jump (space bar -> "up" action)
        try:
            # Try to get control_state - it might need setup_controls() to be called first
            control_state = getattr(character_controller, 'control_state', None)
            
            # If control_state is None, try calling setup_controls() to initialize it
            if control_state is None:
                print("[JUMP] ⚠️ control_state is None, attempting to initialize via setup_controls()...")
                if hasattr(character_controller, 'setup_controls'):
                    try:
                        # setup_controls() requires a speed parameter (cm/s)
                        character_controller.setup_controls(500.0)  # Default movement speed in cm/s
                        # Try getting control_state again after setup
                        control_state = getattr(character_controller, 'control_state', None)
                        if control_state is None:
                            print("[JUMP] ❌ control_state still None after setup_controls()")
                            return False
                        print("[JUMP] ✓ control_state initialized via setup_controls()")
                    except Exception as e:
                        print(f"[JUMP] ❌ setup_controls() failed: {e}")
                        return False
                else:
                    print("[JUMP] ❌ CharacterController has no setup_controls() method")
                    return False
            
            # Set the "up" action to True - this triggers jump in Composer
            # The action_callbacks dict has 'CctMoveUp' which is the callback for jump
            # Call it directly - this is how Composer does it
            if hasattr(control_state, 'action_callbacks'):
                action_callbacks = control_state.action_callbacks
                
                # Call the 'CctMoveUp' callback directly (this is how Composer does it)
                # The callback is a partial that needs an 'evt' parameter (keyboard event)
                if isinstance(action_callbacks, dict) and 'CctMoveUp' in action_callbacks:
                    try:
                        callback = action_callbacks['CctMoveUp']
                        if callable(callback):
                            # Create a dummy keyboard event for the callback
                            # The callback expects an event similar to carb.input.KeyboardEvent
                            # It checks evt.flags & BUTTON_FLAG_PRESSED or evt.flags & BUTTON_FLAG_DOWN
                            import carb.input as ci
                            class DummyKeyboardEvent:
                                def __init__(self):
                                    # Set type to KEY_PRESS to simulate a key press
                                    self.type = ci.KeyboardEventType.KEY_PRESS
                                    self.input = ci.KeyboardInput.SPACE
                                    # Set flags to indicate the button is pressed
                                    self.flags = ci.BUTTON_FLAG_PRESSED
                                    # Set value to 1.0 for button press (0.0 for release)
                                    self.value = 1.0
                            
                            evt = DummyKeyboardEvent()
                            callback(evt)  # Call with dummy event - the partial already has ControlAction.UP and value 1
                            
                            # Schedule reset on next frame to prevent continuous jumping
                            # We need to reset the input value after the physics system processes the jump
                            # Store a flag to reset on next update
                            if not hasattr(self, '_reset_jump_next_frame'):
                                self._reset_jump_next_frame = False
                            
                            self._reset_jump_next_frame = True
                            self._jump_control_state = control_state  # Store reference for reset
                            
                            return True
                    except Exception as e:
                        print(f"[JUMP] ❌ action_callbacks['CctMoveUp'](evt) failed: {e}")
                        import traceback
                        traceback.print_exc()
                        return False
            
            print(f"[JUMP] ❌ Could not find 'CctMoveUp' in action_callbacks")
            if hasattr(control_state, 'action_callbacks'):
                print(f"[JUMP] 💡 Available action_callbacks keys: {list(control_state.action_callbacks.keys()) if isinstance(control_state.action_callbacks, dict) else 'N/A'}")
            return False
                
        except Exception as e:
            print(f"[JUMP] ❌ Error setting control_state.up: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _teleport_to(self, x: float, y: float, z: float):
        try:
            cct = getattr(self, '_nv_cct_interface', None)
            cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
            if not cct:
                print("[AI] No CCT interface available; cannot teleport")
                return False
            # Try several API variants
            for method in ("teleport", "set_position", "warp"):
                if hasattr(cct, method):
                    try:
                        getattr(cct, method)(str(cct_path), float(x), float(y), float(z))
                        return True
                    except Exception:
                        pass
            print("[AI] Teleport APIs not available on CCT")
            return False
        except Exception as e:
            print(f"[AI] Teleport failure: {e}")
            return False

    def _drive_cct_move_with_local_input(self, dt: float, movement_state: dict):
        """Drive CCT movement using control_state.inputs (Composer method) when CharacterController is active.
        Falls back to set_move if CharacterController is not available.
        Note: Jump is handled separately via jump() method when space bar is pressed."""
        character_controller = getattr(self, '_nv_character_controller', None)
        
        # If CharacterController is available, use control_state.inputs (Composer method)
        if character_controller:
            try:
                control_state = getattr(character_controller, 'control_state', None)
                if control_state and hasattr(control_state, 'inputs'):
                    from omni.physxcct.scripts.utils import ControlAction
                    
                    # Set movement inputs using ControlAction enum values
                    # Use separate actions: BACKWARD = 2, FORWARD = 1, LEFT = 4, RIGHT = 3
                    if isinstance(control_state.inputs, (list, dict)):
                        # Helper function to set input value
                        def set_input(action, value):
                            if isinstance(control_state.inputs, list):
                                # Ensure list is long enough (list is 0-indexed, so need length > action)
                                while len(control_state.inputs) <= action:
                                    control_state.inputs.append(0.0)
                                control_state.inputs[action] = value
                            elif isinstance(control_state.inputs, dict):
                                control_state.inputs[action] = value
                        
                        # Forward/Backward - use FORWARD with positive/negative values
                        # W = FORWARD = 1.0, S = FORWARD = -1.0 (backward)
                        forward_value = 0.0
                        if movement_state.get('W', False):
                            forward_value = 1.0
                        elif movement_state.get('S', False):
                            forward_value = -1.0  # Negative FORWARD = backward
                        
                        set_input(ControlAction.FORWARD, forward_value)
                        # Reset BACKWARD to 0 (use only FORWARD with negative for backward)
                        set_input(ControlAction.BACKWARD, 0.0)
                        
                        # Left/Right (strafe) - use RIGHT with positive/negative values
                        # D = RIGHT = 1.0, A = RIGHT = -1.0 (left)
                        right_value = 0.0
                        if movement_state.get('D', False):
                            right_value = 1.0
                        elif movement_state.get('A', False):
                            right_value = -1.0  # Negative RIGHT = left
                        
                        set_input(ControlAction.RIGHT, right_value)
                        # Reset LEFT to 0 (use only RIGHT with negative for left)
                        set_input(ControlAction.LEFT, 0.0)
                    
                    return  # Successfully set control_state inputs
            except Exception as e:
                # If control_state fails, fall back to set_move
                print(f"[MOVEMENT] ⚠️ control_state.inputs failed, falling back to set_move: {e}")
        
        # Fallback: use direct set_move if CharacterController is not available
        cct = getattr(self, '_nv_cct_interface', None)
        cct_path = getattr(self, '_player_character_path', "/PlayerCharacter")
        if not cct:
            return
        
        # Local-space move: X forward/back, Y strafe, Z=0
        move_local = [0.0, 0.0, 0.0]
        base_move_speed = 500.0  # cm/s base speed
        move_speed = base_move_speed * getattr(self, '_movement_speed_multiplier', 1.0)  # Apply speed multiplier
        if movement_state.get('W', False):
            move_local[0] += 1.0
        if movement_state.get('S', False):
            move_local[0] -= 1.0
        if movement_state.get('A', False):
            move_local[1] -= 1.0
        if movement_state.get('D', False):
            move_local[1] += 1.0
        if any(move_local):
            mag = (move_local[0]**2 + move_local[1]**2 + move_local[2]**2) ** 0.5
            move_local[0] = (move_local[0] / mag) * move_speed * dt
            move_local[1] = (move_local[1] / mag) * move_speed * dt
            move_local[2] = 0.0
        else:
            move_local = [0.0, 0.0, 0.0]
        try:
            try:
                import carb._carb as carb_carb
                move_vec = carb_carb.Float3(move_local[0], move_local[1], move_local[2])
            except Exception:
                move_vec = (move_local[0], move_local[1], move_local[2])
            if hasattr(cct, 'set_move'):
                cct.set_move(str(cct_path), move_vec)
        except Exception:
            pass
