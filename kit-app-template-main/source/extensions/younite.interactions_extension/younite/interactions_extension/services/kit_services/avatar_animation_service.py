"""NPC skeletal clip switching — local clip clock, never writes omni.timeline."""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

from pxr import Sdf, Usd, UsdSkel

# Clip id -> SkelAnimation prim name(s) under the avatar anchor.
_CLIP_NAME_ALIASES: Dict[str, Tuple[str, ...]] = {
    "idle": ("Action", "saga_idle", "saga_idle_frame349", "saga_idle_frame_349"),
    "saga_idle": ("Action", "saga_idle", "saga_idle_frame349"),
}

# Freeze frame 1 of the idle clip — not the animated idle loop.
_STATIC_IDLE_CLIP_IDS = frozenset({"static", "tpose"})

# Freeze frame 1 of the idle clip (not skeleton bind / T-pose).
_IDLE_CLIP_ID = "idle"

# Inline bind-pose SkelAnimation on the main armature — not a gameplay clip.
_IGNORE_ANIM_PRIM_NAMES = frozenset({"saga_tpose"})

# NPCs with baked idle clips — local loop (do not rely on the stadium timeline).
_AUTO_PLAY_AVATAR_IDS = frozenset({"saga", "oliv", "vera"})
_BOOTSTRAP_MAX_ATTEMPTS = 180


