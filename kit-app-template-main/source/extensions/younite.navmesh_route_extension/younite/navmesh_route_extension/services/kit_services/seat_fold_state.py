"""Crowd-driven seat fold state — occupied seats are Down, empty seats are Up.

The seated-crowd PointInstancers (one per CAD section) carry a
``primvars:seatId`` that mirrors the seat instancer's ``primvars:seatId``.
Combined with each section's active ``crowd_density`` ``invisibleIds``
we can derive, in O(N), the set of seat ids whose character is *visible*
— i.e. seats that are "occupied".

For every occupied seat we push a Down-state override to
``seat_proto_override`` (priority ``FOLD_PRIORITY``). Empty seats fall
back to the variant's authored Up-state. The seat-nav highlight (and
its higher priority) wins over the Down-state for the single nav
target, so the highlighted seat keeps its green-glow Down look.

This module is a no-op (silent) when:

* The seated crowd payload is not yet loaded (early startup).
* The seat instancer is not loaded yet.
* The seated-crowd density is ``none`` (no characters → no occupied
  seats → empty override map).
* ``pxr`` cannot be imported.

Trigger points (wired in ``extension.py``):

* ``seatedCrowdLayoutChanged`` — variant flip from web/dev UI.
* Initial pass after the seated-crowd payload becomes available
  (debounced ``stage_event:OPENED`` / ``ASSETS_LOADED``).
"""

from typing import Dict, List, Optional, Set, Tuple

from . import seat_proto_override
from .seated_crowd_instancers import iter_crowd_instancers

try:
    from pxr import Usd, UsdGeom
except ImportError:
    Usd = None
    UsdGeom = None

# Mirrors prototype indices in generate_instancer.py.
PROTO_ORANGE_UP = 0
PROTO_WHITE_UP = 1
PROTO_ORANGE_DOWN = 2
PROTO_WHITE_DOWN = 3

_UP_TO_DOWN = {
    PROTO_ORANGE_UP: PROTO_ORANGE_DOWN,
    PROTO_WHITE_UP: PROTO_WHITE_DOWN,
}


def _strongest_crowd_invisible_ids(instancer) -> List[int]:
    """Read ``invisibleIds`` from the strongest opinion (variant-applied
    or session-layer override) on one section instancer."""
    if instancer is None or Usd is None:
        return []
    val = instancer.GetInvisibleIdsAttr().Get()
    if val is None:
        return []
    return [int(x) for x in val]


def _occupied_seat_ids() -> Optional[Set[str]]:
    """Set of seat ids that currently have a *visible* crowd character.

    Returns ``None`` when the crowd is not loaded (caller should not
    push any override in that case — the seats stay Up). Returns an
    empty set when the crowd is loaded but no character is visible
    (density = none). The latter is meaningful: the override map
    should be cleared so any prior Down-state goes away.
    """
    instancers = iter_crowd_instancers()
    if not instancers:
        return None

    occupied: Set[str] = set()
    for crowd in instancers:
        pv_api = UsdGeom.PrimvarsAPI(crowd.GetPrim())
        seat_pv = pv_api.GetPrimvar("seatId")
        if not seat_pv or not seat_pv.HasValue():
            continue
        seat_ids = list(seat_pv.Get() or [])
        inst_ids = crowd.GetIdsAttr().Get()
        invisible = set(_strongest_crowd_invisible_ids(crowd))
        for i, sid in enumerate(seat_ids):
            crowd_id = (
                int(inst_ids[i])
                if inst_ids is not None and i < len(inst_ids)
                else int(i)
            )
            if crowd_id not in invisible:
                occupied.add(str(sid))
    return occupied


def _compute_overrides() -> Tuple[Optional[Dict[str, Tuple[int, int]]], int]:
    """Build the ``{seat_id: (proto, priority)}`` map for occupied seats.

    Returns ``(None, 0)`` when the crowd payload is missing — the caller
    should leave existing overrides alone in that case (early startup).
    """
    occupied = _occupied_seat_ids()
    if occupied is None:
        return None, 0

    overrides: Dict[str, Tuple[int, int]] = {}
    for sid in occupied:
        base = seat_proto_override.get_baseline_proto(sid)
        if base is None:
            continue
        down = _UP_TO_DOWN.get(int(base))
        if down is None:
            continue
        overrides[sid] = (down, seat_proto_override.FOLD_PRIORITY)
    return overrides, len(occupied)


def _active_fold_overrides() -> Dict[str, int]:
    """Current fold-priority opinions in ``seat_proto_override``."""
    prio = seat_proto_override.FOLD_PRIORITY
    return {
        sid: proto
        for sid, (proto, p) in seat_proto_override.get_active_overrides().items()
        if p == prio
    }


def refresh() -> bool:
    """Recompute occupied → Down overrides and flush via seat_proto_override.

    Idempotent — safe to call repeatedly. Silent no-op if crowd not
    loaded or fold map unchanged (e.g. duplicate ``seatedCrowdLayoutChanged``
    from repeated ``scene.loaded`` / ``ui.ready`` on the web).
    """
    overrides, occ_count = _compute_overrides()
    if overrides is None:
        # Crowd payload not loaded yet — defer.
        return False

    desired = {sid: proto for sid, (proto, _prio) in overrides.items()}
    if desired == _active_fold_overrides():
        return True

    seat_proto_override.set_overrides(
        overrides, clear_priority=seat_proto_override.FOLD_PRIORITY)
    print(f"[SEAT_FOLD] Applied Down-state to {len(overrides)} occupied "
          f"seats ({occ_count} crowd characters visible)")
    return True


def reset():
    """Drop all fold-state overrides (e.g. on stage close)."""
    seat_proto_override.set_overrides(
        {}, clear_priority=seat_proto_override.FOLD_PRIORITY)
