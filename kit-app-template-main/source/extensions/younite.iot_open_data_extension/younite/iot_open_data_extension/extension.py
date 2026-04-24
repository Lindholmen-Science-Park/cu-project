import omni.ext


def _bird_eye_pan_target_base_on_screen(target_x: float, target_y_ground: float, target_z: float) -> bool:
    """Pan bird-eye rig on XZ so the **view-center ray** aims at ``(target_x, target_z)`` at the station.

    Keeps player Y and camera rig. Uses ray vs horizontal plane at ``target_y_ground`` when stable;
    if the ray is nearly parallel to the ground, falls back to an XZ line-aim so pan still converges.
    """
    try:
        import carb

        vt = str(carb.settings.get_settings().get("/younite/camera/viewType") or "")
        if vt != "birdEye":
            return False

        import omni.usd
        from pxr import Gf, Usd, UsdGeom

        from younite.usd_viewer_stage_core_extension.services.core_services.world_conventions import (
            PLAYER_CHARACTER_PATH,
            player_camera_path,
        )

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        player_path = str(PLAYER_CHARACTER_PATH)
        player_prim = stage.GetPrimAtPath(player_path)
        if not player_prim or not player_prim.IsValid():
            return False

        xform = UsdGeom.Xformable(player_prim)
        tr_op = xform.GetTranslateOp() or xform.AddTranslateOp()
        cur = tr_op.Get()
        if not cur:
            cur = Gf.Vec3d(0.0, 0.0, 0.0)
        px, py, pz = float(cur[0]), float(cur[1]), float(cur[2])
        y_plane = float(target_y_ground)
        tx, tz = float(target_x), float(target_z)
        max_step = 50_000.0
        tol_cm = 280.0

        def _cam_ray():
            cam_path = player_camera_path(player_path=player_path)
            cam_prim = stage.GetPrimAtPath(str(cam_path))
            if not (cam_prim and cam_prim.IsValid()):
                return None, None
            tc = UsdGeom.XformCache(Usd.TimeCode.Default())
            m = tc.GetLocalToWorldTransform(cam_prim)
            c = m.ExtractTranslation()
            fwd = m.TransformDir(Gf.Vec3d(0.0, 0.0, -1.0))
            fx, fy, fz = float(fwd[0]), float(fwd[1]), float(fwd[2])
            fl = (fx * fx + fy * fy + fz * fz) ** 0.5
            if fl < 1e-9:
                return None, None
            return (
                Gf.Vec3d(float(c[0]), float(c[1]), float(c[2])),
                Gf.Vec3d(fx / fl, fy / fl, fz / fl),
            )

        for _ in range(18):
            ray = _cam_ray()
            if ray[0] is None:
                break
            c, f = ray
            cx, cy, cz = float(c[0]), float(c[1]), float(c[2])
            fx, fy, fz = float(f[0]), float(f[1]), float(f[2])
            ix = iz = None
            # Prefer intersection of view-center ray with horizontal plane at station Y (bird-eye).
            if abs(fy) >= 0.015:
                t_hit = (y_plane - cy) / fy
                if t_hit > 0.0 and t_hit <= 5.0e6:
                    ix = cx + t_hit * fx
                    iz = cz + t_hit * fz
            # Near-parallel to ground: plane hit is unstable — aim in XZ (vertical line through target).
            if ix is None:
                den = fx * fx + fz * fz
                if den < 1e-12:
                    break
                t = ((tx - cx) * fx + (tz - cz) * fz) / den
                if t < 0.0:
                    t = 0.0
                ix = cx + t * fx
                iz = cz + t * fz
            ex = tx - float(ix)
            ez = tz - float(iz)
            mag = (ex * ex + ez * ez) ** 0.5
            if mag < tol_cm:
                break
            if mag > max_step:
                s = max_step / mag
                ex *= s
                ez *= s
            px += ex
            pz += ez
            tr_op.Set(Gf.Vec3d(px, py, pz))
            try:
                from omni.physxcct.scripts import utils as nv_utils

                cct = nv_utils.get_physx_cct_interface()
                if cct:
                    if hasattr(cct, "teleport"):
                        cct.teleport(player_path, px, py, pz)
                    elif hasattr(cct, "set_position"):
                        cct.set_position(player_path, px, py, pz)
            except Exception:
                pass

        return True
    except Exception:
        return False


def _handle_iot_focus_lat_lon(lat: float, lon: float) -> None:
    """Web list: in bird-eye, pan player on XZ only (keep height + rig); else ground teleport."""
    try:
        import carb
        from younite.usd_viewer_stage_core_extension import latlon_to_scene_xyz_for_teleport
        from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

        x, y_base, z = latlon_to_scene_xyz_for_teleport(lat, lon, 0.0, snap_to_ground=False)

        view_type = str(carb.settings.get_settings().get("/younite/camera/viewType") or "")
        if view_type == "birdEye":
            if _bird_eye_pan_target_base_on_screen(x, y_base, z):
                return

        xg, yg, zg = latlon_to_scene_xyz_for_teleport(lat, lon, 0.0)
        ts = get_teleport_service()
        if ts:
            ts.teleport_to_coordinates(xg, yg, zg)
    except Exception:
        pass


