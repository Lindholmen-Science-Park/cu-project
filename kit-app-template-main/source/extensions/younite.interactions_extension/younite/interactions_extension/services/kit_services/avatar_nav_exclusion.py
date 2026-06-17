"""NavMesh exclusion under NPC avatars — one rectangular Exclude volume (POI / 360° pattern).

Uses a single ``NavMeshVolume`` + ``nav:volume:type = "Exclude"`` on ``navigation_layer.usda``,
matching ``NavMeshVolume_01`` etc. Scale matches POI volumes ``(2, 2, 2)`` footprint — not a thin
slice (thin Y caused jagged overlay edges). Legacy ring/disc prims are purged before authoring.
"""
from __future__ import annotations

from typing import Optional, Set, Tuple

_NAV_LAYER_FILENAME = "navigation_layer.usda"
EXCLUSIONS_PARENT_PATH = "/World/AvatarNavExclusions"
VOLUME_HALF_EXTENT_CM = 50.0
# ~75 cm radius → 1.5 m square; default npcSpawnMeters (1 m) stays outside the carved hole.
DEFAULT_RADIUS_CM = 75.0
GROUND_OFFSET_CM = 0.5
# POI holes use (2, 2, 2) on the ±50 cm box → 200 cm cube. Thin Y (0.12) carved a ragged slice.
POI_VOLUME_Y_SCALE = 2.0
_ANCHOR_EPS_CM = 0.5
# Post-bake Y snap is sub-decimetre; exclude volume is ~2 m tall — skip a full dual rebake.
_REBAKE_Y_DELTA_THRESHOLD_CM = 10.0

_pending_avatar_paths: Set[str] = set()
_post_snap_rebake_done = False


def register_avatar_nav_exclusion(avatar_prim_path: str) -> None:
    path = str(avatar_prim_path or "").strip()
    if path:
        _pending_avatar_paths.add(path)
        ensure_avatar_nav_exclusion(path, request_rebake=False)


def _find_nav_layer(stage):
    from pxr import Sdf

    root_layer = stage.GetRootLayer()
    for sub_path in root_layer.subLayerPaths:
        if _NAV_LAYER_FILENAME in sub_path:
            layer = Sdf.Layer.FindRelativeToLayer(root_layer, sub_path)
            if layer:
                return layer
    return None


def _exclude_volume_scale(radius_cm: float) -> Tuple[float, float, float]:
    r = max(float(radius_cm), 60.0)
    diameter = r * 2.0
    xz = diameter / (VOLUME_HALF_EXTENT_CM * 2.0)
    return xz, POI_VOLUME_Y_SCALE, xz


def _snap_y_to_navmesh(wx: float, y_hint: float, wz: float) -> float:
    try:
        import carb
        from younite.navmesh_route_extension.navmesh_route_bridge import (
            get_navmesh_mode_cache_for_dev,
        )

        cache = get_navmesh_mode_cache_for_dev()
        nm = cache.get_active_navmesh() if cache else None
        if nm is None:
            return float(y_hint)
        result = nm.query_closest_point(target=carb.Float3(float(wx), float(y_hint), float(wz)))
        if result is None:
            return float(y_hint)
        cp, _ = result
        if cp is None:
            return float(y_hint)
        return float(cp.y) + GROUND_OFFSET_CM
    except Exception as ex:
        print(f"[interactions] avatar nav exclusion: navmesh snap failed: {ex}")
        return float(y_hint)


def _avatar_world_anchor(stage, avatar_prim_path: str) -> Optional[Tuple[float, float, float]]:
    from pxr import Usd, UsdGeom

    prim = stage.GetPrimAtPath(avatar_prim_path)
    if not prim or not prim.IsValid():
        return None

    xf = UsdGeom.Xformable(prim)
    world_xf = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    t = world_xf.ExtractTranslation()
    wx, wy, wz = float(t[0]), float(t[1]), float(t[2])
    wy = _snap_y_to_navmesh(wx, wy, wz)
    return wx, wy, wz


