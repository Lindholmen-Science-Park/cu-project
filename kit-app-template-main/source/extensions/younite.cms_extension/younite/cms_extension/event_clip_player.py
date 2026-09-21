"""Play event-scene USD clips on a local clock — never writes omni.timeline.

Sampling pauses when the camera is outside the arena. On seating / pitch
it always runs. In the corridor it runs only while the course bounds hit
the camera frustum. Pause freezes the local clip clock — it does not
restart, hide, or unload the payload.
"""
from __future__ import annotations

from typing import Any, List, Optional, Tuple

_DISCOVER_RETRY_FRAMES = 120
_IN_BOWL_ZONES = ("seating", "bowl")
_SHOW_NDC = 1.25
_HIDE_NDC = 1.7
_player: Optional["EventClipPlayer"] = None
# asset_path, mounts, payload_roots, clip_start, clip_end, clip_tps
_ClipPending = Tuple[
    str, List[str], List[str], Optional[float], Optional[float], Optional[float]
]
_pending_clip: Optional[_ClipPending] = None


def _optional_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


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
    clip_start: Optional[float] = None,
    clip_end: Optional[float] = None,
    clip_tps: Optional[float] = None,
) -> None:
    """Remember clip config; start playback only when a web client is connected."""
    global _pending_clip
    mounts = list(mount_paths)
    roots = list(payload_prim_paths)
    start = _optional_float(clip_start)
    end = _optional_float(clip_end)
    tps = _optional_float(clip_tps)
    _pending_clip = (asset_path, mounts, roots, start, end, tps)
    if _player is not None and _player.matches(
        asset_path, mounts, roots, start, end, tps
    ):
        return
    if _client_connected():
        start_event_clip(
            asset_path=asset_path,
            mount_paths=mounts,
            payload_prim_paths=roots,
            clip_start=start,
            clip_end=end,
            clip_tps=tps,
        )


def start_event_clip_for_client() -> None:
    """Start deferred clip from the beginning when the stream client connects."""
    global _pending_clip
    if _pending_clip is None:
        return
    if _player is not None:
        return
    asset_path, mount_paths, payload_prim_paths, clip_start, clip_end, clip_tps = (
        _pending_clip
    )
    start_event_clip(
        asset_path=asset_path,
        mount_paths=mount_paths,
        payload_prim_paths=payload_prim_paths,
        clip_start=clip_start,
        clip_end=clip_end,
        clip_tps=clip_tps,
    )


def start_event_clip(
    *,
    asset_path: str,
    mount_paths: List[str],
    payload_prim_paths: List[str],
    clip_start: Optional[float] = None,
    clip_end: Optional[float] = None,
    clip_tps: Optional[float] = None,
) -> None:
    stop_event_clip()
    player = EventClipPlayer(
        asset_path,
        mount_paths,
        payload_prim_paths,
        clip_start=_optional_float(clip_start),
        clip_end=_optional_float(clip_end),
        clip_tps=_optional_float(clip_tps),
    )
    if player.start():
        global _player
        _player = player


def stop_event_clip() -> None:
    global _player, _pending_clip
    player = _player
    _player = None
    _pending_clip = None
    if player is not None:
        player.stop()
        return
    _strip_registry_event_mounts()


