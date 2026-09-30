"""Point-click feet/eye pose vs PhysX CCT center, used when entering WASD.

Point-and-click keeps ``PlayerCharacter`` at the feet and ``first_person_camera``
at the authored eye height (~1.70 m). CCT ``set_position`` is the collision
*center*. Parking that center on the floor makes PhysX push the prim upward
(scene ``maxDepenetrationVelocity`` is 0.1 m/s), so the eye line ends above
point-and-click. This module places the center above the feet and lowers the
camera local Y by the same offset.
"""

from __future__ import annotations

from typing import Any

# USD capsule stub in player_character.usda (cylinder + hemispheres), not eye height.
CCT_CAPSULE_HEIGHT_FALLBACK_M = 0.22

AUTHORED_EYE_ATTR = "_cct_authored_eye_m"
CENTER_OFFSET_ATTR = "_cct_center_offset_m"


def clamp_step_offset(player_path: str) -> None:
    """PhysX requires stepOffset < capsule height. Authored 0.40 m climbs a 0.22 m stub."""
    try:
        import omni.usd as _omni_usd

        stage = _omni_usd.get_context().get_stage()
        player_prim = stage.GetPrimAtPath(player_path) if stage else None
        if not player_prim or not player_prim.IsValid():
            return
        height_m = _capsule_total_height_m(player_prim)
        step_m = min(0.12, max(0.05, float(height_m) * 0.45))
        attr = player_prim.GetAttribute("physxCharacterController:stepOffset")
        if not attr or not attr.IsValid():
            return
        current = attr.Get()
        if current is not None and float(current) <= step_m + 1e-4:
            return
        attr.Set(float(step_m))
        print(f"[player_core] CCT stepOffset clamped to {step_m:.2f} m (capsule {height_m:.2f} m)")
    except Exception as e:
        print(f"[player_core] CCT stepOffset clamp failed: {e}")


def bind_eye_to_point_click(host: Any, player_path: str, cct: Any) -> None:
    """Place the CCT center above the current feet and remember the camera offset."""
    try:
        from younite.usd_viewer_stage_core_extension.services.core_services.camera_height import (
            read_first_person_camera_height_m,
        )

        feet = _read_feet_world(player_path)
        if not feet:
            return
        offset = _center_offset_m(player_path, cct)
        authored_eye = float(read_first_person_camera_height_m())
        setattr(host, CENTER_OFFSET_ATTR, float(offset))
        setattr(host, AUTHORED_EYE_ATTR, authored_eye)
        set_cct_center(cct, player_path, feet[0], float(feet[1]) + float(offset), feet[2])
        set_camera_local_y(player_path, authored_eye - float(offset))
        print(
            f"[player_core] CCT center {offset:.2f} m above feet; "
            f"camera local Y {authored_eye - offset:.2f} m "
            f"(authored eye {authored_eye:.2f} m)"
        )
    except Exception as e:
        print(f"[player_core] CCT pose sync failed: {e}")


def hold_eye_height(host: Any, player_path: str) -> None:
    """Re-apply the lowered camera local Y while CCT is active."""
    authored = getattr(host, AUTHORED_EYE_ATTR, None)
    offset = getattr(host, CENTER_OFFSET_ATTR, None)
    if authored is None or offset is None:
        return
    set_camera_local_y(player_path, float(authored) - float(offset))


def restore_authored_eye(host: Any, player_path: str) -> None:
    """Put the camera back at the point-click eye height and drop the WASD offset."""
    authored = getattr(host, AUTHORED_EYE_ATTR, None)
    if authored is not None:
        set_camera_local_y(player_path, float(authored))
    setattr(host, AUTHORED_EYE_ATTR, None)
    setattr(host, CENTER_OFFSET_ATTR, None)


def set_cct_center(cct: Any, player_path: str, x: float, y: float, z: float) -> None:
    """``set_position`` is the collision center and takes ``carb.Double3``."""
    if not cct:
        return
    try:
        import carb

        pos = carb.Double3(float(x), float(y), float(z))
        if hasattr(cct, "set_position"):
            cct.set_position(player_path, pos)
        elif hasattr(cct, "teleport"):
            cct.teleport(player_path, pos)
    except Exception as e:
        print(f"[player_core] CCT set_position failed: {e}")


def set_camera_local_y(player_path: str, local_y_m: float) -> None:
    try:
        import omni.usd as _omni_usd
        from pxr import Gf, UsdGeom

        from younite.usd_viewer_stage_core_extension.services.core_services.world_conventions import (
            PLAYER_FIRST_PERSON_CAMERA_NAME,
            player_camera_path,
        )

        stage = _omni_usd.get_context().get_stage()
        if not stage:
            return
        cam_path = player_camera_path(
            player_path=str(player_path),
            camera_name=PLAYER_FIRST_PERSON_CAMERA_NAME,
        )
        cam_prim = stage.GetPrimAtPath(cam_path)
        if not cam_prim or not cam_prim.IsValid():
            return
        tr = UsdGeom.Xformable(cam_prim).GetTranslateOp()
        if not tr:
            return
        cur = tr.Get()
        tr.Set(Gf.Vec3d(float(cur[0]), float(local_y_m), float(cur[2])))
    except Exception:
        pass


def _capsule_total_height_m(player_prim) -> float:
    try:
        from pxr import UsdGeom

        cap = UsdGeom.Capsule(player_prim)
        if cap:
            radius = float(cap.GetRadiusAttr().Get() or 0.0)
            height = float(cap.GetHeightAttr().Get() or 0.0)
            total = height + (2.0 * radius)
            if total > 0.05:
                return total
    except Exception:
        pass
    return float(CCT_CAPSULE_HEIGHT_FALLBACK_M)


def _cylinder_and_radius(player_path: str) -> tuple[float, float]:
    try:
        import omni.usd as _omni_usd
        from pxr import UsdGeom

        stage = _omni_usd.get_context().get_stage()
        player_prim = stage.GetPrimAtPath(player_path) if stage else None
        if player_prim and player_prim.IsValid():
            cap = UsdGeom.Capsule(player_prim)
            if cap:
                radius = float(cap.GetRadiusAttr().Get() or 0.0)
                height = float(cap.GetHeightAttr().Get() or 0.0)
                if radius > 0.0 or height > 0.0:
                    return height, radius
    except Exception:
        pass
    return 0.02, 0.10


def _center_offset_m(player_path: str, cct: Any) -> float:
    """Metres from capsule bottom (feet) up to the collision center."""
    cyl_h, radius = _cylinder_and_radius(player_path)
    full_h = cyl_h + (2.0 * radius)
    cct_h = None
    if cct and hasattr(cct, "get_controller_height"):
        try:
            cct_h = float(cct.get_controller_height(player_path))
        except Exception:
            cct_h = None
    if cct_h and cct_h > 0.05:
        if abs(cct_h - cyl_h) <= abs(cct_h - full_h):
            return (cct_h * 0.5) + radius
        return cct_h * 0.5
    return (cyl_h * 0.5) + radius


def _read_feet_world(player_path: str) -> tuple[float, float, float] | None:
    try:
        import omni.usd as _omni_usd
        from pxr import UsdGeom

        stage = _omni_usd.get_context().get_stage()
        player_prim = stage.GetPrimAtPath(player_path) if stage else None
        if not player_prim or not player_prim.IsValid():
            return None
        world_t = UsdGeom.XformCache().GetLocalToWorldTransform(player_prim).ExtractTranslation()
        return (float(world_t[0]), float(world_t[1]), float(world_t[2]))
    except Exception:
        return None
