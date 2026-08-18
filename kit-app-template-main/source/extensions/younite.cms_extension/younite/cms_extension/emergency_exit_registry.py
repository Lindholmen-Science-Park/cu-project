"""In-memory CMS emergency-exit nav registry — session ``/World/CmsPlacements/`` prims when an event is selected."""
from __future__ import annotations

from typing import Any, Dict, List

_active: bool = False
_exits: List[Dict[str, Any]] = []
_lookup_by_id: Dict[str, Dict[str, Any]] = {}
_lookup_by_prim: Dict[str, Dict[str, Any]] = {}
_nav_xform_specs: List[dict] = []


def clear_cms_emergency_exits() -> None:
    global _active, _exits, _lookup_by_id, _lookup_by_prim, _nav_xform_specs
    _active = False
    _exits = []
    _lookup_by_id = {}
    _lookup_by_prim = {}
    _nav_xform_specs = []


def set_cms_emergency_exits(
    exits: List[Dict[str, Any]],
    *,
    nav_xform_specs: List[dict] | None = None,
) -> None:
    """Publish CMS emergency-exit nav targets for the current manifest merge."""
    global _active, _exits, _lookup_by_id, _lookup_by_prim, _nav_xform_specs
    _exits = list(exits)
    _lookup_by_id = {}
    _lookup_by_prim = {}
    for entry in _exits:
        row_id = str(entry.get("id") or "").strip()
        prim_path = str(entry.get("prim_path") or "").strip()
        if row_id:
            _lookup_by_id[row_id] = entry
        if prim_path:
            _lookup_by_prim[prim_path] = entry
    _nav_xform_specs = list(nav_xform_specs or [])
    _active = bool(_exits)


def cms_emergency_exits_active() -> bool:
    return bool(_active and _exits)


def get_cms_emergency_exit_prim_paths() -> List[str]:
    if not cms_emergency_exits_active():
        return []
    paths = sorted(str(t.get("prim_path") or "") for t in _exits if t.get("prim_path"))
    return paths


def get_cms_emergency_exit_metadata_for_prim(prim_path: str) -> Dict[str, Any] | None:
    entry = _lookup_by_prim.get(str(prim_path or "").strip())
    if not entry:
        return None
    meta = entry.get("metadata")
    return dict(meta) if isinstance(meta, dict) else None


def get_cms_nav_xform_specs() -> List[dict]:
    if not cms_emergency_exits_active():
        return []
    return list(_nav_xform_specs)