class EventClipPlayer:
    """Copy clip-stage samples onto composed prims at clip frame rate.

    Reads the side stage at looping clip time and writes a session-layer
    default. World timeline / tps are never modified. Channels are the bound
    ``SkelAnimation`` plus time-varying character xforms.
    """

    def __init__(
        self,
        asset_path: str,
        mount_paths: List[str],
        payload_prim_paths: List[str],
        clip_start: Optional[float] = None,
        clip_end: Optional[float] = None,
        clip_tps: Optional[float] = None,
    ) -> None:
        self._asset_path = asset_path
        self._mount_paths = [str(p) for p in mount_paths if str(p).strip()]
        self._payload_roots = [str(p) for p in payload_prim_paths if str(p).strip()]
        self._clip_start_override = clip_start
        self._clip_end_override = clip_end
        self._clip_tps_override = clip_tps
        self._clip_stage = None
        # (src_attr on clip stage, dest prim path on composed stage, attr name)
        self._channels: List[Tuple[Any, str, str]] = []
        self._dest_attrs: List[Any] = []
        self._blocked_paths: set = set()
        self._local_tc = 0.0
        self._start_tc = 0.0
        self._end_tc = 0.0
        self._clip_tps = 24.0
        self._last_clip_frame: Optional[int] = None
        self._sub = None
        self._discover_attempts = 0
        self._paused = False
        self._bounds = None
        self._frustum_hit = False

    def matches(
        self,
        asset_path: str,
        mount_paths: List[str],
        payload_prim_paths: List[str],
        clip_start: Optional[float] = None,
        clip_end: Optional[float] = None,
        clip_tps: Optional[float] = None,
    ) -> bool:
        return (
            self._asset_path == asset_path
            and self._mount_paths == [str(p) for p in mount_paths if str(p).strip()]
            and self._payload_roots == [str(p) for p in payload_prim_paths if str(p).strip()]
            and self._clip_start_override == clip_start
            and self._clip_end_override == clip_end
            and self._clip_tps_override == clip_tps
        )

    def start(self) -> bool:
        from pxr import Sdf, Usd

        layer = Sdf.Layer.FindOrOpen(self._asset_path)
        if layer is None:
            print(f"[cms:event_clip] could not open {self._asset_path}")
            return False
        start = (
            self._clip_start_override
            if self._clip_start_override is not None
            else (float(layer.startTimeCode) if layer.HasStartTimeCode() else 0.0)
        )
        end = (
            self._clip_end_override
            if self._clip_end_override is not None
            else (float(layer.endTimeCode) if layer.HasEndTimeCode() else 0.0)
        )
        tps = (
            self._clip_tps_override
            if self._clip_tps_override is not None
            else (float(layer.timeCodesPerSecond) if layer.timeCodesPerSecond else 0.0)
        )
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
        _strip_session_time_samples_for_mounts(self._mount_paths)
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
        self._dest_attrs = []
        self._blocked_paths = set()
        self._clip_stage = None
        self._last_clip_frame = None
        self._paused = False
        self._bounds = None
        self._frustum_hit = False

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
        if not self._should_sample():
            return
        period = max(self._end_tc - self._start_tc, 1.0)
        self._local_tc += dt * self._clip_tps
        if self._local_tc > self._end_tc:
            self._local_tc = self._start_tc + ((self._local_tc - self._start_tc) % period)
        clip_frame = int(self._local_tc)
        if clip_frame == self._last_clip_frame:
            return
        self._last_clip_frame = clip_frame
        self._stamp(self._local_tc)

    def _should_sample(self) -> bool:
        """True = advance and stamp. False = freeze local clip time."""
        try:
            from younite.navmesh_route_extension.services.kit_services.camera_view import (
                aabb_in_frustum,
                camera_frames,
                camera_zone,
            )
        except Exception:
            return self._set_paused(False)
        camera = camera_frames()
        if camera is None:
            return self._set_paused(False)
        wtndc, world_to_camera, cam_world = camera
        zone = camera_zone(cam_world)
        if zone in _IN_BOWL_ZONES:
            self._frustum_hit = True
            return self._set_paused(False)
        if zone == "outside":
            self._frustum_hit = False
            return self._set_paused(True)
        # corridor / foyer / unknown: keep playing only if the course is on camera
        if self._bounds is None:
            self._bounds = _mount_world_aabb(self._mount_paths)
        if self._bounds is None:
            return self._set_paused(False)
        pad = _HIDE_NDC if self._frustum_hit else _SHOW_NDC
        hit = aabb_in_frustum(
            self._bounds[0], self._bounds[1], wtndc, world_to_camera, pad
        )
        self._frustum_hit = hit
        return self._set_paused(not hit)

    def _set_paused(self, paused: bool) -> bool:
        """Return True when sampling should run. Log only when pause flips."""
        if paused != self._paused:
            self._paused = paused
            print(f"[cms:event_clip] {'paused' if paused else 'playing'}")
        return not paused

    def _discover(self) -> None:
        from pxr import Sdf, Usd, UsdGeom, UsdSkel

        clip = self._clip_stage
        if clip is None:
            return
        rebuilt: List[Tuple[Any, str, str]] = []
        seen = set()
        bound_anims = _bound_skel_animation_paths(clip)
        skel_n = 0
        xf_n = 0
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
                if prim.GetTypeName() == "SkelAnimation":
                    if not _skel_animation_wanted(prim, bound_anims):
                        continue
                    anim = UsdSkel.Animation(prim)
                    for getter in (
                        anim.GetTranslationsAttr,
                        anim.GetRotationsAttr,
                        anim.GetScalesAttr,
                    ):
                        try:
                            attr = getter()
                        except Exception:
                            continue
                        if _take_channel(rebuilt, seen, attr, dest_prim):
                            skel_n += 1
                    continue
                try:
                    xf = UsdGeom.Xformable(prim)
                except Exception:
                    xf = None
                if not xf:
                    continue
                for op in xf.GetOrderedXformOps() or []:
                    if _take_channel(rebuilt, seen, op.GetAttr(), dest_prim):
                        xf_n += 1
        self._channels = rebuilt
        self._dest_attrs = [None] * len(rebuilt)
        if rebuilt:
            print(
                f"[cms:event_clip] sampling {len(rebuilt)} time-sampled channel(s) "
                f"(skel {skel_n}, xform {xf_n})"
            )

    def _stamp(self, local_tc: float) -> None:
        try:
            import omni.usd
            from pxr import Sdf, Usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
        if not stage:
            return
        session = stage.GetSessionLayer()
        if session is None:
            return
        clip_time = Usd.TimeCode(local_tc)
        with Sdf.ChangeBlock():
            with Usd.EditContext(stage, session):
                for i, (src_attr, dest_prim_path, attr_name) in enumerate(self._channels):
                    dest_attr = self._dest_attrs[i] if i < len(self._dest_attrs) else None
                    if dest_attr is None:
                        dest_prim = stage.GetPrimAtPath(dest_prim_path)
                        if not dest_prim or not dest_prim.IsValid():
                            continue
                        dest_attr = dest_prim.GetAttribute(attr_name)
                        if not dest_attr or not dest_attr.IsValid():
                            continue
                        self._dest_attrs[i] = dest_attr
                    try:
                        value = src_attr.Get(clip_time)
                    except Exception:
                        continue
                    if value is None:
                        continue
                    try:
                        _hold_session_default(
                            dest_attr,
                            value,
                            session,
                            blocked=self._blocked_paths,
                        )
                    except Exception:
                        continue

    def _clear_session_samples(self) -> None:
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
        if not stage:
            return
        session = stage.GetSessionLayer()
        if session is None:
            return
        _strip_session_time_samples(session, self._mount_paths)
        from pxr import Usd

        with Usd.EditContext(stage, session):
            for dest_attr in self._dest_attrs:
                if not dest_attr or not dest_attr.IsValid():
                    continue
                try:
                    dest_attr.Clear()
                except Exception:
                    pass


