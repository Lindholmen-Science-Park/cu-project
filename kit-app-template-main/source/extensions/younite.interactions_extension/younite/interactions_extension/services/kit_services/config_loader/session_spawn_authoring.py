"""Session-layer NPC and nav-tour spawn Xforms under avatar anchors."""
from __future__ import annotations

import math
from typing import Optional

from .... import usd_helpers

from .cms_npc_registry import spawn_leaf_for_npc
from .npc_body_forward import npc_body_forward_local_z
from .tutorial_spawn_config import (
    TUTORIAL_MEET_DISTANCE_M,
    TUTORIAL_MEET_SPAWN_PRIM_NAME,
    TUTORIAL_SPAWN_PRIM_NAME,
    guide_prim_path,
    guide_spawn_context,
    should_author_tutorial_spawn,
    tutorial_spawn_pose,
)


def _spawn_leaf_name(npc_cfg: dict) -> str:
    return spawn_leaf_for_npc(npc_cfg)


def _npc_spawn_step_m(stage, npc_cfg: dict) -> tuple[float, float]:
    mpu = float(usd_helpers.get_stage_meters_per_unit(stage) or 1.0)
    if mpu <= 0.0:
        mpu = 1.0
    dist_m = float(npc_cfg.get("npcSpawnMeters", 1.0) or 1.0)
    step = dist_m / mpu
    return step, npc_body_forward_local_z(npc_cfg)


def _remove_session_prim(session_layer, path: str) -> None:
    from pxr import Sdf

    try:
        spec = session_layer.GetPrimAtPath(Sdf.Path(path))
        if spec is None:
            return
        parent = spec.nameParent
        if parent is None:
            return
        name = spec.name
        if name in parent.nameChildren:
            del parent.nameChildren[name]
    except Exception:
        pass


def _create_world_fixed_npc_spawn(
    stage,
    session_layer,
    avatar_prim,
    avatar_prim_path: str,
    spawn_leaf: str,
    npc_cfg: dict,
) -> None:
    """World-root spawn baked once from the avatar's initial pose — does not follow face-player yaw."""
    from pxr import Gf, Sdf, Usd, UsdGeom

    step, z_sign = _npc_spawn_step_m(stage, npc_cfg)
    world_path = f"/World/{spawn_leaf}"

    cache = UsdGeom.XformCache(Usd.TimeCode.Default())
    l2w = cache.GetLocalToWorldTransform(avatar_prim)
    local_offset = Gf.Vec3d(0.0, 0.0, z_sign * step)
    world_pos = l2w.Transform(local_offset)
    avatar_pos = l2w.ExtractTranslation()
    # Vector from spawn → avatar. Player body/camera forward is local -Z, so
    # body yaw must use atan2(-dx, -dz) — same as directions_utils.yaw_from_polyline.
    dx = float(avatar_pos[0]) - float(world_pos[0])
    dz = float(avatar_pos[2]) - float(world_pos[2])
    yaw_deg = math.degrees(math.atan2(-dx, -dz))

    nested_path = f"{str(avatar_prim_path).rstrip('/')}/{spawn_leaf}"
    _remove_session_prim(session_layer, nested_path)

    existing_spec = session_layer.GetPrimAtPath(Sdf.Path(world_path))
    if existing_spec is None:
        world_parent = Sdf.CreatePrimInLayer(session_layer, Sdf.Path("/World"))
        if world_parent is None:
            return
        Sdf.PrimSpec(world_parent, spawn_leaf, Sdf.SpecifierDef, "Xform")

    with Usd.EditContext(stage, session_layer):
        sp = stage.GetPrimAtPath(world_path)
        if not sp or not sp.IsValid():
            return
        xf = UsdGeom.Xformable(sp)
        if existing_spec is None:
            xf.ClearXformOpOrder()
            xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(world_pos)
            xf.AddRotateXYZOp().Set(Gf.Vec3d(0.0, yaw_deg, 0.0))
            return

        # Position baked on first create — only refresh facing (e.g. convention fix).
        rotate_op = xf.GetRotateXYZOp()
        if rotate_op:
            cur = rotate_op.Get()
            x_rot = float(cur[0]) if cur is not None else 0.0
            z_rot = float(cur[2]) if cur is not None else 0.0
            rotate_op.Set(Gf.Vec3d(x_rot, yaw_deg, z_rot))
            return

        baked = cache.GetLocalToWorldTransform(sp).ExtractTranslation()
        xf.ClearXformOpOrder()
        xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(baked)
        xf.AddRotateXYZOp().Set(Gf.Vec3d(0.0, yaw_deg, 0.0))


def create_or_update_npc_spawn_point(avatar_prim_path: str, npc_cfg: dict) -> None:
    """Session-layer ``PlayerSpawnPoint_*`` — child of the NPC, or world-fixed for counter NPCs."""
    if npc_cfg.get("skipNpcSpawn"):
        return
    try:
        import omni.usd
        from pxr import Gf, Sdf, Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        avatar_prim = stage.GetPrimAtPath(avatar_prim_path)
        if not avatar_prim or not avatar_prim.IsValid():
            return

        spawn_leaf = _spawn_leaf_name(npc_cfg)
        session_layer = stage.GetSessionLayer()
        step, z_sign = _npc_spawn_step_m(stage, npc_cfg)

        if npc_cfg.get("npcSpawnFixedWorldFacing"):
            _create_world_fixed_npc_spawn(
                stage,
                session_layer,
                avatar_prim,
                avatar_prim_path,
                spawn_leaf,
                npc_cfg,
            )
            return

        legacy_path = f"/World/{spawn_leaf}"
        _remove_session_prim(session_layer, legacy_path)

        parent_path = str(avatar_prim_path).rstrip("/")
        nested_path = f"{parent_path}/{spawn_leaf}"

        parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(parent_path))
        if parent_spec is None:
            return
        spawn_spec = session_layer.GetPrimAtPath(Sdf.Path(nested_path))
        if spawn_spec is None:
            spawn_spec = Sdf.PrimSpec(parent_spec, spawn_leaf, Sdf.SpecifierDef, "Xform")
        else:
            spawn_spec.specifier = Sdf.SpecifierDef
            if not spawn_spec.typeName:
                spawn_spec.typeName = "Xform"

        with Usd.EditContext(stage, session_layer):
            sp = stage.GetPrimAtPath(nested_path)
            if not sp or not sp.IsValid():
                return
            xf = UsdGeom.Xformable(sp)
            xf.ClearXformOpOrder()
            xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                Gf.Vec3d(0.0, 0.0, z_sign * step)
            )
            # Player camera looks local −Z. On wrapper +Z inheriting parent
            # yaw faces the avatar. On wrapper −Z that inherit looks away —
            # 180° Y turns the player back toward the mesh.
            if z_sign < 0.0:
                xf.AddRotateXYZOp().Set(Gf.Vec3d(0.0, 180.0, 0.0))
    except Exception as ex:
        print(f"[interactions] npc spawn point failed for {avatar_prim_path}: {ex}")


def _author_avatar_child_spawn(
    stage,
    session_layer,
    avatar_prim_path: str,
    prim_name: str,
    local_translate,
    local_rotate_y_deg: float,
) -> None:
    """Session-layer Xform under the guide so CMS moves keep the offset."""
    from pxr import Gf, Sdf, Usd, UsdGeom

    parent_path = str(avatar_prim_path).rstrip("/")
    nested_path = f"{parent_path}/{prim_name}"
    parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(parent_path))
    if parent_spec is None:
        return
    spawn_spec = session_layer.GetPrimAtPath(Sdf.Path(nested_path))
    if spawn_spec is None:
        Sdf.PrimSpec(parent_spec, prim_name, Sdf.SpecifierDef, "Xform")
    else:
        spawn_spec.specifier = Sdf.SpecifierDef
        if not spawn_spec.typeName:
            spawn_spec.typeName = "Xform"

    with Usd.EditContext(stage, session_layer):
        sp = stage.GetPrimAtPath(nested_path)
        if not sp or not sp.IsValid():
            return
        xf = UsdGeom.Xformable(sp)
        xf.ClearXformOpOrder()
        xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(local_translate)
        xf.AddRotateXYZOp().Set(Gf.Vec3d(0.0, float(local_rotate_y_deg), 0.0))


