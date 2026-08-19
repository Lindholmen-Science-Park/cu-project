"""Spawn NVIDIA Isaac People USDs on this Y-up / cm stage.

No AnimGraph, BehaviorScript, or physics. Characters are HTTP references
from Isaac 6.0; clips can be bound later.
"""
from __future__ import annotations

import math
import random
from typing import Optional, Tuple

from .constants import LOG_TAG, SIM_FLOOR_Y_MAX_M, SIM_SNAP_XZ_MAX_M

MAX_AGENTS = 100
ROOT_PATH = "/World/PeopleAgents"
CHARACTERS_PATH = "/World/PeopleAgents/Characters"
CHARACTER_PREFIX = "Character_"
SPAWN_RADIUS_M = 4.0
SPAWN_RING_GAP_M = 3.0
SPAWN_INNER_RING_COUNT = 8
SPAWN_CLUSTER_JITTER_CM = 30.0


def _ring_slots(ring_index: int) -> int:
    return SPAWN_INNER_RING_COUNT * (ring_index + 1)


def _spawn_ring_layout(count: int) -> list[tuple[int, int, int]]:
    """Return (ring_index, slot, slots_on_ring) for each agent."""
    layout: list[tuple[int, int, int]] = []
    remaining = count
    ring = 0
    while remaining > 0:
        slots = _ring_slots(ring)
        take = min(slots, remaining)
        for slot in range(take):
            layout.append((ring, slot, take))
        remaining -= take
        ring += 1
    return layout


def _ring_world_pos(origin, ring: int, slot: int, slots_on_ring: int, scale: float):
    radius = (SPAWN_RADIUS_M + ring * SPAWN_RING_GAP_M) * scale
    angle = (2.0 * math.pi * slot) / max(slots_on_ring, 1)
    angle += ring * (math.pi / max(slots_on_ring, 1))
    return offset_xz(origin, radius, angle)


# NVIDIA Isaac Sim 6.0 people (downloaded at runtime; NVIDIA license).
ISAAC_CHARACTER_USDS = [
    "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/6.0/Isaac/People/Characters/male_adult_police_04/male_adult_police_04.usd",
    "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/6.0/Isaac/People/Characters/female_adult_police_01_new/female_adult_police_01_new.usd",
    "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/6.0/Isaac/People/Characters/male_adult_construction_03/male_adult_construction_03.usd",
    "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/6.0/Isaac/People/Characters/F_Business_02/F_Business_02.usd",
    "https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/6.0/Isaac/People/Characters/F_Medical_01/F_Medical_01.usd",
]


def _stage():
    import omni.usd

    return omni.usd.get_context().get_stage()


def units_resolve_scale(stage) -> float:
    from pxr import UsdGeom

    meters_per_unit = UsdGeom.GetStageMetersPerUnit(stage)
    if not meters_per_unit or meters_per_unit <= 0:
        return 1.0
    return 1.0 / meters_per_unit


def navmesh_handle():
    try:
        from younite.navmesh_route_extension.navmesh_route_bridge import (
            get_navmesh_mode_cache_for_dev,
        )

        cache = get_navmesh_mode_cache_for_dev()
        if cache is not None:
            nm = cache.get_active_navmesh()
            if nm is not None:
                return nm
    except Exception:
        pass
    try:
        import omni.anim.navigation.core as nav_mod

        inav = nav_mod.acquire_interface()
        return inav.get_navmesh() if inav else None
    except Exception:
        return None


def _as_point(result):
    if result is None:
        return None
    if isinstance(result, tuple):
        result = result[0]
    return result


def _xyz(point) -> Tuple[float, float, float]:
    if hasattr(point, "x"):
        return float(point.x), float(point.y), float(point.z)
    return float(point[0]), float(point[1]), float(point[2])


def snap_navmesh(mesh, point, *, floor_y: Optional[float] = None, max_dy: Optional[float] = None, max_xz: Optional[float] = None):
    """Snap to NavMesh. Optionally reject other floors / distant sideways snaps."""
    import carb

    if mesh is None:
        return None
    try:
        raw = mesh.query_closest_point(target=point)
    except TypeError:
        try:
            raw = mesh.query_closest_point(point)
        except Exception:
            return None
    except Exception:
        return None
    snapped = _as_point(raw)
    if snapped is None:
        return None
    sx, sy, sz = _xyz(snapped)
    px, py, pz = _xyz(point)
    if max_xz is not None:
        dx = sx - px
        dz = sz - pz
        if (dx * dx + dz * dz) > (max_xz * max_xz):
            return None
    ref_y = py if floor_y is None else float(floor_y)
    if max_dy is not None and abs(sy - ref_y) > max_dy:
        return None
    return carb.Float3(sx, sy, sz)


def snap_or_keep(mesh, point):
    snapped = snap_navmesh(mesh, point)
    return snapped if snapped is not None else point


def shortest_navmesh(mesh, start, end):
    if mesh is None:
        return None
    path = None
    try:
        path = mesh.query_shortest_path(start_pos=start, end_pos=end, straighten=True)
    except TypeError:
        try:
            path = mesh.query_shortest_path(start, end)
        except Exception:
            path = None
    except Exception:
        path = None
    if not path:
        return None
    pts = path.get_points() if hasattr(path, "get_points") else path
    if not pts or len(pts) < 2:
        return None
    return [(float(p.x), float(p.y), float(p.z)) for p in pts]


def offset_xz(origin, distance: float, angle: Optional[float] = None):
    import carb

    if angle is None:
        angle = random.uniform(0.0, 2.0 * math.pi)
    x, y, z = _xyz(origin)
    return carb.Float3(
        x + distance * math.cos(angle),
        y,
        z + distance * math.sin(angle),
    )


