"""
Shared CMS placement clipboard JSON and yellow facing-direction arrow visuals.
"""

from typing import Optional

from .stage_units import metres_to_stage

DIRECTION_LINE_LENGTH_M = 2.5
DIRECTION_LINE_WIDTH_M = 0.04
DIRECTION_LINE_COLOR = (1.0, 0.85, 0.0)  # gold/yellow


def jf(v: float) -> float:
    """JSON-friendly float: drop -0.0 / float noise for tiny magnitudes."""
    x = float(v)
    if abs(x) < 1e-9:
        return 0.0
    return x


def gf_rotation_from_extracted_matrix3d(m3):
    """Build ``Gf.Rotation`` from ``Gf.Matrix3d`` without ``Rotation(Matrix3d)``."""
    import math
    from pxr import Gf

    r00, r01, r02 = float(m3[0][0]), float(m3[0][1]), float(m3[0][2])
    r10, r11, r12 = float(m3[1][0]), float(m3[1][1]), float(m3[1][2])
    r20, r21, r22 = float(m3[2][0]), float(m3[2][1]), float(m3[2][2])

    trace = r00 + r11 + r22
    if trace > 0.0:
        s = 0.5 / math.sqrt(trace + 1.0)
        qw = 0.25 / s
        qx = (r21 - r12) * s
        qy = (r02 - r20) * s
        qz = (r10 - r01) * s
    elif r00 > r11 and r00 > r22:
        s = 2.0 * math.sqrt(max(0.0, 1.0 + r00 - r11 - r22))
        if s < 1e-8:
            return Gf.Rotation(Gf.Quatd(1.0, Gf.Vec3d(0.0, 0.0, 0.0)))
        qw = (r21 - r12) / s
        qx = 0.25 * s
        qy = (r01 + r10) / s
        qz = (r02 + r20) / s
    elif r11 > r22:
        s = 2.0 * math.sqrt(max(0.0, 1.0 + r11 - r00 - r22))
        if s < 1e-8:
            return Gf.Rotation(Gf.Quatd(1.0, Gf.Vec3d(0.0, 0.0, 0.0)))
        qw = (r02 - r20) / s
        qx = (r01 + r10) / s
        qy = 0.25 * s
        qz = (r12 + r21) / s
    else:
        s = 2.0 * math.sqrt(max(0.0, 1.0 + r22 - r00 - r11))
        if s < 1e-8:
            return Gf.Rotation(Gf.Quatd(1.0, Gf.Vec3d(0.0, 0.0, 0.0)))
        qw = (r10 - r01) / s
        qx = (r02 + r20) / s
        qy = (r12 + r21) / s
        qz = 0.25 * s

    n = math.sqrt(qw * qw + qx * qx + qy * qy + qz * qz)
    if n < 1e-12:
        return Gf.Rotation(Gf.Quatd(1.0, Gf.Vec3d(0.0, 0.0, 0.0)))
    qw, qx, qy, qz = qw / n, qx / n, qy / n, qz / n
    return Gf.Rotation(Gf.Quatd(qw, Gf.Vec3d(qx, qy, qz)))


def euler_xyz_deg_from_quat(qw, qx, qy, qz) -> list:
    """Quaternion ``(w, x, y, z)`` → rotateXYZ Euler degrees (matches ``xformOp:rotateXYZ``)."""
    from pxr import Gf

    rotation = Gf.Rotation(
        Gf.Quatd(float(qw), Gf.Vec3d(float(qx), float(qy), float(qz)))
    )
    angles = rotation.Decompose(
        Gf.Vec3d(1, 0, 0),
        Gf.Vec3d(0, 1, 0),
        Gf.Vec3d(0, 0, 1),
    )
    return [jf(float(angles[0])), jf(float(angles[1])), jf(float(angles[2]))]


