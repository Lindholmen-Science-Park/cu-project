import omni.ext


PEOPLE_PRIM_PATH = "/World/test_people"


class PeopleToggleExtension(omni.ext.IExt):
    """
    Toggles visibility of animated people.

    People are pre-loaded during scene load so textures go through Kit's
    managed streaming pipeline.  The extension hides them on stage open
    (default = off) and toggles visibility on demand.
    Visibility is NOT baked into the USDA so Composer can always see them.
    """

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._usd_sub = None
        self._enabled = False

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

            def _on_toggle(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._enabled = bool(payload.get("enabled", not self._enabled))
                print(f"[people_toggle] people {'enabled' if self._enabled else 'disabled'}")
                _set_visibility(self._enabled)
                dispatch_to_events2("peopleToggleStatus", {"enabled": self._enabled})

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.people_toggle_extension/peopleToggle",
                    event_name="peopleToggle",
                    on_event=_on_toggle,
                    order=0,
                )
            )

            # Hide people on stage open (default = off).
            # Visibility is set programmatically so Composer is unaffected.
            try:
                ctx = omni.usd.get_context()
                stream = ctx.get_stage_event_stream()

                def _on_stage_event(e):
                    try:
                        from omni.usd import StageEventType
                        et = int(getattr(e, "type", 0))
                        if et == int(StageEventType.OPENED):
                            self._enabled = False
                            _set_visibility(False)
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
