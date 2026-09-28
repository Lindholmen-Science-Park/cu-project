"""Hide interactive 3D visuals when the player is too close.

Keeps proximity pills (web) working while removing mesh, indicator pyramids,
and pick colliders (collision off while hidden).
Uses horizontal XZ distance; binary hide below hide_m.

Near hide uses session-layer ``MakeInvisible`` on the anchor subtree only —
not the payload orchestrator (that path is for immersive overlay / coin distance).
"""
from __future__ import annotations

from typing import Dict, Optional, Set, Tuple

from ... import usd_helpers
from .subtree_visibility import make_subtree_invisible, make_subtree_visible

DEFAULT_HIDE_M = 1.2

_CULL_ICON_MEDIA = frozenset({"spatialSound", "video360", "videobook", "coinPoi"})


def _pick_collider_path_for_anchor(anchor_path: str) -> str:
    from .config_loader.cms_normalize import (
        CMS_PLACEMENTS_ROOT,
        cms_pick_collider_path_for_placement,
    )
    from .config_loader.session_collider import pick_collider_path

    root = str(anchor_path or "").strip().rstrip("/")
    if not root:
        return ""
    if root.startswith(CMS_PLACEMENTS_ROOT):
        return cms_pick_collider_path_for_placement(root)
    return pick_collider_path(root)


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


def _set_anchor_visual_hidden(stage, anchor_path: str, *, hidden: bool) -> None:
    anchor = stage.GetPrimAtPath(anchor_path)
    if not anchor or not anchor.IsValid():
        return
    if hidden:
        make_subtree_invisible(anchor)
    else:
        make_subtree_visible(anchor)


class ProximityNearCullService:
    """Distance-based near hide for CMS icons, POI coins, and NPC avatars."""

    def __init__(self, *, hide_m: float = DEFAULT_HIDE_M) -> None:
        self._hide_m = float(hide_m)
        self._armed = False
        self._overlay_suppress = False
        self._near_hidden: Dict[str, bool] = {}
        self._world_pos_cache: Dict[str, Tuple[float, float, float]] = {}

    @property
    def near_hidden_paths(self) -> Set[str]:
        return {path for path, hidden in self._near_hidden.items() if hidden}

    def is_near_hidden(self, anchor_path: str) -> bool:
        """True while this anchor is inside the 1.2 m hide (placement or pick path)."""
        from .config_loader.cms_normalize import cms_placement_path_from_any

        path = cms_placement_path_from_any(str(anchor_path or "").strip())
        if not path:
            path = str(anchor_path or "").strip().rstrip("/")
        return bool(path and self._near_hidden.get(path))

    def is_pickable(self, anchor_path: str) -> bool:
        """False when proximity near-cull has hidden this anchor (too close)."""
        from .config_loader.cms_normalize import cms_placement_path_from_any

        path = cms_placement_path_from_any(anchor_path)
        if not path:
            return False
        return not self.is_near_hidden(path)

    def set_armed(self, armed: bool, *, marker_service=None) -> None:
        armed = bool(armed)
        if armed == self._armed:
            return
        self._armed = armed
        if not armed:
            self.restore_all(marker_service=marker_service)

    def set_overlay_suppress(self, suppress: bool, *, marker_service=None) -> None:
        """Pause distance cull during immersive overlay without clearing state."""
        self._overlay_suppress = bool(suppress)

    def reset(self, *, marker_service=None) -> None:
        self.restore_all(marker_service=marker_service)
        self._world_pos_cache.clear()

    def restore_all(self, *, marker_service=None) -> None:
        if not self._near_hidden:
            return

        try:
            import omni.usd
            from pxr import Usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            session_layer = stage.GetSessionLayer()
        except Exception:
            return

        # Clear first so show_for_prim is not rejected as still near-hidden.
        restoring = sorted(self._near_hidden)
        self._near_hidden.clear()
        for anchor_path in restoring:
            _set_anchor_visual_hidden(stage, anchor_path, hidden=False)
            coll_path = _pick_collider_path_for_anchor(anchor_path)
            collider = stage.GetPrimAtPath(coll_path)
            if collider and collider.IsValid() and session_layer:
                try:
                    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
                        _set_collision_enabled(collider, True)
                except Exception:
                    pass
            if marker_service is not None:
                try:
                    marker_service.show_for_prim(anchor_path)
                except Exception:
                    pass

    def update(
        self,
        *,
        icon_registry: dict,
        npc_registry: dict,
        player_pos: Optional[Tuple[float, float, float]],
        stage,
        meters_per_unit: float,
        marker_service=None,
        coin_poi_max_visible_m: Optional[float] = None,
        force_rehide: bool = False,
        is_avatar_chat_hidden=None,
    ) -> None:
        if not self._armed or self._overlay_suppress or player_pos is None or not stage:
            return

        try:
            from pxr import Usd, UsdGeom

            xform_cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        except Exception:
            return

        mpu = float(meters_per_unit or 1.0)
        desired_hidden = self._compute_desired_hidden(
            icon_registry=icon_registry,
            npc_registry=npc_registry,
            player_pos=player_pos,
            stage=stage,
            xform_cache=xform_cache,
            mpu=mpu,
        )
        self._apply_delta(
            desired_hidden,
            icon_registry=icon_registry,
            npc_registry=npc_registry,
            stage=stage,
            marker_service=marker_service,
            player_pos=player_pos,
            xform_cache=xform_cache,
            mpu=mpu,
            coin_poi_max_visible_m=coin_poi_max_visible_m,
            force_rehide=force_rehide,
            is_avatar_chat_hidden=is_avatar_chat_hidden,
        )
        self._maintain_near_hidden(
            stage,
            marker_service=marker_service,
            npc_registry=npc_registry,
        )

    def resync(
        self,
        *,
        icon_registry: dict,
        npc_registry: dict,
        player_pos: Optional[Tuple[float, float, float]],
        stage,
        meters_per_unit: float,
        marker_service=None,
        coin_poi_max_visible_m: Optional[float] = None,
        is_avatar_chat_hidden=None,
    ) -> None:
        """Re-apply near hide after chat/overlay restore may have shown prims."""
        self.update(
            icon_registry=icon_registry,
            npc_registry=npc_registry,
            player_pos=player_pos,
            stage=stage,
            meters_per_unit=meters_per_unit,
            marker_service=marker_service,
            coin_poi_max_visible_m=coin_poi_max_visible_m,
            force_rehide=True,
            is_avatar_chat_hidden=is_avatar_chat_hidden,
        )

    def _compute_desired_hidden(
        self,
        *,
        icon_registry: dict,
        npc_registry: dict,
        player_pos: Tuple[float, float, float],
        stage,
        xform_cache,
        mpu: float,
    ) -> Set[str]:
        hidden: Set[str] = set()

        for entry in (icon_registry or {}).values():
            if not isinstance(entry, dict):
                continue
            cfg = entry.get("icon_config")
            if not isinstance(cfg, dict):
                continue
            media_type = str(cfg.get("mediaType") or "")
            if media_type not in _CULL_ICON_MEDIA:
                continue
            anchor_path = str(entry.get("prim_path") or "").strip()
            if not anchor_path:
                continue
            dist_xz_m = self._dist_xz_m(
                anchor_path, player_pos, stage=stage, xform_cache=xform_cache, mpu=mpu
            )
            if dist_xz_m is None:
                continue
            if media_type == "coinPoi":
                max_vert = entry.get("max_vertical_meters")
                if max_vert is None:
                    max_vert = 1.5
                vert_m = self._vert_m(
                    anchor_path, player_pos, stage=stage, xform_cache=xform_cache, mpu=mpu
                )
                if vert_m is not None and vert_m > float(max_vert):
                    continue
            if dist_xz_m <= self._hide_m:
                hidden.add(anchor_path)

        for entry in (npc_registry or {}).values():
            if not isinstance(entry, dict):
                continue
            anchor_path = str(entry.get("prim_path") or "").strip()
            if not anchor_path:
                continue
            dist_xz_m = self._dist_xz_m(
                anchor_path, player_pos, stage=stage, xform_cache=xform_cache, mpu=mpu
            )
            if dist_xz_m is None:
                continue
            if dist_xz_m <= self._hide_m:
                hidden.add(anchor_path)
        return hidden

    def _apply_delta(
        self,
        desired_hidden: Set[str],
        *,
        icon_registry: dict,
        npc_registry: dict,
        stage,
        marker_service,
        player_pos: Optional[Tuple[float, float, float]] = None,
        xform_cache=None,
        mpu: float = 1.0,
        coin_poi_max_visible_m: Optional[float] = None,
        force_rehide: bool = False,
        is_avatar_chat_hidden=None,
    ) -> None:
        all_anchors = set(self._near_hidden) | desired_hidden

        try:
            from pxr import Usd

            session_layer = stage.GetSessionLayer()
        except Exception:
            session_layer = None

        for anchor_path in sorted(all_anchors):
            want_hidden = anchor_path in desired_hidden
            was_hidden = bool(self._near_hidden.get(anchor_path))

            if want_hidden == was_hidden and not (force_rehide and want_hidden):
                continue

            media_type, npc_mount = self._lookup_anchor_meta(
                anchor_path, icon_registry=icon_registry, npc_registry=npc_registry
            )
            coll_path = _pick_collider_path_for_anchor(anchor_path)

            if want_hidden:
                _set_anchor_visual_hidden(stage, anchor_path, hidden=True)
                collider = stage.GetPrimAtPath(coll_path)
                if collider and collider.IsValid() and session_layer:
                    try:
                        with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
                            _set_collision_enabled(collider, False)
                    except Exception:
                        pass
                if marker_service is not None:
                    try:
                        marker_service.hide_for_prim(anchor_path)
                    except Exception:
                        pass
                self._near_hidden[anchor_path] = True
                continue

            show_visual = True
            if npc_mount is not None and callable(is_avatar_chat_hidden):
                try:
                    if is_avatar_chat_hidden(anchor_path):
                        show_visual = False
                except Exception:
                    pass
            if (
                show_visual
                and media_type == "coinPoi"
                and coin_poi_max_visible_m is not None
                and player_pos is not None
            ):
                dist_m = self._dist_m(
                    anchor_path,
                    player_pos,
                    stage=stage,
                    xform_cache=xform_cache,
                    mpu=mpu,
                )
                if dist_m is not None and dist_m > float(coin_poi_max_visible_m):
                    show_visual = False

            if not show_visual:
                if was_hidden and force_rehide:
                    _set_anchor_visual_hidden(stage, anchor_path, hidden=True)
                self._near_hidden.pop(anchor_path, None)
                continue

            _set_anchor_visual_hidden(stage, anchor_path, hidden=False)
            collider = stage.GetPrimAtPath(coll_path)
            if collider and collider.IsValid() and session_layer:
                try:
                    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
                        _set_collision_enabled(collider, True)
                except Exception:
                    pass
            self._near_hidden.pop(anchor_path, None)
            if marker_service is not None and was_hidden:
                try:
                    marker_service.show_for_prim(anchor_path)
                except Exception:
                    pass

    def _maintain_near_hidden(self, stage, *, marker_service=None, npc_registry=None) -> None:
        """Re-apply hide for NPC anchors so chat restore cannot flash visible.

        CMS / coin near-hide is sticky after ``_apply_delta``; re-issuing
        ``MakeInvisible`` on those subtrees every frame is wasted Hydra work.
        """
        if not any(self._near_hidden.values()):
            return
        npc_paths = {
            str(entry.get("prim_path") or "").strip()
            for entry in (npc_registry or {}).values()
            if isinstance(entry, dict)
        }
        if not npc_paths:
            return
        for anchor_path, hidden in list(self._near_hidden.items()):
            if not hidden or anchor_path not in npc_paths:
                continue
            _set_anchor_visual_hidden(stage, anchor_path, hidden=True)
            if marker_service is not None:
                try:
                    marker_service.hide_for_prim(anchor_path)
                except Exception:
                    pass

    @staticmethod
    def _lookup_anchor_meta(
        anchor_path: str,
        *,
        icon_registry: dict,
        npc_registry: dict,
    ) -> Tuple[Optional[str], Optional[str]]:
        for entry in (icon_registry or {}).values():
            if not isinstance(entry, dict):
                continue
            if str(entry.get("prim_path") or "").strip() == anchor_path:
                cfg = entry.get("icon_config")
                mt = cfg.get("mediaType") if isinstance(cfg, dict) else None
                return (str(mt) if mt else None, None)
        for entry in (npc_registry or {}).values():
            if not isinstance(entry, dict):
                continue
            if str(entry.get("prim_path") or "").strip() == anchor_path:
                cfg = entry.get("npc_config")
                mount = "AvatarModel"
                if isinstance(cfg, dict):
                    mount = str(cfg.get("avatarPayloadMount") or "AvatarModel").strip() or "AvatarModel"
                return (None, mount)
        return (None, None)

    def _world(
        self,
        prim_path: str,
        *,
        stage,
        xform_cache,
    ) -> Optional[Tuple[float, float, float]]:
        return usd_helpers.cached_prim_position(
            self._world_pos_cache,
            prim_path,
            stage=stage,
            xform_cache=xform_cache,
        )

    def _dist_m(
        self,
        prim_path: str,
        player_pos: Tuple[float, float, float],
        *,
        stage,
        xform_cache,
        mpu: float,
    ) -> Optional[float]:
        world = self._world(prim_path, stage=stage, xform_cache=xform_cache)
        if world is None:
            return None
        dx = float(world[0]) - float(player_pos[0])
        dy = float(world[1]) - float(player_pos[1])
        dz = float(world[2]) - float(player_pos[2])
        return ((dx * dx + dy * dy + dz * dz) ** 0.5) * mpu

    def _dist_xz_m(
        self,
        prim_path: str,
        player_pos: Tuple[float, float, float],
        *,
        stage,
        xform_cache,
        mpu: float,
    ) -> Optional[float]:
        world = self._world(prim_path, stage=stage, xform_cache=xform_cache)
        if world is None:
            return None
        dx = float(world[0]) - float(player_pos[0])
        dz = float(world[2]) - float(player_pos[2])
        return ((dx * dx + dz * dz) ** 0.5) * mpu

    def _vert_m(
        self,
        prim_path: str,
        player_pos: Tuple[float, float, float],
        *,
        stage,
        xform_cache,
        mpu: float,
    ) -> Optional[float]:
        world = self._world(prim_path, stage=stage, xform_cache=xform_cache)
        if world is None:
            return None
        dy = float(world[1]) - float(player_pos[1])
        return abs(dy) * mpu