def read_cms_placement_from_prim(prim) -> dict:
    """Build CMS ``placement`` fields from local xform ops (not world matrix)."""
    from pxr import UsdGeom

    position = None
    rotation = None
    single_axis = {"x": None, "y": None, "z": None}
    offset = [0.0, 0.0, 0.0]

    if not (prim and prim.IsValid()):
        return {
            "mode": "transform",
            "position": [0.0, 0.0, 0.0],
            "rotationEulerDeg": [0.0, 0.0, 0.0],
            "offset": offset,
        }

    xformable = UsdGeom.Xformable(prim)
    for op in xformable.GetOrderedXformOps():
        op_name = str(op.GetOpName())
        val = op.Get()
        if val is None:
            continue
        op_type = op.GetOpType()
        if op_type == UsdGeom.XformOp.TypeTranslate:
            if ":offset" in op_name:
                offset = [jf(float(val[0])), jf(float(val[1])), jf(float(val[2]))]
            elif position is None:
                position = [jf(float(val[0])), jf(float(val[1])), jf(float(val[2]))]
        elif op_type == UsdGeom.XformOp.TypeRotateXYZ:
            if ":spin" in op_name.lower():
                continue
            rotation = [jf(float(val[0])), jf(float(val[1])), jf(float(val[2]))]
        elif op_type == UsdGeom.XformOp.TypeOrient:
            # Avatars/Composer-placed prims store rotation as a quaternion
            # (xformOp:orient) rather than rotateXYZ. Convert so the copied
            # placement carries the real facing instead of dropping to zero.
            if ":spin" in op_name.lower():
                continue
            try:
                qw = float(val.GetReal())
                imag = val.GetImaginary()
                rotation = euler_xyz_deg_from_quat(qw, imag[0], imag[1], imag[2])
            except Exception:
                pass
        elif op_type == UsdGeom.XformOp.TypeRotateX:
            if ":spin" not in op_name.lower():
                single_axis["x"] = jf(float(val))
        elif op_type == UsdGeom.XformOp.TypeRotateY:
            if ":spin" not in op_name.lower():
                single_axis["y"] = jf(float(val))
        elif op_type == UsdGeom.XformOp.TypeRotateZ:
            if ":spin" not in op_name.lower():
                single_axis["z"] = jf(float(val))

    if rotation is None and any(v is not None for v in single_axis.values()):
        rotation = [
            single_axis["x"] or 0.0,
            single_axis["y"] or 0.0,
            single_axis["z"] or 0.0,
        ]

    if position is None:
        try:
            from pxr import UsdGeom as _UsdGeom

            world = _UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(
                __import__("pxr").Usd.TimeCode.Default()
            )
            t = world.ExtractTranslation()
            position = [jf(float(t[0])), jf(float(t[1])), jf(float(t[2]))]
        except Exception:
            position = [0.0, 0.0, 0.0]

    if rotation is None:
        rotation = [0.0, 0.0, 0.0]

    return {
        "mode": "transform",
        "position": position,
        "rotationEulerDeg": rotation,
        "offset": offset,
    }


def build_cms_geo_placement(geo_block: dict, rotation_euler_deg) -> dict:
    """Flat CMS placement: crs + coordinates + axisOrder (+ rotationEulerDeg)."""
    if not isinstance(geo_block, dict):
        return {}

    crs = str(geo_block.get("crs") or "")
    coords = list(geo_block.get("coordinates") or [])
    if len(coords) < 2:
        return {}

    crs_upper = crs.upper()
    is_wgs = "4326" in crs_upper or crs_upper in ("WGS84", "GOOGLE")
    if is_wgs:
        rounded = [jf(round(float(coords[0]), 8)), jf(round(float(coords[1]), 8))]
        if len(coords) >= 3:
            rounded.append(jf(round(float(coords[2]), 3)))
    else:
        rounded = [jf(round(float(c), 3)) for c in coords[:3]]

    placement: dict = {
        "crs": crs or ("EPSG:4326" if is_wgs else "EPSG:5845"),
        "coordinates": rounded,
        "axisOrder": str(
            geo_block.get("axisOrder") or ("lonLatHeight" if is_wgs else "eastNorthUp")
        ),
    }

    if rotation_euler_deg:
        rot = [jf(float(v)) for v in rotation_euler_deg]
        if any(abs(v) > 1e-9 for v in rot):
            placement["rotationEulerDeg"] = rot
    return placement


def read_local_xform_ops(prim) -> dict:
    """Read composed ``xformOp:translate`` + first ``rotateXYZ`` from *prim*."""
    from pxr import UsdGeom

    x, y, z = 0.0, 0.0, 0.0
    rot_x, rot_y, rot_z = 0.0, 0.0, 0.0
    if not (prim and prim.IsValid()):
        return {"x": x, "y": y, "z": z, "rotX": rot_x, "rotY": rot_y, "rotZ": rot_z}

    xformable = UsdGeom.Xformable(prim)
    for op in xformable.GetOrderedXformOps():
        val = op.Get()
        if val is None:
            continue
        if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
            x, y, z = jf(float(val[0])), jf(float(val[1])), jf(float(val[2]))
        elif op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
            rot_x = jf(float(val[0]))
            rot_y = jf(float(val[1]))
            rot_z = jf(float(val[2]))
    return {"x": x, "y": y, "z": z, "rotX": rot_x, "rotY": rot_y, "rotZ": rot_z}


