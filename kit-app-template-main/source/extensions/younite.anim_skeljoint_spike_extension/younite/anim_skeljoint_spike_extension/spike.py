"""Probe omni.anim.skelJoint and mount the 20260611 Saga idle pack.

Spike only — not an AnimationRuntime. Never writes omni.timeline, never stamps
SkelAnimation channels each frame, never MakeVisible / prim.Load ad hoc.
"""
from __future__ import annotations

import inspect
import os
import pkgutil
import sys
from typing import Any, Dict, List, Optional, Tuple

LOG = "[skeljoint-spike]"

ROOT_PATH = "/World/SkelJointSpike"
MODEL_LEAF = "AvatarModel"
INST_COUNT = 10
INST_SPACING_M = 1.2
PACK_REL = os.path.join(
    "Assets",
    "saga_animated_20260611",
    "saga_animated_20260611",
    "saga_20260611.usd",
)

_SKELJOINT_CANDIDATES = (
    "omni.anim.skelJoint",
)

_LOCAL_CLOCK_NAME_HINTS = (
    "local_time",
    "localtime",
    "set_time",
    "set_animation_time",
    "evaluate",
    "sample",
    "play_clip",
    "play_animation",
    "set_clip",
    "pose_mode",
    "set_pose",
    "joint_matrix",
    "write_joint",
)


def _print(msg: str) -> None:
    print(f"{LOG} {msg}")


def _public_names(obj: Any, limit: int = 80) -> List[str]:
    names = [n for n in dir(obj) if not n.startswith("_")]
    return names[:limit]


def _looks_like_clock_api(name: str) -> bool:
    lowered = name.lower()
    return any(hint in lowered for hint in _LOCAL_CLOCK_NAME_HINTS)


def resolve_pack_path() -> Optional[str]:
    candidates: List[str] = []
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is not None:
            lid = stage.GetRootLayer().identifier
            probe = os.path.dirname(str(lid))
            for _ in range(12):
                if os.path.basename(probe) == "data":
                    candidates.append(os.path.normpath(os.path.join(probe, PACK_REL)))
                    break
                parent = os.path.dirname(probe)
                if parent == probe:
                    break
                probe = parent
    except Exception:
        pass
    here = os.path.abspath(__file__)
    probe = os.path.dirname(here)
    for _ in range(14):
        data_guess = os.path.join(probe, "source", "data", PACK_REL)
        candidates.append(os.path.normpath(data_guess))
        data_dir = os.path.join(probe, "data", PACK_REL)
        candidates.append(os.path.normpath(data_dir))
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    seen = set()
    for path in candidates:
        if path in seen:
            continue
        seen.add(path)
        if os.path.isfile(path):
            return path
    return None


def _list_registry_hits(mgr) -> List[str]:
    hits: List[str] = []
    for attr in ("get_registry_extensions", "get_extensions"):
        getter = getattr(mgr, attr, None)
        if getter is None:
            continue
        try:
            rows = getter()
        except Exception:
            continue
        if not rows:
            continue
        for row in rows:
            if isinstance(row, dict):
                ext_id = str(row.get("id") or row.get("name") or "")
            else:
                ext_id = str(row)
            if "skeljoint" in ext_id.lower() or "skel_joint" in ext_id.lower():
                hits.append(ext_id)
    return sorted(set(hits))


def enable_skeljoint() -> Dict[str, Any]:
    """Best-effort enable from local cache or Kit registry. Does not bump Kit."""
    import omni.kit.app

    mgr = omni.kit.app.get_app().get_extension_manager()
    registry_hits = _list_registry_hits(mgr)
    enabled: List[str] = []
    errors: List[str] = []
    for name in _SKELJOINT_CANDIDATES:
        try:
            already = False
            if hasattr(mgr, "is_extension_enabled"):
                already = bool(mgr.is_extension_enabled(name))
            if not already:
                mgr.set_extension_enabled_immediate(name, True)
            if hasattr(mgr, "is_extension_enabled") and mgr.is_extension_enabled(name):
                enabled.append(name)
            elif hasattr(mgr, "get_extension_path") and mgr.get_extension_path(name):
                enabled.append(name)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    return {
        "registryHits": registry_hits,
        "enabled": enabled,
        "errors": errors,
    }


