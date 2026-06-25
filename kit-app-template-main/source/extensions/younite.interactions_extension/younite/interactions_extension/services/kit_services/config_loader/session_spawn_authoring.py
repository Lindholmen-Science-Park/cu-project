"""Session-layer NPC and nav-tour spawn Xforms under avatar anchors."""
from __future__ import annotations

import math
from typing import Optional

from .... import usd_helpers

from .tutorial_spawn_config import (
    TUTORIAL_SPAWN_PRIM_NAME,
    should_author_tutorial_spawn,
    tutorial_spawn_pose,
)


def _spawn_leaf_name(npc_cfg: dict) -> str:
    import re

    name_hint = str(npc_cfg.get("spawnPointPrimName") or "").strip()
    if name_hint:
        spawn_leaf = name_hint.split("/")[-1].strip()
        if not spawn_leaf.startswith("PlayerSpawnPoint_"):
            spawn_leaf = f"PlayerSpawnPoint_{spawn_leaf}"
        return spawn_leaf
    raw = str(npc_cfg.get("avatarName") or "NPC").strip()
    suffix = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_") or "NPC"
    return f"PlayerSpawnPoint_{suffix}"


def _npc_spawn_step_cm(stage, npc_cfg: dict) -> tuple[float, float]:
    mpu = float(usd_helpers.get_stage_meters_per_unit(stage) or 0.01)
    if mpu <= 0.0:
        mpu = 0.01
    dist_m = float(npc_cfg.get("npcSpawnMeters", 1.0) or 1.0)
    step = dist_m / mpu
    z_sign = float(npc_cfg.get("npcSpawnForwardLocalZ", 1.0) or 1.0)
    if z_sign not in (-1.0, 1.0):
        z_sign = 1.0
    return step, z_sign


def _remove_session_prim(session_layer, path: str) -> None:
    from pxr import Sdf

    try:
        spec = session_layer.GetPrimAtPath(Sdf.Path(path))
        if spec is not None:
            session_layer.RemovePrim(spec)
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

    step, z_sign = _npc_spawn_step_cm(stage, npc_cfg)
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
        if rotate_op and rotate_op.IsValid():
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
        step, z_sign = _npc_spawn_step_cm(stage, npc_cfg)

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
    except Exception as ex:
        print(f"[interactions] npc spawn point failed for {avatar_prim_path}: {ex}")


def create_or_update_tutorial_spawn_point(
    avatar_prim_path: str,
    *,
    interaction_id: str,
    nav_tour_cfg: Optional[dict],
) -> None:
    """Session-layer ``<avatar>/tutorial_spawnpoint`` — nav-tour start pose relative to NPC."""
    if not should_author_tutorial_spawn(nav_tour_cfg, interaction_id):
        return
    pose = tutorial_spawn_pose(interaction_id)
    if pose is None:
        print(
            f"[interactions] tutorial spawn: no engine profile for guide "
            f"{interaction_id!r}"
        )
        return
    offset_m, local_rotate_y = pose
    prim_name = TUTORIAL_SPAWN_PRIM_NAME
    try:
        import omni.usd
        from pxr import Gf, Sdf, Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        avatar_prim = stage.GetPrimAtPath(avatar_prim_path)
        if not avatar_prim or not avatar_prim.IsValid():
            return

        mpu = float(usd_helpers.get_stage_meters_per_unit(stage) or 0.01)
        if mpu <= 0.0:
            mpu = 0.01
        local_t = Gf.Vec3d(
            float(offset_m[0]) / mpu,
            float(offset_m[1]) / mpu,
            float(offset_m[2]) / mpu,
        )

        session_layer = stage.GetSessionLayer()

        legacy_path = f"/World/{prim_name}"
        try:
            legacy_spec = session_layer.GetPrimAtPath(Sdf.Path(legacy_path))
            if legacy_spec is not None:
                session_layer.RemovePrim(legacy_spec)
        except Exception:
            pass

        parent_path = str(avatar_prim_path).rstrip("/")
        nested_path = f"{parent_path}/{prim_name}"

        parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(parent_path))
        if parent_spec is None:
            return
        spawn_spec = session_layer.GetPrimAtPath(Sdf.Path(nested_path))
        if spawn_spec is None:
            spawn_spec = Sdf.PrimSpec(parent_spec, prim_name, Sdf.SpecifierDef, "Xform")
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
            xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(local_t)
            xf.AddRotateXYZOp().Set(Gf.Vec3d(0.0, local_rotate_y, 0.0))
    except Exception as ex:
        print(f"[interactions] tutorial spawn point failed for {avatar_prim_path}: {ex}")
