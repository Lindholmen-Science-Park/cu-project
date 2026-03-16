import omni.ext


PEOPLE_PRIM_PATH = "/World/test_people"
TRAFFIC_PEOPLE_PRIM_PATH = "/World/cctv1_crowd"


class PeopleToggleExtension(omni.ext.IExt):
    """
    Toggles visibility of animated people.

    People are pre-loaded during scene load so textures go through Kit's
    managed streaming pipeline.  The extension hides them on stage open
    (default = off) and toggles visibility on demand.
    Visibility is NOT baked into the USDA so Composer can always see them.

    Additionally manages traffic-density people (/World/cctv1_crowd):
    the slider sends peopleDensityUpdate with a density value (1-15) and
    this extension shows a proportional number of child prims.
    """

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._usd_sub = None
        self._enabled = False
        self._last_density = 1.0
        self._last_max_density = 15.0

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
                dispatch_to_events2,
            )
            import omni.usd

            ed = carb.eventdispatcher.get_eventdispatcher()
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("peopleToggle"),
                    "peopleToggle",
                )
            except Exception:
                pass
            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("peopleDensityUpdate"),
                    "peopleDensityUpdate",
                )
            except Exception:
                pass

            from younite.payload_orchestrator_core_extension import show_hide, batch_show_hide, Priority

            def _set_visibility(visible: bool):
                return show_hide(PEOPLE_PRIM_PATH, visible, Priority.HIGH, source="people_toggle")

            def _set_traffic_visibility(visible: bool):
                """Hide or show the entire traffic people group (no-op if prim missing)."""
                try:
                    stage = omni.usd.get_context().get_stage()
                    if not stage:
                        return
                    prim = stage.GetPrimAtPath(TRAFFIC_PEOPLE_PRIM_PATH)
                    if not prim or not prim.IsValid():
                        return
                except Exception:
                    return
                show_hide(TRAFFIC_PEOPLE_PRIM_PATH, visible, Priority.HIGH, source="people_toggle")

            def _set_traffic_density(density: float, max_density: float):
                """Show a proportional number of peoples_test_02 children.

                density=1 -> 1 person visible, density=max_density -> all visible.
                Only applies when the people toggle is enabled.
                """
                self._last_density = density
                self._last_max_density = max_density

                if not self._enabled:
                    return

                try:
                    stage = omni.usd.get_context().get_stage()
                    if not stage:
                        return
                    parent = stage.GetPrimAtPath(TRAFFIC_PEOPLE_PRIM_PATH)
                    if not parent.IsValid():
                        print(f"[people_toggle] traffic prim {TRAFFIC_PEOPLE_PRIM_PATH} not found")
                        return

                    show_hide(TRAFFIC_PEOPLE_PRIM_PATH, True, Priority.HIGH, source="people_toggle")

                    children = [c for c in parent.GetChildren() if c.IsValid()]
                    total = len(children)
                    if total == 0:
                        return

                    count = max(1, round(density / max_density * total))
                    count = min(count, total)

                    items = [(child.GetPath().pathString, i < count) for i, child in enumerate(children)]
                    batch_show_hide(items, Priority.HIGH, source="people_toggle", group="people_density")

                    print(f"[people_toggle] traffic density: {count}/{total} people visible (slider={density})")
                except Exception as e:
                    print(f"[people_toggle] traffic density update failed: {e}")

            def _on_toggle(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._enabled = bool(payload.get("enabled", not self._enabled))
                print(f"[people_toggle] people {'enabled' if self._enabled else 'disabled'}")
                _set_visibility(self._enabled)
                if self._enabled:
                    _set_traffic_density(self._last_density, self._last_max_density)
                else:
                    _set_traffic_visibility(False)
                dispatch_to_events2("peopleToggleStatus", {"enabled": self._enabled})

            def _on_density(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                density = float(payload.get("density", 1.0))
                max_density = float(payload.get("maxDensity", 15.0))
                _set_traffic_density(density, max_density)

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.people_toggle_extension/peopleToggle",
                    event_name="peopleToggle",
                    on_event=_on_toggle,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.people_toggle_extension/peopleDensityUpdate",
                    event_name="peopleDensityUpdate",
                    on_event=_on_density,
                    order=0,
                )
            )

            # Hide people on stage open (default = off).
            # Traffic people default to showing 1 person (density=1).
            try:
                import carb.eventdispatcher

                def _on_stage_event(e):
                    try:
                        from omni.usd import StageEventType
                        et = int(getattr(e, "type", 0))
                        if et == int(StageEventType.OPENED):
                            self._enabled = False
                            self._last_density = 1.0
                            self._last_max_density = 15.0
                            _set_visibility(False)
                            _set_traffic_visibility(False)
                            dispatch_to_events2("peopleToggleStatus", {"enabled": False})
                    except Exception:
                        pass

                ed = carb.eventdispatcher.get_eventdispatcher()
                self._usd_sub = ed.observe_event(
                    observer_name="younite.people_toggle_extension/stage_events",
                    event_name="omni.usd@stage_event",
                    on_event=_on_stage_event,
                    order=0,
                )
            except Exception as e:
                print(f"[people_toggle] stage event subscribe failed: {e}")

        except Exception as e:
            print(f"[people_toggle] startup failed: {e}")

    def on_shutdown(self):
        if getattr(self, "_usd_sub", None):
            self._usd_sub = None
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []
