"""Hide interactive 3D visuals when the player is too close.

Keeps proximity pills (web) working while removing mesh + pick collider
clipping. Uses horizontal XZ distance; binary hide below hide_m.
"""
from __future__ import annotations

from typing import Dict, Optional, Set, Tuple

from ... import usd_helpers
from .cms_icon_visibility import (
    _make_subtree_invisible,
    _make_subtree_visible,
    _resolve_npc_orchestrator_paths,
)

_SOURCE = "interactions:proximity_near_cull"

DEFAULT_HIDE_M = 1.2

_CULL_ICON_MEDIA = frozenset({"spatialSound", "video360", "videobook", "coinPoi"})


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


class ProximityNearCullService:
    """Distance-based near hide for CMS icons, POI coins, and NPC avatars."""

    def __init__(self, *, hide_m: float = DEFAULT_HIDE_M) -> None:
        self._hide_m = float(hide_m)
        self._armed = False
        self._overlay_suppress = False
        self._near_hidden: Dict[str, bool] = {}
        self._anchor_vis_paths: Dict[str, list[str]] = {}
        self._collider_was_enabled: Dict[str, bool] = {}

    @property
    def near_hidden_paths(self) -> Set[str]:
        return {path for path, hidden in self._near_hidden.items() if hidden}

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

    def restore_all(self, *, marker_service=None) -> None:
        if not self._near_hidden and not self._collider_was_enabled:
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

        anchors = sorted(set(self._near_hidden) | set(self._anchor_vis_paths))
        show_items: list[Tuple[str, bool]] = []
        for anchor_path in anchors:
            for vis_path in self._anchor_vis_paths.get(anchor_path, [anchor_path]):
                show_items.append((vis_path, True))

        if show_items:
            try:
                from younite.payload_orchestrator_core_extension import Priority, batch_show_hide

                batch_show_hide(
                    show_items,
                    Priority.MEDIUM,
                    source=_SOURCE,
                    group="proximity_near_cull_restore",
                )
            except Exception:
                pass

        for anchor_path in anchors:
            anchor = stage.GetPrimAtPath(anchor_path)
            if anchor and anchor.IsValid():
                _make_subtree_visible(anchor)
            coll_path = f"{anchor_path.rstrip('/')}/Collider"
            if coll_path in self._collider_was_enabled:
                try:
                    with Usd.EditContext(stage, session_layer):
                        collider = stage.GetPrimAtPath(coll_path)
                        if collider and collider.IsValid():
                            _set_collision_enabled(
                                collider, self._collider_was_enabled[coll_path]
                            )
                except Exception:
                    pass
            if marker_service is not None and self._near_hidden.get(anchor_path):
                try:
                    marker_service.show_for_prim(anchor_path)
                except Exception:
                    pass

        self._near_hidden.clear()
        self._anchor_vis_paths.clear()
        self._collider_was_enabled.clear()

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

        mpu = float(meters_per_unit or 0.01)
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
        self._maintain_near_hidden(stage, marker_service=marker_service)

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
        mpu: float = 0.01,
        coin_poi_max_visible_m: Optional[float] = None,
        force_rehide: bool = False,
        is_avatar_chat_hidden=None,
    ) -> None:
        all_anchors = set(self._near_hidden) | desired_hidden
        vis_pending: list[Tuple[str, bool]] = []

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
            vis_paths = self._visual_paths_for_anchor(
                anchor_path, media_type=media_type, npc_mount=npc_mount, stage=stage
            )
            coll_path = f"{anchor_path.rstrip('/')}/Collider"
            anchor = stage.GetPrimAtPath(anchor_path)
            self._anchor_vis_paths[anchor_path] = list(vis_paths)

            if want_hidden:
                for vis_path in vis_paths:
                    vis_pending.append((vis_path, False))
                if anchor and anchor.IsValid():
                    _make_subtree_invisible(anchor)
                if coll_path not in self._collider_was_enabled:
                    collider = stage.GetPrimAtPath(coll_path)
                    if collider and collider.IsValid():
                        self._collider_was_enabled[coll_path] = _read_collision_enabled(
                            collider
                        )
                collider = stage.GetPrimAtPath(coll_path)
                if collider and collider.IsValid() and session_layer:
                    try:
                        with Usd.EditContext(stage, session_layer):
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
                    for vis_path in vis_paths:
                        vis_pending.append((vis_path, False))
                    if anchor and anchor.IsValid():
                        _make_subtree_invisible(anchor)
                self._near_hidden.pop(anchor_path, None)
                continue

            for vis_path in vis_paths:
                vis_pending.append((vis_path, True))
            if anchor and anchor.IsValid():
                _make_subtree_visible(anchor)
            if coll_path in self._collider_was_enabled and session_layer:
                try:
                    with Usd.EditContext(stage, session_layer):
                        collider = stage.GetPrimAtPath(coll_path)
                        if collider and collider.IsValid():
                            _set_collision_enabled(
                                collider, self._collider_was_enabled.pop(coll_path)
                            )
                except Exception:
                    self._collider_was_enabled.pop(coll_path, None)
            if marker_service is not None and was_hidden:
                try:
                    marker_service.show_for_prim(anchor_path)
                except Exception:
                    pass
            self._near_hidden.pop(anchor_path, None)

        if vis_pending:
            try:
                from younite.payload_orchestrator_core_extension import Priority, batch_show_hide

                priority = Priority.HIGH if force_rehide else Priority.MEDIUM
                batch_show_hide(
                    vis_pending,
                    priority,
                    source=_SOURCE,
                    group="proximity_near_cull",
                )
            except Exception:
                pass

    def _maintain_near_hidden(self, stage, *, marker_service=None) -> None:
        """Re-apply sync hide each frame so chat restore cannot flash visible."""
        if not any(self._near_hidden.values()):
            return
        for anchor_path, hidden in list(self._near_hidden.items()):
            if not hidden:
                continue
            anchor = stage.GetPrimAtPath(anchor_path)
            if anchor and anchor.IsValid():
                _make_subtree_invisible(anchor)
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

    @staticmethod
    def _visual_paths_for_anchor(
        anchor_path: str,
        *,
        media_type: Optional[str],
        npc_mount: Optional[str],
        stage=None,
    ) -> list[str]:
        root = str(anchor_path or "").strip().rstrip("/")
        if not root:
            return []
        if npc_mount is not None:
            return _resolve_npc_orchestrator_paths(
                root, npc_mount, require_valid=bool(stage)
            )
        return [root]

    @staticmethod
    def _dist_m(
        prim_path: str,
        player_pos: Tuple[float, float, float],
        *,
        stage,
        xform_cache,
        mpu: float,
    ) -> Optional[float]:
        world = usd_helpers.resolve_prim_position(
            prim_path, stage=stage, xform_cache=xform_cache
        )
        if world is None:
            return None
        dx = float(world[0]) - float(player_pos[0])
        dy = float(world[1]) - float(player_pos[1])
        dz = float(world[2]) - float(player_pos[2])
        return ((dx * dx + dy * dy + dz * dz) ** 0.5) * mpu

    @staticmethod
    def _dist_xz_m(
        prim_path: str,
        player_pos: Tuple[float, float, float],
        *,
        stage,
        xform_cache,
        mpu: float,
    ) -> Optional[float]:
        world = usd_helpers.resolve_prim_position(
            prim_path, stage=stage, xform_cache=xform_cache
        )
        if world is None:
            return None
        dx = float(world[0]) - float(player_pos[0])
        dz = float(world[2]) - float(player_pos[2])
        return ((dx * dx + dz * dz) ** 0.5) * mpu

    @staticmethod
    def _vert_m(
        prim_path: str,
        player_pos: Tuple[float, float, float],
        *,
        stage,
        xform_cache,
        mpu: float,
    ) -> Optional[float]:
        world = usd_helpers.resolve_prim_position(
            prim_path, stage=stage, xform_cache=xform_cache
        )
        if world is None:
            return None
        dy = float(world[1]) - float(player_pos[1])
        return abs(dy) * mpu
