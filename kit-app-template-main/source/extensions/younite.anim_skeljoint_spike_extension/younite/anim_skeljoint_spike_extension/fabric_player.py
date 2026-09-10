"""Sample a UsdSkel clip in memory and write joint TRS to Fabric via USDRT.

Spike only. One-time USD: mount pack, define a sample-free RuntimeAnim, bind it.
Per tick: interpolate cached frames and usdrt.Set() — never pxr attr.Set, never
omni.timeline.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from . import spike

LOG = "[fabric-spike]"
_PLAY_HZ = 30.0


def _print(msg: str) -> None:
    print(f"{LOG} {msg}")


def probe_fabric() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "ok": False,
        "action": "probeFabric",
        "kitPin": "110.1.3",
        "fsd": None,
        "usdrt": False,
        "usdSkel": False,
        "stageId": None,
        "message": "",
    }
    try:
        import carb.settings

        info["fsd"] = bool(carb.settings.get_settings().get("/app/useFabricSceneDelegate"))
    except Exception as exc:
        info["fsd"] = f"error:{exc}"
    try:
        from usdrt import Gf, Sdf, Usd, UsdSkel, Vt  # noqa: F401

        info["usdrt"] = True
        info["usdSkel"] = True
        info["usdrtNames"] = [n for n in dir(UsdSkel) if not n.startswith("_")][:40]
    except Exception as exc:
        info["message"] = f"usdrt import failed: {exc}"
        _print(info["message"])
        return info
    try:
        import omni.usd

        stage_id = omni.usd.get_context().get_stage_id()
        info["stageId"] = int(stage_id)
        urt = Usd.Stage.Attach(stage_id)
        info["usdrtStage"] = urt is not None
        info["ok"] = bool(info["fsd"]) and urt is not None
        info["verdict"] = (
            "fabric_ready" if info["ok"] else "usdrt_ok_but_fsd_off_or_no_stage"
        )
        info["message"] = "usdrt attach ok" if info["ok"] else info["verdict"]
    except Exception as exc:
        info["message"] = f"usdrt attach failed: {exc}"
        info["verdict"] = "usdrt_attach_failed"
    _print(
        f"probe fsd={info.get('fsd')} usdrt={info.get('usdrt')} "
        f"verdict={info.get('verdict')} {info.get('message')}"
    )
    return info


def _idle_clip_path(clips: Dict[str, str]) -> Optional[str]:
    for name, path in clips.items():
        if "idle" in name.lower() and "tpose" not in name.lower():
            return str(path)
    for name, path in clips.items():
        if "tpose" not in name.lower():
            return str(path)
    return None


def _cache_clip(stage, anim_path: str, *, mats: bool = True) -> Optional[Dict[str, Any]]:
    from pxr import Gf, Usd, UsdSkel

    prim = stage.GetPrimAtPath(anim_path)
    if not prim or not prim.IsValid():
        return None
    anim = UsdSkel.Animation(prim)
    joints = list(anim.GetJointsAttr().Get() or [])
    trans_attr = anim.GetTranslationsAttr()
    rot_attr = anim.GetRotationsAttr()
    times = list(trans_attr.GetTimeSamples() or [])
    if not times:
        times = list(rot_attr.GetTimeSamples() or [])
    if not times:
        return None
    times.sort()
    frames: List[Tuple[float, List[Tuple[float, float, float]], List[Tuple[float, float, float, float]]]] = []
    for tc in times:
        trans = trans_attr.Get(Usd.TimeCode(tc))
        rots = rot_attr.Get(Usd.TimeCode(tc))
        if trans is None or rots is None:
            continue
        t_list = [(float(v[0]), float(v[1]), float(v[2])) for v in trans]
        r_list = []
        for q in rots:
            imag = q.GetImaginary()
            r_list.append((float(q.GetReal()), float(imag[0]), float(imag[1]), float(imag[2])))
        frames.append((float(tc), t_list, r_list))
    if not frames:
        return None
    mats16 = [_mats16(_trs_matrices(tr, rot)) for _tc, tr, rot in frames] if mats else []
    return {
        "joints": joints,
        "frames": frames,
        "mats16": mats16,
        "start": frames[0][0],
        "end": frames[-1][0],
        "tps": 30.0,
        "jointCount": len(joints),
        "midIndex": len(frames) // 3,
    }


def _mats16(pxr_mats):
    rows_out = []
    for mat in pxr_mats:
        rows = [mat.GetRow(i) for i in range(4)]
        rows_out.append(
            (
                float(rows[0][0]), float(rows[0][1]), float(rows[0][2]), float(rows[0][3]),
                float(rows[1][0]), float(rows[1][1]), float(rows[1][2]), float(rows[1][3]),
                float(rows[2][0]), float(rows[2][1]), float(rows[2][2]), float(rows[2][3]),
                float(rows[3][0]), float(rows[3][1]), float(rows[3][2]), float(rows[3][3]),
            )
        )
    return rows_out


def _nearest_index(cache: Dict[str, Any], tc: float) -> int:
    frames = cache["frames"]
    if tc <= frames[0][0]:
        return 0
    if tc >= frames[-1][0]:
        return len(frames) - 1
    lo = 0
    hi = len(frames) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if frames[mid][0] <= tc:
            lo = mid
        else:
            hi = mid
    if abs(frames[hi][0] - tc) < abs(frames[lo][0] - tc):
        return hi
    return lo


def _lerp_frame(cache: Dict[str, Any], tc: float):
    frames = cache["frames"]
    if tc <= frames[0][0]:
        return frames[0][1], frames[0][2]
    if tc >= frames[-1][0]:
        return frames[-1][1], frames[-1][2]
    lo = 0
    hi = len(frames) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if frames[mid][0] <= tc:
            lo = mid
        else:
            hi = mid
    t0, tr0, rot0 = frames[lo]
    t1, tr1, rot1 = frames[hi]
    a = 0.0 if t1 <= t0 else (tc - t0) / (t1 - t0)
    trans = [
        (
            tr0[i][0] + (tr1[i][0] - tr0[i][0]) * a,
            tr0[i][1] + (tr1[i][1] - tr0[i][1]) * a,
            tr0[i][2] + (tr1[i][2] - tr0[i][2]) * a,
        )
        for i in range(len(tr0))
    ]
    from pxr import Gf

    rots = []
    for i in range(len(rot0)):
        q0 = Gf.Quatf(rot0[i][0], Gf.Vec3f(rot0[i][1], rot0[i][2], rot0[i][3]))
        q1 = Gf.Quatf(rot1[i][0], Gf.Vec3f(rot1[i][1], rot1[i][2], rot1[i][3]))
        d = q0.GetReal() * q1.GetReal() + Gf.Dot(q0.GetImaginary(), q1.GetImaginary())
        if d < 0.0:
            q1 = -q1
        try:
            q = Gf.Slerp(float(a), q0, q1)
        except Exception:
            q = q0
        imag = q.GetImaginary()
        rots.append((float(q.GetReal()), float(imag[0]), float(imag[1]), float(imag[2])))
    return trans, rots


def _trs_matrices(trans, rots):
    from pxr import Gf

    mats = []
    for t, q in zip(trans, rots):
        xf = Gf.Transform()
        xf.SetTranslation(Gf.Vec3d(float(t[0]), float(t[1]), float(t[2])))
        xf.SetRotation(
            Gf.Rotation(Gf.Quatd(float(q[0]), Gf.Vec3d(float(q[1]), float(q[2]), float(q[3]))))
        )
        mats.append(xf.GetMatrix())
    return mats


def _clear_session_rest(stage, skeleton_path: str) -> str:
    """Drop session restTransforms so FSD keeps reading Fabric, not a USD freeze."""
    from pxr import Sdf

    session = stage.GetSessionLayer()
    if session is None:
        return "no_session"
    prim_spec = session.GetPrimAtPath(Sdf.Path(skeleton_path))
    if prim_spec is None:
        return "no_session_prim"
    removed = []
    for name in ("restTransforms", "skel:restTransforms"):
        attr_spec = prim_spec.attributes.get(name) if hasattr(prim_spec, "attributes") else None
        if attr_spec is None:
            try:
                attr_spec = session.GetAttributeAtPath(Sdf.Path(f"{skeleton_path}.{name}"))
            except Exception:
                attr_spec = None
        if attr_spec is not None:
            try:
                prim_spec.RemoveProperty(attr_spec)
                removed.append(name)
            except Exception:
                pass
    return "cleared:" + ",".join(removed) if removed else "nothing_to_clear"


def _urt_attach():
    from usdrt import Usd

    import omni.usd

    return Usd.Stage.Attach(omni.usd.get_context().get_stage_id())


def _urt_set_mats(skeleton_path: str, mats16, urt_stage) -> str:
    """Write precomputed joint matrices to Fabric restTransforms."""
    from usdrt import Gf, Sdf, UsdSkel, Vt

    prim = urt_stage.GetPrimAtPath(Sdf.Path(skeleton_path))
    if not prim or not prim.IsValid():
        return f"usdrt prim missing {skeleton_path}"
    skel = UsdSkel.Skeleton(prim)
    attr = skel.GetRestTransformsAttr()
    if not attr:
        attr = skel.CreateRestTransformsAttr()
    urt_mats = [Gf.Matrix4d(*row) for row in mats16]
    try:
        attr.Set(Vt.Matrix4dArray(urt_mats))
    except Exception:
        try:
            attr.Set(urt_mats)
        except Exception as exc:
            return f"rest Set failed: {exc}"
    return "ok"


class FabricClipPlayer:
    def __init__(self) -> None:
        self._cache: Optional[Dict[str, Any]] = None
        self._skeletons: List[str] = []
        self._phases: List[float] = []
        self._tc: float = 1.0
        self._wall: float = 0.0
        self._accum: float = 0.0
        self._writes: int = 0
        self._last_write_err: str = ""
        self._playing: bool = False

    @property
    def playing(self) -> bool:
        return self._playing

    def start_idle(self) -> Dict[str, Any]:
        import omni.usd

        probe = probe_fabric()
        mounted = spike.mount_pack(count=spike.INST_COUNT)
        if not mounted.get("ok"):
            mounted["action"] = "playFabricIdle"
            mounted["probe"] = probe
            return mounted

        stage = omni.usd.get_context().get_stage()
        clips = mounted["clips"]
        idle = _idle_clip_path(clips)
        if not idle:
            return {
                "ok": False,
                "action": "playFabricIdle",
                "message": f"no idle clip in {list(clips)}",
                "probe": probe,
            }

        cache = _cache_clip(stage, idle)
        if not cache:
            return {
                "ok": False,
                "action": "playFabricIdle",
                "message": f"idle clip has no time samples: {idle}",
                "probe": probe,
            }

        actors = mounted.get("actors") or [
            {
                "skeleton": mounted["skeleton"],
                "skelRoot": mounted.get("skelRoot"),
            }
        ]
        skeletons: List[str] = []
        unbinds: List[str] = []
        urt_stage = _urt_attach()
        write = "ok"
        mats_a = cache["mats16"][0]
        for actor in actors:
            skeleton = actor["skeleton"]
            unbinds.append(
                spike._unbind_world_clock(
                    stage, skeleton, extra_paths=[actor.get("skelRoot")]
                )
            )
            _clear_session_rest(stage, skeleton)
            one = _urt_set_mats(skeleton, mats_a, urt_stage)
            if one != "ok":
                write = one
            skeletons.append(skeleton)

        self._cache = cache
        self._skeletons = skeletons
        self._phases = []
        self._tc = cache["start"]
        self._wall = 0.0
        self._accum = 0.0
        self._writes = 1 if write == "ok" else 0
        self._last_write_err = "" if write == "ok" else write
        self._playing = write == "ok"
        result = {
            "ok": write == "ok",
            "action": "playFabricIdle",
            "message": (
                f"fabric restTransforms playing x{len(skeletons)}"
                if write == "ok"
                else write
            ),
            "skeleton": skeletons[0] if skeletons else None,
            "skeletons": skeletons,
            "actorCount": len(skeletons),
            "skelRoot": mounted.get("skelRoot"),
            "idleClip": idle,
            "drive": "restTransforms",
            "unbind": unbinds,
            "jointCount": cache["jointCount"],
            "clipRange": [cache["start"], cache["end"]],
            "wroteUsdPerTick": False,
            "usedOmniTimeline": False,
            "firstFabricWrite": write,
            "probe": probe,
        }
        _print(
            f"start mode=restTransforms actors={len(skeletons)} idle={idle} "
            f"joints={cache['jointCount']} range={cache['start']}-{cache['end']} "
            f"fabric={write} (A/B pose swap every 1s so motion is obvious)"
        )
        return result

    def tick(self, dt: float) -> None:
        if not self._playing or not self._cache:
            return
        if dt <= 0.0:
            dt = 1.0 / 60.0
        self._accum += dt
        self._wall = getattr(self, "_wall", 0.0) + dt
        step = 1.0 / _PLAY_HZ
        if self._accum < step:
            return
        self._accum = 0.0
        cache = self._cache
        flash = int(self._wall) % 2
        mid = int(cache.get("midIndex") or 0)
        idx_a = 0 if flash == 0 else mid
        idx_b = mid if flash == 0 else 0
        mats_a = cache["mats16"][idx_a]
        mats_b = cache["mats16"][idx_b]
        import time as _time

        t0 = _time.perf_counter()
        urt_stage = _urt_attach()
        write = "ok"
        for i, skeleton in enumerate(self._skeletons):
            one = _urt_set_mats(
                skeleton, mats_a if (i % 2 == 0) else mats_b, urt_stage
            )
            if one != "ok":
                write = one
        elapsed_ms = (_time.perf_counter() - t0) * 1000.0
        if write == "ok":
            self._writes += 1
            if self._writes in (2, 30, 300) or self._writes % 300 == 0:
                _print(
                    f"fabric writes={self._writes} actors={len(self._skeletons)} "
                    f"flash={flash} write_ms={elapsed_ms:.1f}"
                )
        else:
            self._last_write_err = write
            if self._writes < 3:
                _print(f"fabric write failed: {write}")

    def stop(self) -> Dict[str, Any]:
        was_playing = self._playing
        writes = self._writes
        err = self._last_write_err
        self._playing = False
        self._cache = None
        self._skeletons = []
        self._phases = []
        unmounted = spike.stop()
        result = {
            "ok": True,
            "action": "stop",
            "message": unmounted.get("message") or "stopped",
            "wasPlaying": was_playing,
            "fabricWrites": writes,
            "lastFabricError": err,
            "wroteUsdPerTick": False,
        }
        _print(f"stop writes={writes} err={err or 'none'}")
        return result
