"""Route measure toggle, bulk POI/exit routing, generic POI teleport."""

from __future__ import annotations

import asyncio

from .poi_state import discover_pois, enrich_results
from .wiring import NavmeshWireContext


def register(ctx: NavmeshWireContext, dispatch_view_transition_ready, dispatch_view_transition_ready_after_settle) -> None:
    ext = ctx.ext
    observe = ctx.observe
    normalize_event_payload = ctx.normalize_event_payload
    carb = ctx.carb
    POI_CONFIGS = ctx.poi_configs

    def _on_route_measure_set(evt):
        try:
            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            enabled = payload.get("enabled", True)
            ext._svc.set_route_measure_enabled(bool(enabled))
        except Exception as e:
            print(f"[navmesh_route] routeMeasureSet failed: {e}")

    def _resolve_player_ref_for_poi_lists():
        """Pick the player position to measure POI routes from."""
        try:
            s = carb.settings.get_settings()
            view_type = str(s.get("/younite/camera/viewType") or "firstPerson")
            if view_type == "birdEye" and s.get("/younite/player/lastFpPosValid"):
                return (
                    float(s.get("/younite/player/lastFpPosX") or 0),
                    float(s.get("/younite/player/lastFpPosY") or 0),
                    float(s.get("/younite/player/lastFpPosZ") or 0),
                )
        except Exception:
            pass
        return "/World/PlayerCharacter"

    def _on_routes_to_exits_request(evt):
        """Exit route handler with data-gating."""
        try:
            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            exit_refs = payload.get("exitRefs") or payload.get("exit_refs") or []
            if not isinstance(exit_refs, (list, tuple)):
                exit_refs = [exit_refs]
            if not exit_refs:
                cfg = POI_CONFIGS["exit"]
                exit_refs = discover_pois(cfg["prefix"], data_lookup=cfg.get("_data_lookup"))
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            use_wp = POI_CONFIGS["exit"].get("use_waypoints", False)
            results = ext._svc.compute_routes_to_exits(list(exit_refs), use_waypoints=use_wp)
            enrich_results(results, POI_CONFIGS["exit"].get("_data_lookup"))
            dispatch_to_events2("navmeshRoutesToExitsResult", {"results": results[: POI_CONFIGS["exit"]["max_results"]]})
        except Exception as e:
            print(f"[navmesh_route] navmeshRoutesToExitsRequest failed: {e}")
            try:
                from younite.messaging_core_extension.message_utils import dispatch_to_events2

                dispatch_to_events2("navmeshRoutesToExitsResult", {"results": [], "error": str(e)})
            except Exception:
                pass

    def _on_routes_to_pois_request(evt):
        """Generic POI route handler. Payload: { poiType }"""
        try:
            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            poi_type = payload.get("poiType") or payload.get("poi_type") or ""
            cfg = POI_CONFIGS.get(poi_type)
            if not cfg:
                from younite.messaging_core_extension.message_utils import dispatch_to_events2

                dispatch_to_events2("navmeshRoutesToPoisResult", {
                    "poiType": poi_type, "results": [], "error": f"Unknown poiType: {poi_type}"
                })
                return
            refs = discover_pois(cfg["prefix"], data_lookup=cfg.get("_data_lookup"))
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            use_wp = cfg.get("use_waypoints", False)
            player_ref = _resolve_player_ref_for_poi_lists()
            results = ext._svc.compute_routes_to_exits(
                list(refs), player_ref=player_ref, use_waypoints=use_wp,
            )
            enrich_results(results, cfg.get("_data_lookup"))
            max_results = cfg.get("max_results", 10)
            dispatch_to_events2("navmeshRoutesToPoisResult", {
                "poiType": poi_type, "results": results[:max_results]
            })
        except Exception as e:
            print(f"[navmesh_route] navmeshRoutesToPoisRequest failed: {e}")
            try:
                from younite.messaging_core_extension.message_utils import dispatch_to_events2

                dispatch_to_events2("navmeshRoutesToPoisResult", {
                    "poiType": payload.get("poiType", ""), "results": [], "error": str(e)
                })
            except Exception:
                pass

    observe("routeMeasureSet", _on_route_measure_set)
    observe("navmeshRoutesToExitsRequest", _on_routes_to_exits_request)
    observe("navmeshRoutesToPoisRequest", _on_routes_to_pois_request)

    def _on_poi_teleport(evt):
        payload = normalize_event_payload(getattr(evt, "payload", None) or {})
        prim_path = str(payload.get("primPath") or payload.get("prim_path") or "").strip()
        if not prim_path:
            return

        try:
            import omni.usd
            from pxr import UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                raise RuntimeError("No USD stage")

            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                raise RuntimeError(f"Prim not found: {prim_path}")

            xformable = UsdGeom.Xformable(prim)
            world_mtx = xformable.ComputeLocalToWorldTransform(0)
            pos = world_mtx.ExtractTranslation()

            from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

            tp = get_teleport_service()
            if not tp:
                raise RuntimeError("TeleportService not available")

            ok = tp.teleport_to_coordinates(float(pos[0]), float(pos[1]), float(pos[2]))
            if not ok:
                raise RuntimeError("teleport_to_coordinates returned False")

            print(f"[navmesh_route] POI teleport to {prim_path} at ({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f})")
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("poiTeleportResult", {"primPath": prim_path, "success": True})
            asyncio.ensure_future(dispatch_view_transition_ready_after_settle(True))
        except Exception as e:
            print(f"[navmesh_route] POI teleport failed: {e}")
            try:
                from younite.messaging_core_extension.message_utils import dispatch_to_events2

                dispatch_to_events2("poiTeleportResult", {"primPath": prim_path, "success": False, "error": str(e)})
            except Exception:
                pass
            dispatch_view_transition_ready(False)

    observe("poiTeleport", _on_poi_teleport)