def create_or_update_tutorial_spawn_point(
    avatar_prim_path: str,
    *,
    interaction_id: str,
    nav_tour_cfg: Optional[dict],
    npc_cfg: Optional[dict] = None,
) -> None:
    """Session-layer tour spawns parented on the guide avatar.

    ``tutorial_spawnpoint`` is the look-step pose from ``_GUIDE_SPAWN_PROFILES``.
    ``tutorial_meet_spawnpoint`` is 3.5 m along the mesh forward, facing the guide,
    so the walk and cancel targets follow CMS placement instead of
    ``PlayerSpawnPoint_01``.
    """
    if not should_author_tutorial_spawn(nav_tour_cfg, interaction_id):
        return
    try:
        import omni.usd
        from pxr import Gf

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        avatar_prim = stage.GetPrimAtPath(avatar_prim_path)
        if not avatar_prim or not avatar_prim.IsValid():
            return

        mpu = float(usd_helpers.get_stage_meters_per_unit(stage) or 1.0)
        if mpu <= 0.0:
            mpu = 1.0
        session_layer = stage.GetSessionLayer()

        pose = tutorial_spawn_pose(interaction_id)
        if pose is None:
            print(
                f"[interactions] tutorial spawn: no engine profile for guide "
                f"{interaction_id!r}"
            )
        else:
            offset_m, local_rotate_y = pose
            _remove_session_prim(session_layer, f"/World/{TUTORIAL_SPAWN_PRIM_NAME}")
            _author_avatar_child_spawn(
                stage,
                session_layer,
                avatar_prim_path,
                TUTORIAL_SPAWN_PRIM_NAME,
                Gf.Vec3d(
                    float(offset_m[0]) / mpu,
                    float(offset_m[1]) / mpu,
                    float(offset_m[2]) / mpu,
                ),
                local_rotate_y,
            )

        z_sign = npc_body_forward_local_z(npc_cfg or {})
        meet_yaw = 180.0 if z_sign < 0.0 else 0.0
        _remove_session_prim(session_layer, f"/World/{TUTORIAL_MEET_SPAWN_PRIM_NAME}")
        _author_avatar_child_spawn(
            stage,
            session_layer,
            avatar_prim_path,
            TUTORIAL_MEET_SPAWN_PRIM_NAME,
            Gf.Vec3d(0.0, 0.0, z_sign * (TUTORIAL_MEET_DISTANCE_M / mpu)),
            meet_yaw,
        )
    except Exception as ex:
        print(f"[interactions] tutorial spawn point failed for {avatar_prim_path}: {ex}")


_TUTORIAL_SPAWN_LEAVES = frozenset({
    TUTORIAL_SPAWN_PRIM_NAME,
    TUTORIAL_MEET_SPAWN_PRIM_NAME,
})


def _valid_prim_path(stage, path: str) -> str:
    prim = stage.GetPrimAtPath(path) if path else None
    if prim and prim.IsValid():
        return path
    return ""


def _find_spawn_leaf(stage, leaf: str) -> str:
    """Guide child, then CMS placements, then one level under /World."""
    guide = guide_prim_path()
    if guide:
        hit = _valid_prim_path(stage, f"{guide}/{leaf}")
        if hit:
            return hit
    placements = stage.GetPrimAtPath("/World/CmsPlacements")
    if placements and placements.IsValid():
        for row in placements.GetChildren():
            child = row.GetChild(leaf)
            if child and child.IsValid():
                return str(child.GetPath())
    world = stage.GetPrimAtPath("/World")
    if world and world.IsValid():
        for child in world.GetChildren():
            nested = child.GetChild(leaf)
            if nested and nested.IsValid():
                return str(nested.GetPath())
        return _valid_prim_path(stage, f"/World/{leaf}")
    return ""


def resolve_tutorial_spawn_path(stage, requested: str) -> str:
    """Map a tour spawn leaf or path to the session prim the walk can read.

    ``PlayerSpawnPoint_01`` lived at ``/World/<name>``. The meet stand is a
    child of the CMS guide (``/World/CmsPlacements/<id>/tutorial_meet_spawnpoint``),
    so a leaf-only or stale path must be rewritten before ``GetPrimAtPath``.
    """
    raw = str(requested or "").strip()
    leaf = raw.rstrip("/").rsplit("/", 1)[-1]
    if leaf not in _TUTORIAL_SPAWN_LEAVES or stage is None:
        return raw
    if raw.startswith("/"):
        hit = _valid_prim_path(stage, raw)
        if hit:
            return hit
    if leaf == TUTORIAL_MEET_SPAWN_PRIM_NAME:
        guide, interaction_id, nav_tour_cfg, npc_cfg = guide_spawn_context()
        if guide and not _valid_prim_path(stage, f"{guide}/{leaf}"):
            create_or_update_tutorial_spawn_point(
                guide,
                interaction_id=interaction_id,
                nav_tour_cfg=nav_tour_cfg,
                npc_cfg=npc_cfg,
            )
    found = _find_spawn_leaf(stage, leaf)
    if found:
        return found
    print(f"[nav_tour] {leaf} not on stage (requested {raw!r})")
    return raw
