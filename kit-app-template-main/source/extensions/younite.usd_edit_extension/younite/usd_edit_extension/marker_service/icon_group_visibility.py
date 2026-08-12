"""Hide/restore iconGroup and avatar payload models while marker dots are visible."""

from ..edit_layer_manager import _get_stage
from .engine_config import load_avatar_anchors


class IconGroupVisibility:
    """Tracks payload paths hidden via the Payload Orchestrator during Show Markers."""

    def __init__(self):
        self._hidden_paths: set = set()

    def hide_for_markers(self, markers: list) -> None:
        try:
            from younite.payload_orchestrator_core_extension import hide, Priority
        except Exception as exc:
            print(f"[usd_edit:marker] payload orchestrator unavailable: {exc}")
            return

        for m in markers:
            if m.get("isAvatarAnchor"):
                model_path = str(m.get("avatarModelPath") or "").strip()
                if not model_path:
                    continue
                if model_path in self._hidden_paths:
                    continue
                if hide(model_path, Priority.HIGH, source="usd_edit:marker"):
                    self._hidden_paths.add(model_path)
                continue
            if not m.get("isIconGroup"):
                continue
            path = m["primPath"]
            if path in self._hidden_paths:
                continue
            if hide(path, Priority.HIGH, source="usd_edit:marker"):
                self._hidden_paths.add(path)

        self._clear_session_rotation_opinions(markers)

    def restore_all(self) -> None:
        paths_to_restore = set(self._hidden_paths)
        for name, info in load_avatar_anchors().items():
            mount = info.get("mount", "AvatarModel")
            paths_to_restore.add(f"/World/{name}")
            paths_to_restore.add(f"/World/{name}/{mount}")

        if not paths_to_restore:
            return
        try:
            from younite.payload_orchestrator_core_extension import show, Priority
        except Exception as exc:
            print(f"[usd_edit:marker] payload orchestrator unavailable: {exc}")
            self._hidden_paths.clear()
            return

        for path in paths_to_restore:
            show(path, Priority.HIGH, source="usd_edit:marker")
        self._hidden_paths.clear()

    @staticmethod
    def _clear_session_rotation_opinions(markers: list) -> None:
        from pxr import Sdf

        stage = _get_stage()
        if not stage:
            return
        session = stage.GetSessionLayer()
        if not session:
            return

        cleared = 0
        for m in markers:
            if not m.get("isIconGroup") and not m.get("isAvatarAnchor"):
                continue
            path = m["primPath"]
            prim_spec = session.GetPrimAtPath(Sdf.Path(path))
            if not prim_spec:
                continue
            attr_spec = prim_spec.attributes.get("xformOp:rotateXYZ")
            if attr_spec is None:
                continue
            try:
                prim_spec.RemoveProperty(attr_spec)
                cleared += 1
            except Exception as exc:
                print(f"[usd_edit:marker] could not clear session rotation on {path}: {exc}")
        if cleared:
            print(f"[usd_edit:marker] cleared {cleared} stale session-layer rotation opinion(s)")
