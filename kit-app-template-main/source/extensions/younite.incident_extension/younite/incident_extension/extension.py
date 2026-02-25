"""
Incident creator: add incident cubes from web UI (click-to-place via picking).
Cubes live on the navigation sublayer and trigger a NavMesh rebake so paths avoid them.
"""

import asyncio
import omni.ext

from .incident_placement_service import IncidentPlacementService


class IncidentExtension(omni.ext.IExt):
    """Add incidents from web UI; place cube on nav layer and rebake NavMesh."""

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._placement = IncidentPlacementService()

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import normalize_event_payload, dispatch_to_events2

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.incident_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            def _parse_vec3(payload: dict, keys: list):
                for k in keys:
                    if k not in payload:
                        continue
                    v = payload.get(k)
                    if isinstance(v, (list, tuple)) and len(v) >= 3:
                        try:
                            return (float(v[0]), float(v[1]), float(v[2]))
                        except Exception:
                            continue
                    if isinstance(v, dict):
                        x = v.get("x", v.get("X"))
                        y = v.get("y", v.get("Y"))
                        z = v.get("z", v.get("Z"))
                        if x is not None and y is not None and z is not None:
                            try:
                                return (float(x), float(y), float(z))
                            except Exception:
                                continue
                return None

            def _on_pick_result(evt):
                # Same payload extraction as markers extension (evt.payload)
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                intent = str(payload.get("intent") or "").strip().lower()
                if intent not in ("incident", "incident.place", "addincident"):
                    return
                print("[incident] processing pick with intent=incident")
                hit = payload.get("hit")
                if not hit or not isinstance(hit, dict) or not hit.get("world"):
                    print("[incident] pick.result intent=incident but no hit.world in payload")
                    return
                w = hit["world"]
                try:
                    pos = (float(w.get("x")), float(w.get("y")), float(w.get("z")))
                    label = payload.get("label") or payload.get("incidentLabel") or "Incident"
                    print(f"[incident] Placing incident at ({pos[0]:.0f}, {pos[1]:.0f}, {pos[2]:.0f})")
                    path = self._placement.place_incident(pos, label=label)
                    if path:
                        dispatch_to_events2("incidentAdded", {
                            "incidentPath": path,
                            "position": {"x": pos[0], "y": pos[1], "z": pos[2]},
                            "label": label,
                        })
                        dispatch_to_events2("navmeshRebakeRequest", {})
                    else:
                        print("[incident] place_incident returned None")
                except Exception as e:
                    print(f"[incident] placement from pick failed: {e}")
                    import traceback
                    traceback.print_exc()

            def _on_incident_add(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                pos = _parse_vec3(payload, ["position", "pos", "worldPos", "world"])
                if pos is None:
                    return
                label = payload.get("label") or payload.get("incidentLabel") or "Incident"
                path = self._placement.place_incident(pos, label=label)
                if path:
                    dispatch_to_events2("incidentAdded", {
                        "incidentPath": path,
                        "position": {"x": pos[0], "y": pos[1], "z": pos[2]},
                        "label": label,
                    })
                    dispatch_to_events2("navmeshRebakeRequest", {})

            # Subscribe to both .result and .response (picking dispatches same payload to both)
            _observe("younite.pick.result", _on_pick_result)
            _observe("younite.pick.response", _on_pick_result)
            _observe("incidentAdd", _on_incident_add)
            print("[incident] subscribed to younite.pick.result, younite.pick.response, incidentAdd")
        except Exception as e:
            print(f"[incident] subscribe failed: {e}")
            import traceback
            traceback.print_exc()

    def on_shutdown(self):
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []
        self._placement = None
