"""Sunny Sky HDR rig driven by the quick-menu clock, season, and weather.

The photographic dome cannot move its sun up and down. Clock time scales
brightness and yaws the whole rig so the baked sun and the distant light stay
aligned. Season and weather scale that noon baseline further.

Noon intensities match ``dynamic_environment.usda``. CU season days
(spring 80, summer 172, autumn 266, winter 355) fall in the bands below.
Startup day 187 is summer.
"""

from pxr import Gf, Sdf, UsdGeom

# Noon baseline. Summer midday uses these as-is.
DOME_NOON = 800.0
SUN_NOON = 2200.0

# day_end, name, sun scale, dome scale, color
# Autumn and winter drop the sun harder than the dome so the sky stays
# readable while white surfaces stop clipping.
_SEASONS = (
    (120, "spring", 0.88, 0.92, (0.90, 0.95, 1.00)),
    (230, "summer", 1.00, 1.00, (1.00, 0.98, 0.95)),
    (310, "autumn", 0.55, 0.72, (1.00, 0.68, 0.40)),
    (366, "winter", 0.38, 0.52, (0.60, 0.72, 1.00)),
)

_DOME_REL = "Sunny_Sky/sky"
_SUN_REL = "Sunny_Sky/DistantLight"
_ROOT_REL = "Sunny_Sky"

_time = 12.0
_day = 187.0
_latitude = 57.7089
_weather = "partlyCloudy"


def apply_hdr_sky(stage, env_base, payload, *, time_of_day, day_of_year, latitude, solar_angles, weather_presets) -> bool:
    """Write the rig on the current edit target. Returns False when the rig is absent."""
    root, dome, sun = _rig_prims(stage, env_base)
    if root is None:
        return False
    _note_payload(payload, time_of_day, day_of_year, latitude, weather_presets)
    _write_rig(root, dome, sun, solar_angles, weather_presets)
    return True


def _rig_prims(stage, env_base):
    root = stage.GetPrimAtPath(f"{env_base}/{_ROOT_REL}")
    dome = stage.GetPrimAtPath(f"{env_base}/{_DOME_REL}")
    sun = stage.GetPrimAtPath(f"{env_base}/{_SUN_REL}")
    if root and root.IsValid() and dome and dome.IsValid() and sun and sun.IsValid():
        return root, dome, sun
    return None, None, None


def _note_payload(payload, time_of_day, day_of_year, latitude, weather_presets) -> None:
    global _time, _day, _latitude, _weather
    if "timeOfDay" in payload:
        _time = float(time_of_day)
    if "dayOfYear" in payload:
        _day = float(day_of_year)
    if "latitude" in payload:
        _latitude = float(latitude)
    preset = str(payload.get("weatherPreset", ""))
    if preset in weather_presets:
        _weather = preset


def _write_rig(root, dome, sun, solar_angles, weather_presets) -> None:
    name, sun_scale, dome_scale, season_color = _season(_day)
    weather_sun, weather_dome, weather_color = _weather_scale(_weather, weather_presets)
    gain = _clock_gain(_time)
    color = _hour_color(_time, _mul_color(season_color, weather_color))
    dome_intensity = DOME_NOON * gain * dome_scale * weather_dome
    sun_intensity = SUN_NOON * gain * sun_scale * weather_sun
    _set_float(dome, "intensity", dome_intensity)
    _set_float(sun, "intensity", sun_intensity)
    _set_color(dome, color)
    _set_color(sun, color)
    angles = solar_angles(_time, _day, _latitude)
    _set_yaw(root, float(angles["azimuth"]) - 180.0)
    print(
        f"[sky] hdr {name} time={_time:.1f} day={_day:.0f} "
        f"sun={sun_intensity:.0f} dome={dome_intensity:.0f}"
    )


def _season(day_of_year: float):
    day = float(day_of_year) % 365.0
    for day_end, name, sun_scale, dome_scale, color in _SEASONS:
        if day <= day_end:
            return name, sun_scale, dome_scale, color
    return _SEASONS[-1][1:]


def _clock_gain(hour: float) -> float:
    """1.0 around midday, about 0.78 at 08:00, about 0.37 at 19:00, 0.15 at midnight."""
    hour = float(hour) % 24.0
    span = abs(hour - 12.5)
    if span <= 2.5:
        return 1.0
    if span >= 8.5:
        return 0.15
    t = (span - 2.5) / 6.0
    smooth = t * t * (3.0 - 2.0 * t)
    return 1.0 + (0.15 - 1.0) * smooth


def _hour_color(hour: float, base):
    """Noon keeps the season color. Evening warms. Night cools."""
    gain = _clock_gain(hour)
    if gain >= 0.85:
        return base
    if gain <= 0.2:
        return _lerp_color(base, (0.45, 0.55, 0.85), 0.65)
    return _lerp_color(base, (1.0, 0.72, 0.48), 0.40)


def _weather_scale(preset_key: str, weather_presets):
    """Sun and dome scales relative to partlyCloudy."""
    preset = weather_presets.get(preset_key) or weather_presets["partlyCloudy"]
    base = weather_presets["partlyCloudy"]
    sun = float(preset["distant"]) / float(base["distant"])
    dome = float(preset["dome"]) / float(base["dome"])
    return sun, dome, preset.get("sun_color", (1.0, 0.98, 0.95))


def _lerp_color(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _mul_color(a, b):
    return tuple(a[i] * b[i] for i in range(3))


def _set_float(prim, name: str, value: float) -> None:
    attr = prim.GetAttribute(name)
    if not attr or not attr.IsValid():
        attr = prim.CreateAttribute(name, Sdf.ValueTypeNames.Float)
    attr.Set(float(value))


def _set_color(prim, rgb) -> None:
    attr = prim.GetAttribute("inputs:color")
    if not attr or not attr.IsValid():
        attr = prim.CreateAttribute("inputs:color", Sdf.ValueTypeNames.Color3f)
    attr.Set(Gf.Vec3f(float(rgb[0]), float(rgb[1]), float(rgb[2])))


def _set_yaw(root, yaw_deg: float) -> None:
    attr = root.GetAttribute("xformOp:rotateY")
    if attr and attr.IsValid():
        attr.Set(float(yaw_deg))
        return
    op = UsdGeom.Xformable(root).AddRotateYOp()
    if op:
        op.Set(float(yaw_deg))
