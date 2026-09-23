"""Session-layer MakeVisible / MakeInvisible on an anchor and all descendants."""
from __future__ import annotations


def make_subtree_visible(anchor_prim) -> int:
    """``MakeVisible`` (+ ``Load``) on anchor and every descendant."""
    from pxr import UsdGeom

    if not anchor_prim or not anchor_prim.IsValid():
        return 0

    restored = 0
    stack = [anchor_prim]
    while stack:
        prim = stack.pop()
        # Session pick cubes stay invisible. Chat show must not draw them.
        if prim.GetName() == "Collider":
            continue
        for child in prim.GetChildren():
            if child.GetName() == "Collider":
                continue
            stack.append(child)
        try:
            prim.Load()
        except Exception:
            pass
        img = UsdGeom.Imageable(prim)
        if img:
            img.MakeVisible()
            restored += 1
    return restored


def make_subtree_invisible(anchor_prim) -> int:
    """``MakeInvisible`` on anchor and every descendant."""
    from pxr import UsdGeom

    if not anchor_prim or not anchor_prim.IsValid():
        return 0

    hidden = 0
    stack = [anchor_prim]
    while stack:
        prim = stack.pop()
        if prim.GetName() == "Collider":
            continue
        for child in prim.GetChildren():
            if child.GetName() == "Collider":
                continue
            stack.append(child)
        img = UsdGeom.Imageable(prim)
        if img:
            img.MakeInvisible()
            hidden += 1
    return hidden
