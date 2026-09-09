"""Wait for CMS/event-scene payload *compose*, not Hydra GPU draw.

Kit has no “Hydra finished this mesh” callback. ``prim.IsLoaded()`` is true
when USD has composed the payload (HTTP USDZ included). The orchestrator
queue going idle means Load/Show ops have run. A short frame settle after
that is the same gap we use for coins — not a renderer-ready API.
"""
from __future__ import annotations

_PAYLOAD_ROOTS = (
    "/World/CmsPlacements",
    "/World/HorseShowEvent",
)


def _prim_has_payload(prim) -> bool:
    try:
        if prim.HasPayload():
            return True
    except Exception:
        pass
    try:
        return prim.GetMetadata("payload") is not None
    except Exception:
        return False


def _orchestrator_busy() -> bool:
    try:
        from younite.payload_orchestrator_core_extension import PayloadOrchestrator

        pending = PayloadOrchestrator.instance().get_stats().get("pending", 0)
        return int(pending or 0) > 0
    except Exception:
        return False


def _unloaded_payloads_under(stage, root_path: str) -> bool:
    from pxr import Usd

    root = stage.GetPrimAtPath(root_path)
    if not root or not root.IsValid():
        return False
    for prim in Usd.PrimRange(root):
        if not prim or not prim.IsValid():
            continue
        if not _prim_has_payload(prim):
            continue
        try:
            if not prim.IsLoaded():
                return True
        except Exception:
            return True
    return False


def startup_meshes_still_loading(stage) -> bool:
    """True while queued Load/Show remain or a CMS/event payload is not composed."""
    if stage is None:
        return False
    if _orchestrator_busy():
        return True
    for path in _PAYLOAD_ROOTS:
        if _unloaded_payloads_under(stage, path):
            return True
    return False