def _import_skeljoint_modules() -> Tuple[List[str], Dict[str, List[str]]]:
    imported: List[str] = []
    public: Dict[str, List[str]] = {}
    for name in list(sys.modules) + [
        "omni.anim.skelJoint",
        "omni.anim.skelJoint.scripts",
        "omni.anim.skel_joint",
    ]:
        if "skeljoint" not in name.lower() and "skel_joint" not in name.lower():
            continue
        if name in imported:
            continue
        try:
            mod = sys.modules.get(name) or __import__(name, fromlist=["*"])
        except Exception:
            continue
        imported.append(name)
        public[name] = _public_names(mod)
        if hasattr(mod, "__path__"):
            try:
                for finder, sub, _ispkg in pkgutil.walk_packages(mod.__path__, name + "."):
                    if sub not in imported:
                        try:
                            submod = __import__(sub, fromlist=["*"])
                            imported.append(sub)
                            public[sub] = _public_names(submod)
                        except Exception:
                            pass
            except Exception:
                pass
    return imported, public


def _dump_settings() -> List[str]:
    keys: List[str] = []
    try:
        import carb.settings

        settings = carb.settings.get_settings()
        prefixes = (
            "/exts/omni.anim.skelJoint",
            "/persistent/exts/omni.anim.skelJoint",
            "/exts/omni.anim.skel_joint",
        )
        for prefix in prefixes:
            try:
                raw = settings.get(prefix)
            except Exception:
                raw = None
            if raw is not None:
                keys.append(f"{prefix}={raw!r}")
    except Exception as exc:
        keys.append(f"settings_error={exc}")
    return keys


def _dump_commands() -> List[str]:
    names: List[str] = []
    try:
        import omni.kit.commands

        get_list = getattr(omni.kit.commands, "get_command_list", None)
        if callable(get_list):
            for item in get_list() or []:
                text = str(item)
                if "skel" in text.lower() or "omnijoint" in text.lower() or "joint" in text.lower():
                    names.append(text)
        else:
            for attr in dir(omni.kit.commands):
                if _looks_like_clock_api(attr) or "joint" in attr.lower() or "skel" in attr.lower():
                    names.append(attr)
    except Exception as exc:
        names.append(f"commands_error={exc}")
    return names[:60]


def probe() -> Dict[str, Any]:
    enable_info = enable_skeljoint()
    imported, public = _import_skeljoint_modules()
    clockish: List[str] = []
    for mod_name, names in public.items():
        for name in names:
            if _looks_like_clock_api(name):
                clockish.append(f"{mod_name}.{name}")
    payload = {
        "ok": bool(enable_info.get("enabled") or imported),
        "action": "probe",
        "kitPin": "110.1.3",
        "enabled": enable_info.get("enabled") or [],
        "registryHits": enable_info.get("registryHits") or [],
        "enableErrors": enable_info.get("errors") or [],
        "importedModules": imported,
        "clockLikeApis": clockish,
        "settings": _dump_settings(),
        "commands": _dump_commands(),
        "verdict": _verdict(enable_info, imported, clockish),
    }
    _print(f"probe enabled={payload['enabled']} modules={imported}")
    _print(f"probe clock-like={clockish or '(none)'}")
    _print(f"probe public={public}")
    _print(f"probe verdict={payload['verdict']}")
    return payload


def _verdict(enable_info: Dict[str, Any], imported: List[str], clockish: List[str]) -> str:
    if not enable_info.get("enabled") and not imported:
        return "skelJoint_not_loaded"
    if clockish:
        return "has_clock_like_api_needs_play_test"
    return "loaded_no_obvious_local_clock"


def _player_pose() -> Optional[Tuple[Tuple[float, float, float], Optional[Tuple[float, float]]]]:
    try:
        from younite.usd_viewer_player_core_extension import extension as _pc

        inst = getattr(_pc, "_instance", None)
        if not inst:
            return None
        pls = inst.get_player_location_service()
        if not pls:
            return None
        pos = pls.get_player_world_position()
        if not pos or len(pos) < 3:
            return None
        origin = (float(pos[0]), float(pos[1]), float(pos[2]))
        fwd = None
        get_fwd = getattr(pls, "get_player_forward", None)
        if callable(get_fwd):
            raw = get_fwd()
            if raw and len(raw) >= 3:
                fx, fz = float(raw[0]), float(raw[2])
                length = (fx * fx + fz * fz) ** 0.5
                if length > 1e-4:
                    fwd = (fx / length, fz / length)
        return origin, fwd
    except Exception:
        return None


