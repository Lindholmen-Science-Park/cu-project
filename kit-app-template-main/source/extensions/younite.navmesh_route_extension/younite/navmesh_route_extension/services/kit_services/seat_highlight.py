"""Runtime seat highlight via PointInstancer prototype swap.

Prototype layout (v2):
  0 = Chair (orange/red, upper tier)
  1 = ChairWhite (lower tier)
  2 = ChairHighlight (green glow)

Highlighting swaps protoIndices[i] to HIGHLIGHT_INDEX.
Unhighlighting clears the session layer opinion so the variant data shows through.

All highlight edits are written to the session layer so they never pollute
the VariantSet data on the root layer.

This module also drives ``seated_crowd_highlight``: whenever a seat is
highlighted as a navigation target, the seated-crowd character on that
seat is hidden so the green chair is visible. The crowd hide is a no-op
when the seated-crowd payload is missing or when the seat has no
character (e.g. wheelchair/companion tiers, or already hidden by the
current density variant).
"""

from typing import Dict, Optional
import omni.usd

from . import seated_crowd_highlight

try:
    from pxr import Usd, UsdGeom, Vt
except ImportError:
    Usd = None
    UsdGeom = None
    Vt = None

INSTANCER_PATH = "/World/Skandinavium/seats_instanced/SeatInstancer"
HIGHLIGHT_INDEX = 2

_seat_index_map: Optional[Dict[str, int]] = None
_highlighted_seat: Optional[str] = None
_highlighted_instance_idx: Optional[int] = None
_highlighted_original_proto: Optional[int] = None


def _get_stage():
    ctx = omni.usd.get_context()
    return ctx.get_stage() if ctx else None


def _get_instancer():
    """Return the PointInstancer prim, or None."""
    stage = _get_stage()
    if not stage:
        return None
    prim = stage.GetPrimAtPath(INSTANCER_PATH)
    if prim and prim.IsValid():
        return UsdGeom.PointInstancer(prim)
    return None


def _build_seat_index_map() -> Dict[str, int]:
    """Read the seatId primvar and build {seat_number: instance_index}."""
    global _seat_index_map
    instancer = _get_instancer()
    if not instancer:
        _seat_index_map = {}
        return _seat_index_map

    pv_api = UsdGeom.PrimvarsAPI(instancer.GetPrim())
    seat_pv = pv_api.GetPrimvar("seatId")
    if not seat_pv or not seat_pv.HasValue():
        print("[SEAT_HIGHLIGHT] seatId primvar not found on instancer")
        _seat_index_map = {}
        return _seat_index_map

    seat_ids = seat_pv.Get()
    _seat_index_map = {}
    if seat_ids:
        for idx, sid in enumerate(seat_ids):
            _seat_index_map[str(sid)] = idx

    print(f"[SEAT_HIGHLIGHT] Built seat index map: {len(_seat_index_map)} entries")
    return _seat_index_map


def _ensure_map() -> Dict[str, int]:
    global _seat_index_map
    if _seat_index_map is None:
        return _build_seat_index_map()
    return _seat_index_map


def invalidate_cache():
    """Clear the cached seat-to-index mapping (call on variant switch)."""
    global _seat_index_map
    _seat_index_map = None
    seated_crowd_highlight.invalidate_cache()


def highlight_seat(seat_number: str) -> bool:
    """Highlight a single seat by swapping its prototype to the highlight variant.

    Writes to the session layer so variant data is never polluted.
    Automatically unhighlights any previously highlighted seat first.
    Returns True on success.
    """
    global _highlighted_seat, _highlighted_instance_idx, _highlighted_original_proto

    unhighlight_seat()

    seat_map = _ensure_map()
    key = str(seat_number).strip()
    instance_idx = seat_map.get(key)
    if instance_idx is None:
        instance_idx = seat_map.get(key.upper())
        if instance_idx is not None:
            key = key.upper()
    if instance_idx is None:
        print(f"[SEAT_HIGHLIGHT] Seat '{seat_number}' not found in index map")
        return False

    instancer = _get_instancer()
    if not instancer:
        return False

    proto_indices = instancer.GetProtoIndicesAttr().Get()
    if not proto_indices or instance_idx >= len(proto_indices):
        return False

    original_proto = proto_indices[instance_idx]

    indices_list = list(proto_indices)
    indices_list[instance_idx] = HIGHLIGHT_INDEX

    stage = _get_stage()
    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, session):
        instancer.GetProtoIndicesAttr().Set(Vt.IntArray(indices_list))

    _highlighted_seat = key
    _highlighted_instance_idx = instance_idx
    _highlighted_original_proto = original_proto

    print(f"[SEAT_HIGHLIGHT] Highlighted seat {seat_number} "
          f"(idx={instance_idx}, proto {original_proto} -> {HIGHLIGHT_INDEX})")

    seated_crowd_highlight.hide_for_seat(key)
    return True


def unhighlight_seat():
    """Clear any highlight by removing the session layer opinion on protoIndices."""
    global _highlighted_seat, _highlighted_instance_idx, _highlighted_original_proto

    if _highlighted_instance_idx is None:
        # Still drop any stale crowd-hide if it somehow lingers (defensive).
        seated_crowd_highlight.restore()
        return

    stage = _get_stage()
    if not stage:
        _highlighted_seat = None
        _highlighted_instance_idx = None
        _highlighted_original_proto = None
        seated_crowd_highlight.restore()
        return

    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, session):
        instancer = _get_instancer()
        if instancer:
            instancer.GetProtoIndicesAttr().Clear()

    prev = _highlighted_seat
    _highlighted_seat = None
    _highlighted_instance_idx = None
    _highlighted_original_proto = None
    print(f"[SEAT_HIGHLIGHT] Unhighlighted seat {prev} (session layer cleared)")

    seated_crowd_highlight.restore()


def get_highlighted_seat() -> Optional[str]:
    """Return the currently highlighted seat number, or None."""
    return _highlighted_seat
