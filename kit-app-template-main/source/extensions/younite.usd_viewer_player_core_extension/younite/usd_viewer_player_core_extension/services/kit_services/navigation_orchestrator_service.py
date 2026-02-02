import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple


@dataclass
class NavigationState:
    # Manual input mode (WASD/joystick are handled by ModernMovementController).
    movement_mode: str = "wasd"  # "wasd" | "mobileJoystick" | "pointClick" | "disabled"

    # Navigation/path planning
    navigation_enabled: bool = True
    draw_path: bool = True

    # Auto-move (player): placeholder only (implemented later)
    auto_move: bool = False

    # Target / references
    route_id: str = "player"
    startpoint_path: Optional[str] = None
    endpoint_path: Optional[str] = None
    start_pos: Optional[Tuple[float, float, float]] = None
    end_pos: Optional[Tuple[float, float, float]] = None

    # Optional costs
    camera_area_costs: Optional[Dict[str, float]] = None

    # Diagnostics
    last_updated_ms: int = field(default_factory=lambda: int(time.time() * 1000))


class NavigationOrchestratorService:
    """
    PlayerCore-owned orchestrator that merges UI/device state into:
    - manual input enable/disable
    - navmesh route calculation/visualization requests (routeId-scoped)
    - (later) player auto-move for point&click

    It is readiness-gated: it will not act until PlayerCore reports ready.
    """

    def __init__(self, *, movement_controller=None, settings=None):
        self._movement_controller = movement_controller
        self._settings = settings
        self._subs = []
        self._player_ready = False
        self._state = NavigationState()
        self._last_waypoints: Dict[str, Any] = {}

    def start(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                try:
                    self._subs.append(
                        ed.observe_event(
                            observer_name=f"younite.usd_viewer_player_core_extension/{name}",
                            event_name=name,
                            on_event=handler,
                            order=0,
                        )
                    )
                except Exception:
                    pass

            def _on_player_ready(evt):
                _payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._player_ready = bool(_payload.get("success", True))
                self._apply_state()

            def _on_nav_state_set(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._merge_state_from_payload(payload)
                self._apply_state()

            def _on_pick_response(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                intent = str(payload.get("intent") or "")
                if intent != "navigation.pointClick":
                    return
                hit = payload.get("hit") or {}
                world = hit.get("world") if isinstance(hit, dict) else None
                if not (isinstance(world, dict) and world):
                    return
                try:
                    self._state.end_pos = (float(world.get("x")), float(world.get("y")), float(world.get("z")))
                    self._state.endpoint_path = None
                    self._state.last_updated_ms = int(time.time() * 1000)
                except Exception:
                    return
                self._apply_state()

            def _on_waypoints(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                rid = str(payload.get("routeId") or "")
                if not rid:
                    return
                self._last_waypoints[rid] = payload

            _observe("younite.player.ready", _on_player_ready)
            _observe("navigationStateSet", _on_nav_state_set)
            # Option A picking response
            _observe("younite.pick.response", _on_pick_response)
            # Consume navmesh outputs (for future auto-move)
            _observe("navmeshRouteWaypoints", _on_waypoints)
        except Exception as e:
            print(f"[player_core] navigation orchestrator start failed: {e}")

    def stop(self) -> None:
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []

    def _merge_state_from_payload(self, payload: Dict[str, Any]) -> None:
        s = self._state
        try:
            if "movementMode" in payload:
                s.movement_mode = str(payload.get("movementMode") or s.movement_mode)
            if "navigationEnabled" in payload:
                s.navigation_enabled = bool(payload.get("navigationEnabled"))
            if "drawPath" in payload:
                s.draw_path = bool(payload.get("drawPath"))
            if "autoMove" in payload:
                s.auto_move = bool(payload.get("autoMove"))
            if "routeId" in payload:
                rid = str(payload.get("routeId") or "").strip()
                if rid:
                    s.route_id = rid

            # Target
            if "startpointPath" in payload:
                s.startpoint_path = str(payload.get("startpointPath") or "") or None
            if "endpointPath" in payload:
                s.endpoint_path = str(payload.get("endpointPath") or "") or None

            # World positions (arrays or dicts)
            def _parse_vec3(v):
                if isinstance(v, (list, tuple)) and len(v) >= 3:
                    return (float(v[0]), float(v[1]), float(v[2]))
                if isinstance(v, dict):
                    x = v.get("x", v.get("X"))
                    y = v.get("y", v.get("Y"))
                    z = v.get("z", v.get("Z"))
                    if x is not None and y is not None and z is not None:
                        return (float(x), float(y), float(z))
                return None

            if "startPos" in payload:
                s.start_pos = _parse_vec3(payload.get("startPos"))
            if "endPos" in payload:
                s.end_pos = _parse_vec3(payload.get("endPos"))

            if "cameraAreaCosts" in payload and isinstance(payload.get("cameraAreaCosts"), dict):
                s.camera_area_costs = dict(payload.get("cameraAreaCosts") or {})

            # Enforce: player autoMove is only meaningful in pointClick mode.
            if s.movement_mode != "pointClick":
                s.auto_move = False

            s.last_updated_ms = int(time.time() * 1000)
        except Exception:
            pass

    def _apply_state(self) -> None:
        # Readiness gating: do nothing until player is initialized.
        if not self._player_ready:
            return

        # Manual input enable/disable
        try:
            if self._movement_controller and hasattr(self._movement_controller, "set_input_enabled"):
                self._movement_controller.set_input_enabled(self._state.movement_mode != "disabled")
        except Exception:
            pass

        # Placeholder: auto-move not implemented yet.
        if self._state.auto_move and self._state.movement_mode == "pointClick":
            try:
                from younite.messaging_core_extension.message_utils import dispatch_to_events2
                dispatch_to_events2(
                    "navigationAutoMoveStatus",
                    {"active": False, "reason": "not_implemented", "routeId": self._state.route_id},
                )
            except Exception:
                pass

        # Dispatch route calculation (or stop) based on state.
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            rid = self._state.route_id or "player"

            if not self._state.navigation_enabled:
                dispatch_to_events2("navmeshRouteStop", {"routeId": rid})
                return

            start_ref = None
            if self._state.start_pos is not None:
                start_ref = self._state.start_pos
            elif self._state.startpoint_path:
                start_ref = self._state.startpoint_path
            else:
                start_ref = "/World/PlayerCharacter"

            end_ref = None
            if self._state.end_pos is not None:
                end_ref = self._state.end_pos
            elif self._state.endpoint_path:
                end_ref = self._state.endpoint_path

            # No endpoint yet: do nothing (keep current route if any).
            if end_ref is None:
                return

            # Point & click targets are typically static world positions.
            # We do NOT want periodic recalculation for that use-case.
            enable_periodic_recalc = True
            if self._state.movement_mode == "pointClick":
                enable_periodic_recalc = False
            if isinstance(end_ref, tuple):
                enable_periodic_recalc = False

            payload: Dict[str, Any] = {
                "routeId": rid,
                "drawPath": bool(self._state.draw_path),
                "enablePeriodicRecalc": bool(enable_periodic_recalc),
                "startUseGround": True,
            }
            if isinstance(start_ref, tuple):
                payload["startPos"] = [start_ref[0], start_ref[1], start_ref[2]]
            else:
                payload["startpointPath"] = str(start_ref)

            if isinstance(end_ref, tuple):
                payload["endPos"] = [end_ref[0], end_ref[1], end_ref[2]]
            else:
                payload["endpointPath"] = str(end_ref)

            if isinstance(self._state.camera_area_costs, dict):
                payload["cameraAreaCosts"] = dict(self._state.camera_area_costs)

            dispatch_to_events2("navmeshRouteCalculate", payload)
        except Exception:
            pass

