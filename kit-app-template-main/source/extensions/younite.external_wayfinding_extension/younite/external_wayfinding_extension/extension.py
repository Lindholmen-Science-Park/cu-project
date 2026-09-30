"""Dev extension: Gate AI wayfinding fetch + debug visualization only."""

from __future__ import annotations

import omni.ext


class ExternalWayfindingExtension(omni.ext.IExt):
    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._subscribe()

    def on_shutdown(self):
        for sub in self._subs:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []
        try:
            from .wayfinding_service import clear_route_visuals

            clear_route_visuals()
        except Exception:
            pass

    def _subscribe(self):
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
                normalize_event_payload,
            )

            from .api_client import WayfindingAPIError
            from .wayfinding_service import (
                clear_route_visuals,
                fetch_and_visualize_nodes,
                fetch_and_visualize_route,
            )

            for alias in (
                "externalWayfindFetch",
                "externalWayfindClear",
                "externalWayfindShowNodes",
            ):
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(alias),
                        alias,
                    )
                except Exception:
                    pass

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name: str, handler):
                token = ed.observe_event(
                    observer_name=f"younite.external_wayfinding_extension/{name}",
                    event_name=name,
                    on_event=handler,
                )
                self._subs.append(token)

            def _reply(request_id: str, payload: dict):
                out = dict(payload)
                if request_id:
                    out["requestId"] = request_id
                dispatch_to_events2("externalWayfindResult", out)

            def _on_fetch(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                request_id = str(payload.get("requestId") or payload.get("request_id") or "")

                try:
                    import json

                    safe = {
                        k: v
                        for k, v in payload.items()
                        if k not in ("requestId", "request_id")
                    }
                    print(
                        f"[external_wayfind] inbound fetch"
                        f"{f' requestId={request_id!r}' if request_id else ''}: "
                        f"{json.dumps(safe, ensure_ascii=False)}"
                    )

                    start_geo = payload.get("start") or payload.get("startGeo")
                    dest_geo = payload.get("destination") or payload.get("dest") or payload.get("destinationGeo")
                    if not isinstance(dest_geo, dict):
                        raise ValueError("destination geo block is required")

                    options = payload.get("options") or {}
                    if not isinstance(options, dict):
                        options = {}

                    use_player = bool(
                        payload.get("usePlayerStart")
                        or payload.get("use_player_start")
                    )

                    result = fetch_and_visualize_route(
                        start_geo=start_geo if isinstance(start_geo, dict) else None,
                        destination_geo=dest_geo,
                        use_player_start=use_player,
                        accessible_route=bool(
                            options.get("accessibleRoute")
                            or options.get("accessible_route")
                        ),
                        prefer_elevator=bool(
                            options.get("preferElevator")
                            or options.get("prefer_elevator")
                        ),
                        model=str(payload.get("model") or "enriched"),
                    )
                    _reply(request_id, result)
                except WayfindingAPIError as exc:
                    print(f"[external_wayfind] API error: {exc}")
                    _reply(request_id, {"success": False, "error": str(exc)})
                except Exception as exc:
                    print(f"[external_wayfind] fetch failed: {exc}")
                    _reply(request_id, {"success": False, "error": str(exc)})

            def _on_clear(_evt):
                clear_route_visuals()
                dispatch_to_events2("externalWayfindResult", {"success": True, "cleared": True})

            def _on_show_nodes(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                request_id = str(payload.get("requestId") or payload.get("request_id") or "")
                try:
                    result = fetch_and_visualize_nodes(
                        model=str(payload.get("model") or "enriched"),
                    )
                    _reply(request_id, result)
                except Exception as exc:
                    print(f"[external_wayfind] node graph failed: {exc}")
                    _reply(request_id, {"success": False, "error": str(exc)})

            _observe("externalWayfindFetch", _on_fetch)
            _observe("externalWayfindClear", _on_clear)
            _observe("externalWayfindShowNodes", _on_show_nodes)

            print("[external_wayfind] Extension started")
        except Exception as exc:
            print(f"[external_wayfind] subscribe failed: {exc}")
