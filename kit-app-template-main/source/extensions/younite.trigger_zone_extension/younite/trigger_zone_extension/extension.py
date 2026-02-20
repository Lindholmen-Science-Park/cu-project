import omni.ext

from .services.trigger_zone_service import TriggerZoneService


def _resolve_prim_position(prim_path: str):
    """Resolve a USD prim path to its world-space (x, y, z) position."""
    try:
        import omni.usd
        from pxr import Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return None
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return None
        cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        m = cache.GetLocalToWorldTransform(prim)
        if hasattr(m, "ExtractTranslation"):
            t = m.ExtractTranslation()
            return (float(t[0]), float(t[1]), float(t[2]))
        return (float(m[3][0]), float(m[3][1]), float(m[3][2]))
    except Exception:
        return None


class TriggerZoneExtension(omni.ext.IExt):
    """
    Spatial trigger zones.

    Other extensions (or the web app) create zones via the ``triggerZoneCreate``
    event.  Each frame the service checks the player's XZ distance against all
    active zones and dispatches ``triggerZoneEntered`` when the player is inside
    the radius.  One-shot zones auto-remove after firing.
    """

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._update_sub = None
        self._service = None

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
                dispatch_to_events2,
            )

            ed = carb.eventdispatcher.get_eventdispatcher()

            for evt_name in ("triggerZoneCreate", "triggerZoneRemove", "triggerZoneClearAll"):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(evt_name), evt_name)
                except Exception:
                    pass

            # ------ player position accessor (lazy; player_core may start later) ------

            def _get_player_position():
                try:
                    from younite.usd_viewer_player_core_extension import extension as _pc_mod
                    inst = getattr(_pc_mod, "_instance", None)
                    if inst:
                        svc = inst.get_player_location_service()
                        if svc:
                            return svc.get_player_world_position()
                except Exception:
                    pass
                return None

            # ------ service + enter callback ------

            def _on_zone_entered(zone):
                try:
                    dispatch_to_events2("triggerZoneEntered", {
                        "zoneId": zone.zone_id,
                        "zoneType": zone.zone_type,
                        "payload": zone.payload,
                    })
                    print(f"[trigger_zone] Zone entered: {zone.zone_id} (type={zone.zone_type})")
                except Exception as e:
                    print(f"[trigger_zone] dispatch failed: {e}")

            self._service = TriggerZoneService(get_player_position=_get_player_position)
            self._service.on_enter(_on_zone_entered)

            # ------ inbound event handlers ------

            def _on_create(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                zone_id = str(payload.get("zoneId") or payload.get("zone_id") or "")
                if not zone_id:
                    return

                position = None
                pos_raw = payload.get("position")
                if isinstance(pos_raw, (list, tuple)) and len(pos_raw) >= 3:
                    position = (float(pos_raw[0]), float(pos_raw[1]), float(pos_raw[2]))
                elif isinstance(pos_raw, dict):
                    position = (
                        float(pos_raw.get("x", 0)),
                        float(pos_raw.get("y", 0)),
                        float(pos_raw.get("z", 0)),
                    )

                prim_path = payload.get("primPath") or payload.get("prim_path")
                if position is None and prim_path:
                    position = _resolve_prim_position(str(prim_path))

                if position is None:
                    print(f"[trigger_zone] Cannot resolve position for zone {zone_id}")
                    return

                radius = float(payload.get("radius", 150.0))
                zone_type = str(payload.get("zoneType") or payload.get("zone_type") or "generic")
                one_shot = payload.get("oneShot")
                if one_shot is None:
                    one_shot = payload.get("one_shot", True)
                zone_payload = payload.get("payload") or {}
                if not isinstance(zone_payload, dict):
                    zone_payload = {}

                self._service.add_zone(
                    zone_id=zone_id,
                    position=position,
                    radius=radius,
                    zone_type=zone_type,
                    one_shot=bool(one_shot),
                    payload=zone_payload,
                )
                print(f"[trigger_zone] Zone created: {zone_id} at ({position[0]:.1f}, {position[1]:.1f}, {position[2]:.1f}) r={radius}")

            def _on_remove(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                zone_id = str(payload.get("zoneId") or payload.get("zone_id") or "")
                if zone_id and self._service:
                    removed = self._service.remove_zone(zone_id)
                    if removed:
                        print(f"[trigger_zone] Zone removed: {zone_id}")

            def _on_clear(evt):
                if self._service:
                    self._service.clear_all()
                    print("[trigger_zone] All zones cleared")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.trigger_zone_extension/triggerZoneCreate",
                    event_name="triggerZoneCreate",
                    on_event=_on_create,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.trigger_zone_extension/triggerZoneRemove",
                    event_name="triggerZoneRemove",
                    on_event=_on_remove,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.trigger_zone_extension/triggerZoneClearAll",
                    event_name="triggerZoneClearAll",
                    on_event=_on_clear,
                    order=0,
                )
            )

            # ------ per-frame proximity check ------

            app = kit_app.get_app()
            self._update_sub = app.get_update_event_stream().create_subscription_to_pop(
                self._on_update,
                name="TriggerZone Update",
            )

            # ------ clear zones on scene switch ------

            try:
                ctx = __import__("omni.usd").usd.get_context()
                stream = ctx.get_stage_event_stream()

                def _on_stage_event(e):
                    try:
                        from omni.usd import StageEventType
                        if int(getattr(e, "type", 0)) == int(StageEventType.OPENED):
                            if self._service:
                                self._service.clear_all()
                                print("[trigger_zone] Zones cleared (stage opened)")
                    except Exception:
                        pass

                self._stage_sub = stream.create_subscription_to_pop(
                    _on_stage_event,
                    name="younite.trigger_zone_extension/stage_events",
                )
            except Exception:
                self._stage_sub = None

            print("[trigger_zone] started")
        except Exception as e:
            print(f"[trigger_zone] startup failed: {e}")

    def _on_update(self, event):
        try:
            dt = float(getattr(event, "dt", 0.0)) or (1.0 / 60.0)
            if self._service:
                self._service.update(dt)
        except Exception:
            pass

    def on_shutdown(self):
        if getattr(self, "_update_sub", None):
            self._update_sub = None
        if getattr(self, "_stage_sub", None):
            self._stage_sub = None
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []
        if getattr(self, "_service", None):
            self._service.clear_all()
        self._service = None
