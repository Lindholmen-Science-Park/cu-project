"""Single owner of the chair instancers' session-layer ``protoIndices``.

Both ``seat_highlight`` (one seat → green Highlight) and ``seat_fold_state``
(occupied seats → Down) need to flip prototype indices. This module is
the **only** writer of the session-layer ``protoIndices`` opinion on every
``Section_*`` chair PointInstancer. Callers key overrides by **seat id**.

Prototype indices (must match ``generate_instancer.py``):
  0 = ChairOrangeUp     (default, upper tier)
  1 = ChairWhiteUp      (default, lower tier)
  2 = ChairOrangeDown   (occupied / nav target — upper tier)
  3 = ChairWhiteDown    (occupied / nav target — lower tier)
  4 = ChairHighlight    (green-glow nav target, Down geometry)

No-op if the seat payload is not loaded yet or ``pxr`` is unavailable.
"""

from typing import Dict, Optional, Tuple

import omni.usd

from .seat_instancers import SEAT_ROOT_PATH, iter_seat_instancers

try:
    from pxr import Usd, UsdGeom, Vt
except ImportError:
    Usd = None
    UsdGeom = None
    Vt = None

# Live path of the seating VariantSet Xform (children are Section_*).
INSTANCER_PATH = SEAT_ROOT_PATH

FOLD_PRIORITY = 1
NAV_VISITED_PRIORITY = 5
HIGHLIGHT_PRIORITY = 10

PROTO_ORANGE_UP = 0
PROTO_WHITE_UP = 1
PROTO_ORANGE_DOWN = 2
PROTO_WHITE_DOWN = 3
_UP_TO_DOWN = {PROTO_ORANGE_UP: PROTO_ORANGE_DOWN,
               PROTO_WHITE_UP: PROTO_WHITE_DOWN}

# seat_id -> (proto_idx, priority)
_overrides: Dict[str, Tuple[int, int]] = {}
# seat_id -> (instancer_path, local_idx)
_seat_index: Optional[Dict[str, Tuple[str, int]]] = None


def _get_stage():
    ctx = omni.usd.get_context()
    return ctx.get_stage() if ctx else None


def _build_seat_index() -> Dict[str, Tuple[str, int]]:
    global _seat_index
    mapping: Dict[str, Tuple[str, int]] = {}
    for instancer in iter_seat_instancers():
        prim = instancer.GetPrim()
        path = str(prim.GetPath())
        pv_api = UsdGeom.PrimvarsAPI(prim)
        seat_pv = pv_api.GetPrimvar("seatId")
        if not seat_pv or not seat_pv.HasValue():
            continue
        for i, sid in enumerate(seat_pv.Get() or []):
            mapping[str(sid)] = (path, int(i))
    _seat_index = mapping
    return mapping


def _ensure_index() -> Dict[str, Tuple[str, int]]:
    if _seat_index is None:
        return _build_seat_index()
    return _seat_index


def invalidate_index():
    """Drop the seat-id map (call after a seating variant flip)."""
    global _seat_index
    _seat_index = None


def _instancer_at(path: str):
    stage = _get_stage()
    if not stage or UsdGeom is None or not path:
        return None
    prim = stage.GetPrimAtPath(path)
    if prim and prim.IsValid() and prim.GetTypeName() == "PointInstancer":
        return UsdGeom.PointInstancer(prim)
    return None


def _baseline_proto_indices(instancer):
    """``protoIndices`` from the strongest *non-session* opinion."""
    if instancer is None or Usd is None:
        return None
    stage = _get_stage()
    if not stage:
        return None
    session = stage.GetSessionLayer()
    attr = instancer.GetProtoIndicesAttr()
    for spec in attr.GetPropertyStack(Usd.TimeCode.Default()):
        if spec.layer == session:
            continue
        default = spec.default
        if default is not None:
            return list(int(x) for x in default)
    return None


def _flush() -> bool:
    """Recompute each section's merged array and write session opinions."""
    if Usd is None:
        return False
    stage = _get_stage()
    if not stage:
        return False
    session = stage.GetSessionLayer()
    index = _ensure_index()
    instancers = list(iter_seat_instancers())
    if not instancers:
        return False

    by_path: Dict[str, Dict[int, int]] = {}
    for sid, (proto_idx, _prio) in _overrides.items():
        loc = index.get(sid)
        if loc is None:
            continue
        path, local_i = loc
        by_path.setdefault(path, {})[local_i] = proto_idx

    for instancer in instancers:
        path = str(instancer.GetPrim().GetPath())
        local = by_path.get(path) or {}
        with Usd.EditContext(stage, session):
            if not local:
                instancer.GetProtoIndicesAttr().Clear()
                continue
            baseline = _baseline_proto_indices(instancer)
            if baseline is None:
                continue
            merged = list(baseline)
            n = len(merged)
            for i, proto_idx in local.items():
                if 0 <= i < n:
                    merged[i] = proto_idx
            instancer.GetProtoIndicesAttr().Set(Vt.IntArray(merged))
    return True


def set_overrides(updates: Dict[str, Tuple[int, int]],
                  clear_priority: Optional[int] = None) -> bool:
    """Bulk-replace overrides at one priority, keyed by seat id."""
    if clear_priority is not None:
        for sid in [k for k, (_p, prio) in _overrides.items()
                    if prio == clear_priority]:
            del _overrides[sid]
    for sid, (proto_idx, prio) in updates.items():
        key = str(sid)
        existing = _overrides.get(key)
        if existing is None or prio >= existing[1]:
            _overrides[key] = (proto_idx, prio)
    return _flush()


def set_one(seat_id: str, proto_idx: int, priority: int) -> bool:
    key = str(seat_id)
    existing = _overrides.get(key)
    if existing is not None and priority < existing[1]:
        return False
    _overrides[key] = (proto_idx, priority)
    return _flush()


def clear_one(seat_id: str, priority: int) -> bool:
    key = str(seat_id)
    existing = _overrides.get(key)
    if existing is None or existing[1] != priority:
        return False
    del _overrides[key]
    return _flush()


def get_baseline_proto(seat_id: str) -> Optional[int]:
    loc = _ensure_index().get(str(seat_id))
    if loc is None:
        return None
    path, local_i = loc
    baseline = _baseline_proto_indices(_instancer_at(path))
    if baseline is None or local_i < 0 or local_i >= len(baseline):
        return None
    return int(baseline[local_i])


def set_down_for_seat(seat_id: str, priority: int) -> bool:
    base = get_baseline_proto(seat_id)
    if base is None:
        return False
    down = _UP_TO_DOWN.get(base)
    if down is None:
        return False
    return set_one(str(seat_id), down, priority)


def reapply() -> bool:
    """Re-flush against the current variant baseline."""
    invalidate_index()
    return _flush()


def reset():
    _overrides.clear()
    invalidate_index()
    _flush()


def get_active_overrides() -> Dict[str, Tuple[int, int]]:
    return dict(_overrides)
