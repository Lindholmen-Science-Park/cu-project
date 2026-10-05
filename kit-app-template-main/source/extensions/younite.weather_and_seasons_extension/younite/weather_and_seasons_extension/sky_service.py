"""
Sky control: applies time-of-day, clouds, and sun direction to the dynamic sky.
Enforces minimum light intensities so the scene is never pitch black (references may load with 0 or low values).
"""

# Weather presets: cloud_coverage (-0.5 blue sky to 0.5 overcast),
# sun/dome intensity, sun color (RGB — warm white for clear, cool blue-gray for storms)
WEATHER_PRESETS = {
    "clearSky":      {"cloud_coverage": -0.5, "cumulus": True,  "distant": 2600, "dome": 0.9,  "sun_color": (1.0, 0.98, 0.95), "rain": 0.0, "snow": 0.0},
    "partlyCloudy":  {"cloud_coverage":  0.0, "cumulus": True,  "distant": 2400, "dome": 0.85, "sun_color": (0.95, 0.95, 0.95), "rain": 0.0, "snow": 0.0},
    "cloudy":        {"cloud_coverage":  0.3, "cumulus": True,  "distant": 2100, "dome": 0.7,  "sun_color": (0.85, 0.87, 0.92), "rain": 0.0, "snow": 0.0},
    "overcast":      {"cloud_coverage":  0.5, "cumulus": True,  "distant": 1500, "dome": 0.55, "sun_color": (0.75, 0.78, 0.85), "rain": 0.0, "snow": 0.0},
    "foggy":         {"cloud_coverage":  0.5, "cumulus": True,  "distant":  900, "dome": 0.35, "sun_color": (0.6, 0.63, 0.72),  "rain": 0.0, "snow": 0.0, "fog": 0.5},
    "rainy":         {"cloud_coverage":  0.5, "cumulus": True,  "distant":  900, "dome": 0.35, "sun_color": (0.6, 0.63, 0.72),  "rain": 0.5, "snow": 0.0},
    "snowy":         {"cloud_coverage":  0.5, "cumulus": True,  "distant":  900, "dome": 0.35, "sun_color": (0.6, 0.63, 0.72),  "rain": 0.0, "snow": 0.5},
    "darkStorm":     {"cloud_coverage":  0.5, "cumulus": True,  "distant":  500, "dome": 0.2,  "sun_color": (0.45, 0.48, 0.58), "rain": 1.0, "snow": 0.0},
    "lightSnow":     {"cloud_coverage":  0.35, "cumulus": True, "distant": 2100, "dome": 0.65, "sun_color": (0.88, 0.9, 0.95),   "rain": 0.0, "snow": 0.5},
    "heavySnow":     {"cloud_coverage":  0.5, "cumulus": True,  "distant": 1300, "dome": 0.45, "sun_color": (0.72, 0.76, 0.88),  "rain": 0.0, "snow": 1.0},
}


_desired_rain: float = 0.0
_desired_snow: float = 0.0


def get_desired_precipitation() -> tuple[float, float]:
    """Return (rain_intensity, snow_intensity) regardless of current view type."""
    return (_desired_rain, _desired_snow)


def _is_bird_eye() -> bool:
    try:
        import carb
        return carb.settings.get_settings().get("/younite/camera/viewType") == "birdEye"
    except Exception:
        return False


