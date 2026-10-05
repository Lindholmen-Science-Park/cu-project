"""Routes viewport pick responses to registered clickables.

``younite.picking_extension`` emits PhysX raycast hits on ``younite.pick.response``.
This router walks the hit prim path (e.g. CMS placement ``…/Collider`` → placement)
and runs approach / onClick actions. Proximity near-cull blocks clicks on anchors
that are too close.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from ... import usd_helpers

NAV_REQUEST_EVENT = "younite.navigation.requestPoint"
OSM_ROUTE_OVERLAY_CLICK_EVENT = "younite.osm_route_overlay.click"

OSM_ROUTE_OVERLAY_PRIM_PREFIX = "/World/OsmRouteDevOverlay"


class ClickRouter:
    """Translate pick hits into click actions or approach-then-act sequences."""

    def __init__(
        self,
        *,
        action_handler,
        approach_service,
        marker_service,
        rotation_service,
        get_player_pos: Callable[[], Optional[tuple]],
        get_click_points_by_path: Callable[[], dict],
        get_meters_per_unit: Callable[[], float],
        is_anchor_pickable: Optional[Callable[[str], bool]] = None,
    ):
        self._actions = action_handler
        self._approach = approach_service
        self._marker = marker_service
        self._rotation = rotation_service
        self._get_player_pos = get_player_pos
        self._get_click_points_by_path = get_click_points_by_path
        self._get_mpu = get_meters_per_unit
        self._is_anchor_pickable = is_anchor_pickable or (lambda _path: True)

    @staticmethod
    def _extract_world_coord(hit: dict) -> Optional[Tuple[float, float, float]]:
        w = hit.get("world") if isinstance(hit, dict) else None
        if isinstance(w, dict):
            try:
                return (float(w.get("x", 0)), float(w.get("y", 0)), float(w.get("z", 0)))
            except Exception:
                pass
        return None

    @staticmethod
    def _try_navigation_graph_pick(payload: dict, hit: dict) -> bool:
        """Node Planner open — ray hits drawn sphere: select / connect / move; Create or Move on ground."""
        try:
            from younite.navmesh_dev_overlays_extension.services.navigation_graph_overlay_service import (
                get_navigation_graph_overlay,
            )
            from younite.navmesh_dev_overlays_extension.services.navigation_graph_service import (
                get_navigation_graph_service,
            )

            overlay = get_navigation_graph_overlay()
            if not overlay.is_feature_enabled():
                return False
            svc = get_navigation_graph_service()

            # Create always places on the ground, even when the ray also
            # hits a nearby sphere (entrances sit close together).
            if svc.tool_mode() == "add_node":
                world = ClickRouter._extract_world_coord(hit)
                if world is not None:
                    svc.set_create_draft_pos(world)
                    return True
                svc.report_pick_miss(
                    "No ground hit — click walkable ground to place a node."
                )
                return True

            ndc_x = payload.get("ndcX")
            ndc_y = payload.get("ndcY")
            node_id = None
            if ndc_x is not None and ndc_y is not None:
                node_id = overlay.pick_node_on_view_ray(float(ndc_x), float(ndc_y))

            if node_id:
                svc.handle_node_pick(node_id)
                return True
            if svc.tool_mode() == "move":
                world = ClickRouter._extract_world_coord(hit)
                if world is not None:
                    svc.move_armed_node_to(world)
                else:
                    svc.report_pick_miss(
                        "No ground hit — click walkable ground to place the node."
                    )
                return True
            return False
        except Exception:
            return False

    def handle_pick_response(self, payload: dict) -> None:
        intent = str(payload.get("intent") or "")
        if intent not in ("pointClick", "osmRouteOverlayMarker"):
            return

        hit = payload.get("hit") or {}
        if not isinstance(hit, dict):
            hit = {}

        if intent == "pointClick" and self._try_navigation_graph_pick(payload, hit):
            return

        try:
            if self._approach:
                self._approach.cancel()
        except Exception:
            pass

        prim_path = str(
            hit.get("primPath")
            or hit.get("collider")
            or hit.get("colliderPrimPath")
            or hit.get("bodyPrimPath")
            or ""
        ).strip()

        clickable, matched_path = self._resolve_clickable(prim_path)
        # Nav-tour interact step opens Saga's chat without the CMS range.
        # Near-cull would otherwise swallow the click and look like a miss.
        nav_tour_chat = bool(payload.get("navTourInteract")) and str(
            (clickable or {}).get("interactionType") or ""
        ) == "npc"
        if clickable and matched_path and not nav_tour_chat and not self._is_anchor_pickable(matched_path):
            # Too close: the proximity pill is the only opener. Do not treat the
            # hit as a ground click — that calls marker.show() and brings the
            # yellow pyramids back.
            return
        world = self._extract_world_coord(hit)

        if clickable:
            self._execute_clickable(
                clickable,
                matched_path or prim_path,
                skip_range=nav_tour_chat,
            )
            return

        try:
            self._marker.show()
        except Exception:
            pass

        allow_nav = bool(payload.get("allowNavigation", False)) or intent == "osmRouteOverlayMarker"
        if world is not None and allow_nav:
            prim_path = str(
                hit.get("primPath")
                or hit.get("colliderPrimPath")
                or hit.get("bodyPrimPath")
                or ""
            ).strip()
            on_osm_route_overlay = bool(
                prim_path and prim_path.startswith(OSM_ROUTE_OVERLAY_PRIM_PREFIX)
            )
            if intent == "osmRouteOverlayMarker" or on_osm_route_overlay:
                self._dispatch_osm_route_overlay_click(world, prim_path)
            else:
                self._dispatch_nav_request(world, prim_path)

    def _resolve_clickable(self, prim_path: str):
        """Walk up the prim path until a registered clickable is found."""
        if not prim_path:
            return None, ""
        by_path = self._get_click_points_by_path() or {}
        probe = prim_path
        while probe:
            if probe in by_path:
                return by_path.get(probe), probe
            if probe == "/":
                break
            if "/" not in probe.strip("/"):
                probe = "/"
            else:
                probe = probe.rsplit("/", 1)[0] or "/"
        return None, ""

    @staticmethod
    def _actions_include_chat_open(actions: List[Dict[str, Any]]) -> bool:
        for action in actions or []:
            if not isinstance(action, dict):
                continue
            if str(action.get("action") or "") == "avatarChat.open":
                return True
        return False

    def _execute_clickable(
        self,
        clickable: dict,
        matched_path: str,
        *,
        skip_range: bool = False,
    ) -> None:
        interactable_id = str(clickable.get("id") or matched_path or "clickable")

        actions: List[Dict[str, Any]] = []
        try:
            for b in (clickable.get("behaviors") or []):
                if isinstance(b, dict) and b.get("type") == "action":
                    actions.extend(list(((b.get("actions") or {}).get("onClick") or [])))
        except Exception:
            actions = []

        is_npc = str(clickable.get("interactionType") or "") == "npc"

        try:
            if not is_npc:
                self._marker.show()
        except Exception:
            pass

        click_prim = usd_helpers.resolve_prim_path_from_config(clickable.get("position") or {})
        player_pos = self._get_player_pos()
        face_yaw_offset_deg = 0.0
        try:
            face_yaw_offset_deg = float(clickable.get("_face_yaw_offset_deg") or 0.0)
        except (TypeError, ValueError):
            face_yaw_offset_deg = 0.0

        if is_npc and click_prim and player_pos:
            self._rotation.start_rotation_toward(
                click_prim, player_pos, yaw_offset_deg=face_yaw_offset_deg,
            )

        approach_cfg = clickable.get("approach")
        if skip_range:
            # Onboarding interact: open chat here. Do not queue a walk that
            # locked navigation would cancel, and do not apply CMS radius.
            self._actions.execute_onclick(interactable_id=interactable_id, actions=actions)
            return

        if isinstance(approach_cfg, dict) and approach_cfg.get("openOnArrival") is False:
            if self._handle_approach_only_click(clickable, click_prim, player_pos):
                return

        if isinstance(approach_cfg, dict) and click_prim:
            distance_m = float(approach_cfg.get("distanceMeters", 3.0) or 3.0)
            target_world = usd_helpers.resolve_prim_position(click_prim)
            if target_world and self._approach:
                iid = interactable_id
                acts = list(actions)
                npc_prim_for_arrival = click_prim if is_npc else None

                def _on_arrival():
                    if npc_prim_for_arrival:
                        pp = self._get_player_pos()
                        if pp:
                            self._rotation.start_rotation_toward(
                                npc_prim_for_arrival,
                                pp,
                                yaw_offset_deg=face_yaw_offset_deg,
                            )
                    self._actions.execute_onclick(interactable_id=iid, actions=acts)
                    if not ClickRouter._actions_include_chat_open(acts):
                        try:
                            if npc_prim_for_arrival:
                                self._marker.show_for_prim(npc_prim_for_arrival)
                            else:
                                self._marker.show()
                        except Exception:
                            pass

                if self._approach.request(
                    target_pos=target_world,
                    distance_meters=distance_m,
                    on_arrival=_on_arrival,
                ):
                    return

        if self._out_of_click_range(clickable, click_prim, player_pos):
            return

        self._actions.execute_onclick(interactable_id=interactable_id, actions=actions)

    @staticmethod
    def _parse_radius_meters(raw) -> Optional[float]:
        if raw is None:
            return None
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None

    def _handle_approach_only_click(
        self,
        clickable: dict,
        click_prim: str,
        player_pos: Optional[Tuple[float, float, float]],
    ) -> bool:
        """Walk toward a rich-media icon in medium range without auto-opening.

        Returns ``True`` when the click is fully handled (ignore or walk started).
        Returns ``False`` when the player is within pill range and the caller
        should fire ``onClick``.
        """
        approach_cfg = clickable.get("approach") or {}
        trigger = clickable.get("trigger") or {}
        radius_m = self._parse_radius_meters(trigger.get("radiusMeters"))
        if radius_m is None or not click_prim or not player_pos:
            return True

        target_world = usd_helpers.resolve_prim_position(click_prim)
        if not target_world:
            return True

        dist_m = self._dist_xz_meters(player_pos, target_world)

        max_dist = self._parse_radius_meters(approach_cfg.get("maxDistanceMeters"))
        if max_dist is not None and dist_m > max_dist:
            return True

        if dist_m <= radius_m:
            return False

        distance_m = float(approach_cfg.get("distanceMeters", 2.0) or 2.0)
        buffer_m = (
            float(self._approach.ARRIVAL_BUFFER_METERS)
            if self._approach
            else 1.0
        )
        stop_m = distance_m
        if stop_m + buffer_m > radius_m:
            stop_m = max(0.5, radius_m - buffer_m)

        if self._approach and self._approach.request(
            target_pos=target_world,
            distance_meters=stop_m,
            on_arrival=lambda: None,
        ):
            return True

        return dist_m > radius_m

    def _dist_xz_meters(
        self,
        player_pos: Tuple[float, float, float],
        target_world: Tuple[float, float, float],
    ) -> float:
        mpu = float(self._get_mpu() or 1.0)
        dx = float(player_pos[0]) - float(target_world[0])
        dz = float(player_pos[2]) - float(target_world[2])
        return math.sqrt(dx * dx + dz * dz) * mpu

    def _out_of_click_range(
        self,
        clickable: dict,
        click_prim: str,
        player_pos: Optional[Tuple[float, float, float]],
    ) -> bool:
        trigger = clickable.get("trigger") or {}
        radius_m = self._parse_radius_meters(trigger.get("radiusMeters"))
        if radius_m is None or not click_prim or not player_pos:
            return False
        target_world = usd_helpers.resolve_prim_position(click_prim)
        if not target_world:
            return False
        return self._dist_xz_meters(player_pos, target_world) > radius_m

    @staticmethod
    def _dispatch_nav_request(world, pick_prim_path: str = "") -> None:
        try:
            import carb.eventdispatcher

            evt_payload: Dict[str, Any] = {
                "world": {"x": world[0], "y": world[1], "z": world[2]},
            }
            if pick_prim_path:
                evt_payload["pickPrimPath"] = pick_prim_path
            carb.eventdispatcher.get_eventdispatcher().dispatch_event(
                NAV_REQUEST_EVENT,
                evt_payload,
            )
        except Exception:
            pass

    @staticmethod
    def _dispatch_osm_route_overlay_click(world, pick_prim_path: str = "") -> None:
        try:
            import carb.eventdispatcher

            evt_payload: Dict[str, Any] = {
                "world": {"x": world[0], "y": world[1], "z": world[2]},
            }
            if pick_prim_path:
                evt_payload["pickPrimPath"] = pick_prim_path
            carb.eventdispatcher.get_eventdispatcher().dispatch_event(
                OSM_ROUTE_OVERLAY_CLICK_EVENT,
                evt_payload,
            )
        except Exception:
            pass
