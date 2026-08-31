"""Play event-scene USD clips on a local clock — never writes omni.timeline."""
from __future__ import annotations

from typing import Any, List, Optional, Tuple

_DISCOVER_RETRY_FRAMES = 120
_player: Optional["EventClipPlayer"] = None
_pending_clip: Optional[Tuple[str, List[str], List[str]]] = None


def _client_connected() -> bool:
    try:
        import carb.settings

        return bool(carb.settings.get_settings().get("/younite/client/connected"))
    except Exception:
        return False


def prepare_event_clip(
    *,
    asset_path: str,
    mount_paths: List[str],
    payload_prim_paths: List[str],
) -> None:
    """Remember clip config; start playback only when a web client is connected."""
    global _pending_clip
    _pending_clip = (asset_path, list(mount_paths), list(payload_prim_paths))
    if _client_connected():
        start_event_clip(
            asset_path=asset_path,
            mount_paths=mount_paths,
            payload_prim_paths=payload_prim_paths,
        )


def start_event_clip_for_client() -> None:
    """Start deferred clip from the beginning when the stream client connects."""
    global _pending_clip
    if _pending_clip is None:
        return
    if _player is not None:
        return
    asset_path, mount_paths, payload_prim_paths = _pending_clip
    start_event_clip(
        asset_path=asset_path,
        mount_paths=mount_paths,
        payload_prim_paths=payload_prim_paths,
    )


def start_event_clip(
    *,
    asset_path: str,
    mount_paths: List[str],
    payload_prim_paths: List[str],
) -> None:
    stop_event_clip()
    player = EventClipPlayer(asset_path, mount_paths, payload_prim_paths)
    if player.start():
        global _player
        _player = player


def stop_event_clip() -> None:
    global _player, _pending_clip
    player = _player
    _player = None
    _pending_clip = None
    if player is None:
        return
    player.stop()


