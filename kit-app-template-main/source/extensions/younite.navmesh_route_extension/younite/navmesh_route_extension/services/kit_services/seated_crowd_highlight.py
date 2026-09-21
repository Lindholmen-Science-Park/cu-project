"""Hide a single seated-crowd character while its seat is highlighted as
a navigation target.

Companion to ``seat_highlight.py`` — that module swaps the seat's
prototype to the green ``ChairHighlight``; this module additionally
adds the *character* sitting on that seat to that section PointInstancer's
``invisibleIds`` so the user can actually see the glowing target chair.

Mechanism (mirrors ``seat_highlight``):
  * Maps ``seatId -> (instancer prim path, instance id)`` by reading
    ``primvars:seatId`` + ``ids`` on every section instancer under
    ``/World/Skandinavium/seated_people``.
  * Writes a unioned ``invisibleIds`` value to the **session layer**
    only — the variant's authored ``invisibleIds`` (which encodes the
    crowd-density variant) is never modified.
  * Reads the variant baseline by walking the property stack and
    skipping the session-layer opinion (so we always union against the
    correct density), making the override stable across density flips
    when ``on_variant_changed()`` is called.

The module is a no-op (returns ``False`` / does nothing) when the
seated-crowd payload has not loaded yet, when the seat ID is unknown,
or when ``pxr`` cannot be imported. Callers can call without guards.
"""

from typing import Dict, List, Optional, Tuple

import omni.usd

from .seated_crowd_instancers import iter_crowd_instancers

try:
    from pxr import Usd, UsdGeom, Vt
except ImportError:
    Usd = None
    UsdGeom = None
    Vt = None

# seat_id -> (instancer_path, crowd_id)
_seat_to_crowd: Optional[Dict[str, Tuple[str, int]]] = None
_currently_hidden_seat: Optional[str] = None
_currently_hidden_path: Optional[str] = None


def _get_stage():
    ctx = omni.usd.get_context()
    return ctx.get_stage() if ctx else None


def _get_instancer_at(path: str):
    stage = _get_stage()
    if not stage or UsdGeom is None or not path:
        return None
    prim = stage.GetPrimAtPath(path)
    if prim and prim.IsValid() and prim.GetTypeName() == "PointInstancer":
        return UsdGeom.PointInstancer(prim)
    return None


def _build_seat_id_map() -> Dict[str, Tuple[str, int]]:
    """Read every section instancer's ``seatId`` + ``ids``."""
    global _seat_to_crowd
    mapping: Dict[str, Tuple[str, int]] = {}
    n_inst = 0
    for instancer in iter_crowd_instancers():
        n_inst += 1
        prim = instancer.GetPrim()
        path = str(prim.GetPath())
        pv_api = UsdGeom.PrimvarsAPI(prim)
        seat_pv = pv_api.GetPrimvar("seatId")
        if not seat_pv or not seat_pv.HasValue():
            continue
        seat_ids = seat_pv.Get() or []
        inst_ids = instancer.GetIdsAttr().Get()
        for i, sid in enumerate(seat_ids):
            crowd_id = (
                int(inst_ids[i])
                if inst_ids is not None and i < len(inst_ids)
                else int(i)
            )
            mapping[str(sid)] = (path, crowd_id)
    _seat_to_crowd = mapping
    if mapping:
        print(f"[SEATED_CROWD_HL] Built seatId -> crowd id map: "
              f"{len(mapping)} entries across {n_inst} instancer(s)")
    else:
        print("[SEATED_CROWD_HL] seatId primvar not found on any crowd "
              "instancer (regenerate seated_people.usda)")
    return mapping


def _ensure_map() -> Dict[str, Tuple[str, int]]:
    if _seat_to_crowd is None:
        return _build_seat_id_map()
    return _seat_to_crowd