class IotOpenDataExtension(omni.ext.IExt):
    """Dev-only IoT: WAQI air-quality + GBFS bike-share payloads -> USD markers under /World/IoT_*."""

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._usd_sub = None
        self._air_svc = None
        self._bike_svc = None
        self._air_visible = False
        self._bike_visible = False

        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            from .air_quality_service import AirQualityStationsService
            from .bike_share_service import BikeShareStationsService

            for alias in (
                "iotAirQualityStations",
                "iotAirQualityToggle",
                "iotAirQualityFocusStation",
                "iotAirQualityHighlightStation",
                "iotBikeShareStations",
                "iotBikeShareToggle",
                "iotBikeShareFocusStation",
                "iotBikeShareHighlightStation",
            ):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(alias), alias)
                except Exception:
                    pass

            self._air_svc = AirQualityStationsService()
            self._bike_svc = BikeShareStationsService()
            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_air_stations(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                stations = payload.get("stations")
                if not isinstance(stations, list):
                    return
                try:
                    n = self._air_svc.sync_stations(stations)
                    self._air_visible = n > 0
                    if self._air_svc:
                        self._air_svc.set_group_visible(self._air_visible)
                except Exception:
                    pass

            def _on_air_toggle(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._air_visible = bool(payload.get("enabled", True))
                try:
                    if self._air_svc:
                        self._air_svc.set_group_visible(self._air_visible)
                except Exception:
                    pass

            def _on_air_focus(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                try:
                    lat = float(payload.get("lat"))
                    lon = float(payload.get("lon"))
                except (TypeError, ValueError):
                    return
                _handle_iot_focus_lat_lon(lat, lon)

            def _on_air_highlight(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                raw = payload.get("id")
                sid = None
                if raw is None or raw is False:
                    sid = None
                else:
                    sid = str(raw).strip() or None
                try:
                    if self._air_svc:
                        self._air_svc.set_highlight_station_id(sid)
                except Exception:
                    pass

            def _on_bike_stations(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                stations = payload.get("stations")
                if not isinstance(stations, list):
                    return
                try:
                    n = self._bike_svc.sync_stations(stations)
                    self._bike_visible = n > 0
                    if self._bike_svc:
                        self._bike_svc.set_group_visible(self._bike_visible)
                except Exception:
                    pass

            def _on_bike_toggle(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._bike_visible = bool(payload.get("enabled", True))
                try:
                    if self._bike_svc:
                        self._bike_svc.set_group_visible(self._bike_visible)
                except Exception:
                    pass

            def _on_bike_focus(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                try:
                    lat = float(payload.get("lat"))
                    lon = float(payload.get("lon"))
                except (TypeError, ValueError):
                    return
                _handle_iot_focus_lat_lon(lat, lon)

            def _on_bike_highlight(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                raw = payload.get("id")
                sid = None
                if raw is None or raw is False:
                    sid = None
                else:
                    sid = str(raw).strip() or None
                try:
                    if self._bike_svc:
                        self._bike_svc.set_highlight_station_id(sid)
                except Exception:
                    pass

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.iot_open_data/iotAirQualityStations",
                    event_name="iotAirQualityStations",
                    on_event=_on_air_stations,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.iot_open_data/iotAirQualityToggle",
                    event_name="iotAirQualityToggle",
                    on_event=_on_air_toggle,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.iot_open_data/iotAirQualityFocusStation",
                    event_name="iotAirQualityFocusStation",
                    on_event=_on_air_focus,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.iot_open_data/iotAirQualityHighlightStation",
                    event_name="iotAirQualityHighlightStation",
                    on_event=_on_air_highlight,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.iot_open_data/iotBikeShareStations",
                    event_name="iotBikeShareStations",
                    on_event=_on_bike_stations,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.iot_open_data/iotBikeShareToggle",
                    event_name="iotBikeShareToggle",
                    on_event=_on_bike_toggle,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.iot_open_data/iotBikeShareFocusStation",
                    event_name="iotBikeShareFocusStation",
                    on_event=_on_bike_focus,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.iot_open_data/iotBikeShareHighlightStation",
                    event_name="iotBikeShareHighlightStation",
                    on_event=_on_bike_highlight,
                    order=0,
                )
            )

            def _on_stage_event(e):
                try:
                    et = int(getattr(e, "type", 0))
                    from omni.usd import StageEventType

                    if et in (int(StageEventType.CLOSED), int(StageEventType.OPENED)):
                        if self._air_svc:
                            self._air_svc.clear()
                        if self._bike_svc:
                            self._bike_svc.clear()
                except Exception:
                    pass

            self._usd_sub = ed.observe_event(
                observer_name="younite.iot_open_data/stage",
                event_name="omni.usd@stage_event",
                on_event=_on_stage_event,
                order=0,
            )
        except Exception as e:
            print(f"[iot_open_data] startup failed: {e}")

    def on_shutdown(self):
        if getattr(self, "_usd_sub", None):
            self._usd_sub = None
        if getattr(self, "_subs", None):
            self._subs.clear()
        self._air_svc = None
        self._bike_svc = None