class EventClipPlayer:
    """Copy clip-stage samples onto the composed prims at the current world time.

    Hydra still evaluates the main stage clock. We stamp a single session-layer
    sample at that clock each frame, using values read from a side stage at the
    clip's own looping time. World timeline / tps are never modified.
    """

    def __init__(
        self,
        asset_path: str,
        mount_paths: List[str],
        payload_prim_paths: List[str],
    ) -> None:
        self._asset_path = asset_path
        self._mount_paths = [str(p) for p in mount_paths if str(p).strip()]
        self._payload_roots = [str(p) for p in payload_prim_paths if str(p).strip()]
        self._clip_stage = None
        # (src_attr on clip stage, dest prim path on composed stage, attr name)
        self._channels: List[Tuple[Any, str, str]] = []
        self._local_tc = 0.0
        self._start_tc = 0.0
        self._end_tc = 0.0
        self._clip_tps = 24.0
        self._last_stage_tc: Optional[float] = None
        self._sub = None
        self._discover_attempts = 0

    def start(self) -> bool:
        from pxr import Sdf, Usd

        layer = Sdf.Layer.FindOrOpen(self._asset_path)
        if layer is None:
            print(f"[cms:event_clip] could not open {self._asset_path}")
            return False
        start = float(layer.startTimeCode) if layer.HasStartTimeCode() else 0.0
        end = float(layer.endTimeCode) if layer.HasEndTimeCode() else 0.0
        tps = float(layer.timeCodesPerSecond) if layer.timeCodesPerSecond else 0.0
        if end <= start or tps <= 0:
            print(f"[cms:event_clip] no time range on {self._asset_path}")
            return False
        try:
            self._clip_stage = Usd.Stage.Open(layer)
        except Exception as exc:
            print(f"[cms:event_clip] stage open failed: {exc}")
            return False
        if self._clip_stage is None:
            return False
        self._start_tc = start
        self._end_tc = end
        self._clip_tps = tps
        self._local_tc = start
        self._subscribe()
        duration = (end - start) / tps
        print(
            f"[cms:event_clip] local loop {start:g}–{end:g} @ {tps:g} fps ({duration:.1f}s)"
        )
        return True

    def stop(self) -> None:
        self._unsubscribe()
        self._clear_session_samples()
        self._channels = []
        self._clip_stage = None
        self._last_stage_tc = None

    def _subscribe(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._sub = ed.observe_event(
                observer_name="younite.cms_extension/event_clip_player",
                event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update,
                order=0,
            )
        except Exception as exc:
            print(f"[cms:event_clip] update subscribe failed: {exc}")

    def _unsubscribe(self) -> None:
        self._sub = None

    def _on_update(self, event) -> None:
        dt = 0.0
        try:
            payload = getattr(event, "payload", None) or {}
            if isinstance(payload, dict):
                dt = float(payload.get("dt", 0.0) or 0.0)
        except Exception:
            dt = 0.0
        if dt <= 0.0:
            return
        if not self._channels:
            self._discover_attempts += 1
            if self._discover_attempts > _DISCOVER_RETRY_FRAMES:
                if self._discover_attempts == _DISCOVER_RETRY_FRAMES + 1:
                    print("[cms:event_clip] no time-sampled channels found")
                return
            self._discover()
            if not self._channels:
                return
        period = max(self._end_tc - self._start_tc, 1.0)
        self._local_tc += dt * self._clip_tps
        if self._local_tc > self._end_tc:
            self._local_tc = self._start_tc + ((self._local_tc - self._start_tc) % period)
        self._stamp(self._local_tc)

    def _discover(self) -> None:
        from pxr import Sdf, Usd, UsdGeom, UsdSkel

        clip = self._clip_stage
        if clip is None:
            return
        rebuilt: List[Tuple[Any, str, str]] = []
        seen = set()
        bound_anims = _bound_skel_animation_paths(clip)
        for payload_root in self._payload_roots:
            root = clip.GetPrimAtPath(payload_root)
            if not root or not root.IsValid():
                continue
            prefix = Sdf.Path(payload_root)
            # All payload prims compose under the same Git Xform shell.
            mount = self._mount_paths[0] if self._mount_paths else ""
            if not mount:
                continue
            dest_root = Sdf.Path(mount)
            for prim in Usd.PrimRange(root):
                dest_prim = str(prim.GetPath().ReplacePrefix(prefix, dest_root))
                attrs = []
                if prim.GetTypeName() == "SkelAnimation":
                    if bound_anims and str(prim.GetPath()) not in bound_anims:
                        continue
                    anim = UsdSkel.Animation(prim)
                    for getter in (
                        anim.GetTranslationsAttr,
                        anim.GetRotationsAttr,
                        anim.GetScalesAttr,
                    ):
                        try:
                            attrs.append(getter())
                        except Exception:
                            pass
                try:
                    xf = UsdGeom.Xformable(prim)
                except Exception:
                    xf = None
                if xf:
                    for op in xf.GetOrderedXformOps() or []:
                        attrs.append(op.GetAttr())
                for attr in attrs:
                    if not attr or not attr.IsValid() or not attr.ValueMightBeTimeVarying():
                        continue
                    key = (dest_prim, attr.GetName())
                    if key in seen:
                        continue
                    seen.add(key)
                    rebuilt.append((attr, dest_prim, attr.GetName()))
        self._channels = rebuilt
        if rebuilt:
            print(f"[cms:event_clip] sampling {len(rebuilt)} time-sampled channel(s)")

    def _stamp(self, local_tc: float) -> None:
        try:
            import omni.usd
            from pxr import Usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
        if not stage:
            return
        session = stage.GetSessionLayer()
        if session is None:
            return
        stage_tc = _current_stage_time_code(stage)
        clip_time = Usd.TimeCode(local_tc)
        stamp_time = Usd.TimeCode(stage_tc)
        prev = self._last_stage_tc
        with Usd.EditContext(stage, session):
            for src_attr, dest_prim_path, attr_name in self._channels:
                dest_prim = stage.GetPrimAtPath(dest_prim_path)
                if not dest_prim or not dest_prim.IsValid():
                    continue
                dest_attr = dest_prim.GetAttribute(attr_name)
                if not dest_attr or not dest_attr.IsValid():
                    continue
                try:
                    value = src_attr.Get(clip_time)
                except Exception:
                    continue
                if value is None:
                    continue
                try:
                    if prev is not None and abs(prev - stage_tc) > 1e-6:
                        dest_attr.ClearAtTime(Usd.TimeCode(prev))
                    dest_attr.Set(value, stamp_time)
                except Exception:
                    continue
        self._last_stage_tc = stage_tc

    def _clear_session_samples(self) -> None:
        if not self._channels:
            return
        try:
            import omni.usd
            from pxr import Usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
        if not stage:
            return
        session = stage.GetSessionLayer()
        if session is None:
            return
        prev = self._last_stage_tc
        with Usd.EditContext(stage, session):
            for _src, dest_prim_path, attr_name in self._channels:
                dest_prim = stage.GetPrimAtPath(dest_prim_path)
                if not dest_prim or not dest_prim.IsValid():
                    continue
                dest_attr = dest_prim.GetAttribute(attr_name)
                if not dest_attr or not dest_attr.IsValid():
                    continue
                try:
                    if prev is not None:
                        dest_attr.ClearAtTime(Usd.TimeCode(prev))
                except Exception:
                    pass


def _bound_skel_animation_paths(clip_stage) -> set:
    """SkelAnimation prims already targeted by skel:animationSource."""
    from pxr import Usd, UsdSkel

    paths = set()
    try:
        prims = Usd.PrimRange(clip_stage.GetPseudoRoot())
    except Exception:
        return paths
    for prim in prims:
        if prim.GetTypeName() != "Skeleton":
            continue
        try:
            rel = UsdSkel.Skeleton(prim).GetAnimationSourceRel()
            for target in rel.GetTargets() if rel and rel.IsValid() else []:
                paths.add(str(target))
        except Exception:
            continue
    return paths


def _current_stage_time_code(stage) -> float:
    try:
        import omni.timeline

        tl = omni.timeline.get_timeline_interface()
        tps = float(stage.GetTimeCodesPerSecond() or 60.0)
        if tl is None:
            return 0.0
        try:
            return float(tl.seconds_to_time_code(tl.get_current_time()))
        except Exception:
            return float(tl.get_current_time()) * tps
    except Exception:
        return 0.0