class AvatarAnimationService:
    def __init__(self) -> None:
        # anchor path -> playback / freeze state
        self._states: Dict[str, dict] = {}
        # anchor path -> {avatar_id, attempts}
        self._pending_autoplay: Dict[str, dict] = {}

    def schedule_idle_loops(self, npc_registry: Optional[dict]) -> None:
        """Queue default autoplay for avatars in ``_AUTO_PLAY_AVATAR_IDS``."""
        if not isinstance(npc_registry, dict):
            return
        for _npc_id, entry in npc_registry.items():
            if not isinstance(entry, dict):
                continue
            cfg = entry.get("npc_config") or {}
            avatar_id = str(cfg.get("avatarId") or "").strip().lower()
            if avatar_id not in _AUTO_PLAY_AVATAR_IDS:
                continue
            anchor = str(entry.get("prim_path") or "").strip()
            if not anchor:
                continue
            self._pending_autoplay[anchor] = {
                "avatar_id": avatar_id,
                "attempts": 0,
            }

    def bootstrap_idle_loops(self) -> None:
        """Retry autoplay start until skeleton/clips are composed (payload async)."""
        if not self._pending_autoplay:
            return
        for anchor, info in list(self._pending_autoplay.items()):
            attempts = int(info.get("attempts") or 0)
            if attempts >= _BOOTSTRAP_MAX_ATTEMPTS:
                self._pending_autoplay.pop(anchor, None)
                continue
            if self._is_autoplay_active(anchor):
                self._pending_autoplay.pop(anchor, None)
                continue
            ok, _message = self.start_idle_loop(anchor)
            info["attempts"] = attempts + 1
            if ok:
                self._pending_autoplay.pop(anchor, None)

    def start_idle_loop(self, avatar_anchor_path: str) -> Tuple[bool, str]:
        """Loop the pack's single baked idle clip."""
        return self._begin_playback(
            avatar_anchor_path,
            clip_id=_IDLE_CLIP_ID,
            loop=True,
            mode="idle",
        )

    def _is_autoplay_active(self, anchor: str) -> bool:
        state = self._states.get(anchor)
        if not state or state.get("freeze"):
            return False
        return bool(state.get("loop")) and str(state.get("mode") or "") == "idle"

    def stop_to_idle(self, *, avatar_anchor_path: str) -> Tuple[bool, str]:
        """Freeze on frame 1 of the idle clip — keeps natural stand, not bind T-pose."""
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return False, "no stage"

            skeleton_path, clips = self._discover_rig(stage, avatar_anchor_path)
            if not skeleton_path:
                return False, f"skeleton not found under {avatar_anchor_path}"

            anim_path = self._resolve_clip_path(clips, _IDLE_CLIP_ID)
            if anim_path is None:
                found = ", ".join(sorted(clips.keys())) or "(none)"
                return False, f"idle clip {_IDLE_CLIP_ID!r} not found; discovered: {found}"

            self._ensure_prim_loaded(str(anim_path))
            self._clear_state_stamps(self._states.get(avatar_anchor_path))
            self._bind_animation_source(stage, skeleton_path, anim_path)
            channels, start, _end, tps = _prepare_clip(stage, anim_path)
            state = {
                "anchor": avatar_anchor_path,
                "freeze": True,
                "freeze_tc": start,
                "tps": tps,
                "channels": channels,
                "last_stamp_tc": None,
            }
            self._states[avatar_anchor_path] = state
            _stamp_channels(stage, state, start)
            return True, "ok"
        except Exception as exc:
            return False, str(exc)

    def play_for_avatar(
        self,
        *,
        avatar_anchor_path: str,
        clip_id: str,
        loop: bool = False,
    ) -> Tuple[bool, str]:
        clip_key = str(clip_id or "").strip().lower()
        if clip_key in _STATIC_IDLE_CLIP_IDS:
            return self.stop_to_idle(avatar_anchor_path=avatar_anchor_path)
        return self._begin_playback(
            avatar_anchor_path,
            clip_id=clip_id,
            loop=loop,
            mode="manual",
        )

    def _begin_playback(
        self,
        avatar_anchor_path: str,
        *,
        clip_id: str,
        loop: bool,
        mode: str,
    ) -> Tuple[bool, str]:
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return False, "no stage"

            skeleton_path, clips = self._discover_rig(stage, avatar_anchor_path)
            if not skeleton_path:
                return False, f"skeleton not found under {avatar_anchor_path}"

            anim_path = self._resolve_clip_path(clips, clip_id)
            if anim_path is None:
                found = ", ".join(sorted(clips.keys())) or "(none)"
                return False, f"clip {clip_id!r} not found; discovered: {found}"

            self._ensure_prim_loaded(str(anim_path))

            self._clear_state_stamps(self._states.get(avatar_anchor_path))
            self._bind_animation_source(stage, skeleton_path, anim_path)
            channels, start, end, tps = _prepare_clip(stage, anim_path)
            state = {
                "anchor": avatar_anchor_path,
                "skeleton": skeleton_path,
                "clip_id": clip_id,
                "anim_path": anim_path,
                "start": start,
                "end": end,
                "tps": tps,
                "current_tc": start,
                "loop": bool(loop),
                "mode": mode,
                "last_wall": time.time(),
                "freeze": False,
                "channels": channels,
                "last_stamp_tc": None,
            }
            self._states[avatar_anchor_path] = state
            _stamp_channels(stage, state, start)
            return True, "ok"
        except Exception as exc:
            return False, str(exc)

    def tick(self, dt: float = 0.0) -> None:
        if not self._states:
            return
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
        if stage is None:
            return
        for anchor in list(self._states.keys()):
            self._tick_state(stage, anchor, float(dt or 0.0))

    def _tick_state(self, stage: Usd.Stage, anchor: str, dt: float) -> None:
        state = self._states.get(anchor)
        if not state:
            return
        try:
            if state.get("freeze"):
                _stamp_channels(stage, state, float(state["freeze_tc"]))
                return

            if dt <= 0.0:
                now = time.time()
                dt = max(0.0, now - float(state["last_wall"]))
                state["last_wall"] = now
            if dt <= 0.0:
                return

            t = float(state["current_tc"]) + dt * float(state["tps"])
            start = float(state["start"])
            end = float(state["end"])
            period = max(end - start, 1.0)

            if t > end:
                if state["loop"]:
                    t = start + ((t - start) % period)
                else:
                    self._handle_clip_end(anchor)
                    return

            state["current_tc"] = t
            _stamp_channels(stage, state, t)
        except Exception:
            pass

    def clear(self) -> None:
        anchors = list(self._states.keys())
        for anchor in anchors:
            try:
                self.stop_to_idle(avatar_anchor_path=anchor)
            except Exception:
                self._clear_state_stamps(self._states.pop(anchor, None))
        self._pending_autoplay.clear()

    def _handle_clip_end(self, anchor: str) -> None:
        self.start_idle_loop(anchor)

    def _clear_state_stamps(self, state: Optional[dict]) -> None:
        if not state:
            return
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
        with Usd.EditContext(stage, session):
            for dest, _times, _values in state.get("channels") or []:
                if not dest or not dest.IsValid():
                    continue
                try:
                    dest.Clear()
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # Discovery / USD helpers
    # ------------------------------------------------------------------

    def _discover_rig(
        self, stage: Usd.Stage, anchor_path: str
    ) -> Tuple[Optional[Sdf.Path], Dict[str, Sdf.Path]]:
        anchor = stage.GetPrimAtPath(anchor_path)
        if not anchor or not anchor.IsValid():
            return None, {}

        clips: Dict[str, Sdf.Path] = {}
        skeleton_path: Optional[Sdf.Path] = None
        skel_root_path: Optional[Sdf.Path] = None

        for prim in Usd.PrimRange(anchor):
            type_name = prim.GetTypeName()
            name = prim.GetName()
            if type_name == "SkelAnimation":
                if name in _IGNORE_ANIM_PRIM_NAMES:
                    continue
                clips[name] = prim.GetPath()
            elif type_name == "SkelRoot" and skel_root_path is None:
                skel_root_path = prim.GetPath()

        if skel_root_path is not None:
            skel_root = stage.GetPrimAtPath(skel_root_path)
            if skel_root and skel_root.IsValid():
                for child in skel_root.GetChildren():
                    if child.GetTypeName() == "Skeleton":
                        skeleton_path = child.GetPath()
                        break
                if skeleton_path is None:
                    for desc in Usd.PrimRange(skel_root):
                        if desc.GetTypeName() == "Skeleton":
                            skeleton_path = desc.GetPath()
                            break

        return skeleton_path, clips

    def _resolve_clip_path(
        self, clips: Dict[str, Sdf.Path], clip_id: str
    ) -> Optional[Sdf.Path]:
        key = str(clip_id or "").strip()
        names = _CLIP_NAME_ALIASES.get(key, (key,))
        for name in names:
            if name in clips:
                return clips[name]
        for name in names:
            for clip_name, path in clips.items():
                if name in clip_name or name in str(path):
                    return path
        # Mixamo / Blender packs often ship one unnamed-to-us clip (not Action).
        if key.lower() in {"idle", _IDLE_CLIP_ID} and clips:
            return next(iter(clips.values()))
        return None

    def _bind_animation_source(
        self,
        stage: Usd.Stage,
        skeleton_path: Sdf.Path,
        anim_path: Sdf.Path,
    ) -> None:
        session = stage.GetSessionLayer()
        if session is None:
            raise RuntimeError("no session layer")

        with Usd.EditContext(stage, session):
            skel_prim = stage.GetPrimAtPath(skeleton_path)
            if not skel_prim or not skel_prim.IsValid():
                raise RuntimeError(f"invalid skeleton {skeleton_path}")
            rel = skel_prim.GetRelationship("skel:animationSource")
            if not rel or not rel.IsValid():
                skel_api = UsdSkel.Skeleton(skel_prim)
                rel = skel_api.GetAnimationSourceRel()
            rel.SetTargets([anim_path])

    def _ensure_prim_loaded(self, prim_path: str) -> None:
        try:
            from younite.payload_orchestrator_core_extension import (
                Priority,
                load_prim,
                show,
            )

            load_prim(prim_path, Priority.HIGH, source="avatar_anim_dev")
            show(prim_path, Priority.HIGH, source="avatar_anim_dev")
        except Exception:
            pass


