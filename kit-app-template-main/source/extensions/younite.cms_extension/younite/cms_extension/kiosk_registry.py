"""In-memory CMS kiosk nav registry — session ``/World/CmsPlacements/`` prims when an event is selected."""
from __future__ import annotations

from typing import Any, Dict, List

_active: bool = False
_kiosks: List[Dict[str, Any]] = []
_lookup_by_id: Dict[str, Dict[str, Any]] = {}
_lookup_by_prim: Dict[str, Dict[str, Any]] = {}
_nav_xform_specs: List[dict] = []


def clear_cms_kiosks() -> None:
    global _active, _kiosks, _lookup_by_id, _lookup_by_prim, _nav_xform_specs
    _active = False
    _kiosks = []
    _lookup_by_id = {}
    _lookup_by_prim = {}
    _nav_xform_specs = []


def set_cms_kiosks(
    kiosks: List[Dict[str, Any]],
    *,
    nav_xform_specs: List[dict] | None = None,
) -> None:
    """Publish CMS kiosk nav targets for the current manifest merge."""
    global _active, _kiosks, _lookup_by_id, _lookup_by_prim, _nav_xform_specs
    _kiosks = list(kiosks)
    _lookup_by_id = {}
    _lookup_by_prim = {}
    for entry in _kiosks:
        row_id = str(entry.get("id") or "").strip()
        prim_path = str(entry.get("prim_path") or "").strip()
        if row_id:
            _lookup_by_id[row_id] = entry
        if prim_path:
            _lookup_by_prim[prim_path] = entry
    _nav_xform_specs = list(nav_xform_specs or [])
    _active = bool(_kiosks)


def cms_kiosks_active() -> bool:
    return bool(_active and _kiosks)


def get_cms_kiosk_prim_paths() -> List[str]:
    if not cms_kiosks_active():
        return []
    paths = sorted(str(k.get("prim_path") or "") for k in _kiosks if k.get("prim_path"))
    return paths


def get_cms_kiosk_metadata_for_prim(prim_path: str) -> Dict[str, Any] | None:
    entry = _lookup_by_prim.get(str(prim_path or "").strip())
    if not entry:
        return None
    meta = entry.get("metadata")
    return dict(meta) if isinstance(meta, dict) else None


def get_cms_nav_xform_specs() -> List[dict]:
    if not cms_kiosks_active():
        return []
    return list(_nav_xform_specs)