def _mount_world_aabb(mount_paths: List[str]):
    """World AABB of the event shell (course / horses). None if not composed."""
    try:
        import omni.usd
        from pxr import Gf, Usd, UsdGeom
    except Exception:
        return None
    stage = omni.usd.get_context().get_stage()
    if not stage:
        return None
    cache = UsdGeom.BBoxCache(
        Usd.TimeCode.Default(),
        [UsdGeom.Tokens.default_, UsdGeom.Tokens.proxy, UsdGeom.Tokens.render],
    )
    mnx = mny = mnz = None
    mxx = mxy = mxz = None
    for raw in mount_paths:
        path = str(raw or "").strip()
        if not path:
            continue
        prim = stage.GetPrimAtPath(path)
        if not prim or not prim.IsValid():
            continue
        try:
            box = cache.ComputeWorldBound(prim).ComputeAlignedBox()
        except Exception:
            continue
        if box.IsEmpty():
            continue
        mn = box.GetMin()
        mx = box.GetMax()
        mnx = float(mn[0]) if mnx is None else min(mnx, float(mn[0]))
        mny = float(mn[1]) if mny is None else min(mny, float(mn[1]))
        mnz = float(mn[2]) if mnz is None else min(mnz, float(mn[2]))
        mxx = float(mx[0]) if mxx is None else max(mxx, float(mx[0]))
        mxy = float(mx[1]) if mxy is None else max(mxy, float(mx[1]))
        mxz = float(mx[2]) if mxz is None else max(mxz, float(mx[2]))
    if mnx is None:
        return None
    return (Gf.Vec3d(mnx, mny, mnz), Gf.Vec3d(mxx, mxy, mxz))