def invalidate_cache():
    """Drop the cached ``seat_id -> (instancer, crowd_id)`` mapping.

    Call after the seated-crowd payload reloads or after the
    PointInstancer's instance arrays change (which currently never
    happens at runtime — variants only modify ``invisibleIds`` — but
    this is symmetric with ``seat_highlight.invalidate_cache``).
    """
    global _seat_to_crowd
    _seat_to_crowd = None


def _baseline_invisible_ids(instancer) -> List[int]:
    """Return ``invisibleIds`` from the strongest *non-session* opinion."""
    stage = _get_stage()
    if instancer is None or stage is None or Usd is None:
        return []
    session = stage.GetSessionLayer()
    attr = instancer.GetInvisibleIdsAttr()
    for spec in attr.GetPropertyStack(Usd.TimeCode.Default()):
        if spec.layer == session:
            continue
        default = spec.default
        if default is not None:
            return [int(x) for x in default]
    return []


def _set_session_invisible_ids(instancer, ids: List[int]):
    if instancer is None or Usd is None or Vt is None:
        return
    stage = _get_stage()
    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, session):
        instancer.GetInvisibleIdsAttr().Set(Vt.Int64Array(ids))


def _clear_session_invisible_ids(instancer):
    if instancer is None or Usd is None:
        return
    stage = _get_stage()
    session = stage.GetSessionLayer()
    attr = instancer.GetInvisibleIdsAttr()
    with Usd.EditContext(stage, session):
        attr.Clear()


def hide_for_seat(seat_id: str) -> bool:
    """Hide the crowd character that sits on ``seat_id``.

    Tracks the hidden seat so a subsequent variant flip can re-apply the
    override against the new density baseline (see ``on_variant_changed``).
    Returns ``True`` if the override was written (or was already correct
    for this seat); ``False`` if the seat ID is unknown or the crowd
    payload is not loaded.
    """
    global _currently_hidden_seat, _currently_hidden_path
    if Usd is None:
        return False
    seat_map = _ensure_map()
    key = str(seat_id).strip()
    hit = seat_map.get(key) or seat_map.get(key.upper())
    if hit is None:
        return False

    path, crowd_id = hit
    instancer = _get_instancer_at(path)
    if instancer is None:
        return False

    if _currently_hidden_path and _currently_hidden_path != path:
        prev = _get_instancer_at(_currently_hidden_path)
        if prev is not None:
            _clear_session_invisible_ids(prev)

    baseline = _baseline_invisible_ids(instancer)
    if crowd_id not in baseline:
        baseline.append(crowd_id)
    _set_session_invisible_ids(instancer, baseline)
    _currently_hidden_seat = key
    _currently_hidden_path = path
    print(f"[SEATED_CROWD_HL] Hid character for seat '{key}' "
          f"(crowd id {crowd_id} on {path})")
    return True


def restore() -> bool:
    """Drop the session-layer override so the variant value shows through.

    No-op if nothing is currently hidden. Returns ``True`` if an
    override was cleared.
    """
    global _currently_hidden_seat, _currently_hidden_path
    if Usd is None or _currently_hidden_seat is None:
        return False
    instancer = _get_instancer_at(_currently_hidden_path or "")
    if instancer is not None:
        _clear_session_invisible_ids(instancer)
    prev = _currently_hidden_seat
    _currently_hidden_seat = None
    _currently_hidden_path = None
    print(f"[SEATED_CROWD_HL] Restored character for seat '{prev}' "
          f"(session layer cleared)")
    return True


def on_variant_changed():
    """Re-apply the hide against the new variant baseline.

    Called by ``navmesh_route_extension/extension.py`` whenever
    ``seatedCrowdLayoutChanged`` fires. If a seat is currently held
    hidden, recompute and rewrite the union; otherwise no-op.
    """
    if _currently_hidden_seat is None:
        return
    seat = _currently_hidden_seat
    restore()
    hide_for_seat(seat)


def get_hidden_seat() -> Optional[str]:
    """Return the seat ID currently being hidden, or ``None``."""
    return _currently_hidden_seat