def _stage_tps(stage: Usd.Stage) -> float:
    tps = stage.GetTimeCodesPerSecond()
    return float(tps) if tps else 60.0


def _authoring_samples(attr) -> Tuple[list, list, Any]:
    """Native layer keys/values — not composed stage times (those are 2× on a 60 tps stage)."""
    try:
        stack = attr.GetPropertyStack(Usd.TimeCode.Default())
    except Exception:
        stack = []
    for spec in stack or []:
        layer = getattr(spec, "layer", None)
        path = getattr(spec, "path", None)
        if layer is None or path is None:
            continue
        try:
            raw_times = layer.ListTimeSamplesForPath(path)
        except Exception:
            raw_times = None
        if not raw_times:
            continue
        times = [float(t) for t in raw_times]
        times.sort()
        values = []
        ok = True
        for t in times:
            try:
                values.append(layer.QueryTimeSample(path, t))
            except Exception:
                ok = False
                break
        if ok and values:
            return times, values, layer
    return [], [], None


def _clip_playback_tps(layer) -> float:
    """Authored Mixamo/Blender rate. Not stage 60 (2× fast) and not remapped 710@60."""
    if layer is not None:
        try:
            has_tps = getattr(layer, "HasTimeCodesPerSecond", None)
            authored = bool(has_tps() if callable(has_tps) else has_tps)
            if authored:
                tps = float(layer.timeCodesPerSecond)
                if 23.0 <= tps <= 36.0:
                    return tps
        except Exception:
            pass
    return 30.0