def make_dot_material(stage, mat_path, color):
    from pxr import UsdShade, Sdf, Gf

    mat = UsdShade.Material.Define(stage, mat_path)
    shader = UsdShade.Shader.Define(stage, f"{mat_path}/Shader")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color))
    shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.85)
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.4)
    shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return mat


def _stage_wgs84_geo_block(x: float, y: float, z: float) -> dict:
    """Lat, lon, and stage Y. Same frame as Gate waypoint placement."""
    from younite.usd_viewer_stage_core_extension.services.core_services.gate_frame import (
        usd_to_wgs84_rh,
    )

    lon, lat, height = usd_to_wgs84_rh(x, y, z)
    return {
        "crs": "EPSG:4326",
        "coordinates": [
            jf(round(lat, 8)),
            jf(round(lon, 8)),
            jf(height),
        ],
        "axisOrder": "latLonHeight",
    }


def build_placement_clipboard_json(
    prim,
    *,
    include_full_diagnostic: bool = False,
    panel_local: Optional[dict] = None,
    panel_rotation_fallback: Optional[tuple] = None,
    essential_note_suffix: str = "",
    geo_error_context: str = "position",
    geo_wgs84_stage_height: bool = False,
) -> dict:
    """Return ``{clipboardJson, clipKind}`` or ``{error}`` for browser clipboard copy."""
    import json
    from pxr import Usd, UsdGeom, Gf

    if not (prim and prim.IsValid()):
        return {"error": "Prim is not valid"}

    try:
        xformable = UsdGeom.Xformable(prim)
        local_to_world = xformable.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        trans = local_to_world.ExtractTranslation()

        rot_m = local_to_world.ExtractRotationMatrix()
        rot_wx = rot_wy = rot_wz = 0.0
        world_rot = gf_rotation_from_extracted_matrix3d(rot_m)
        try:
            angles = world_rot.Decompose(
                Gf.Vec3d(1, 0, 0),
                Gf.Vec3d(0, 1, 0),
                Gf.Vec3d(0, 0, 1),
            )
            rot_wx = jf(float(angles[0]))
            rot_wy = jf(float(angles[1]))
            rot_wz = jf(float(angles[2]))
        except Exception:
            if panel_rotation_fallback is not None:
                rot_wx = jf(float(panel_rotation_fallback[0]))
                rot_wy = jf(float(panel_rotation_fallback[1]))
                rot_wz = jf(float(panel_rotation_fallback[2]))
            elif panel_local is not None:
                rot_wx = jf(float(panel_local["rotX"]))
                rot_wy = jf(float(panel_local["rotY"]))
                rot_wz = jf(float(panel_local["rotZ"]))

        row_major = []
        for i in range(4):
            row = local_to_world[i]
            row_major.extend([
                jf(float(row[0])), jf(float(row[1])),
                jf(float(row[2])), jf(float(row[3])),
            ])

        q = world_rot.GetQuat()
        qi = q.GetImaginary()
        quat_payload = {
            "w": jf(float(q.GetReal())),
            "x": jf(float(qi[0])),
            "y": jf(float(qi[1])),
            "z": jf(float(qi[2])),
        }

        scale_payload = {"x": 1.0, "y": 1.0, "z": 1.0}
        try:
            xf = Gf.Transform()
            xf.SetMatrix(local_to_world)
            sc = xf.GetScale()
            scale_payload = {
                "x": jf(float(sc[0])),
                "y": jf(float(sc[1])),
                "z": jf(float(sc[2])),
            }
        except Exception:
            pass

        local_panel = None
        rot_panel_block = None
        if panel_local is not None:
            panel_rx = jf(float(panel_local["rotX"]))
            panel_ry = jf(float(panel_local["rotY"]))
            panel_rz = jf(float(panel_local["rotZ"]))
            rot_panel_block = {"x": panel_rx, "y": panel_ry, "z": panel_rz}
            local_panel = {
                "translate": {
                    "x": jf(float(panel_local["x"])),
                    "y": jf(float(panel_local["y"])),
                    "z": jf(float(panel_local["z"])),
                },
                "rotateEulerDegXYZ": rot_panel_block,
            }

        tx, ty, tz = jf(float(trans[0])), jf(float(trans[1])), jf(float(trans[2]))

        cms_placement = read_cms_placement_from_prim(prim)
        rotation_euler = cms_placement.get("rotationEulerDeg")

        geo_payload_full: dict = {}
        if include_full_diagnostic and geo_wgs84_stage_height:
            try:
                geo_payload_full = {"wgs84": _stage_wgs84_geo_block(tx, ty, tz)}
            except Exception as exc:
                geo_payload_full = {"_notes": [f"geo resolution failed: {exc}"]}
        elif include_full_diagnostic:
            try:
                from younite.usd_viewer_stage_core_extension.services.core_services.crs_coordinate_service import (
                    world_xyz_to_geo_clipboard,
                )

                geo_resolved = world_xyz_to_geo_clipboard(tx, ty, tz)
                geo_notes = list(geo_resolved.get("notes") or [])
                geo_payload = {
                    k: geo_resolved.get(k)
                    for k in ("wgs84", "sweref5845", "cityTileLocalM")
                    if geo_resolved.get(k)
                }
                if geo_notes:
                    geo_payload["_notes"] = geo_notes
                geo_payload_full = {**geo_payload, "usdWorld": geo_resolved.get("usdWorld")}
            except Exception as exc:
                geo_payload_full = {"_notes": [f"geo resolution failed: {exc}"]}

        max_abs_delta = 0.0
        if rot_panel_block is not None:
            max_abs_delta = max(
                abs(rot_panel_block["x"] - rot_wx),
                abs(rot_panel_block["y"] - rot_wy),
                abs(rot_panel_block["z"] - rot_wz),
            )

        essential_note = (
            "CMS manifest placement: default copy = mode transform + position (OV) + "
            "rotationEulerDeg + offset; optional geo sibling for CRS rows. "
            "Full diagnostic adds matrix/quaternion verification."
            + essential_note_suffix
        )
        if max_abs_delta > 0.5:
            essential_note += (
                f" Panel vs world Euler differ by up to {max_abs_delta:.1f}° per axis."
            )

        prim_path_s = str(prim.GetPath())
        prim_name_s = prim.GetName()

        nested = {
            "primPath": prim_path_s,
            "primName": prim_name_s,
            "geo": geo_payload_full,
            "placement": cms_placement,
            "essential": {
                "geo": geo_payload_full,
                "placement": cms_placement,
                "location": {"x": tx, "y": ty, "z": tz},
                "rotationDegWorld": {"x": rot_wx, "y": rot_wy, "z": rot_wz},
                "rotationDegPanel": rot_panel_block,
                "units": (
                    "geo: WGS84 + SWEREF EPSG:5845 + city tile-local metres. "
                    "location: composed USD world. Angles: degrees."
                ),
                "note": essential_note,
            },
            "full": {
                "_note": (
                    "Verification bundle — compare with `essential`. "
                    "Remove `full` from emitted JSON once values are trusted."
                ),
                "coordinateSpace": "world",
                "notes": (
                    "translation: ExtractTranslation(localToWorld). "
                    "rotationQuaternion: orthogonal 3×3 → Quatd (trace method) → "
                    "Gf.Rotation(Quatd); Matrix3d ctor is not bound in this Kit build. "
                    "rotationDegXYZWorld: same as essential.rotationDegWorld "
                    "(Gf.Rotation.Decompose X,Y,Z), or panel fallback if Decompose fails. "
                    "matrix4RowMajor: Gf.Matrix4d rows 0..3. "
                    "scale: Gf.Transform.SetMatrix(localToWorld).GetScale(). "
                    "localXformPanel: composed xformOp translate + rotateXYZ from "
                    "GetOrderedXformOps (panel; may include session overrides)."
                ),
                "translation": {"x": tx, "y": ty, "z": tz},
                "scale": scale_payload,
                "rotationQuaternion": quat_payload,
                "rotationDegXYZWorld": {"x": rot_wx, "y": rot_wy, "z": rot_wz},
                "matrix4RowMajor": row_major,
                "localXformPanel": local_panel,
            },
        }

        if include_full_diagnostic:
            body = nested
            clip_kind = "full"
        else:
            # Default clipboard: OV transform placement (manifest mode: transform) plus
            # optional geo sibling for CRS-based manifest rows.
            body = dict(cms_placement)
            clip_kind = "transform"
            try:
                if geo_wgs84_stage_height:
                    body["geo"] = _stage_wgs84_geo_block(tx, ty, tz)
                else:
                    from younite.usd_viewer_stage_core_extension.services.core_services.crs_coordinate_service import (
                        world_xyz_to_geo_clipboard,
                    )

                    geo_resolved = world_xyz_to_geo_clipboard(tx, ty, tz)
                    if geo_resolved.get("wgs84"):
                        geo_block = geo_resolved.get("sweref5845") or geo_resolved.get("wgs84")
                        geo_placement = build_cms_geo_placement(geo_block, rotation_euler)
                        if geo_placement.get("crs"):
                            body["geo"] = {
                                k: geo_placement[k]
                                for k in ("crs", "coordinates", "axisOrder")
                                if k in geo_placement
                            }
            except Exception as exc:
                print(
                    f"[usd_edit] geo resolution skipped for clipboard ({geo_error_context}): {exc}"
                )

        return {
            "clipboardJson": json.dumps(body, indent=2),
            "clipKind": clip_kind,
        }
    except Exception as exc:
        return {"error": f"World transform failed: {exc}"}


