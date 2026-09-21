"""Runtime seat highlight via PointInstancer prototype swap.

Prototype layout (v3 — 5 prototypes, see ``generate_instancer.py``):
  0 = ChairOrangeUp     (default, upper tier)
  1 = ChairWhiteUp      (default, lower tier)
  2 = ChairOrangeDown   (occupied / nav target — upper tier)
  3 = ChairWhiteDown    (occupied / nav target — lower tier)
  4 = ChairHighlight    (green-glow nav target, Down geometry)

Highlighting publishes a single override at ``HIGHLIGHT_PRIORITY`` via
``seat_proto_override``; that module owns the session-layer
``protoIndices`` opinion and merges in any crowd-driven Down-state
(``seat_fold_state`` runs at the lower ``FOLD_PRIORITY``). The highlight
priority outranks fold-state so the green chair always wins for the
single nav target — including when that seat is also occupied by a
crowd character, which the seated-crowd hide takes care of separately.

This module also drives ``seated_crowd_highlight``: whenever a seat is
highlighted as a navigation target, the seated-crowd character on that
seat is hidden so the green chair is visible. The crowd hide is a
no-op when the seated-crowd payload is missing or when the seat has
no character (e.g. wheelchair/companion tiers, or already hidden by
the current density variant).
"""

from typing import Optional, Set

from . import seated_crowd_highlight, seat_proto_override
from .seat_instancers import iter_seat_instancers

try:
    from pxr import UsdGeom
except ImportError:
    UsdGeom = None

HIGHLIGHT_INDEX = 4

_known_seats: Optional[Set[str]] = None
_highlighted_seat: Optional[str] = None


def _build_known_seats() -> Set[str]:
    """Read every section instancer's seatId primvar."""
    global _known_seats
    known: Set[str] = set()
    if UsdGeom is None:
        _known_seats = known
        return known
    for instancer in iter_seat_instancers():
        pv_api = UsdGeom.PrimvarsAPI(instancer.GetPrim())
        seat_pv = pv_api.GetPrimvar("seatId")
        if not seat_pv or not seat_pv.HasValue():
            continue
        for sid in seat_pv.Get() or []:
            known.add(str(sid))
    _known_seats = known
    if known:
        print(f"[SEAT_HIGHLIGHT] Built seat index: {len(known)} entries")
    else:
        print("[SEAT_HIGHLIGHT] seatId primvar not found on any chair instancer")
    return _known_seats


def _ensure_known() -> Set[str]:
    global _known_seats
    if _known_seats is None:
        return _build_known_seats()
    return _known_seats


def invalidate_cache():
    """Clear the cached seat-id set (call on variant switch)."""
    global _known_seats
    _known_seats = None
    seat_proto_override.invalidate_index()
    seated_crowd_highlight.invalidate_cache()


def highlight_seat(seat_number: str) -> bool:
    """Highlight a single seat by swapping its prototype to the highlight variant.

    Routes through ``seat_proto_override`` so the change composes with
    any crowd-driven Down-state without overwriting it. Automatically
    unhighlights any previously highlighted seat first. Returns True
    on success.
    """
    global _highlighted_seat

    unhighlight_seat()

    known = _ensure_known()
    key = str(seat_number).strip()
    if key not in known:
        upper = key.upper()
        if upper in known:
            key = upper
        else:
            print(f"[SEAT_HIGHLIGHT] Seat '{seat_number}' not found")
            return False

    ok = seat_proto_override.set_one(
        key, HIGHLIGHT_INDEX,
        seat_proto_override.HIGHLIGHT_PRIORITY)
    if not ok:
        return False

    _highlighted_seat = key
    print(f"[SEAT_HIGHLIGHT] Highlighted seat {seat_number} "
          f"(proto -> {HIGHLIGHT_INDEX})")

    seated_crowd_highlight.hide_for_seat(key)
    return True


def unhighlight_seat():
    """Remove the highlight; leave the seat in the Down (unfolded) pose.

    Once the user has navigated to a seat, the chair stays unfolded for
    the rest of the session — they have effectively "sat down" there.
    The Down-state is written at ``NAV_VISITED_PRIORITY`` (above
    fold-state, below highlight) so it survives subsequent crowd
    density flips and lets the next nav-target highlight take over
    without losing the previous seat's unfolded state.
    """
    global _highlighted_seat

    if _highlighted_seat is None:
        seated_crowd_highlight.restore()
        return

    key = _highlighted_seat
    seat_proto_override.clear_one(key, seat_proto_override.HIGHLIGHT_PRIORITY)
    seat_proto_override.set_down_for_seat(
        key, seat_proto_override.NAV_VISITED_PRIORITY)

    _highlighted_seat = None
    print(f"[SEAT_HIGHLIGHT] Unhighlighted seat {key} (left as Down)")

    seated_crowd_highlight.restore()


def get_highlighted_seat() -> Optional[str]:
    """Return the currently highlighted seat number, or None."""
    return _highlighted_seat