def _hold_session_default(dest_attr, value, session, *, blocked: set) -> None:
    """Write a session default and block weaker time samples.

    A stronger default does not hide weaker clip keys. The playing stadium
    clock still interpolates those keys — that is the livestream rubber-band.
    """
    from pxr import Usd

    path = dest_attr.GetPath()
    key = str(path)
    spec = session.GetAttributeAtPath(path)
    if spec is not None:
        try:
            if spec.HasInfo("timeSamples"):
                spec.ClearInfo("timeSamples")
        except Exception:
            pass
    if key not in blocked:
        try:
            dest_attr.Block()
        except Exception:
            pass
        blocked.add(key)
    dest_attr.Set(value, Usd.TimeCode.Default())


def _strip_session_time_samples_for_mounts(mount_paths: List[str]) -> None:
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
    except Exception:
        return
    if not stage:
        return
    session = stage.GetSessionLayer()
    if session is None:
        return
    _strip_session_time_samples(session, mount_paths)


def _strip_session_time_samples(session, mount_paths: List[str]) -> None:
    """Drop leftover world-time samples under event mounts (session layer only)."""
    from pxr import Sdf

    for mount in mount_paths:
        mount = str(mount or "").strip()
        if not mount:
            continue
        root_path = Sdf.Path(mount)
        root = session.GetPrimAtPath(root_path)
        if root is None:
            continue
        stack = [root]
        while stack:
            prim_spec = stack.pop()
            for attr_spec in list(getattr(prim_spec, "attributes", None) or []):
                try:
                    if attr_spec.HasInfo("timeSamples"):
                        attr_spec.ClearInfo("timeSamples")
                except Exception:
                    continue
            try:
                stack.extend(list(prim_spec.nameChildren) or [])
            except Exception:
                pass


def _strip_registry_event_mounts() -> None:
    """Remove leftover clip time samples even if the player instance was dropped."""
    try:
        import omni.usd

        from .event_scene_layers import load_event_scene_layer_registry

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        session = stage.GetSessionLayer()
        if session is None:
            return
        mounts: List[str] = []
        layers = load_event_scene_layer_registry().get("layers") or {}
        for cfg in layers.values() if isinstance(layers, dict) else []:
            if not isinstance(cfg, dict):
                continue
            for raw in cfg.get("primPaths") or []:
                path = str(raw or "").strip()
                if path:
                    mounts.append(path)
        _strip_session_time_samples(session, mounts)
    except Exception:
        pass


def _take_channel(
    rebuilt: List[Tuple[Any, str, str]],
    seen: set,
    attr,
    dest_prim: str,
) -> bool:
    if not attr or not attr.IsValid() or not attr.ValueMightBeTimeVarying():
        return False
    key = (dest_prim, attr.GetName())
    if key in seen:
        return False
    seen.add(key)
    rebuilt.append((attr, dest_prim, attr.GetName()))
    return True


def _skel_animation_wanted(prim, bound_anims: set) -> bool:
    return bool(bound_anims) and str(prim.GetPath()) in bound_anims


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
        targets = []
        try:
            rel = prim.GetRelationship("skel:animationSource")
            if rel and rel.IsValid():
                targets = list(rel.GetTargets() or [])
        except Exception:
            targets = []
        if not targets:
            try:
                rel = UsdSkel.Skeleton(prim).GetAnimationSourceRel()
                if rel and rel.IsValid():
                    targets = list(rel.GetTargets() or [])
            except Exception:
                targets = []
        for target in targets:
            paths.add(str(target))
    return paths
