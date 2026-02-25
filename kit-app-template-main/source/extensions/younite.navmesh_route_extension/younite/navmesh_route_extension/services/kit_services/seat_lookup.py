"""Seat position lookup: maps seat number -> world coordinates.

Loads seats_lookup.json (compact: {"00":[x,y,z], ...}) from the extension's
own config/ directory.
"""

import json
import os
from typing import Optional, Tuple, Dict

_lookup: Optional[Dict[str, list]] = None

_CONFIG_DIR = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "..", "config"))


def _find_lookup_path() -> Optional[str]:
    """Locate seats_lookup.json in the extension's config folder."""
    p = os.path.join(_CONFIG_DIR, "seats_lookup.json")
    if os.path.isfile(p):
        return p
    return None


def _ensure_loaded() -> Dict[str, list]:
    global _lookup
    if _lookup is not None:
        return _lookup

    path = _find_lookup_path()
    if not path:
        print("[SEAT_LOOKUP] seats_lookup.json not found near stage root")
        _lookup = {}
        return _lookup

    try:
        with open(path, 'r') as f:
            _lookup = json.load(f)
        print(f"[SEAT_LOOKUP] Loaded {len(_lookup)} seats from {path}")
    except Exception as e:
        print(f"[SEAT_LOOKUP] Failed to load {path}: {e}")
        _lookup = {}

    return _lookup


def get_seat_position(seat_number: str) -> Optional[Tuple[float, float, float]]:
    """Look up a seat by number string. Returns (x, y, z) world position or None."""
    lookup = _ensure_loaded()

    padded = seat_number.zfill(2) if len(seat_number) < 2 else seat_number
    pos = lookup.get(padded) or lookup.get(seat_number)

    if pos and len(pos) >= 3:
        return (float(pos[0]), float(pos[1]), float(pos[2]))
    return None


def reload():
    """Force reload of the lookup (e.g. after scene change)."""
    global _lookup
    _lookup = None


def get_seat_count() -> int:
    """Return total number of seats in the lookup."""
    return len(_ensure_loaded())
