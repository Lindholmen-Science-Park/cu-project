"""First-person camera frames and AABB-in-frustum tests.

Used by seated-crowd/chair section cull and Horse Show clip pause.
Zone classify is ``arena_rings.player_zone``.
"""

from typing import Optional


def camera_frames():
    """Return ``(world_to_ndc, world_to_camera, cam_world)`` or ``None``."""
    try:
        import omni.usd
        from omni.kit.viewport.utility import get_active_viewport
        from pxr import Gf, UsdGeom
    except Exception:
        return None
    viewport = get_active_viewport()
    if viewport is None:
        return None
    wtndc = getattr(viewport, "world_to_ndc", None)
    if wtndc is None or not hasattr(wtndc, "Transform"):
        return None
    camera_path = getattr(viewport, "camera_path", None)
    if not camera_path:
        return None
    stage = omni.usd.get_context().get_stage()
    if not stage:
        return None
    prim = stage.GetPrimAtPath(camera_path)
    if not prim or not prim.IsValid():
        return None
    l2w = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(0)
    world_to_camera = l2w.GetInverse()
    cam_world = l2w.ExtractTranslation()
    return wtndc, world_to_camera, Gf.Vec3d(cam_world)


def camera_zone(cam_world) -> Optional[str]:
    """``outside`` / ``corridor`` / ``seating`` / ``bowl``, or ``None``."""
    try:
        from .navigation_graph.arena_rings import player_zone
    except Exception:
        return None
    try:
        return player_zone(
            (float(cam_world[0]), float(cam_world[1]), float(cam_world[2]))
        )
    except Exception:
        return None


def aabb_in_frustum(mn, mx, wtndc, world_to_camera, pad: float) -> bool:
    """True if any AABB corner is in front of the camera and inside padded NDC."""
    from pxr import Gf

    for x in (mn[0], mx[0]):
        for y in (mn[1], mx[1]):
            for z in (mn[2], mx[2]):
                p = Gf.Vec3d(float(x), float(y), float(z))
                cam = world_to_camera.Transform(p)
                if float(cam[2]) >= 0.0:
                    continue
                v = wtndc.Transform(p)
                if abs(float(v[0])) <= pad and abs(float(v[1])) <= pad:
                    return True
    return False
