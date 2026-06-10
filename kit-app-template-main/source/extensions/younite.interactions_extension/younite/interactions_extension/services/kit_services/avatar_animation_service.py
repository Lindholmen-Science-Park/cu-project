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
    "thoughtful_head_nod": ("thoughtful_head_nod",),
    "talking": ("talking",),
}

_STATIC_IDLE_CLIP_IDS = frozenset({"idle", "static", "tpose"})

# Natural standing pose: first frame of this clip (not skeleton bind / T-pose).
_IDLE_CLIP_ID = "thoughtful_head_nod"


class AvatarAnimationService:
    def __init__(self) -> None:
        self._state: Optional[dict] = None
        self._saved_timeline: Optional[dict] = None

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
            print(
                f"[avatar_anim] idle (frozen frame {start}) "
                f"skeleton={skeleton_path} anim={anim_path}"
            )
            return True, "ok"
        except Exception as exc:
            print(f"[avatar_anim] idle failed: {exc}")
            return False, str(exc)

    def play_for_avatar(
        self,
        *,
        avatar_anchor_path: str,
        clip_id: str,
        loop: bool = False,
    ) -> Tuple[bool, str]:
        try:
            clip_key = str(clip_id or "").strip().lower()
            if clip_key in _STATIC_IDLE_CLIP_IDS:
                return self.stop_to_idle(avatar_anchor_path=avatar_anchor_path)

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
            self._save_timeline_if_needed(stage_tps)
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
                "last_wall": time.time(),
            }
            print(
                f"[avatar_anim] play {clip_id} loop={loop} "
                f"skeleton={skeleton_path} anim={anim_path} "
                f"range={start}-{end} tps={tps}"
            )
            return True, "ok"
        except Exception as exc:
            print(f"[avatar_anim] play failed: {exc}")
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
                    self.stop_to_idle(avatar_anchor_path=self._state["anchor"])
                    return

            self._state["current_tc"] = t
            self._set_time_code(t, stage_tps)
        except Exception as exc:
            print(f"[avatar_anim] tick failed: {exc}")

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

        start: Optional[float] = None
        end: Optional[float] = None
        tps: Optional[float] = None

        if prim.HasAuthoredMetadata("startTimeCode"):
            start = float(prim.GetMetadata("startTimeCode"))
        if prim.HasAuthoredMetadata("endTimeCode"):
            end = float(prim.GetMetadata("endTimeCode"))

        for spec in prim.GetPrimStack():
            layer = spec.layer
            if layer is None:
                continue
            if start is None and layer.HasStartTimeCode():
                start = float(layer.startTimeCode)
            if end is None and layer.HasEndTimeCode():
                end = float(layer.endTimeCode)
            if tps is None and layer.timeCodesPerSecond:
                tps = float(layer.timeCodesPerSecond)

        path_str = str(anim_path).lower()
        name_str = prim.GetName().lower()
        if end is None:
            if "61frame" in path_str or "thoughtful" in name_str:
                end = 61.0
            elif "242frame" in path_str or "talking" in name_str:
                end = 242.0

        if start is None:
            start = 1.0
        if end is None or end <= start:
            end = start + 60.0
        if tps is None or tps <= 0:
            tps = float(stage.GetTimeCodesPerSecond() or 30.0)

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
        except Exception as exc:
            print(f"[avatar_anim] load/show skipped for {prim_path}: {exc}")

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
    if aid == "saga":
        return "/World/Saga"
    if aid == "oliv":
        return "/World/Oliv"
    return None
