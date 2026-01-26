import carb


def apply_sky_control(raw_payload) -> None:
    """Apply sky/environment controls to the current USD stage.

    Kept as a Kit-facing service because it mutates the live USD stage and is driven
    via messaging events (skyControlRequest).
    """
    try:
        import omni.usd
        from pxr import UsdGeom, Usd

        from ...message_utils import normalize_event_payload

        payload = normalize_event_payload(raw_payload)

        # Ensure payload is a dict
        if not isinstance(payload, dict):
            return

        # Get the USD stage
        stage = omni.usd.get_context().get_stage()
        if not stage:
            carb.log_error("No USD stage available for sky control")
            return

        # Find Environment prim (environment.core reads from here)
        env_prim = stage.GetPrimAtPath("/Environment")
        if not env_prim or not env_prim.IsValid():
            for alt_path in [
                "/World/Environment",
                "/main_scene/Environment",
                "/World/SkyEnvironment",
                "/World/main_scene/Environment",
                "/World/main_scene/World/Environment",
            ]:
                alt_prim = stage.GetPrimAtPath(alt_path)
                if alt_prim and alt_prim.IsValid():
                    env_prim = alt_prim
                    break

        if not env_prim or not env_prim.IsValid():
            return

        # Find sky shader prim (for shader-level attributes)
        env_base = str(env_prim.GetPath())
        sky_shader_candidates = [
            f"{env_base}/sky/Looks/SkyMaterial/Shader",
            f"{env_base}/sky/Looks/ProceduralSky/Shader",
            "/World/Environment/sky/Looks/SkyMaterial/Shader",
            "/Environment/sky/Looks/SkyMaterial/Shader",
            "/World/Environment/sky/Looks/ProceduralSky/Shader",
            "/Environment/sky/Looks/ProceduralSky/Shader",
        ]
        sky_shader_prim = None
        for candidate in sky_shader_candidates:
            prim = stage.GetPrimAtPath(candidate)
            if prim and prim.IsValid():
                sky_shader_prim = prim
                break

        # Find sun positioning prims for calculating sun position
        axis_sha_paths = [
            f"{env_base}/sky/AxisNorth/AxisLatitude/AxisSHA",
            "/World/Environment/sky/AxisNorth/AxisLatitude/AxisSHA",
            "/Environment/sky/AxisNorth/AxisLatitude/AxisSHA",
        ]
        axis_declination_paths = [
            f"{env_base}/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination",
            "/World/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination",
            "/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination",
        ]
        axis_azimuth_paths = [
            f"{env_base}/sky/AxisNorth/AxisAzimuth",
            "/World/Environment/sky/AxisNorth/AxisAzimuth",
            "/Environment/sky/AxisNorth/AxisAzimuth",
        ]
        axis_elevation_paths = [
            f"{env_base}/sky/AxisNorth/AxisAzimuth/AxisElevation",
            "/World/Environment/sky/AxisNorth/AxisAzimuth/AxisElevation",
            "/Environment/sky/AxisNorth/AxisAzimuth/AxisElevation",
        ]

        axis_sha_prim = next((stage.GetPrimAtPath(p) for p in axis_sha_paths if stage.GetPrimAtPath(p)), None)
        axis_declination_prim = next((stage.GetPrimAtPath(p) for p in axis_declination_paths if stage.GetPrimAtPath(p)), None)
        axis_azimuth_prim = next((stage.GetPrimAtPath(p) for p in axis_azimuth_paths if stage.GetPrimAtPath(p)), None)
        axis_elevation_prim = next((stage.GetPrimAtPath(p) for p in axis_elevation_paths if stage.GetPrimAtPath(p)), None)

        # Find DistantLight (sun)
        distant_light_candidates = [
            f"{env_base}/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination/DistantLight",
            "/World/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination/DistantLight",
            "/Environment/sky/AxisNorth/AxisLatitude/AxisSHA/AxisDeclination/DistantLight",
        ]
        distant_light_prim = None
        for candidate in distant_light_candidates:
            prim = stage.GetPrimAtPath(candidate)
            if prim and prim.IsValid():
                distant_light_prim = prim
                break

        # Use session layer to edit attributes (required for referenced USD files)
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
                    carb.log_error(f"Error setting {attr_name}: {e}")
                    return False

            def calculate_solar_angles(time_of_day, day_of_year, latitude=51.426):
                sha_degrees = 15.0 * (12.0 - time_of_day)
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

            # Read existing values for calculations if not provided
            current_time = payload.get("timeOfDay", None)
            current_day = payload.get("dayOfYear", None)
            current_lat = payload.get("latitude", None)

            latitude = 57.7089  # Default: Gothenburg, Sweden
            if current_lat is not None:
                latitude = float(current_lat)
            elif sky_shader_prim:
                lat_attr = sky_shader_prim.GetAttribute("inputs:Latitude")
                if lat_attr:
                    latitude = lat_attr.Get() or latitude

            day_of_year = 100.0
            if current_day is not None:
                day_of_year = float(current_day)
            elif sky_shader_prim:
                day_attr = sky_shader_prim.GetAttribute("inputs:DayOfYear")
                if day_attr:
                    day_of_year = day_attr.Get() or day_of_year

            time_of_day = 14.0
            if current_time is not None:
                time_of_day = float(current_time)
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

            # Time of Day
            if "timeOfDay" in payload:
                time_of_day = float(payload["timeOfDay"])
                if env_prim:
                    set_attribute(env_prim, "time:current", time_of_day, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:TimeOfDay", time_of_day, float)
                    if recalculate_sun and solar_angles:
                        set_attribute(sky_shader_prim, "inputs:SHA", solar_angles["sha"], float)

                if recalculate_sun and solar_angles and axis_sha_prim:
                    sha_rotation_x = 180.0 - solar_angles["sha"]
                    rot_attr = axis_sha_prim.GetAttribute("xformOp:rotateZYX")
                    if rot_attr:
                        current_rot = rot_attr.Get()
                        new_rot = Gf.Vec3d(
                            sha_rotation_x,
                            current_rot[1] if current_rot else 0.0,
                            current_rot[2] if current_rot else 0.0,
                        )
                        rot_attr.Set(new_rot)
                    else:
                        xformable = UsdGeom.Xformable(axis_sha_prim)
                        op = xformable.AddRotateZYXOp()
                        if op:
                            op.Set(Gf.Vec3d(sha_rotation_x, 0.0, 0.0))

                if recalculate_sun and solar_angles and axis_azimuth_prim:
                    azimuth_rotation_y = solar_angles["azimuth"]
                    rot_attr = axis_azimuth_prim.GetAttribute("xformOp:rotateZYX")
                    if rot_attr:
                        current_rot = rot_attr.Get()
                        new_rot = Gf.Vec3d(
                            current_rot[0] if current_rot else 0.0,
                            azimuth_rotation_y,
                            current_rot[2] if current_rot else 0.0,
                        )
                        rot_attr.Set(new_rot)
                    else:
                        xformable = UsdGeom.Xformable(axis_azimuth_prim)
                        op = xformable.AddRotateZYXOp()
                        if op:
                            op.Set(Gf.Vec3d(0.0, azimuth_rotation_y, 0.0))

                if recalculate_sun and solar_angles and axis_elevation_prim and sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:Elevation", solar_angles["elevation"], float)
                    elevation_rotation_z = solar_angles["elevation"]
                    rot_attr = axis_elevation_prim.GetAttribute("xformOp:rotateZYX")
                    if rot_attr:
                        current_rot = rot_attr.Get()
                        new_rot = Gf.Vec3d(
                            current_rot[0] if current_rot else 0.0,
                            current_rot[1] if current_rot else 0.0,
                            elevation_rotation_z,
                        )
                        rot_attr.Set(new_rot)
                    else:
                        xformable = UsdGeom.Xformable(axis_elevation_prim)
                        op = xformable.AddRotateZYXOp()
                        if op:
                            op.Set(Gf.Vec3d(0.0, 0.0, elevation_rotation_z))

                if recalculate_sun and solar_angles and sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:Azimuth", solar_angles["azimuth"], float)

                if distant_light_prim:
                    if recalculate_sun and solar_angles and solar_angles["elevation"] <= 0:
                        set_attribute(distant_light_prim, "inputs:intensity", 0.0, float)
                    elif recalculate_sun and solar_angles and solar_angles["elevation"] < 10:
                        intensity = 2000.0 * (solar_angles["elevation"] / 10.0)
                        set_attribute(distant_light_prim, "inputs:intensity", intensity, float)
                    elif time_of_day < 6 or time_of_day >= 20:
                        set_attribute(distant_light_prim, "inputs:intensity", 0.0, float)
                    elif time_of_day < 8 or time_of_day >= 18:
                        set_attribute(distant_light_prim, "inputs:intensity", 2000.0, float)
                    else:
                        set_attribute(distant_light_prim, "inputs:intensity", 5000.0, float)

            # Cloud Coverage
            if "cloudCoverage" in payload:
                cloud_coverage = float(payload["cloudCoverage"])
                if env_prim:
                    set_attribute(env_prim, "weather:cloud_coverage", cloud_coverage, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:CloudCoverage", cloud_coverage, float)

            # Haze
            if "haze" in payload:
                haze_value = float(payload["haze"])
                if env_prim:
                    set_attribute(env_prim, "weather:haze", haze_value, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:haze", haze_value, float)

            # Day of Year
            if "dayOfYear" in payload:
                day_of_year = float(payload["dayOfYear"])
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:DayOfYear", day_of_year, float)
                if recalculate_sun:
                    solar_angles = calculate_solar_angles(time_of_day, day_of_year, latitude)
                    if axis_declination_prim:
                        declination_rotation_z = solar_angles["declination"]
                        rot_attr = axis_declination_prim.GetAttribute("xformOp:rotateZYX")
                        if rot_attr:
                            current_rot = rot_attr.Get()
                            new_rot = Gf.Vec3d(
                                current_rot[0] if current_rot else 0.0,
                                current_rot[1] if current_rot else 0.0,
                                declination_rotation_z,
                            )
                            rot_attr.Set(new_rot)
                        else:
                            xformable = UsdGeom.Xformable(axis_declination_prim)
                            op = xformable.AddRotateZYXOp()
                            if op:
                                op.Set(Gf.Vec3d(0.0, 0.0, declination_rotation_z))
                    if sky_shader_prim:
                        set_attribute(sky_shader_prim, "inputs:Declination", solar_angles["declination"], float)
                        set_attribute(sky_shader_prim, "inputs:Elevation", solar_angles["elevation"], float)
                        set_attribute(sky_shader_prim, "inputs:Azimuth", solar_angles["azimuth"], float)

            # Latitude
            if "latitude" in payload:
                latitude = float(payload["latitude"])
                if env_prim:
                    set_attribute(env_prim, "location:latitude", latitude, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:Latitude", latitude, float)
                solar_angles = calculate_solar_angles(time_of_day, day_of_year, latitude)
                if axis_sha_prim:
                    sha_rotation_x = 180.0 - solar_angles["sha"]
                    rot_attr = axis_sha_prim.GetAttribute("xformOp:rotateZYX")
                    if rot_attr:
                        current_rot = rot_attr.Get()
                        new_rot = Gf.Vec3d(
                            sha_rotation_x,
                            current_rot[1] if current_rot else 0.0,
                            current_rot[2] if current_rot else 0.0,
                        )
                        rot_attr.Set(new_rot)
                if axis_declination_prim:
                    declination_rotation_z = solar_angles["declination"]
                    rot_attr = axis_declination_prim.GetAttribute("xformOp:rotateZYX")
                    if rot_attr:
                        current_rot = rot_attr.Get()
                        new_rot = Gf.Vec3d(
                            current_rot[0] if current_rot else 0.0,
                            current_rot[1] if current_rot else 0.0,
                            declination_rotation_z,
                        )
                        rot_attr.Set(new_rot)
                if axis_azimuth_prim:
                    azimuth_rotation_y = solar_angles["azimuth"]
                    rot_attr = axis_azimuth_prim.GetAttribute("xformOp:rotateZYX")
                    if rot_attr:
                        current_rot = rot_attr.Get()
                        new_rot = Gf.Vec3d(
                            current_rot[0] if current_rot else 0.0,
                            azimuth_rotation_y,
                            current_rot[2] if current_rot else 0.0,
                        )
                        rot_attr.Set(new_rot)
                if axis_elevation_prim:
                    elevation_rotation_z = solar_angles["elevation"]
                    rot_attr = axis_elevation_prim.GetAttribute("xformOp:rotateZYX")
                    if rot_attr:
                        current_rot = rot_attr.Get()
                        new_rot = Gf.Vec3d(
                            current_rot[0] if current_rot else 0.0,
                            current_rot[1] if current_rot else 0.0,
                            elevation_rotation_z,
                        )
                        rot_attr.Set(new_rot)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:SHA", solar_angles["sha"], float)
                    set_attribute(sky_shader_prim, "inputs:Declination", solar_angles["declination"], float)
                    set_attribute(sky_shader_prim, "inputs:Elevation", solar_angles["elevation"], float)
                    set_attribute(sky_shader_prim, "inputs:Azimuth", solar_angles["azimuth"], float)

            # Longitude
            if "longitude" in payload:
                longitude = float(payload["longitude"])
                if env_prim:
                    set_attribute(env_prim, "location:longitude", longitude, float)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:Longitude", longitude, float)

            # Cumulus Enabled
            if "cumulusEnabled" in payload:
                cumulus_enabled = bool(payload["cumulusEnabled"])
                if env_prim:
                    set_attribute(env_prim, "weather:cumulus_enabled", cumulus_enabled, bool)
                if sky_shader_prim:
                    set_attribute(sky_shader_prim, "inputs:CumulusEnabled", cumulus_enabled, bool)

        # Force render update to pick up sky changes
        try:
            from omni.kit.viewport.utility import get_active_viewport

            viewport = get_active_viewport()
            if viewport:
                viewport.set_active_camera(viewport.get_active_camera())
        except Exception as e:
            carb.log_warn(f"Could not force viewport refresh: {e}")

    except Exception as e:
        carb.log_error(f"Error handling sky control: {e}")
        import traceback

        carb.log_error(f"Traceback: {traceback.format_exc()}")