def _author_exclude_volume(stage, path: str, *, scale: Tuple[float, float, float]) -> None:
    from pxr import Gf, Sdf, UsdGeom

    half = VOLUME_HALF_EXTENT_CM
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        prim = stage.DefinePrim(path, "NavMeshVolume")

    prim.SetMetadata("apiSchemas", Sdf.TokenListOp.Create({"NavMeshAreaAPI"}))
    gprim = UsdGeom.Gprim(prim)
    gprim.CreateExtentAttr().Set(
        [
            Gf.Vec3f(-half, -half, -half),
            Gf.Vec3f(half, half, half),
        ]
    )
    xf = UsdGeom.Xformable(prim)
    xf.ClearXformOpOrder()
    xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Vec3d(0.0, 0.0, 0.0))
    xf.AddScaleOp().Set(Gf.Vec3f(scale[0], scale[1], scale[2]))

    prim.CreateAttribute("nav:area", Sdf.ValueTypeNames.String).Set("Walkable")
    prim.CreateAttribute("nav:volume:type", Sdf.ValueTypeNames.Token).Set("Exclude")


def _purge_avatar_exclusion_root(stage, root_path: str) -> None:
    """Remove an avatar exclusion subtree (drops ring/disc experiments from prior bakes)."""
    prim = stage.GetPrimAtPath(root_path)
    if prim and prim.IsValid():
        stage.RemovePrim(root_path)


def _exclusion_matches_anchor(
    stage,
    root_path: str,
    volume_path: str,
    anchor: Tuple[float, float, float],
    vol_scale: Tuple[float, float, float],
) -> bool:
    from pxr import UsdGeom

    root = stage.GetPrimAtPath(root_path)
    volume = stage.GetPrimAtPath(volume_path)
    if not root or not root.IsValid() or not volume or not volume.IsValid():
        return False
    vol_type = volume.GetAttribute("nav:volume:type")
    if not vol_type or vol_type.Get() != "Exclude":
        return False

    xf = UsdGeom.Xformable(root)
    ops = xf.GetOrderedXformOps()
    if not ops:
        return False
    t = ops[0].Get()
    if t is None:
        return False
    wx, wy, wz = anchor
    if (
        abs(float(t[0]) - wx) > _ANCHOR_EPS_CM
        or abs(float(t[1]) - wy) > _ANCHOR_EPS_CM
        or abs(float(t[2]) - wz) > _ANCHOR_EPS_CM
    ):
        return False

    vol_xf = UsdGeom.Xformable(volume)
    vol_ops = vol_xf.GetOrderedXformOps()
    if len(vol_ops) < 2:
        return False
    s = vol_ops[-1].Get()
    if s is None:
        return False
    sx, sy, sz = vol_scale
    return (
        abs(float(s[0]) - sx) < 0.01
        and abs(float(s[1]) - sy) < 0.01
        and abs(float(s[2]) - sz) < 0.01
    )


def _read_exclusion_root_y(stage, root_path: str) -> Optional[float]:
    try:
        from pxr import UsdGeom

        root = stage.GetPrimAtPath(root_path)
        if not root or not root.IsValid():
            return None
        xf = UsdGeom.Xformable(root)
        ops = xf.GetOrderedXformOps()
        if not ops:
            return None
        t = ops[0].Get()
        if t is None:
            return None
        return float(t[1])
    except Exception:
        return None


