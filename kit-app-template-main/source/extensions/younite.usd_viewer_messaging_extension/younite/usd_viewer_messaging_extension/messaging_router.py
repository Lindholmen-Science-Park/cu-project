import carb
import carb.eventdispatcher


class MessagingRouter:
    """Central Events 2.0 router that dispatches incoming app messages to services.

    This keeps message wiring out of controllers/managers and centralizes all
    event subscriptions and handler mapping in one place.
    """

    def __init__(self, *, fog_service=None, camera_service=None, weather_service=None, stage_manager=None):
        self._subscriptions = []
        self._fog_service = fog_service
        self._camera_service = camera_service
        self._weather_service = weather_service
        self._stage_manager = stage_manager

        self._subscribe_events()

    def _subscribe_events(self):
        ed = carb.eventdispatcher.get_eventdispatcher()

        # Map event names to local dispatch methods
        handlers = {
            "getChildrenRequest": self._on_get_children,
            "fogControlRequest": self._on_fog_control,
            "physicsControlRequest": self._on_physics_control,
            "cameraViewSwitchRequest": self._on_camera_view_switch,
            "resetStage": self._on_reset_camera,
            "ui_interaction": self._on_ui_interaction,
            # Keep movement-related events registered for completeness (no-ops today)
            "movement": self._on_movement_command,
            "mouseLook": self._on_mouse_look_command,
            "teleportConfirmation": self._on_teleport_confirmation,
            "movementSpeedChange": self._on_movement_speed_change,
            # Optional weather updates from frontend (if present)
            "weatherUpdate": self._on_weather_update,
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
            enabled = bool(event.payload.get("enabled", True))
            intensity = float(event.payload.get("intensity", 1.0))
            # Prefer simple fog when available; fall back to RTX fog underneath
            self._fog_service.set_fog(enabled=enabled, intensity=intensity, mode="auto")
        except Exception as e:
            carb.log_error(f"Fog control error: {e}")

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

    def _on_physics_control(self, event: carb.events.IEvent):
        try:
            action = event.payload.get("action", "start")
            # Defer to the existing physics bridge handler
            from younite.physics_controller_extension.physics_handler import handle_physics_request
            ok = handle_physics_request(action)
            # Send response for UI feedback
            ed = carb.eventdispatcher.get_eventdispatcher()
            payload = {"result": "success" if ok else "error", "message": f"Physics {action} {'successful' if ok else 'failed'}"}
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

    # The following are present for completeness; currently no-ops
    def _on_movement_command(self, event: carb.events.IEvent):
        try:
            carb.log_info(f"Movement command received: {event.payload}")
        except Exception:
            pass

    def _on_mouse_look_command(self, event: carb.events.IEvent):
        try:
            carb.log_info(f"Mouse look command received: {event.payload}")
        except Exception:
            pass

    def _on_teleport_confirmation(self, event: carb.events.IEvent):
        try:
            carb.log_info(f"Teleport confirmation received: {event.payload}")
        except Exception:
            pass

    def _on_ui_interaction(self, event: carb.events.IEvent):
        try:
            carb.log_info(f"UI interaction received: {event.payload}")
        except Exception:
            pass

    def _on_movement_speed_change(self, event: carb.events.IEvent):
        try:
            carb.log_info(f"Movement speed changed: {event.payload}")
        except Exception:
            pass

    def on_shutdown(self):
        for sub in self._subscriptions:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subscriptions.clear()


