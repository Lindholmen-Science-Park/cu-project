"""Locate seated-crowd PointInstancers (one per CAD section).

The payload root is still ``/World/Skandinavium/seated_people``. Children
named ``Section_*`` are PointInstancers. A leftover ``PeopleInstancer``
from the pre-split file is also accepted so hide/fold keep working until
that layer is regenerated.
"""

from typing import List

import omni.usd

try:
    from pxr import UsdGeom
except ImportError:
    UsdGeom = None

CROWD_ROOT_PATH = "/World/Skandinavium/seated_people"


def _get_stage():
    ctx = omni.usd.get_context()
    return ctx.get_stage() if ctx else None


def iter_crowd_instancers(stage=None) -> List:
    """Return PointInstancers under the seated-crowd root (may be empty)."""
    if UsdGeom is None:
        return []
    st = stage or _get_stage()
    if not st:
        return []
    root = st.GetPrimAtPath(CROWD_ROOT_PATH)
    if not root or not root.IsValid():
        return []
    found = []
    for child in root.GetChildren():
        if child.GetTypeName() == "PointInstancer":
            found.append(UsdGeom.PointInstancer(child))
    return found
