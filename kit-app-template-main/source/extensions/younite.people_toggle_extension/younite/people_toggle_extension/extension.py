import omni.ext


PEOPLE_PRIM_PATH = "/World/test_people"
TRAFFIC_PEOPLE_PRIM_PATH = "/World/peoples_test_02"


class PeopleToggleExtension(omni.ext.IExt):
    """
    Toggles visibility of animated people.

    People are pre-loaded during scene load so textures go through Kit's
    managed streaming pipeline.  The extension hides them on stage open
    (default = off) and toggles visibility on demand.
    Visibility is NOT baked into the USDA so Composer can always see them.

    Additionally manages traffic-density people (/World/peoples_test_02):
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

            def _set_visibility(visible: bool):
                try:
                    from pxr import UsdGeom
                    stage = omni.usd.get_context().get_stage()
                    if not stage:
                        return False
                    prim = stage.GetPrimAtPath(PEOPLE_PRIM_PATH)
                    if not prim.IsValid():
                        print(f"[people_toggle] prim {PEOPLE_PRIM_PATH} not found")
                        return False
                    img = UsdGeom.Imageable(prim)
                    if visible:
                        img.MakeVisible()
                    else:
                        img.MakeInvisible()
                    return True
                except Exception as e:
                    print(f"[people_toggle] visibility change failed: {e}")
                    return False

            def _set_traffic_visibility(visible: bool):
                """Hide or show the entire traffic people group."""
                try:
                    from pxr import UsdGeom
                    stage = omni.usd.get_context().get_stage()
                    if not stage:
                        return
                    parent = stage.GetPrimAtPath(TRAFFIC_PEOPLE_PRIM_PATH)
                    if not parent.IsValid():
                        return
                    img = UsdGeom.Imageable(parent)
                    if visible:
                        img.MakeVisible()
                    else:
                        img.MakeInvisible()
                except Exception:
                    pass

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
                    from pxr import UsdGeom
                    stage = omni.usd.get_context().get_stage()
                    if not stage:
                        return
                    parent = stage.GetPrimAtPath(TRAFFIC_PEOPLE_PRIM_PATH)
                    if not parent.IsValid():
                        print(f"[people_toggle] traffic prim {TRAFFIC_PEOPLE_PRIM_PATH} not found")
                        return

                    parent_img = UsdGeom.Imageable(parent)
                    parent_img.MakeVisible()

                    children = [c for c in parent.GetChildren() if c.IsValid()]
                    total = len(children)
                    if total == 0:
                        return

                    count = max(1, round(density / max_density * total))
                    count = min(count, total)

                    for i, child in enumerate(children):
                        img = UsdGeom.Imageable(child)
                        if i < count:
                            img.MakeVisible()
                        else:
                            img.MakeInvisible()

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
                ctx = omni.usd.get_context()
                stream = ctx.get_stage_event_stream()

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

                self._usd_sub = stream.create_subscription_to_pop(
                    _on_stage_event,
                    name="younite.people_toggle_extension/stage_events",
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
