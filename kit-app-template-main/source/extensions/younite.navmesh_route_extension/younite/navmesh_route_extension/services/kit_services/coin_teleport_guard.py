"""
Temporarily suppress POI coin prims during ``poiTeleport``.

Coins carry session-layer PhysX pick cubes (``…/Collider``) centered above the
anchor. Teleporting to the coin Xform can place the CCT inside that volume even
when ground snap picks the correct navmesh Y. Hiding coin roots and disabling
those colliders for one frame avoids fighting the interaction pick geometry
without coin-specific logic in bookmark or ground-snap code.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Dict, Iterator, List


def _coin_root_paths(stage) -> List[str]:
    world = stage.GetPrimAtPath("/World")
    if not world or not world.IsValid():
        return []
    return [
        str(p.GetPath())
        for p in world.GetChildren()
        if p.GetName().startswith("coin_")
    ]


def _read_collision_enabled(prim) -> bool:
    try:
        from pxr import UsdPhysics

        api = UsdPhysics.CollisionAPI(prim)
        if not api:
            return True
        attr = api.GetCollisionEnabledAttr()
        if not attr or not attr.HasAuthoredOpinion():
            return True
        return bool(attr.Get())
    except Exception:
        return True


def _set_collision_enabled(prim, enabled: bool) -> None:
    try:
        from pxr import UsdPhysics

        api = UsdPhysics.CollisionAPI(prim)
        if not api:
            api = UsdPhysics.CollisionAPI.Apply(prim)
        attr = api.GetCollisionEnabledAttr()
        if attr:
            attr.Set(bool(enabled))
    except Exception:
        pass


def _prim_was_visible(stage, prim_path: str) -> bool:
    try:
        from pxr import UsdGeom

        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return False
        img = UsdGeom.Imageable(prim)
        if not img:
            return False
        vis = img.ComputeVisibility()
        return vis != UsdGeom.Tokens.invisible
    except Exception:
        return False


@contextmanager
def suppress_coins_for_teleport(stage) -> Iterator[None]:
    """Hide ``/World/coin_*`` roots and disable their ``Collider`` PhysX for the block."""
    roots = _coin_root_paths(stage)
    if not roots:
        yield
        return

    visibility_before: Dict[str, bool] = {p: _prim_was_visible(stage, p) for p in roots}
    collision_before: Dict[str, bool] = {}

    collider_paths: List[str] = []
    for root in roots:
        coll_path = f"{root}/Collider"
        collider = stage.GetPrimAtPath(coll_path)
        if collider and collider.IsValid():
            collider_paths.append(coll_path)
            collision_before[coll_path] = _read_collision_enabled(collider)

    try:
        from younite.payload_orchestrator_core_extension import Priority, batch_show_hide

        batch_show_hide(
            [(p, False) for p in roots],
            Priority.CRITICAL,
            source="poi_teleport",
            group="poi_teleport_coins",
        )
    except Exception:
        pass

    session_layer = None
    try:
        session_layer = stage.GetSessionLayer()
    except Exception:
        session_layer = None

    if session_layer and collider_paths:
        try:
            from pxr import Usd

            with Usd.EditContext(stage, session_layer):
                for coll_path in collider_paths:
                    collider = stage.GetPrimAtPath(coll_path)
                    if collider and collider.IsValid():
                        _set_collision_enabled(collider, False)
        except Exception:
            pass

    try:
        yield
    finally:
        if session_layer and collision_before:
            try:
                from pxr import Usd

                with Usd.EditContext(stage, session_layer):
                    for coll_path, was_enabled in collision_before.items():
                        collider = stage.GetPrimAtPath(coll_path)
                        if collider and collider.IsValid():
                            _set_collision_enabled(collider, was_enabled)
            except Exception:
                pass

        try:
            from younite.payload_orchestrator_core_extension import Priority, batch_show_hide

            batch_show_hide(
                [(p, visibility_before.get(p, False)) for p in roots],
                Priority.CRITICAL,
                source="poi_teleport",
                group="poi_teleport_coins_restore",
            )
        except Exception:
            pass


__all__ = ["suppress_coins_for_teleport"]
