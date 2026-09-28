"""Dev-only Kit viewport overlays for dual-mode NavMesh (debug mesh + stair diff)."""

from __future__ import annotations

import omni.ext


class NavMeshDevOverlaysExtension(omni.ext.IExt):
    """Subscribes to web toggles and dual-bake / mode events; owns overlay services."""

    def on_startup(self, _ext_id: str):
        self._subs = []

        from younite.navmesh_route_extension.navmesh_route_bridge import (
            get_navmesh_mode_cache_for_dev,
            schedule_navmesh_rebake_if_idle,
        )
        from younite.messaging_core_extension.message_utils import (
            normalize_event_payload,
            register_outbound_events,
        )
        from .services.accessibility_diff_service import AccessibilityDiffService
        from .services.active_navmesh_overlay_service import ActiveNavMeshOverlayService
        from .services.navigation_graph_overlay_service import get_navigation_graph_overlay
        from .services.navigation_graph_service import get_navigation_graph_service
        from .services.collider_debug_overlay_service import ColliderDebugOverlayService
        from .services.navmesh_edge_guardian_service import NavMeshEdgeGuardianService
        from .services.arena_rings_overlay_service import get_arena_rings_overlay

        mode_cache = get_navmesh_mode_cache_for_dev()
        if mode_cache is None:
            print(
                "[navmesh_dev_overlays] WARNING: NavMesh mode cache bridge is unset — "
                "ensure younite.navmesh_route_extension loaded before this extension."
            )

        self._diff_service = AccessibilityDiffService(mode_cache)
        self._navmesh_overlay = ActiveNavMeshOverlayService(mode_cache)
        self._navigation_graph_overlay = get_navigation_graph_overlay()
        self._navigation_graph_service = get_navigation_graph_service()
        self._edge_guardian = NavMeshEdgeGuardianService()
        self._collider_debug = ColliderDebugOverlayService()
        self._arena_rings_overlay = get_arena_rings_overlay()

        try:
            register_outbound_events(
                [
                    "accessibilityDiffStatus",
                    "navmeshDebugStatus",
                    "navmeshEdgeGuardianStatus",
                    "navigationGraphStatus",
                    "nodePlannerState",
                    "colliderDebugStatus",
                    "arenaRingsOverlayStatus",
                ]
            )
        except Exception as exc:
            print(f"[navmesh_dev_overlays] register_outbound_events failed: {exc}")

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _alias(name: str) -> None:
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass

            def _observe(name: str, handler, order: int = 0) -> None:
                _alias(name)
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.navmesh_dev_overlays_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=order,
                    )
                )

            def _after_enable(service, log_prefix: str) -> None:
                mc = get_navmesh_mode_cache_for_dev()
                if mc is not None and mc.is_ready():
                    try:
                        service.recompute()
                    except Exception as exc:
                        print(f"[{log_prefix}] recompute after enable failed: {exc}")
                    return
                schedule_navmesh_rebake_if_idle()

            def _on_accessibility_diff_show(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    self._diff_service.set_feature_enabled(vis)
                    if vis:
                        _after_enable(self._diff_service, "ACCESS_DIFF")
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] accessibilityDiffShow failed: {exc}")

            def _on_navmesh_debug_show(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    self._navmesh_overlay.set_feature_enabled(vis)
                    if vis:
                        _after_enable(self._navmesh_overlay, "NAVMESH_DEBUG")
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] navmeshDebugShow failed: {exc}")

            def _on_navigation_graph_show(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    svc = self._navigation_graph_service
                    svc.set_overlay_visible(vis)
                    if vis:
                        count = len(svc.nodes_by_id())
                        print(f"[navmesh_dev_overlays] Node Planner open — {count} nodes in graph")
                        svc._push_state()
                    self._navigation_graph_overlay.set_feature_enabled(vis)
                    if not vis:
                        svc._push_state()
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] navigationGraphShow failed: {exc}")

            def _on_node_planner_select(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    node_id = payload.get("nodeId")
                    conn_target = payload.get("connectionTarget")
                    self._navigation_graph_service.select_node(
                        str(node_id) if node_id else None,
                        conn_target=str(conn_target) if conn_target else None,
                    )
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerSelect failed: {exc}")

            def _on_node_planner_tool_mode(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    self._navigation_graph_service.set_tool_mode(str(payload.get("mode") or "select"))
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerToolMode failed: {exc}")

            def _on_node_planner_update_node(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    node_id = str(payload.get("nodeId") or "")
                    fields = payload.get("fields") or {}
                    if node_id:
                        self._navigation_graph_service.update_node(node_id, fields)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerUpdateNode failed: {exc}")

            def _on_node_planner_nudge_node(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    node_id = str(payload.get("nodeId") or "")
                    if not node_id:
                        return
                    self._navigation_graph_service.nudge_node_position(
                        node_id,
                        float(payload.get("dx") or 0.0),
                        float(payload.get("dy") or 0.0),
                        float(payload.get("dz") or 0.0),
                    )
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerNudgeNode failed: {exc}")

            def _on_node_planner_update_connection(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    from_id = str(payload.get("fromId") or "")
                    to_id = str(payload.get("toId") or "")
                    fields = payload.get("fields") or {}
                    if from_id and to_id:
                        self._navigation_graph_service.update_connection(from_id, to_id, fields)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerUpdateConnection failed: {exc}")

            def _on_node_planner_connect(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    from_id = str(payload.get("fromId") or "")
                    to_id = str(payload.get("toId") or "")
                    if from_id and to_id:
                        self._navigation_graph_service.add_connection(
                            from_id,
                            to_id,
                            cost=float(payload.get("cost") or 1.0),
                            conn_type=str(payload.get("type") or "walk"),
                            wheelchair=bool(payload.get("wheelchair_accessible", True)),
                        )
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerConnect failed: {exc}")

            def _on_node_planner_disconnect(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    from_id = str(payload.get("fromId") or "")
                    to_id = str(payload.get("toId") or "")
                    if from_id and to_id:
                        self._navigation_graph_service.remove_connection(from_id, to_id)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerDisconnect failed: {exc}")

            def _on_node_planner_delete_node(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    node_id = str(payload.get("nodeId") or "")
                    if node_id:
                        self._navigation_graph_service.remove_node(node_id)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerDeleteNode failed: {exc}")

            def _on_node_planner_save(evt):
                try:
                    self._navigation_graph_service.save()
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerSave failed: {exc}")

            def _on_node_planner_reload(evt):
                try:
                    self._navigation_graph_service.reload()
                    if self._navigation_graph_overlay.is_feature_enabled():
                        self._navigation_graph_overlay.recompute()
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerReload failed: {exc}")

            def _on_node_planner_add_node(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    pos = payload.get("pos")
                    if not isinstance(pos, (list, tuple)) or len(pos) < 3:
                        draft = self._navigation_graph_service.create_draft_pos()
                        if draft is None:
                            self._navigation_graph_service.report_pick_miss(
                                "Click walkable ground first, then click Create node."
                            )
                            return
                        pos = list(draft)
                    # Section is optional. Main entrances omit it.
                    section = str(payload.get("section") or "").strip()
                    fields: dict = {
                        "kind": str(payload.get("kind") or "corridor"),
                    }
                    nid = self._navigation_graph_service.add_node_at(
                        (float(pos[0]), float(pos[1]), float(pos[2])),
                        kind=fields["kind"],
                        node_id=payload.get("nodeId"),
                    )
                    if nid and section:
                        self._navigation_graph_service.update_node(nid, {"section": section})
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerAddNode failed: {exc}")

            def _on_node_planner_cancel_connect(evt):
                try:
                    self._navigation_graph_service.cancel_connect()
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerCancelConnect failed: {exc}")

            def _on_node_planner_cancel_move(evt):
                try:
                    self._navigation_graph_service.cancel_move()
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerCancelMove failed: {exc}")

            def _on_node_planner_clear_create(evt):
                try:
                    self._navigation_graph_service.clear_create_draft()
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] nodePlannerClearCreate failed: {exc}")

            def _on_edge_guardian_show(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    self._edge_guardian.set_feature_enabled(vis)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] navmeshEdgeGuardianShow failed: {exc}")

            def _on_arena_rings_overlay_show(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    self._arena_rings_overlay.set_feature_enabled(vis)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] arenaRingsOverlayShow failed: {exc}")

            def _on_collider_debug_show(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    self._collider_debug.set_feature_enabled(vis)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] colliderDebugShow failed: {exc}")

            def _on_pick_response(evt):
                if not self._collider_debug.is_feature_enabled():
                    return
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    intent = str(payload.get("intent") or "")
                    if intent == "navTourProbe":
                        return
                    self._collider_debug.on_pick_response(payload)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] collider last-pick failed: {exc}")

            def _on_dual_bake_complete(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    if not bool(payload.get("success", False)):
                        return
                    if self._navigation_graph_overlay.is_feature_enabled():
                        try:
                            self._navigation_graph_overlay.on_stage_ready()
                        except Exception as exc:
                            print(f"[navmesh_dev_overlays] nav graph recompute after bake failed: {exc}")
                    if self._diff_service.is_feature_enabled():
                        try:
                            self._diff_service.recompute()
                        except Exception as exc:
                            print(f"[navmesh_dev_overlays] diff recompute after bake failed: {exc}")
                    if self._navmesh_overlay.is_feature_enabled():
                        try:
                            self._navmesh_overlay.recompute()
                        except Exception as exc:
                            print(
                                f"[navmesh_dev_overlays] debug overlay recompute after bake failed: {exc}"
                            )
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] navmeshDualBakeComplete handler failed: {exc}")

            def _on_navmesh_mode_status(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    if str(payload.get("status") or "") != "ready":
                        return
                    if self._navmesh_overlay.is_feature_enabled():
                        try:
                            self._navmesh_overlay.recompute()
                        except Exception as exc:
                            print(
                                f"[navmesh_dev_overlays] debug overlay recompute after mode failed: {exc}"
                            )
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] navmeshModeStatus handler failed: {exc}")

            def _on_update(evt):
                dt = 0.0
                try:
                    payload = getattr(evt, "payload", None) or {}
                    if isinstance(payload, dict):
                        dt = float(payload.get("dt", 0.0))
                except Exception:
                    dt = 0.0
                if dt <= 0.0:
                    dt = 1.0 / 60.0
                if self._edge_guardian.is_feature_enabled():
                    try:
                        self._edge_guardian.update(dt)
                    except Exception as exc:
                        print(f"[navmesh_dev_overlays] edge guardian update failed: {exc}")
                if self._navigation_graph_overlay.is_feature_enabled():
                    try:
                        self._navigation_graph_overlay.tick_debounced_recompute()
                    except Exception as exc:
                        print(f"[navmesh_dev_overlays] nav graph debounced recompute failed: {exc}")

            _observe("accessibilityDiffShow", _on_accessibility_diff_show)
            _observe("navmeshDebugShow", _on_navmesh_debug_show)
            _observe("navigationGraphShow", _on_navigation_graph_show)
            _observe("nodePlannerSelect", _on_node_planner_select)
            _observe("nodePlannerToolMode", _on_node_planner_tool_mode)
            _observe("nodePlannerUpdateNode", _on_node_planner_update_node)
            _observe("nodePlannerNudgeNode", _on_node_planner_nudge_node)
            _observe("nodePlannerUpdateConnection", _on_node_planner_update_connection)
            _observe("nodePlannerConnect", _on_node_planner_connect)
            _observe("nodePlannerDisconnect", _on_node_planner_disconnect)
            _observe("nodePlannerDeleteNode", _on_node_planner_delete_node)
            _observe("nodePlannerSave", _on_node_planner_save)
            _observe("nodePlannerReload", _on_node_planner_reload)
            _observe("nodePlannerAddNode", _on_node_planner_add_node)
            _observe("nodePlannerCancelConnect", _on_node_planner_cancel_connect)
            _observe("nodePlannerCancelMove", _on_node_planner_cancel_move)
            _observe("nodePlannerClearCreate", _on_node_planner_clear_create)
            _observe("navmeshEdgeGuardianShow", _on_edge_guardian_show)
            _observe("colliderDebugShow", _on_collider_debug_show)
            _observe("arenaRingsOverlayShow", _on_arena_rings_overlay_show)
            _observe("younite.pick.response", _on_pick_response)
            _observe("navmeshDualBakeComplete", _on_dual_bake_complete)
            _observe("navmeshModeStatus", _on_navmesh_mode_status)

            def _on_scene_loaded(evt):
                if self._navigation_graph_overlay.is_feature_enabled():
                    try:
                        self._navigation_graph_overlay.on_stage_ready()
                    except Exception as exc:
                        print(f"[navmesh_dev_overlays] nav graph recompute after scene.loaded failed: {exc}")
                if self._arena_rings_overlay.is_feature_enabled():
                    try:
                        self._arena_rings_overlay.on_stage_ready()
                    except Exception as exc:
                        print(f"[navmesh_dev_overlays] arena rings recompute after scene.loaded failed: {exc}")

            def _on_stage_event(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    if str(payload.get("name") or "") != "opened":
                        return
                    if self._navigation_graph_overlay.is_feature_enabled():
                        self._navigation_graph_overlay.on_stage_ready()
                    if self._arena_rings_overlay.is_feature_enabled():
                        self._arena_rings_overlay.on_stage_ready()
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] overlay recompute after stage open failed: {exc}")

            _observe("scene.loaded", _on_scene_loaded)
            _observe("omni.usd@stage_event", _on_stage_event)
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_dev_overlays_extension/update",
                    event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                    on_event=_on_update,
                    order=0,
                )
            )

        except Exception as exc:
            print(f"[navmesh_dev_overlays] event subscribe failed: {exc}")
        else:
            print("[navmesh_dev_overlays] edge guardian listener ready (navmeshEdgeGuardianShow)")

    def on_shutdown(self):
        try:
            if getattr(self, "_edge_guardian", None):
                self._edge_guardian.set_feature_enabled(False)
        except Exception:
            pass
        try:
            if getattr(self, "_collider_debug", None):
                self._collider_debug.set_feature_enabled(False)
        except Exception:
            pass
        try:
            if getattr(self, "_navigation_graph_overlay", None):
                self._navigation_graph_overlay.set_feature_enabled(False)
        except Exception:
            pass
        try:
            if getattr(self, "_arena_rings_overlay", None):
                self._arena_rings_overlay.set_feature_enabled(False)
        except Exception:
            pass
        self._subs.clear()
        self._diff_service = None
        self._navmesh_overlay = None
        self._navigation_graph_overlay = None
        self._navigation_graph_service = None
        self._edge_guardian = None
        self._collider_debug = None
        self._arena_rings_overlay = None
