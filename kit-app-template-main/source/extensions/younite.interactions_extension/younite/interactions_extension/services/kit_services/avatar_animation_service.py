"""Dev / proof-of-concept NPC skeletal clip switching (Phase 1).

Switches ``skel:animationSource`` on the avatar skeleton and drives stage time
within the clip range. Global stage time is used intentionally for this spike —
production should move to per-avatar playback or value clips.
"""
from __future__ import annotations

import time
from typing import Dict, Optional, Tuple

from pxr import Sdf, Usd, UsdSkel

# Clip id -> SkelAnimation prim name(s) under the avatar anchor.
_CLIP_NAME_ALIASES: Dict[str, Tuple[str, ...]] = {
    # v3 saga_avatar export (Blender collect): SkelAnimation prim is "Action"
    "idle": ("Action", "saga_idle_frame349", "saga_idle_frame_349"),
    "saga_idle_frame349": ("Action", "saga_idle_frame349", "saga_idle_frame_349"),
    "saga_idle_frame_349": ("Action", "saga_idle_frame349", "saga_idle_frame_349"),
    # v2 Saga/SubUSDs clip names (legacy)
    "saga_idle_frame_349_total": ("saga_idle_frame_349_total", "Action"),
    "waving": ("saga_waving_frame_30_total",),
    "wave": ("saga_waving_frame_30_total",),
    "saga_waving_frame_30_total": ("saga_waving_frame_30_total",),
    "looking": ("saga_looking_frame_144_total",),
    "look": ("saga_looking_frame_144_total",),
    "saga_looking_frame_144_total": ("saga_looking_frame_144_total",),
}

# Freeze frame 1 of the idle clip — not the animated idle loop.
_STATIC_IDLE_CLIP_IDS = frozenset({"static", "tpose"})

# Freeze frame 1 of the idle clip (not skeleton bind / T-pose).
_IDLE_CLIP_ID = "idle"

# Inline bind-pose SkelAnimation on the main armature — not a gameplay clip.
_IGNORE_ANIM_PRIM_NAMES = frozenset({"saga_tpose"})

# NPCs with scripted autoplay after payload mount (Phase 1: Saga only).
_AUTO_PLAY_AVATAR_IDS = frozenset({"saga"})
# v3 saga_avatar ships idle only until wave/looking SubUSDs arrive from the provider.
_SAGA_COMBO_SEQUENCE: Tuple[str, ...] = ("idle",)
_BOOTSTRAP_MAX_ATTEMPTS = 180