def apply_sky_control(raw_payload):
    """Apply sky/environment controls to the current USD stage.

    Sets Environment-prim properties, shader inputs, AND axis rotations
    (AxisSHA, AxisDeclination, AxisAzimuth, AxisElevation) to position the
    DistantLight consistently with the DomeLight sky texture.

    Returns:
        "ok" if environment and DistantLight were found and time-of-day applied.
        "no_env" if /World/Environment was missing.
        "no_light" if Environment existed but DistantLight was not found.
    """
    try:
        import omni.usd
        from pxr import UsdGeom, Usd

        from younite.messaging_core_extension.message_utils import normalize_event_payload
        from .hdr_sky import apply_hdr_sky

        payload = normalize_event_payload(raw_payload)

        if not isinstance(payload, dict):
            return "ok"

        stage = omni.usd.get_context().get_stage()
        if not stage:
            print("[sky] No USD stage available for sky control")
            return "no_env"

        env_prim = stage.GetPrimAtPath("/World/Environment")

        if not env_prim or not env_prim.IsValid():
            print("[sky] /World/Environment not found or invalid — sky control skipped (stage may still be loading)")
            return "no_env"

        env_base = str(env_prim.GetPath())
        sky_shader_prim = stage.GetPrimAtPath(f"{env_base}/sky/Looks/SkyMaterial/Shader")
        if not sky_shader_prim or not sky_shader_prim.IsValid():
            sky_shader_prim = None

        axis_sha_prim = stage.GetPrimAtPath(f"{env_base}/sky/AxisNorth/AxisLatitude/AxisSHA")
        axis_declination_prim = stage.GetPrimAtPath(f"{env_base}/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination")
        axis_azimuth_prim = stage.GetPrimAtPath(f"{env_base}/sky/AxisNorth/AxisAzimuth")
        axis_elevation_prim = stage.GetPrimAtPath(f"{env_base}/sky/AxisNorth/AxisAzimuth/AxisElevation")
        if not axis_sha_prim or not axis_sha_prim.IsValid():
            axis_sha_prim = None
        if not axis_declination_prim or not axis_declination_prim.IsValid():
            axis_declination_prim = None
        if not axis_azimuth_prim or not axis_azimuth_prim.IsValid():
            axis_azimuth_prim = None
        if not axis_elevation_prim or not axis_elevation_prim.IsValid():
            axis_elevation_prim = None

        distant_light_prim = stage.GetPrimAtPath(f"{env_base}/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination/DistantLight")
        if not distant_light_prim or not distant_light_prim.IsValid():
            distant_light_prim = None

        dome_light_prim = stage.GetPrimAtPath(f"{env_base}/sky/DomeLight")
        if not dome_light_prim or not dome_light_prim.IsValid():
            dome_light_prim = None

        use_hdr = False

        edit_context = Usd.EditContext(stage, Usd.EditTarget(stage.GetSessionLayer()))

        with edit_context:
            import math
            from pxr import Sdf, Gf

            def set_attribute(prim, attr_name, value, attr_type=float):
                if not prim:
                    return False
                attr = prim.GetAttribute(attr_name)
                if not attr:
                    if attr_type == float:
                        attr = prim.CreateAttribute(attr_name, Sdf.ValueTypeNames.Float)
                    elif attr_type == bool:
                        attr = prim.CreateAttribute(attr_name, Sdf.ValueTypeNames.Bool)
                    elif attr_type == int:
                        attr = prim.CreateAttribute(attr_name, Sdf.ValueTypeNames.Int)
                    else:
                        return False
                if not attr:
                    return False
                try:
                    if attr_type == bool:
                        converted_value = bool(value)
                    elif attr_type == int:
                        converted_value = int(value)
                    else:
                        converted_value = float(value)
                    return attr.Set(converted_value)
                except Exception as e:
                    print(f"[sky] Error setting {attr_name}: {e}")
                    return False

            def calculate_solar_angles(time_of_day, day_of_year, latitude=51.426):
                sha_degrees = 15.0 * (time_of_day - 12.0)
                declination_rad = math.radians(360.0 * (284.0 + day_of_year) / 365.0)
                declination_degrees = 23.45 * math.sin(declination_rad)

                lat_rad = math.radians(latitude)
                sha_rad = math.radians(sha_degrees)
                dec_rad = math.radians(declination_degrees)

                elevation_rad = math.asin(
                    math.sin(lat_rad) * math.sin(dec_rad)
                    + math.cos(lat_rad) * math.cos(dec_rad) * math.cos(sha_rad)
                )
                elevation_degrees = math.degrees(elevation_rad)

                if elevation_degrees > 0:
                    az_cos = (math.sin(dec_rad) - math.sin(elevation_rad) * math.sin(lat_rad)) / (
                        math.cos(elevation_rad) * math.cos(lat_rad)
                    )
                    az_cos = max(-1.0, min(1.0, az_cos))
                    azimuth_rad = math.acos(az_cos)
                    if sha_degrees > 0:
                        azimuth_degrees = 180.0 - math.degrees(azimuth_rad)
                    else:
                        azimuth_degrees = 180.0 + math.degrees(azimuth_rad)
                else:
                    azimuth_degrees = 180.0

                return {
                    "sha": sha_degrees,
                    "declination": declination_degrees,
                    "elevation": elevation_degrees,
                    "azimuth": azimuth_degrees,
                }

            current_time = payload.get("timeOfDay", None)
            current_day = payload.get("dayOfYear", None)
            current_lat = payload.get("latitude", None)

            def _to_float(val, default):
                if val is None:
                    return default
                try:
                    return float(val)
                except (TypeError, ValueError):
                    return default

            latitude = 57.7089
            if current_lat is not None:
                latitude = _to_float(current_lat, latitude)
            elif sky_shader_prim:
                lat_attr = sky_shader_prim.GetAttribute("inputs:Latitude")
                if lat_attr:
                    latitude = lat_attr.Get() or latitude

            day_of_year = 187.0
            if current_day is not None:
                day_of_year = _to_float(current_day, day_of_year)
            elif sky_shader_prim:
                day_attr = sky_shader_prim.GetAttribute("inputs:DayOfYear")
                if day_attr:
                    day_of_year = day_attr.Get() or day_of_year

            time_of_day = 12.0
            if current_time is not None:
                time_of_day = _to_float(current_time, time_of_day)
            elif sky_shader_prim:
                time_attr = sky_shader_prim.GetAttribute("inputs:TimeOfDay")
                if time_attr:
                    time_of_day = time_attr.Get() or time_of_day

            recalculate_sun = (
                "timeOfDay" in payload or "dayOfYear" in payload or "latitude" in payload
            )
            solar_angles = None
            if recalculate_sun:
                solar_angles = calculate_solar_angles(time_of_day, day_of_year, latitude)

            def _set_axis_rotation(axis_prim, component, value):
                """Set one component (0=X, 1=Y, 2=Z in rotateZYX vec) on an axis prim."""
                if not axis_prim:
                    return
                rot_attr = axis_prim.GetAttribute("xformOp:rotateZYX")
                if rot_attr:
                    cur = rot_attr.Get()
                    vals = list(cur) if cur else [0.0, 0.0, 0.0]
                    vals[component] = value
                    rot_attr.Set(Gf.Vec3d(*vals))
                else:
                    xf = UsdGeom.Xformable(axis_prim)
                    op = xf.AddRotateZYXOp()
                    if op:
                        vals = [0.0, 0.0, 0.0]
                        vals[component] = value
                        op.Set(Gf.Vec3d(*vals))

            if "timeOfDay" in payload:
                time_of_day = _to_float(payload["timeOfDay"], time_of_day)
                if env_prim:
                    set_attribute(env_prim, "time:current", time_of_day, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:TimeOfDay", time_of_day, float)
                    if recalculate_sun and solar_angles:
                        set_attribute(sky_shader_prim, "inputs:SHA", solar_angles["sha"], float)
                        set_attribute(sky_shader_prim, "inputs:Elevation", solar_angles["elevation"], float)
                        set_attribute(sky_shader_prim, "inputs:Azimuth", solar_angles["azimuth"], float)

                if recalculate_sun and solar_angles:
                    _set_axis_rotation(axis_sha_prim, 0, 180.0 - solar_angles["sha"])
                    _set_axis_rotation(axis_azimuth_prim, 1, solar_angles["azimuth"])
                    _set_axis_rotation(axis_elevation_prim, 2, solar_angles["elevation"])

            if "cloudCoverage" in payload:
                raw_coverage = _to_float(payload["cloudCoverage"], 0.5)
                cloud_coverage = raw_coverage - 0.5
                if env_prim:
                    set_attribute(env_prim, "weather:cloud_coverage", cloud_coverage, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:CloudCoverage", cloud_coverage, float)

            if "dayOfYear" in payload:
                day_of_year = _to_float(payload["dayOfYear"], day_of_year)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:DayOfYear", day_of_year, float)
                if recalculate_sun:
                    solar_angles = calculate_solar_angles(time_of_day, day_of_year, latitude)
                    _set_axis_rotation(axis_declination_prim, 2, solar_angles["declination"])
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, "inputs:Declination", solar_angles["declination"], float)
                        set_attribute(sky_shader_prim, "inputs:Elevation", solar_angles["elevation"], float)
                        set_attribute(sky_shader_prim, "inputs:Azimuth", solar_angles["azimuth"], float)

            if "latitude" in payload:
                latitude = _to_float(payload["latitude"], latitude)
                if env_prim:
                    set_attribute(env_prim, "location:latitude", latitude, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:Latitude", latitude, float)
                solar_angles = calculate_solar_angles(time_of_day, day_of_year, latitude)
                _set_axis_rotation(axis_sha_prim, 0, 180.0 - solar_angles["sha"])
                _set_axis_rotation(axis_declination_prim, 2, solar_angles["declination"])
                _set_axis_rotation(axis_azimuth_prim, 1, solar_angles["azimuth"])
                _set_axis_rotation(axis_elevation_prim, 2, solar_angles["elevation"])
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:SHA", solar_angles["sha"], float)
                    set_attribute(sky_shader_prim, "inputs:Declination", solar_angles["declination"], float)
                    set_attribute(sky_shader_prim, "inputs:Elevation", solar_angles["elevation"], float)
                    set_attribute(sky_shader_prim, "inputs:Azimuth", solar_angles["azimuth"], float)

            if "longitude" in payload:
                longitude = _to_float(payload["longitude"], 11.97)
                if env_prim:
                    set_attribute(env_prim, "location:longitude", longitude, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:Longitude", longitude, float)

            if "cumulusEnabled" in payload:
                cumulus_enabled = bool(payload["cumulusEnabled"])
                if env_prim:
                    set_attribute(env_prim, "weather:cumulus_enabled", cumulus_enabled, bool)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:CumulusEnabled", cumulus_enabled, bool)

            if "weatherPreset" in payload:
                preset_key = str(payload["weatherPreset"])
                preset = WEATHER_PRESETS.get(preset_key)
                if preset:
                    cc = preset["cloud_coverage"]
                    cu = preset["cumulus"]
                    if env_prim:
                        set_attribute(env_prim, "weather:cloud_coverage", cc, float)
                        set_attribute(env_prim, "weather:cumulus_enabled", cu, bool)
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, "inputs:CloudCoverage", cc, float)
                        set_attribute(sky_shader_prim, "inputs:CumulusEnabled", cu, bool)
                    if distant_light_prim:
                        set_attribute(distant_light_prim, "inputs:intensity", preset["distant"], float)
                        sc = preset.get("sun_color", (1.0, 0.98, 0.95))
                        color_attr = distant_light_prim.GetAttribute("inputs:color")
                        if color_attr:
                            color_attr.Set(Gf.Vec3f(sc[0], sc[1], sc[2]))
                        else:
                            distant_light_prim.CreateAttribute("inputs:color", Sdf.ValueTypeNames.Color3f).Set(
                                Gf.Vec3f(sc[0], sc[1], sc[2])
                            )
                    if dome_light_prim:
                        set_attribute(dome_light_prim, "inputs:intensity", preset["dome"], float)
                    try:
                        global _desired_rain, _desired_snow
                        from .rain_service import start_rain, stop_rain
                        from .snow_service import start_snow, stop_snow
                        from .wet_ground_service import set_wet
                        rain_intensity = float(preset.get("rain", 0.0))
                        snow_intensity = float(preset.get("snow", 0.0))
                        _desired_rain = rain_intensity
                        _desired_snow = snow_intensity
                        precipitation = rain_intensity > 0 or snow_intensity > 0
                        bird_eye = _is_bird_eye()
                        if snow_intensity > 0:
                            stop_rain()
                            if not bird_eye:
                                start_snow(snow_intensity)
                        elif rain_intensity > 0:
                            stop_snow()
                            if not bird_eye:
                                start_rain(rain_intensity)
                        else:
                            stop_rain()
                            stop_snow()
                        set_wet("weather", precipitation, stage=stage)
                    except Exception:
                        pass
                    try:
                        from .fog_service import FogService
                        fog_intensity = preset.get("fog", 0.0)
                        FogService().set_fog(enabled=fog_intensity > 0, intensity=fog_intensity)
                    except Exception:
                        pass
                    print(f"[sky] Weather preset applied: {preset_key}")
                else:
                    print(f"[sky] Unknown weather preset: {preset_key}")

            if "weatherPreset" not in payload:
                MIN_DOME_INTENSITY = 0.5
                MIN_DISTANT_INTENSITY = 1800.0
                if dome_light_prim:
                    attr = dome_light_prim.GetAttribute("inputs:intensity")
                    if attr:
                        try:
                            val = attr.Get()
                            if val is not None and float(val) < MIN_DOME_INTENSITY:
                                set_attribute(dome_light_prim, "inputs:intensity", MIN_DOME_INTENSITY, float)
                        except (TypeError, ValueError):
                            set_attribute(dome_light_prim, "inputs:intensity", MIN_DOME_INTENSITY, float)
                    else:
                        set_attribute(dome_light_prim, "inputs:intensity", MIN_DOME_INTENSITY, float)
                if distant_light_prim:
                    attr = distant_light_prim.GetAttribute("inputs:intensity")
                    if attr:
                        try:
                            val = attr.Get()
                            if val is not None and float(val) < MIN_DISTANT_INTENSITY:
                                set_attribute(distant_light_prim, "inputs:intensity", MIN_DISTANT_INTENSITY, float)
                        except (TypeError, ValueError):
                            set_attribute(distant_light_prim, "inputs:intensity", MIN_DISTANT_INTENSITY, float)
                    else:
                        set_attribute(distant_light_prim, "inputs:intensity", MIN_DISTANT_INTENSITY, float)

            use_hdr = apply_hdr_sky(
                stage,
                env_base,
                payload,
                time_of_day=time_of_day,
                day_of_year=day_of_year,
                latitude=latitude,
                solar_angles=calculate_solar_angles,
                weather_presets=WEATHER_PRESETS,
            )

        # Refresh the viewport camera after lights are ready so weather
        # changes take effect. Do not poke during player-ready / IBL cycle.
        lights_ready = False
        try:
            import carb

            lights_ready = bool(carb.settings.get_settings().get("/younite/stage/initialized"))
        except Exception:
            lights_ready = False
        if lights_ready:
            try:
                from omni.kit.viewport.utility import get_active_viewport

                viewport = get_active_viewport()
                if viewport:
                    viewport.set_active_camera(viewport.get_active_camera())
            except Exception:
                pass

        if not distant_light_prim and not use_hdr:
            return "no_light"
        print("[sky] Sky control applied")
        return "ok"

    except Exception as e:
        print(f"[sky] Error handling sky control: {e}")
        import traceback
        print(traceback.format_exc())
        return "no_env"


_ENV_PATH = "/World/Environment"
_HDR_DOME_PATH = f"{_ENV_PATH}/Sunny_Sky/sky"
# Dome recentre only — never write shader CloudTime (per-frame or 1 Hz).
_FOLLOW_EPSILON_M = 8.0
_FOLLOW_INTERVAL_S = 0.35
# Alternating offset so each startup refresh differs from the last one.
# A same-value write is a Hydra no-op, which is why the sky stays black
# until Overview moves the camera and the translate actually changes.
_refresh_nudge_m = 0.5
_REFRESH_HOLD_FRAMES = 8

_runtime_sub = None
_last_follow = None
_follow_age = 0.0


def _event_dt(event) -> float:
    try:
        payload = getattr(event, "payload", None) or {}
        if isinstance(payload, dict):
            dt = float(payload.get("dt", 0.0))
            if dt > 0.0:
                return dt
    except Exception:
        pass
    return 1.0 / 60.0


def _viewport_camera_world_pos():
    try:
        import omni.usd
        from omni.kit.viewport.utility import get_active_viewport
        from pxr import Usd, UsdGeom

        viewport = get_active_viewport()
        if not viewport:
            return None
        cam_path = viewport.get_active_camera()
        if not cam_path:
            return None
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return None
        prim = stage.GetPrimAtPath(cam_path)
        if not prim or not prim.IsValid():
            return None
        matrix = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        t = matrix.ExtractTranslation()
        return (float(t[0]), float(t[1]), float(t[2]))
    except Exception:
        return None


def snap_sky_dome_to_camera() -> bool:
    """Place ``/World/Environment`` on the viewport camera.

    Cumulus ``SkySphere`` stays scale 10000 (~100 m on the metre stage). The
    city is kilometres across and offset from origin; growing the mesh is not
    safe. The camera must sit at the dome centre or the sky is black.
    Returns True if a snap was written.
    """
    global _last_follow
    try:
        import omni.usd
        from pxr import Gf, Usd, UsdGeom

        pos = _viewport_camera_world_pos()
        if pos is None:
            return False
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        env = stage.GetPrimAtPath(_ENV_PATH)
        if not env or not env.IsValid():
            return False

        with Usd.EditContext(stage, stage.GetSessionLayer()):
            tr = env.GetAttribute("xformOp:translate")
            if not tr:
                UsdGeom.Xformable(env).AddTranslateOp()
                tr = env.GetAttribute("xformOp:translate")
            if not tr:
                return False
            tr.Set(Gf.Vec3d(pos[0], pos[1], pos[2]))
            _last_follow = pos
        return True
    except Exception:
        return False


async def refresh_sky_dome(app) -> None:
    """Force the renderer to rebuild the dome background.

    Startup snaps write the camera position the dome already has, and Hydra
    ignores that. The old refresh nudged half a metre and snapped back within
    two frames, so the net change was often dropped too. Overview works
    because the bird-eye camera leaves a new translate in place.

    The HDR dome is infinite, so a lasting sub-metre offset does not move the
    picture. Each call uses the other offset and holds it for several frames.
    """
    global _last_follow, _refresh_nudge_m
    try:
        import omni.usd
        from pxr import Gf, Usd

        pos = _viewport_camera_world_pos()
        stage = omni.usd.get_context().get_stage()
        env = stage.GetPrimAtPath(_ENV_PATH) if stage else None
        if pos is None or not env or not env.IsValid():
            return
        nudge = _refresh_nudge_m
        _refresh_nudge_m = 1.0 if nudge < 0.75 else 0.5
        target = (pos[0], pos[1] + nudge, pos[2])
        dome = stage.GetPrimAtPath(_HDR_DOME_PATH)
        intensity = dome.GetAttribute("intensity") if dome and dome.IsValid() else None
        original = intensity.Get() if intensity else None
        with Usd.EditContext(stage, stage.GetSessionLayer()):
            tr = env.GetAttribute("xformOp:translate")
            if not tr:
                return
            tr.Set(Gf.Vec3d(*target))
            if intensity and original is not None:
                intensity.Set(float(original) + 1.0)
        _last_follow = target
        for _ in range(_REFRESH_HOLD_FRAMES):
            await app.next_update_async()
        if intensity and original is not None:
            with Usd.EditContext(stage, stage.GetSessionLayer()):
                intensity.Set(float(original))
        from omni.kit.viewport.utility import get_active_viewport

        viewport = get_active_viewport()
        if viewport:
            viewport.set_active_camera(viewport.get_active_camera())
        print(f"[sky] dome refresh held offset {nudge:.1f} m for {_REFRESH_HOLD_FRAMES} frames")
    except Exception as exc:
        print(f"[sky] dome refresh failed: {exc}")


def log_sky_state(tag: str) -> None:
    """One-line sky diagnostic: camera vs dome centre, sky sphere / dome light state."""
    try:
        import omni.usd
        from omni.kit.viewport.utility import get_active_viewport
        from pxr import Usd, UsdGeom, UsdShade

        stage = omni.usd.get_context().get_stage()
        if not stage:
            print(f"[sky:state] {tag} no stage")
            return
        viewport = get_active_viewport()
        cam_path = viewport.get_active_camera() if viewport else None
        cam = _viewport_camera_world_pos()
        tc = Usd.TimeCode.Default()

        def _fmt(v):
            return "None" if v is None else "(%.1f, %.1f, %.1f)" % (v[0], v[1], v[2])

        env = stage.GetPrimAtPath(_ENV_PATH)
        env_tr = None
        sess_tr = None
        if env and env.IsValid():
            attr = env.GetAttribute("xformOp:translate")
            env_tr = attr.Get() if attr else None
            spec = stage.GetSessionLayer().GetAttributeAtPath(f"{_ENV_PATH}.xformOp:translate")
            sess_tr = spec.default if spec else None

        sphere = stage.GetPrimAtPath(f"{_ENV_PATH}/sky/AxisNorth/SkySphere")
        sphere_info = "missing"
        if sphere and sphere.IsValid():
            m = UsdGeom.Xformable(sphere).ComputeLocalToWorldTransform(tc)
            c = m.ExtractTranslation()
            scale = m.GetRow3(0).GetLength()
            dist = None
            if cam is not None:
                dist = ((cam[0] - c[0]) ** 2 + (cam[1] - c[1]) ** 2 + (cam[2] - c[2]) ** 2) ** 0.5
            vis = UsdGeom.Imageable(sphere).ComputeVisibility(tc)
            mat, _ = UsdShade.MaterialBindingAPI(sphere).ComputeBoundMaterial()
            sphere_info = "centre=%s scale=%.3g camDist=%s vis=%s mat=%s" % (
                _fmt(c), scale, "None" if dist is None else "%.2f" % dist, vis,
                mat.GetPath() if mat else None,
            )

        dome = stage.GetPrimAtPath(_HDR_DOME_PATH)
        if not dome or not dome.IsValid():
            dome = stage.GetPrimAtPath(f"{_ENV_PATH}/sky/DomeLight")
        dome_info = "missing"
        if dome and dome.IsValid():
            inten = dome.GetAttribute("intensity")
            if not inten or not inten.Get():
                inten = dome.GetAttribute("inputs:intensity")
            tex = dome.GetAttribute("texture:file")
            tex_val = tex.Get() if tex else None
            resolved = getattr(tex_val, "resolvedPath", "") if tex_val else ""
            dome_info = "path=%s vis=%s intensity=%s tex=%s" % (
                dome.GetPath(),
                UsdGeom.Imageable(dome).ComputeVisibility(tc),
                inten.Get() if inten else None,
                resolved or ("UNRESOLVED(%s)" % tex_val if tex_val else "none"),
            )

        mdl = "missing"
        shader = stage.GetPrimAtPath(f"{_ENV_PATH}/sky/Looks/SkyMaterial/Shader")
        if shader and shader.IsValid():
            src = shader.GetAttribute("info:mdl:sourceAsset")
            val = src.Get() if src else None
            mdl = getattr(val, "resolvedPath", "") or "UNRESOLVED(%s)" % val

        print(
            f"[sky:state] {tag} cam={cam_path} {_fmt(cam)} envTr={_fmt(env_tr)} "
            f"sessionTr={_fmt(sess_tr)} lastFollow={_fmt(_last_follow)} "
            f"sphere[{sphere_info}] dome[{dome_info}] mdl={mdl}"
        )
    except Exception as exc:
        print(f"[sky:state] {tag} failed: {exc}")


def _on_sky_runtime_update(event) -> None:
    global _follow_age
    if _last_follow is None:
        snap_sky_dome_to_camera()
        return
    dt = _event_dt(event)
    _follow_age += dt
    if _follow_age < _FOLLOW_INTERVAL_S:
        return
    _follow_age = 0.0
    pos = _viewport_camera_world_pos()
    if pos is None:
        return
    last = _last_follow
    dx = pos[0] - last[0]
    dy = pos[1] - last[1]
    dz = pos[2] - last[2]
    if dx * dx + dy * dy + dz * dz < _FOLLOW_EPSILON_M * _FOLLOW_EPSILON_M:
        return
    snap_sky_dome_to_camera()


def start_sky_runtime() -> None:
    """Recentre the environment dome when the camera walks away."""
    global _runtime_sub, _last_follow, _follow_age
    if _runtime_sub is not None:
        return
    _last_follow = None
    _follow_age = 0.0
    try:
        import carb.eventdispatcher
        import omni.kit.app

        ed = carb.eventdispatcher.get_eventdispatcher()
        _runtime_sub = ed.observe_event(
            observer_name="younite.weather_and_seasons_extension/sky_service/runtime",
            event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
            on_event=_on_sky_runtime_update,
            order=0,
        )
    except Exception as exc:
        print(f"[sky] runtime start failed: {exc}")


def stop_sky_runtime() -> None:
    global _runtime_sub, _last_follow
    _runtime_sub = None
    _last_follow = None


