"""Locate chair PointInstancers (one per CAD section).

Payload root is ``/World/Skandinavium/seats_instanced``. ``SeatInstancer``
is an Xform that holds the ``seating`` VariantSet; children named
``Section_*`` are PointInstancers. A leftover single PointInstancer at
``SeatInstancer`` (pre-split file) is also accepted.
"""

from typing import List

import omni.usd

try:
    from pxr import UsdGeom
except ImportError:
    UsdGeom = None

SEAT_ROOT_PATH = "/World/Skandinavium/seats_instanced/SeatInstancer"


def _get_stage():
    ctx = omni.usd.get_context()
    return ctx.get_stage() if ctx else None


def iter_seat_instancers(stage=None) -> List:
    """Return chair PointInstancers under the seat root (may be empty)."""
    if UsdGeom is None:
        return []
    st = stage or _get_stage()
    if not st:
        return []
    root = st.GetPrimAtPath(SEAT_ROOT_PATH)
    if not root or not root.IsValid():
        return []
    found = []
    for child in root.GetChildren():
        if child.GetTypeName() == "PointInstancer":
            found.append(UsdGeom.PointInstancer(child))
    if not found and root.GetTypeName() == "PointInstancer":
        found.append(UsdGeom.PointInstancer(root))
    return found