def _place_root(stage, session_layer) -> None:
    from pxr import Gf, Sdf, Usd, UsdGeom

    parent = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(ROOT_PATH))
    parent.specifier = Sdf.SpecifierDef
    parent.typeName = "Xform"
    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        prim = stage.GetPrimAtPath(ROOT_PATH)
        xf = UsdGeom.Xformable(prim)
        pose = _player_pose()
        tx, ty, tz = 0.0, 0.0, 0.0
        if pose:
            origin, fwd = pose
            if fwd:
                tx = origin[0] + fwd[0] * 2.0
                ty = origin[1]
                tz = origin[2] + fwd[1] * 2.0
            else:
                tx, ty, tz = origin[0] + 2.0, origin[1], origin[2]
        translate = xf.GetXformOp(UsdGeom.XformOp.TypeTranslate)
        if not translate:
            translate = xf.AddTranslateOp(precision=UsdGeom.XformOp.PrecisionDouble)
        translate.Set(Gf.Vec3d(tx, ty, tz))


def inst_root_path(index: int) -> str:
    return f"{ROOT_PATH}/Inst_{index:02d}"


def _ensure_instance(
    stage,
    session_layer,
    asset_path: str,
    index: int,
    count: int,
    right_xz: Tuple[float, float],
) -> str:
    from pxr import Gf, Sdf, Usd, UsdGeom

    parent_spec = session_layer.GetPrimAtPath(Sdf.Path(ROOT_PATH))
    inst_name = f"Inst_{index:02d}"
    inst_path = Sdf.Path(ROOT_PATH).AppendChild(inst_name)
    inst_spec = session_layer.GetPrimAtPath(inst_path)
    if inst_spec is None:
        inst_spec = Sdf.PrimSpec(parent_spec, inst_name, Sdf.SpecifierDef, "Xform")
    else:
        inst_spec.specifier = Sdf.SpecifierDef
        if not inst_spec.typeName:
            inst_spec.typeName = "Xform"
    model_path = inst_path.AppendChild(MODEL_LEAF)
    model_spec = session_layer.GetPrimAtPath(model_path)
    if model_spec is None:
        model_spec = Sdf.PrimSpec(inst_spec, MODEL_LEAF, Sdf.SpecifierDef, "Xform")
    else:
        model_spec.specifier = Sdf.SpecifierDef
        if not model_spec.typeName:
            model_spec.typeName = "Xform"
    proto_model = Sdf.Path(inst_root_path(0)).AppendChild(MODEL_LEAF)
    if index == 0:
        existing = {
            str(item.assetPath)
            for item in list(model_spec.payloadList.prependedItems)
            + list(model_spec.payloadList.appendedItems)
        }
        if asset_path not in existing:
            try:
                model_spec.payloadList.prependedItems.clear()
            except Exception:
                pass
            try:
                model_spec.payloadList.appendedItems.clear()
            except Exception:
                pass
            model_spec.payloadList.prependedItems.append(Sdf.Payload(asset_path))
    else:
        has_ref = any(
            str(getattr(item, "primPath", "")) == str(proto_model)
            for item in list(model_spec.referenceList.prependedItems)
            + list(model_spec.referenceList.appendedItems)
        )
        if not has_ref:
            try:
                model_spec.referenceList.prependedItems.clear()
            except Exception:
                pass
            model_spec.referenceList.prependedItems.append(
                Sdf.Reference(primPath=proto_model)
            )
    lateral = (index - (count - 1) * 0.5) * INST_SPACING_M
    with Usd.EditContext(stage, Usd.EditTarget(session_layer)):
        prim = stage.GetPrimAtPath(inst_path)
        xf = UsdGeom.Xformable(prim)
        translate = xf.GetXformOp(UsdGeom.XformOp.TypeTranslate)
        if not translate:
            translate = xf.AddTranslateOp(precision=UsdGeom.XformOp.PrecisionDouble)
        translate.Set(
            Gf.Vec3d(right_xz[0] * lateral, 0.0, right_xz[1] * lateral)
        )
    return str(model_path)


def _iter_prims(root):
    """Kit 110 pxr has no Prim.GetAllDescendants — use PrimRange (includes root)."""
    from pxr import Usd

    if not root or not root.IsValid():
        return
    for prim in Usd.PrimRange(root):
        yield prim