class AvatarAnimationService:
    def __init__(self) -> None:
        self._state: Optional[dict] = None
        self._saved_timeline: Optional[dict] = None
        # anchor path -> {avatar_id, attempts}
        self._pending_autoplay: Dict[str, dict] = {}
        self._saga_npc_id: str = ""
        self._saga_anchor: str = ""
        self._saga_in_greeting_range: bool = False

    def schedule_idle_loops(self, npc_registry: Optional[dict]) -> None:
        """Queue default autoplay for avatars in ``_AUTO_PLAY_AVATAR_IDS``."""
        self._saga_npc_id = ""
        self._saga_anchor = ""
        self._saga_in_greeting_range = False
        if not isinstance(npc_registry, dict):
            return
        for npc_id, entry in npc_registry.items():
            if not isinstance(entry, dict):
                continue
            cfg = entry.get("npc_config") or {}
            avatar_id = str(cfg.get("avatarId") or "").strip().lower()
            if avatar_id not in _AUTO_PLAY_AVATAR_IDS:
                continue
            anchor = str(entry.get("prim_path") or "").strip()
            if not anchor:
                continue
            if avatar_id == "saga":
                self._saga_npc_id = str(npc_id)
                self._saga_anchor = anchor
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
            ok, _message = self.start_combo_loop(anchor)
            info["attempts"] = attempts + 1
            if ok:
                self._pending_autoplay.pop(anchor, None)

    def on_nearest_npc(self, nearest_id: str, npc_registry: Optional[dict]) -> None:
        """Switch Saga between greeting idle loop and idle→wave×5 combo."""
        if not self._saga_anchor or not self._saga_npc_id:
            return
        in_range = bool(nearest_id and nearest_id == self._saga_npc_id)
        if in_range == self._saga_in_greeting_range:
            return
        self._saga_in_greeting_range = in_range
        if in_range:
            self.enter_greeting_mode(self._saga_anchor)
        else:
            self.start_combo_loop(self._saga_anchor)

    def start_combo_loop(self, avatar_anchor_path: str) -> Tuple[bool, str]:
        """Idle once → wave ×5 → repeat (clip-local timing)."""
        return self._begin_playback(
            avatar_anchor_path,
            clip_id=_SAGA_COMBO_SEQUENCE[0],
            loop=False,
            mode="combo",
            sequence=_SAGA_COMBO_SEQUENCE,
            sequence_index=0,
        )

    def enter_greeting_mode(self, avatar_anchor_path: str) -> Tuple[bool, str]:
        """Loop idle while the player is in NPC greeting proximity."""
        return self._begin_playback(
            avatar_anchor_path,
            clip_id="idle",
            loop=True,
            mode="greeting",
        )

    def _is_autoplay_active(self, anchor: str) -> bool:
        if not self._state or self._state.get("freeze"):
            return False
        if str(self._state.get("anchor") or "") != anchor:
            return False
        return self._state.get("mode") in {"combo", "greeting"}

    @staticmethod
    def _timeline():
        import omni.timeline

        return omni.timeline.get_timeline_interface()

    @staticmethod
    def _stage_tps(stage: Usd.Stage) -> float:
        tps = stage.GetTimeCodesPerSecond()
        return float(tps) if tps else 60.0

    def _time_code_to_seconds(self, time_code: float, stage_tps: float) -> float:
        tl = self._timeline()
        if tl is not None:
            try:
                return float(tl.time_code_to_seconds(float(time_code)))
            except Exception:
                pass
        return float(time_code) / stage_tps

    def _get_time_code(self, stage_tps: float) -> float:
        tl = self._timeline()
        if tl is None:
            raise RuntimeError("no timeline")
        try:
            return float(tl.seconds_to_time_code(tl.get_current_time()))
        except Exception:
            return float(tl.get_current_time()) * stage_tps

    def _set_time_code(self, time_code: float, stage_tps: float) -> None:
        tl = self._timeline()
        if tl is None:
            raise RuntimeError("no timeline")
        tl.set_current_time(self._time_code_to_seconds(time_code, stage_tps))
        if not tl.is_playing():
            tl.play()

    def _save_timeline_if_needed(self, stage_tps: float) -> None:
        if self._saved_timeline is not None:
            return
        tl = self._timeline()
        self._saved_timeline = {
            "time_code": self._get_time_code(stage_tps),
            "was_playing": bool(tl and tl.is_playing()),
        }

    def _restore_timeline(self, stage: Usd.Stage) -> None:
        if self._saved_timeline is None:
            return
        try:
            stage_tps = self._stage_tps(stage)
            self._set_time_code(self._saved_timeline["time_code"], stage_tps)
            tl = self._timeline()
            if tl and not self._saved_timeline["was_playing"]:
                try:
                    tl.pause()
                except Exception:
                    pass
        except Exception:
            pass
        self._saved_timeline = None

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
            start, _, _tps = self._anim_time_range(stage, anim_path)
            self._bind_animation_source(stage, skeleton_path, anim_path)

            stage_tps = self._stage_tps(stage)
            self._set_time_code(start, stage_tps)
            self._saved_timeline = None
            self._state = {
                "anchor": avatar_anchor_path,
                "freeze": True,
                "freeze_tc": start,
                "stage_tps": stage_tps,
            }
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
        sequence: Optional[Tuple[str, ...]] = None,
        sequence_index: int = 0,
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

            start, end, tps = self._anim_time_range(stage, anim_path)
            self._bind_animation_source(stage, skeleton_path, anim_path)

            stage_tps = self._stage_tps(stage)
            if mode == "manual":
                self._save_timeline_if_needed(stage_tps)
            else:
                self._saved_timeline = None
            self._set_time_code(start, stage_tps)
            self._state = {
                "anchor": avatar_anchor_path,
                "skeleton": skeleton_path,
                "clip_id": clip_id,
                "anim_path": anim_path,
                "start": start,
                "end": end,
                "tps": tps,
                "stage_tps": stage_tps,
                "current_tc": start,
                "loop": bool(loop),
                "mode": mode,
                "last_wall": time.time(),
            }
            if sequence is not None:
                self._state["sequence"] = tuple(sequence)
                self._state["sequence_index"] = int(sequence_index)
            return True, "ok"
        except Exception as exc:
            return False, str(exc)

    def tick(self) -> None:
        if not self._state:
            return
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return

            if self._state.get("freeze"):
                self._set_time_code(
                    float(self._state["freeze_tc"]),
                    float(self._state["stage_tps"]),
                )
                return

            now = time.time()
            dt = max(0.0, now - float(self._state["last_wall"]))
            self._state["last_wall"] = now

            t = float(self._state["current_tc"]) + dt * float(self._state["tps"])
            start = float(self._state["start"])
            end = float(self._state["end"])
            stage_tps = float(self._state["stage_tps"])
            period = max(end - start, 1.0)

            if t > end:
                if self._state["loop"]:
                    t = start + ((t - start) % period)
                else:
                    self._handle_clip_end()
                    return

            self._state["current_tc"] = t
            self._set_time_code(t, stage_tps)
        except Exception:
            pass

    def clear(self) -> None:
        anchor = self._state.get("anchor") if self._state else None
        if anchor:
            try:
                self.stop_to_idle(avatar_anchor_path=anchor)
                return
            except Exception:
                pass
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if stage is not None:
                self._restore_timeline(stage)
        except Exception:
            pass
        self._state = None
        self._pending_autoplay.clear()
        self._saga_in_greeting_range = False

    def _handle_clip_end(self) -> None:
        if not self._state:
            return
        anchor = str(self._state.get("anchor") or "")
        mode = str(self._state.get("mode") or "")
        if mode == "combo":
            self._advance_combo(anchor)
            return
        if (
            self._saga_in_greeting_range
            and anchor == self._saga_anchor
        ):
            self.enter_greeting_mode(anchor)
            return
        if anchor == self._saga_anchor:
            self.start_combo_loop(anchor)
            return
        self.stop_to_idle(avatar_anchor_path=anchor)

    def _advance_combo(self, anchor: str) -> None:
        seq = tuple(self._state.get("sequence") or _SAGA_COMBO_SEQUENCE)
        idx = (int(self._state.get("sequence_index") or 0) + 1) % len(seq)
        self._begin_playback(
            anchor,
            clip_id=seq[idx],
            loop=False,
            mode="combo",
            sequence=seq,
            sequence_index=idx,
        )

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
        return None

    def _anim_time_range(
        self, stage: Usd.Stage, anim_path: Sdf.Path
    ) -> Tuple[float, float, float]:
        prim = stage.GetPrimAtPath(anim_path)
        if not prim or not prim.IsValid():
            raise RuntimeError(f"invalid anim prim {anim_path}")

        # Composed sample times are already remapped into the *stage* time
        # domain (main_scene is 60 tps; Blender USDZ clips are 30). Layer
        # start/endTimeCode stay in the clip's native codes — using those as
        # stage times loops at halfway (355 of 710).
        start: Optional[float] = None
        end: Optional[float] = None
        anim = UsdSkel.Animation(prim)
        sample_times: list = []
        for attr in (
            anim.GetTranslationsAttr(),
            anim.GetRotationsAttr(),
            anim.GetScalesAttr(),
        ):
            if attr:
                sample_times.extend(attr.GetTimeSamples())
        if sample_times:
            start = float(min(sample_times))
            end = float(max(sample_times))

        if start is None and prim.HasAuthoredMetadata("startTimeCode"):
            start = float(prim.GetMetadata("startTimeCode"))
        if end is None and prim.HasAuthoredMetadata("endTimeCode"):
            end = float(prim.GetMetadata("endTimeCode"))

        if start is None or end is None:
            for spec in prim.GetPrimStack():
                layer = spec.layer
                if layer is None:
                    continue
                if start is None and layer.HasStartTimeCode():
                    start = float(layer.startTimeCode)
                if end is None and layer.HasEndTimeCode():
                    end = float(layer.endTimeCode)

        path_str = str(anim_path).lower()
        name_str = prim.GetName().lower()
        if end is None:
            if "349" in path_str or "idle" in name_str:
                end = 349.0
            elif "30" in path_str and "waving" in name_str:
                end = 30.0
            elif "144" in path_str or "looking" in name_str:
                end = 144.0
            elif "61frame" in path_str or "thoughtful" in name_str:
                end = 61.0
            elif "242frame" in path_str or "talking" in name_str:
                end = 242.0

        if start is None:
            start = 1.0
        if end is None or end <= start:
            end = start + 60.0

        # Advance in stage time codes to match remapped samples.
        tps = self._stage_tps(stage)
        if tps <= 0:
            tps = 60.0

        return float(start), float(end), float(tps)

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