def _uninstance_tree(prim) -> None:
    from pxr import Usd

    for node in Usd.PrimRange(prim):
        if node.IsInstanceable():
            node.SetInstanceable(False)


def _ensure_parents(stage) -> None:
    if not stage.GetPrimAtPath(ROOT_PATH):
        stage.DefinePrim(ROOT_PATH, "Xform")
    if not stage.GetPrimAtPath(CHARACTERS_PATH):
        stage.DefinePrim(CHARACTERS_PATH, "Xform")


def _next_character_index() -> int:
    highest = 0
    for path in list_agent_paths():
        name = path.rsplit("/", 1)[-1]
        if not name.startswith(CHARACTER_PREFIX):
            continue
        try:
            highest = max(highest, int(name[len(CHARACTER_PREFIX):]))
        except ValueError:
            continue
    return highest + 1


def _apply_spawn_xform(prim, translate, facing_deg: float, scale: float) -> None:
    from pxr import Gf, UsdGeom

    x, y, z = _xyz(translate)
    xf = UsdGeom.Xformable(prim)
    xf.ClearXformOpOrder()
    xf.AddTranslateOp().Set(Gf.Vec3d(x, y, z))
    xf.AddRotateYOp(opSuffix="facing").Set(float(facing_deg))
    xf.AddRotateXYZOp(opSuffix="upAxis").Set(Gf.Vec3f(-90.0, 0.0, 0.0))
    if scale != 1.0:
        xf.AddScaleOp(opSuffix="unitsResolve").Set(Gf.Vec3f(scale, scale, scale))


def spawn_visual_agents(
    count: int,
    origin: Optional[Tuple[float, float, float]],
    *,
    clustered: bool = False,
) -> int:
    """Reference Isaac people on the origin's NavMesh floor. Returns spawned count."""
    import carb
    import omni.usd

    from .constants import SIM_FLOOR_Y_MAX_M, SIM_SNAP_XZ_MAX_M

    stage = omni.usd.get_context().get_stage()
    if not stage:
        raise RuntimeError("no USD stage")

    existing = len(list_agent_paths())
    room = max(0, MAX_AGENTS - existing)
    count = max(0, min(room, int(count)))
    if count <= 0:
        return 0
    _ensure_parents(stage)
    scale = units_resolve_scale(stage)
    mesh = navmesh_handle()
    max_dy = SIM_FLOOR_Y_MAX_M * scale
    max_xz = SIM_SNAP_XZ_MAX_M * scale

    origin_pt = None
    floor_y = None
    if origin is not None:
        probe = carb.Float3(float(origin[0]), float(origin[1]), float(origin[2]))
        origin_pt = snap_navmesh(mesh, probe, max_dy=max_dy, max_xz=max_xz) or snap_navmesh(mesh, probe)
        if origin_pt is not None:
            floor_y = float(origin_pt.y)

    start_index = _next_character_index()
    rings = _spawn_ring_layout(count)
    added = 0
    for i, (ring, slot, slots_on_ring) in enumerate(rings):
        usd_path = random.choice(ISAAC_CHARACTER_USDS)
        name = f"{CHARACTER_PREFIX}{start_index + i}"
        prim_path = f"{CHARACTERS_PATH}/{name}"
        prim = stage.DefinePrim(prim_path, "Xform")
        prim.GetReferences().AddReference(usd_path)

        if origin_pt is not None and clustered:
            jitter = 30.0
            pos = snap_navmesh(
                mesh,
                carb.Float3(
                    float(origin_pt.x) + random.uniform(-jitter, jitter),
                    float(origin_pt.y),
                    float(origin_pt.z) + random.uniform(-jitter, jitter),
                ),
                floor_y=floor_y,
                max_dy=max_dy,
                max_xz=max_xz,
            ) or origin_pt
        elif origin_pt is not None:
            probe = _ring_world_pos(origin_pt, ring, slot, slots_on_ring, scale)
            pos = snap_navmesh(
                mesh, probe, floor_y=floor_y, max_dy=max_dy,
            ) or origin_pt
        else:
            pos = carb.Float3(0.0, 0.0, 0.0)

        _apply_spawn_xform(prim, pos, facing_deg=0.0, scale=scale)
        _uninstance_tree(prim)
        print(f"{LOG_TAG} spawn {prim_path}")
        added += 1
    return added


def relocate_agent(
    prim_path: str,
    translate,
    facing_deg: float,
    *,
    swap_usd: bool = False,
) -> bool:
    """Move an existing agent. Optionally swap the Isaac USD for variety."""
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    if not stage:
        return False
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return False
    if swap_usd:
        prim.GetReferences().ClearReferences()
        prim.GetReferences().AddReference(random.choice(ISAAC_CHARACTER_USDS))
        _uninstance_tree(prim)
    _apply_spawn_xform(prim, translate, facing_deg, units_resolve_scale(stage))
    return True


def list_agent_paths() -> list:
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    if not stage:
        return []
    parent = stage.GetPrimAtPath(CHARACTERS_PATH)
    if not parent or not parent.IsValid():
        return []
    paths = []
    for prim in parent.GetChildren():
        if prim.IsValid() and prim.GetName().startswith(CHARACTER_PREFIX):
            paths.append(str(prim.GetPath()))
    return paths


def despawn_all() -> None:
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    if not stage:
        return
    prim = stage.GetPrimAtPath(ROOT_PATH)
    if prim and prim.IsValid():
        stage.RemovePrim(ROOT_PATH)


def remove_agents(paths: list) -> None:
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    if not stage:
        return
    for path in paths:
        prim = stage.GetPrimAtPath(path)
        if prim and prim.IsValid():
            stage.RemovePrim(path)