def _discover_rig(stage, anchor: str):
    root = stage.GetPrimAtPath(anchor)
    if not root or not root.IsValid():
        return None, None, {}
    skel_root = None
    for prim in _iter_prims(root):
        if prim.GetTypeName() == "SkelRoot":
            skel_root = prim
            break
    if skel_root is None:
        return None, None, {}
    skeleton = None
    clips = {}
    search_root = skel_root.GetParent() or skel_root
    for prim in _iter_prims(search_root):
        if prim.GetTypeName() == "Skeleton":
            name = prim.GetName()
            if "Armature_" in name:
                continue
            if skeleton is None or name == "saga_tpose_armature":
                skeleton = prim
        if prim.GetTypeName() == "SkelAnimation":
            clips[prim.GetName()] = prim.GetPath()
    return skel_root.GetPath(), (skeleton.GetPath() if skeleton else None), clips


def _load_nested_payloads(stage, anchor: str) -> None:
    from younite.payload_orchestrator_core_extension import Priority, load_prim, show

    root = stage.GetPrimAtPath(anchor)
    if not root or not root.IsValid():
        return
    for prim in _iter_prims(root):
        if prim.HasPayload():
            path = str(prim.GetPath())
            load_prim(path, Priority.HIGH, source="skeljoint_spike")
            show(path, Priority.HIGH, source="skeljoint_spike")


def _unbind_world_clock(stage, skeleton_path, extra_paths=None) -> str:
    """Clear animationSource so the stadium 0–3600 clock cannot evaluate clip keys."""
    from pxr import Usd, UsdSkel

    paths = [skeleton_path]
    if extra_paths:
        paths.extend(extra_paths)
    cleared = []
    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, Usd.EditTarget(session)):
        for path in paths:
            if not path:
                continue
            prim = stage.GetPrimAtPath(path)
            if not prim or not prim.IsValid():
                continue
            bind = UsdSkel.BindingAPI.Apply(prim)
            rel = bind.GetAnimationSourceRel()
            rel.ClearTargets(True)
            cleared.append(str(path))
    return "unbound:" + ",".join(cleared) if cleared else "skeleton_missing"


def _try_skeljoint_on_skeleton(skeleton_path: str, clips: Dict[str, Any]) -> Dict[str, Any]:
    """Inspect APIs and try documented OmniJoint bind commands only.

    Do not invoke unknown clock/Fabric entry points — a bad call on the livestream
    can device-lost. Signatures are logged for the next targeted try.
    """
    attempts: List[str] = []
    signatures: List[str] = []
    idle = None
    for name, path in clips.items():
        if "idle" in name.lower():
            idle = str(path)
            break
    try:
        import omni.kit.commands

        for cmd in (
            "CreateOmniJoints",
            "ApplyOmniJoints",
            "SkelJointCreateOmniJoints",
            "AddOmniJoints",
        ):
            try:
                omni.kit.commands.execute(cmd, prim_path=str(skeleton_path))
                attempts.append(f"command:{cmd}=ok")
            except Exception as exc:
                attempts.append(f"command:{cmd}={exc}")
    except Exception as exc:
        attempts.append(f"commands={exc}")

    imported, public = _import_skeljoint_modules()
    for mod_name, names in public.items():
        mod = sys.modules.get(mod_name)
        if mod is None:
            continue
        for name in names:
            if not _looks_like_clock_api(name):
                continue
            fn = getattr(mod, name, None)
            if not callable(fn):
                signatures.append(f"{mod_name}.{name}=not_callable")
                continue
            try:
                signatures.append(f"{mod_name}.{name}{inspect.signature(fn)}")
            except Exception:
                signatures.append(f"{mod_name}.{name}=<builtin>")
    return {
        "importedModules": imported,
        "attempts": attempts,
        "clockLikeSignatures": signatures,
        "idleClip": idle,
    }