def ensure_avatar_nav_exclusion(
    avatar_prim_path: str,
    *,
    radius_cm: float = DEFAULT_RADIUS_CM,
    request_rebake: bool = False,
) -> Tuple[Optional[str], float]:
    try:
        import omni.usd
        from pxr import Gf, Sdf, Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            print("[interactions] avatar nav exclusion: no stage")
            return None, 0.0

        anchor = _avatar_world_anchor(stage, avatar_prim_path)
        if anchor is None:
            print(
                f"[interactions] avatar nav exclusion: avatar prim missing {avatar_prim_path}"
            )
            return None, 0.0

        wx, wy, wz = anchor
        leaf = avatar_prim_path.rstrip("/").split("/")[-1] or "Avatar"
        root_path = f"{EXCLUSIONS_PARENT_PATH}/{leaf}"
        volume_path = f"{root_path}/ExcludeVolume"

        nav_layer = _find_nav_layer(stage)
        if not nav_layer:
            print("[interactions] avatar nav exclusion: navigation sublayer not found")
            nav_layer = stage.GetRootLayer()

        vol_scale = _exclude_volume_scale(radius_cm)

        if _exclusion_matches_anchor(stage, root_path, volume_path, (wx, wy, wz), vol_scale):
            return root_path, 0.0

        old_y = _read_exclusion_root_y(stage, root_path)

        with Usd.EditContext(stage, nav_layer):
            parent = stage.GetPrimAtPath(EXCLUSIONS_PARENT_PATH)
            if not parent or not parent.IsValid():
                stage.DefinePrim(EXCLUSIONS_PARENT_PATH, "Xform")

            # Full replace — guarantees no stale ExcludeRing_* / ExcludeFill_* on the nav layer.
            _purge_avatar_exclusion_root(stage, root_path)

            stage.DefinePrim(root_path, "Xform")
            root_xf = UsdGeom.Xformable(stage.GetPrimAtPath(root_path))
            root_xf.ClearXformOpOrder()
            root_xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                Gf.Vec3d(wx, wy, wz)
            )
            _author_exclude_volume(stage, volume_path, scale=vol_scale)

        try:
            from younite.payload_orchestrator_core_extension import Priority, show

            show(EXCLUSIONS_PARENT_PATH, Priority.HIGH, source="avatar_nav_exclusion")
            show(root_path, Priority.HIGH, source="avatar_nav_exclusion")
            show(volume_path, Priority.HIGH, source="avatar_nav_exclusion")
        except Exception as ex:
            print(f"[interactions] avatar nav exclusion: show() failed: {ex}")

        sx, sy, sz = vol_scale
        print(
            f"[interactions] Avatar nav exclusion '{root_path}' "
            f"world=({wx:.1f}, {wy:.1f}, {wz:.1f}) radius={radius_cm:.0f}cm "
            f"shape=exclude_volume scale=({sx:.2f},{sy:.2f},{sz:.2f}) type=Exclude "
            f"(single box, POI-style)"
        )

        if request_rebake:
            try:
                from younite.navmesh_route_extension.navmesh_route_bridge import (
                    schedule_navmesh_rebake_if_idle,
                )

                schedule_navmesh_rebake_if_idle()
            except Exception:
                from younite.messaging_core_extension.message_utils import dispatch_to_events2

                dispatch_to_events2("navmeshRebakeRequest", {})

        y_delta_cm = abs(wy - old_y) if old_y is not None else 0.0
        return root_path, y_delta_cm
    except Exception as ex:
        print(f"[interactions] avatar nav exclusion failed for {avatar_prim_path}: {ex}")
        import traceback

        traceback.print_exc()
        return None, 0.0


def refresh_pending_avatar_exclusions_after_bake(*, request_rebake: bool = True) -> None:
    global _post_snap_rebake_done

    if not _pending_avatar_paths:
        return

    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return

        max_y_delta_cm = 0.0
        for path in list(_pending_avatar_paths):
            _, y_delta_cm = ensure_avatar_nav_exclusion(path, request_rebake=False)
            max_y_delta_cm = max(max_y_delta_cm, y_delta_cm)

        if (
            max_y_delta_cm > _REBAKE_Y_DELTA_THRESHOLD_CM
            and request_rebake
            and not _post_snap_rebake_done
        ):
            _post_snap_rebake_done = True
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            print(
                f"[interactions] Avatar nav exclusions moved {max_y_delta_cm:.1f}cm vertically "
                f"after bake — requesting one rebake"
            )
            dispatch_to_events2("navmeshRebakeRequest", {})
    except Exception as ex:
        print(f"[interactions] refresh_pending_avatar_exclusions_after_bake failed: {ex}")


def subscribe_avatar_nav_exclusion_events(subs: list) -> None:
    try:
        import carb.eventdispatcher
        import omni.kit.app as kit_app

        ed = carb.eventdispatcher.get_eventdispatcher()

        def _on_dual_bake(evt):
            payload = getattr(evt, "payload", None) or {}
            if isinstance(payload, dict) and not payload.get("success", True):
                return
            refresh_pending_avatar_exclusions_after_bake(request_rebake=True)

        try:
            kit_app.register_event_alias(
                carb.events.type_from_string("navmeshDualBakeComplete"),
                "navmeshDualBakeComplete",
            )
        except Exception:
            pass

        subs.append(
            ed.observe_event(
                observer_name="younite.interactions_extension/avatarNavExclusionBake",
                event_name="navmeshDualBakeComplete",
                on_event=_on_dual_bake,
                order=50,
            )
        )
    except Exception as ex:
        print(f"[interactions] avatar nav exclusion event subscribe failed: {ex}")