def show_facing_direction_line(stage, line_path: str, prim) -> None:
    """Draw a yellow BasisCurves arrow from *prim* in its local forward (-Z) direction."""
    import math
    from pxr import Usd, UsdGeom, Gf

    if not stage or not (prim and prim.IsValid()):
        return

    local = read_local_xform_ops(prim)
    translate = Gf.Vec3d(local["x"], local["y"], local["z"])
    rotate = Gf.Vec3d(local["rotX"], local["rotY"], local["rotZ"])

    rx = math.radians(rotate[0])
    ry = math.radians(rotate[1])

    fwd_x = -math.sin(ry) * math.cos(rx)
    fwd_y = math.sin(rx)
    fwd_z = -math.cos(ry) * math.cos(rx)

    length = metres_to_stage(DIRECTION_LINE_LENGTH_M, stage)
    width = metres_to_stage(DIRECTION_LINE_WIDTH_M, stage)
    start = Gf.Vec3f(float(translate[0]), float(translate[1]), float(translate[2]))
    end = Gf.Vec3f(
        float(translate[0] + fwd_x * length),
        float(translate[1] + fwd_y * length),
        float(translate[2] + fwd_z * length),
    )

    head_len = length * 0.18
    head_spread = head_len * 0.45
    fwd_norm = math.sqrt(fwd_x ** 2 + fwd_z ** 2) or 1.0
    perp_x = -fwd_z / fwd_norm
    perp_z = fwd_x / fwd_norm
    back_x = -fwd_x / (math.sqrt(fwd_x ** 2 + fwd_z ** 2) or 1.0)
    back_z = -fwd_z / (math.sqrt(fwd_x ** 2 + fwd_z ** 2) or 1.0)

    arrow_l = Gf.Vec3f(
        float(end[0] + back_x * head_len + perp_x * head_spread),
        float(end[1]),
        float(end[2] + back_z * head_len + perp_z * head_spread),
    )
    arrow_r = Gf.Vec3f(
        float(end[0] + back_x * head_len - perp_x * head_spread),
        float(end[1]),
        float(end[2] + back_z * head_len - perp_z * head_spread),
    )

    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, Usd.EditTarget(session)):
        curves = UsdGeom.BasisCurves.Define(stage, line_path)
        curves.CreateTypeAttr("linear")
        curves.CreateCurveVertexCountsAttr([2, 2, 2])
        curves.CreatePointsAttr([start, end, end, arrow_l, end, arrow_r])
        curves.CreateWidthsAttr([width] * 6)
        curves.GetDisplayColorAttr().Set([Gf.Vec3f(*DIRECTION_LINE_COLOR)])


def clear_facing_direction_line(stage, line_path: str) -> None:
    from pxr import Usd, UsdGeom

    if not stage:
        return

    prim = stage.GetPrimAtPath(line_path)
    if prim and prim.IsValid():
        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, Usd.EditTarget(session)):
            UsdGeom.Imageable(prim).MakeInvisible()
            stage.RemovePrim(line_path)