def mount_pack(count: int = 1) -> Dict[str, Any]:
    """Session-payload the 20260611 pack `count` times. Compose only, no clip stamps."""
    import omni.usd
    from younite.payload_orchestrator_core_extension import Priority, load_prim, show

    pack = resolve_pack_path()
    if not pack:
        return {
            "ok": False,
            "message": (
                f"pack not found ({PACK_REL}) — optional local test USD, "
                "not shipped; drop it back under source/data/Assets to re-run"
            ),
        }

    stage = omni.usd.get_context().get_stage()
    if stage is None:
        return {"ok": False, "message": "no stage"}
    session = stage.GetSessionLayer()
    if session is None:
        return {"ok": False, "message": "no session layer"}

    n = max(1, int(count))
    pose = _player_pose()
    fwd = pose[1] if pose else None
    if fwd:
        right_xz = (-fwd[1], fwd[0])
    else:
        right_xz = (1.0, 0.0)

    _place_root(stage, session)
    load_prim(ROOT_PATH, Priority.HIGH, source="skeljoint_spike")
    show(ROOT_PATH, Priority.HIGH, source="skeljoint_spike")

    actors: List[Dict[str, Any]] = []
    clips: Dict[str, Any] = {}
    model_paths: List[str] = []
    for i in range(n):
        model_path = _ensure_instance(stage, session, pack, i, n, right_xz)
        model_paths.append(model_path)
        load_prim(model_path, Priority.HIGH, source="skeljoint_spike")
        show(model_path, Priority.HIGH, source="skeljoint_spike")
        load_prim(inst_root_path(i), Priority.HIGH, source="skeljoint_spike")
        show(inst_root_path(i), Priority.HIGH, source="skeljoint_spike")
        _load_nested_payloads(stage, inst_root_path(i))
        skel_root, skeleton, found = _discover_rig(stage, inst_root_path(i))
        if found:
            clips = {k: str(v) for k, v in found.items()}
        if skeleton is not None:
            actors.append(
                {
                    "index": i,
                    "instPath": inst_root_path(i),
                    "modelPath": model_path,
                    "skelRoot": str(skel_root) if skel_root else None,
                    "skeleton": str(skeleton),
                }
            )

    if len(actors) < n:
        return {
            "ok": False,
            "message": f"composed {len(actors)}/{n} — retry",
            "pack": pack,
            "count": n,
            "modelPath": model_paths[0] if model_paths else None,
            "modelPaths": model_paths,
            "actors": actors,
            "clips": clips,
        }
    return {
        "ok": True,
        "pack": pack,
        "count": n,
        "modelPath": actors[0]["modelPath"],
        "modelPaths": model_paths,
        "skelRoot": actors[0]["skelRoot"],
        "skeleton": actors[0]["skeleton"],
        "actors": actors,
        "clips": clips,
    }


def mount_and_try_idle() -> Dict[str, Any]:
    probe_info = probe()
    mounted = mount_pack()
    if not mounted.get("ok"):
        mounted["action"] = "playIdle"
        mounted["probe"] = probe_info
        return mounted

    import omni.usd

    stage = omni.usd.get_context().get_stage()
    skeleton = mounted["skeleton"]
    clips = mounted["clips"]
    unbind = _unbind_world_clock(stage, skeleton)
    drive = _try_skeljoint_on_skeleton(str(skeleton), clips)
    result = {
        "ok": True,
        "action": "playIdle",
        "message": "mounted; world-time animationSource cleared; skelJoint attempts logged",
        "skelRoot": mounted.get("skelRoot"),
        "skeleton": skeleton,
        "clips": clips,
        "pack": mounted.get("pack"),
        "modelPath": mounted.get("modelPath"),
        "unbind": unbind,
        "drive": drive,
        "probe": probe_info,
        "wroteSkelAnimation": False,
        "usedOmniTimeline": False,
    }
    _print(f"playIdle skeleton={skeleton} clips={list(clips)} drive={drive.get('attempts')}")
    return result


def stop() -> Dict[str, Any]:
    import omni.usd
    from pxr import Usd

    removed = False
    try:
        stage = omni.usd.get_context().get_stage()
        session = stage.GetSessionLayer() if stage else None
        if session is not None and stage.GetPrimAtPath(ROOT_PATH):
            with Usd.EditContext(stage, Usd.EditTarget(session)):
                stage.RemovePrim(ROOT_PATH)
                removed = True
    except Exception as exc:
        _print(f"session RemovePrim failed: {exc}")
    _print(f"stopped sessionRemoved={removed}")
    return {
        "ok": True,
        "action": "stop",
        "message": f"removed {ROOT_PATH}",
        "sessionRemoved": removed,
    }
