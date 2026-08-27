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
        from .services.bowl_connectivity_overlay_service import BowlConnectivityOverlayService
        from .services.navmesh_edge_guardian_service import NavMeshEdgeGuardianService

        mode_cache = get_navmesh_mode_cache_for_dev()
        if mode_cache is None:
            print(
                "[navmesh_dev_overlays] WARNING: NavMesh mode cache bridge is unset — "
                "ensure younite.navmesh_route_extension loaded before this extension."
            )

        self._diff_service = AccessibilityDiffService(mode_cache)
        self._navmesh_overlay = ActiveNavMeshOverlayService(mode_cache)
        self._bowl_connectivity_overlay = BowlConnectivityOverlayService()
        self._edge_guardian = NavMeshEdgeGuardianService()

        try:
            register_outbound_events(
                [
                    "accessibilityDiffStatus",
                    "navmeshDebugStatus",
                    "navmeshEdgeGuardianStatus",
                    "bowlConnectivityStatus",
                    "bowlConnectivityNodeIdentified",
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

            def _observe(name: str, handler) -> None:
                _alias(name)
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.navmesh_dev_overlays_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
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

            def _on_bowl_connectivity_show(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    self._bowl_connectivity_overlay.set_feature_enabled(vis)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] bowlConnectivityShow failed: {exc}")

            def _on_bowl_connectivity_labels(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    self._bowl_connectivity_overlay.set_labels_enabled(vis)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] bowlConnectivityLabelsShow failed: {exc}")

            def _on_pick_request_for_bowl_node(evt):
                # Dev identify: only while bowl overlay spheres are visible.
                if not self._bowl_connectivity_overlay.is_feature_enabled():
                    return
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    ndc_x = payload.get("ndcX")
                    ndc_y = payload.get("ndcY")
                    if ndc_x is None or ndc_y is None:
                        return
                    self._bowl_connectivity_overlay.identify_from_ndc(
                        float(ndc_x), float(ndc_y)
                    )
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] bowl ray identify failed: {exc}")

            def _on_edge_guardian_show(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    vis = bool(payload.get("visible", False))
                    self._edge_guardian.set_feature_enabled(vis)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] navmeshEdgeGuardianShow failed: {exc}")

            def _on_dual_bake_complete(evt):
                try:
                    payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                    if not bool(payload.get("success", False)):
                        return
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
                if not self._edge_guardian.is_feature_enabled():
                    return
                dt = 0.0
                try:
                    payload = getattr(evt, "payload", None) or {}
                    if isinstance(payload, dict):
                        dt = float(payload.get("dt", 0.0))
                except Exception:
                    dt = 0.0
                if dt <= 0.0:
                    dt = 1.0 / 60.0
                try:
                    self._edge_guardian.update(dt)
                except Exception as exc:
                    print(f"[navmesh_dev_overlays] edge guardian update failed: {exc}")

            _observe("accessibilityDiffShow", _on_accessibility_diff_show)
            _observe("navmeshDebugShow", _on_navmesh_debug_show)
            _observe("bowlConnectivityShow", _on_bowl_connectivity_show)
            _observe("bowlConnectivityLabelsShow", _on_bowl_connectivity_labels)
            _observe("younite.pick.request", _on_pick_request_for_bowl_node)
            _observe("navmeshEdgeGuardianShow", _on_edge_guardian_show)
            _observe("navmeshDualBakeComplete", _on_dual_bake_complete)
            _observe("navmeshModeStatus", _on_navmesh_mode_status)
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
            if getattr(self, "_bowl_connectivity_overlay", None):
                self._bowl_connectivity_overlay.set_feature_enabled(False)
        except Exception:
            pass
        self._subs.clear()
        self._diff_service = None
        self._navmesh_overlay = None
        self._bowl_connectivity_overlay = None
        self._edge_guardian = None
