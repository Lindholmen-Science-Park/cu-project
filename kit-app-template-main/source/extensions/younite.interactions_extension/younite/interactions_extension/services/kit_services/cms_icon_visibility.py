"""Hide CMS rich-media icons, POI coins, and NPC avatars during immersive overlays.

CMS/coins use the Payload Orchestrator via :class:`CmsIconVisibility`.
Engine.json NPC avatars (Saga/Oliv/Vera) use :class:`NpcImmersiveVisibility` —
**not** ``avatarPrim.hide`` / ``avatarPrim.show`` (those are chat-only in
``ai_agent_extension``).
"""

from __future__ import annotations

import carb
from typing import Any, Dict, Optional, Set, Tuple

from .config_loader.cms_normalize import CMS_PLACEMENTS_ROOT

_LOG = "[interactions:cms_icon_overlay]"
_NPC_LOG = "[interactions:immersive_npc]"
_NPC_SOURCE = "interactions:immersive_npc"
_NPC_DEFERRED_FRAMES = 15

NpcEntry = Tuple[str, str]  # (prim_path, payload_mount)


class CmsIconVisibility:
    """Tracks CMS + coin prims hidden via Payload Orchestrator."""

    def __init__(self) -> None:
        self._hidden_paths: Set[str] = set()

    def hide_others(
        self,
        except_prim_path: str = "",
        *,
        icon_registry: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Hide CMS placement icons and engine/POI coins (not NPC avatars)."""
        try:
            import omni.usd
            from younite.payload_orchestrator_core_extension import Priority, hide

            stage = omni.usd.get_context().get_stage()
            if not stage:
                carb.log_warn(f"{_LOG} hide_others: no stage")
                return
        except Exception as exc:
            carb.log_warn(f"{_LOG} hide_others: setup failed: {exc}")
            return

        except_path = str(except_prim_path or "").strip().rstrip("/")
        cms_hidden = 0
        coin_hidden = 0

        root = stage.GetPrimAtPath(CMS_PLACEMENTS_ROOT)
        if root and root.IsValid():
            for child in root.GetChildren():
                path = str(child.GetPath())
                if except_path and path.rstrip("/") == except_path:
                    carb.log_info(f"{_LOG} hide_others: skip active CMS {path}")
                    continue
                if self._hide_path(path, hide_fn=hide, priority=Priority.HIGH):
                    cms_hidden += 1
        else:
            carb.log_info(f"{_LOG} hide_others: no {CMS_PLACEMENTS_ROOT} root")

        coin_paths: set[str] = set()
        for entry in (icon_registry or {}).values():
            if not isinstance(entry, dict):
                continue
            cfg = entry.get("icon_config")
            if not isinstance(cfg, dict) or cfg.get("mediaType") != "coinPoi":
                continue
            prim_path = str(entry.get("prim_path") or "").strip()
            if prim_path:
                coin_paths.add(prim_path)

        world = stage.GetPrimAtPath("/World")
        if world and world.IsValid():
            for child in world.GetChildren():
                if child.GetName().startswith("coin_"):
                    coin_paths.add(str(child.GetPath()))

        for path in sorted(coin_paths):
            if except_path and path.rstrip("/") == except_path:
                continue
            if self._hide_path(path, hide_fn=hide, priority=Priority.HIGH):
                coin_hidden += 1

        carb.log_info(
            f"{_LOG} hide_others: except={except_path or '(none)'} "
            f"cms={cms_hidden} coins={coin_hidden} tracked={len(self._hidden_paths)}"
        )

    def reset_tracked(self) -> None:
        """Drop tracked hide paths without orchestrator show (e.g. after CMS remount)."""
        if self._hidden_paths:
            carb.log_info(f"{_LOG} reset_tracked: dropped {len(self._hidden_paths)} stale path(s)")
        self._hidden_paths.clear()

    def restore_all(self) -> None:
        """Show every CMS/coin prim hidden by ``hide_others`` (skips prims removed from stage)."""
        if not self._hidden_paths:
            carb.log_info(f"{_LOG} restore_all: nothing tracked — skip")
            return
        try:
            import omni.usd
            from younite.payload_orchestrator_core_extension import Priority, load_prim, show
        except Exception as exc:
            carb.log_warn(f"{_LOG} restore_all: orchestrator unavailable: {exc}")
            self._hidden_paths.clear()
            return

        stage = omni.usd.get_context().get_stage()
        paths = sorted(self._hidden_paths)
        self._hidden_paths.clear()
        valid_paths = [
            path
            for path in paths
            if stage and stage.GetPrimAtPath(path) and stage.GetPrimAtPath(path).IsValid()
        ]
        dropped = len(paths) - len(valid_paths)
        if dropped:
            carb.log_info(f"{_LOG} restore_all: dropped {dropped} removed prim(s)")
        if not valid_paths:
            carb.log_info(f"{_LOG} restore_all: nothing left on stage — skip")
            return
        carb.log_info(f"{_LOG} restore_all: {len(valid_paths)} path(s) → {valid_paths}")
        for path in valid_paths:
            load_prim(path, Priority.CRITICAL, source="interactions:cms_icon_overlay")
            show(path, Priority.CRITICAL, source="interactions:cms_icon_overlay")

    def _hide_path(self, path: str, *, hide_fn, priority) -> bool:
        path = str(path or "").strip()
        if not path or path in self._hidden_paths:
            return False
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if not stage or not stage.GetPrimAtPath(path) or not stage.GetPrimAtPath(path).IsValid():
                return False
        except Exception:
            return False
        ok = hide_fn(path, priority, source="interactions:cms_icon_overlay")
        if ok:
            self._hidden_paths.add(path)
            carb.log_info(f"{_LOG} hide queued {path}")
        else:
            carb.log_warn(f"{_LOG} hide rejected (orchestrator?) {path}")
        return ok


def _resolve_npc_orchestrator_paths(
    prim_path: str,
    payload_mount: str = "AvatarModel",
    *,
    require_valid: bool = False,
) -> list[str]:
    """Anchor, mount, and payload candidate paths (matches ``attach_npc_payload``)."""
    from .config_loader.session_npc_authoring import _npc_payload_candidate_paths

    root = str(prim_path or "").strip().rstrip("/")
    if not root:
        return []
    mount = str(payload_mount or "AvatarModel").strip() or "AvatarModel"
    mount_path = f"{root}/{mount}"
    ordered: list[str] = [root, mount_path]
    ordered.extend(_npc_payload_candidate_paths(root, mount))
    seen: set[str] = set()
    out: list[str] = []
    for path in ordered:
        if path in seen:
            continue
        seen.add(path)
        out.append(path)

    if not require_valid:
        return out

    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return out[:1]
        valid = [
            p for p in out if stage.GetPrimAtPath(p) and stage.GetPrimAtPath(p).IsValid()
        ]
        return valid or out[:1]
    except Exception:
        return out[:1]


def _make_subtree_visible(anchor_prim) -> int:
    """``MakeVisible`` on anchor and every descendant (composed payload meshes)."""
    from pxr import UsdGeom

    if not anchor_prim or not anchor_prim.IsValid():
        return 0

    restored = 0
    stack = [anchor_prim]
    while stack:
        prim = stack.pop()
        for child in prim.GetChildren():
            stack.append(child)
        try:
            prim.Load()
        except Exception:
            pass
        img = UsdGeom.Imageable(prim)
        if img:
            img.MakeVisible()
            restored += 1
    return restored


def _make_subtree_invisible(anchor_prim) -> int:
    """``MakeInvisible`` on anchor and every descendant (matches chat hide resync)."""
    from pxr import UsdGeom

    if not anchor_prim or not anchor_prim.IsValid():
        return 0

    hidden = 0
    stack = [anchor_prim]
    while stack:
        prim = stack.pop()
        for child in prim.GetChildren():
            stack.append(child)
        img = UsdGeom.Imageable(prim)
        if img:
            img.MakeInvisible()
            hidden += 1
    return hidden


def restore_npc_avatar_subtree(
    prim_path: str,
    payload_mount: str = "AvatarModel",
    *,
    source: str = _NPC_SOURCE,
) -> int:
    """Restore one NPC like ``attach_npc_payload`` + full subtree ``MakeVisible``."""
    root = str(prim_path or "").strip().rstrip("/")
    if not root:
        return 0

    try:
        import omni.usd
        from younite.payload_orchestrator_core_extension import Priority, load_prim, show

        stage = omni.usd.get_context().get_stage()
        if not stage:
            carb.log_warn(f"{_NPC_LOG} restore skipped — no stage for {root}")
            return 0

        paths = _resolve_npc_orchestrator_paths(root, payload_mount, require_valid=True)
        for path in paths:
            load_prim(path, Priority.CRITICAL, source=source)
            show(path, Priority.CRITICAL, source=source)

        anchor = stage.GetPrimAtPath(root)
        return _make_subtree_visible(anchor)
    except Exception as exc:
        carb.log_warn(f"{_NPC_LOG} restore failed for {root}: {exc}")
        return 0


class NpcImmersiveVisibility:
    """Hide/show engine.json NPCs during spatial sound / 360° (not chat)."""

    def __init__(self) -> None:
        self._hidden_entries: list[NpcEntry] = []
        self._pending_restore: list[NpcEntry] = []
        self._deferred_frames = 0
        self._deferred_sub = None

    def peek_hidden(self) -> list[NpcEntry]:
        return list(self._hidden_entries)

    def hide_npcs(self, entries: list[NpcEntry]) -> None:
        from younite.payload_orchestrator_core_extension import Priority, hide

        self._cancel_deferred()
        self._hidden_entries = list(entries)
        for prim_path, mount in entries:
            paths = _resolve_npc_orchestrator_paths(
                prim_path, mount, require_valid=True
            )
            for path in paths:
                hide(path, Priority.HIGH, source=_NPC_SOURCE)

    def restore_npcs(self, entries: Optional[list[NpcEntry]] = None) -> None:
        to_restore = list(entries if entries is not None else self._hidden_entries)
        self._hidden_entries = []
        if not to_restore:
            return

        self._pending_restore = to_restore
        self._deferred_frames = _NPC_DEFERRED_FRAMES
        for prim_path, mount in to_restore:
            restore_npc_avatar_subtree(prim_path, mount)
        self._ensure_deferred_sub()

    def shutdown(self) -> None:
        if self._hidden_entries:
            self.restore_npcs(list(self._hidden_entries))
        self._cancel_deferred()

    def _ensure_deferred_sub(self) -> None:
        if self._deferred_sub is not None:
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _on_update(_evt) -> None:
                if self._deferred_frames <= 0:
                    self._cancel_deferred()
                    return
                self._deferred_frames -= 1
                for prim_path, mount in list(self._pending_restore):
                    restore_npc_avatar_subtree(prim_path, mount)
                if self._deferred_frames <= 0:
                    self._cancel_deferred()

            self._deferred_sub = ed.observe_event(
                observer_name="younite.interactions_extension/immersive_npc_resync",
                event_name=kit_app.GLOBAL_EVENT_UPDATE,
                on_event=_on_update,
                order=0,
            )
        except Exception as exc:
            carb.log_warn(f"{_NPC_LOG} deferred subscribe failed: {exc}")

    def _cancel_deferred(self) -> None:
        self._deferred_sub = None
        self._pending_restore = []
        self._deferred_frames = 0


def sync_force_npc_visible(prim_path: str, payload_mount: str = "AvatarModel") -> None:
    """Synchronous MakeVisible + Load fallback when async orchestrator show is not enough."""
    from .config_loader.session_npc_authoring import _npc_payload_candidate_paths

    try:
        import omni.usd
        from pxr import UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            carb.log_warn(f"{_LOG} sync_force_npc_visible: no stage for {prim_path}")
            return

        root = str(prim_path or "").strip().rstrip("/")
        mount = str(payload_mount or "AvatarModel").strip() or "AvatarModel"
        mount_path = f"{root}/{mount}"
        candidates = [root, mount_path]
        candidates.extend(_npc_payload_candidate_paths(root, mount))
        seen: set[str] = set()
        for path in candidates:
            if path in seen:
                continue
            seen.add(path)
            prim = stage.GetPrimAtPath(path)
            if not prim or not prim.IsValid():
                continue
            try:
                prim.Load()
            except Exception:
                pass
            img = UsdGeom.Imageable(prim)
            if img:
                img.MakeVisible()
    except Exception as exc:
        carb.log_warn(f"{_LOG} sync_force_npc_visible failed for {prim_path}: {exc}")
