"""Bird-eye pin service — Events 2.0 wiring and pick / teleport / dismiss flow."""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from .constants import FALLBACK_PINNED_LOCATION_TITLE, MAX_MAGNET_SNAP_XZ_CM
from .labels import spawn_point_label, waypoint_label
from .magnets import nearest_magnet_with_xz_dist2
from .osm import BirdEyePinOsmSnap
from .projector import clear_pin_overlay_state, push_pin_marker
from .reverse_geocode import reverse_geocode_street_label
from .sheet import dispatch_pin_error, dispatch_pin_sheet


class BirdEyePinService:
    """Subscribes to pick / teleport / dismiss; delegates magnets and OSM to helpers."""

    def __init__(self, *, mode_cache: Any, route_projector: Any = None):
        self._mode_cache = mode_cache
        self._route_projector = route_projector
        self._subs: List[Any] = []
        self._osm = BirdEyePinOsmSnap(mode_cache)

    def start(self) -> None:
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import register_outbound_events

            register_outbound_events(["birdEyePinSheet", "birdEyePinError"])

            ed = carb.eventdispatcher.get_eventdispatcher()

            for evt_name in ("younite.pick.result", "pinTeleport", "birdEyePinDismiss"):
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(evt_name), evt_name
                    )
                except Exception:
                    pass

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/bird_eye_pin_service/pick_result",
                    event_name="younite.pick.result",
                    on_event=self._on_pick_result,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/bird_eye_pin_service/pin_teleport",
                    event_name="pinTeleport",
                    on_event=self._on_pin_teleport,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/bird_eye_pin_service/pin_dismiss",
                    event_name="birdEyePinDismiss",
                    on_event=self._on_pin_dismiss,
                    order=0,
                )
            )
        except Exception as e:
            print(f"[bird_eye_pin] subscribe failed: {e}")

    def stop(self) -> None:
        self._subs.clear()

    def _on_pin_dismiss(self, _evt) -> None:
        clear_pin_overlay_state(self._route_projector)

    def _on_pin_teleport(self, evt) -> None:
        try:
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
                payload_truthy,
            )

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            try:
                x = float(payload.get("x"))
                y = float(payload.get("y"))
                z = float(payload.get("z"))
            except (TypeError, ValueError):
                print("[bird_eye_pin] pinTeleport: invalid coordinates")
                return

            try:
                from younite.usd_viewer_stage_core_extension.services.core_services.geo_coordinate_service import (
                    GeoCoordinateService,
                )
                from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

                snap_to_ground = payload_truthy(payload, "snapToGround")
                x, y, z = GeoCoordinateService.resolve_pin_teleport_xyz(
                    x, y, z, snap_to_ground=snap_to_ground
                )

                restore_fp_view = payload_truthy(payload, "restoreFpView")
                world_body_yaw_deg = None
                if not restore_fp_view:
                    try:
                        yaw_raw = payload.get("worldBodyYawDeg")
                        if yaw_raw is not None:
                            world_body_yaw_deg = float(yaw_raw)
                    except (TypeError, ValueError):
                        world_body_yaw_deg = None

                tp = get_teleport_service()
                if not tp:
                    print("[bird_eye_pin] pinTeleport: TeleportService unavailable")
                    return
                import omni.usd
                from contextlib import nullcontext

                from younite.navmesh_route_extension.services.kit_services.coin_teleport_guard import (
                    suppress_coins_for_teleport,
                )

                stage = omni.usd.get_context().get_stage()
                coin_guard = suppress_coins_for_teleport(stage) if stage else nullcontext()
                with coin_guard:
                    ok = tp.teleport_to_coordinates(
                        x,
                        y,
                        z,
                        world_body_yaw_deg=world_body_yaw_deg,
                    )
                    if ok and restore_fp_view:
                        def _rot(key: str, default: float = 0.0) -> float:
                            try:
                                v = payload.get(key)
                                return float(v) if v is not None else default
                            except (TypeError, ValueError):
                                return default

                        tp.restore_first_person_view_rotation(
                            body_rot_x=_rot("bodyRotX"),
                            body_rot_y=_rot("bodyRotY"),
                            body_rot_z=_rot("bodyRotZ"),
                            cam_rot_x=_rot("camRotX"),
                            cam_rot_y=_rot("camRotY"),
                        )
                if not ok:
                    print("[bird_eye_pin] pinTeleport: teleport_to_coordinates returned False")
            except Exception as e:
                print(f"[bird_eye_pin] pinTeleport failed: {e}")
        except Exception as e:
            print(f"[bird_eye_pin] pinTeleport handler crashed: {e}")

    def _on_pick_result(self, evt) -> None:
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            if str(payload.get("intent") or "") != "birdEyePin":
                return

            hit = payload.get("hit")
            if not isinstance(hit, dict):
                dispatch_pin_error("No 3D hit under that click.")
                return

            world = hit.get("world") or {}
            try:
                x = float(world.get("x"))
                y = float(world.get("y"))
                z = float(world.get("z"))
            except (TypeError, ValueError):
                dispatch_pin_error("Pick returned an invalid world position.")
                return

            click_world = (x, y, z)
            clear_pin_overlay_state(self._route_projector)

            found = nearest_magnet_with_xz_dist2(click_world)
            max_r2 = MAX_MAGNET_SNAP_XZ_CM * MAX_MAGNET_SNAP_XZ_CM
            if found is not None:
                name, pos, is_spawn, xz_d2 = found
                if xz_d2 <= max_r2:
                    self._emit_magnet_pin(name, pos, is_spawn)
                else:
                    self._handle_outside(click_world)
            else:
                self._handle_outside(click_world)
        except Exception as e:
            print(f"[bird_eye_pin] pick result handler failed: {e}")
            dispatch_pin_error("Pin service failed while handling the click.")

    def _emit_magnet_pin(
        self,
        name: str,
        pos: Tuple[float, float, float],
        is_spawn: bool,
    ) -> None:
        title = spawn_point_label(name) if is_spawn else waypoint_label(name)
        spawn_point = name if is_spawn else ""
        push_pin_marker(self._route_projector, pos)
        dispatch_pin_sheet(
            world=pos,
            title=title,
            spawn_point=spawn_point,
            magnet_name=name,
            is_inside=True,
        )

    def _handle_outside(self, click_world: Tuple[float, float, float]) -> None:
        snapped: Optional[Tuple[float, float, float]] = self._osm.snap_click(click_world)
        if snapped is None:
            dispatch_pin_error(
                "OSM road network unavailable — outside-NavMesh pinning is offline.",
            )
            return

        location_name = self._street_label_for_pin(snapped)
        push_pin_marker(self._route_projector, snapped)
        dispatch_pin_sheet(
            world=snapped,
            title=location_name or FALLBACK_PINNED_LOCATION_TITLE,
            spawn_point="",
            magnet_name="",
            is_inside=False,
            location_name=location_name,
        )

    @staticmethod
    def _street_label_for_pin(world: Tuple[float, float, float]) -> str:
        try:
            return reverse_geocode_street_label(world) or ""
        except Exception as e:
            print(f"[bird_eye_pin] reverse geocode failed: {e}")
            return ""