def _unscale_composed_times(times: list, stage_tps: float) -> list:
    """Undo 30 fps → 60 tps compose remap so playback uses authored frame numbers."""
    if not times or stage_tps <= 31.0:
        return times
    return [float(t) * 30.0 / stage_tps for t in times]


def _prepare_clip(
    stage: Usd.Stage, anim_path: Sdf.Path
) -> Tuple[List[Tuple[Any, list, list]], float, float, float]:
    """Cache authored clip samples and play them at clip fps (usually 30).

    Mixamo/Blender USDZ clips are frame 1–N at 30 fps. Playing those frames at
    stage 60 tps is 2× fast. Playing composed ~2–710 at 60 is the same seconds
    as 30 fps only when the remap is clean — use authored frames + 30 fps.
    """
    prim = stage.GetPrimAtPath(anim_path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"invalid anim prim {anim_path}")
    anim = UsdSkel.Animation(prim)
    channels: List[Tuple[Any, list, list]] = []
    sample_times: list = []
    clip_layer = None
    for getter in (
        anim.GetTranslationsAttr,
        anim.GetRotationsAttr,
        anim.GetScalesAttr,
    ):
        try:
            dest = getter()
        except Exception:
            continue
        if not dest or not dest.IsValid():
            continue
        times, values, layer = _authoring_samples(dest)
        if times:
            if clip_layer is None:
                clip_layer = layer
        else:
            composed = [float(t) for t in (dest.GetTimeSamples() or [])]
            if not composed:
                continue
            values = [dest.Get(Usd.TimeCode(t)) for t in composed]
            times = (
                _unscale_composed_times(composed, _stage_tps(stage))
                if max(composed) >= 400.0
                else composed
            )
        channels.append((dest, times, values))
        sample_times.extend(times)

    start = float(min(sample_times)) if sample_times else 1.0
    end = float(max(sample_times)) if sample_times else start + 60.0
    if end <= start:
        end = start + 60.0
    return channels, start, end, _clip_playback_tps(clip_layer)


def _held_sample(times: list, values: list, local_tc: float):
    if not times:
        return None
    if local_tc <= times[0]:
        return values[0]
    if local_tc >= times[-1]:
        return values[-1]
    lo = 0
    hi = len(times) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if times[mid] <= local_tc:
            lo = mid
        else:
            hi = mid
    return values[lo]


def _stamp_channels(stage: Usd.Stage, state: dict, local_tc: float) -> None:
    channels = state.get("channels") or []
    if not channels:
        return
    stamp_key = int(local_tc)
    if state.get("last_stamp_tc") == stamp_key:
        return
    session = stage.GetSessionLayer()
    if session is None:
        return
    blocked = state.setdefault("blocked_paths", set())
    with Sdf.ChangeBlock():
        with Usd.EditContext(stage, session):
            for dest, times, values in channels:
                if not dest or not dest.IsValid():
                    continue
                value = _held_sample(times, values, local_tc)
                if value is None:
                    continue
                try:
                    _hold_session_default(dest, value, session, blocked=blocked)
                except Exception:
                    continue
    state["last_stamp_tc"] = stamp_key


def _hold_session_default(dest_attr, value, session, *, blocked: set) -> None:
    """Session default only; block weaker USDZ keys so the stadium clock cannot interpolate them."""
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


def resolve_avatar_anchor_path(
    avatar_id: str, npc_registry: Optional[dict]
) -> Optional[str]:
    aid = str(avatar_id or "").strip().lower()
    if not aid:
        return None
    if isinstance(npc_registry, dict):
        for entry in npc_registry.values():
            if not isinstance(entry, dict):
                continue
            cfg = entry.get("npc_config") or {}
            if str(cfg.get("avatarId") or "").strip().lower() == aid:
                path = str(entry.get("prim_path") or "").strip()
                if path:
                    return path
    try:
        from .config_loader.cms_npc_registry import prim_for_avatar_id

        cms_path = str(prim_for_avatar_id(aid) or "").strip()
        if cms_path:
            return cms_path
    except Exception:
        pass
    if aid == "saga":
        try:
            from .config_loader.tutorial_spawn_config import guide_prim_path

            path = str(guide_prim_path() or "").strip()
            if path:
                return path
        except Exception:
            pass
    return None
