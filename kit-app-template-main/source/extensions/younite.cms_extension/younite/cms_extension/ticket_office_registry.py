"""In-memory CMS ticket office nav registry — session ``/World/CmsPlacements/`` prims when an event is selected."""
from __future__ import annotations

from typing import Any, Dict, List

_active: bool = False
_ticket_offices: List[Dict[str, Any]] = []
_lookup_by_id: Dict[str, Dict[str, Any]] = {}
_lookup_by_prim: Dict[str, Dict[str, Any]] = {}
_nav_xform_specs: List[dict] = []


def clear_cms_ticket_offices() -> None:
    global _active, _ticket_offices, _lookup_by_id, _lookup_by_prim, _nav_xform_specs
    _active = False
    _ticket_offices = []
    _lookup_by_id = {}
    _lookup_by_prim = {}
    _nav_xform_specs = []


def set_cms_ticket_offices(
    ticket_offices: List[Dict[str, Any]],
    *,
    nav_xform_specs: List[dict] | None = None,
) -> None:
    """Publish CMS ticket office nav targets for the current manifest merge."""
    global _active, _ticket_offices, _lookup_by_id, _lookup_by_prim, _nav_xform_specs
    _ticket_offices = list(ticket_offices)
    _lookup_by_id = {}
    _lookup_by_prim = {}
    for entry in _ticket_offices:
        row_id = str(entry.get("id") or "").strip()
        prim_path = str(entry.get("prim_path") or "").strip()
        if row_id:
            _lookup_by_id[row_id] = entry
        if prim_path:
            _lookup_by_prim[prim_path] = entry
    _nav_xform_specs = list(nav_xform_specs or [])
    _active = bool(_ticket_offices)


def cms_ticket_offices_active() -> bool:
    return bool(_active and _ticket_offices)


def get_cms_ticket_office_prim_paths() -> List[str]:
    if not cms_ticket_offices_active():
        return []
    paths = sorted(str(k.get("prim_path") or "") for k in _ticket_offices if k.get("prim_path"))
    return paths


def get_cms_ticket_office_metadata_for_prim(prim_path: str) -> Dict[str, Any] | None:
    entry = _lookup_by_prim.get(str(prim_path or "").strip())
    if not entry:
        return None
    meta = entry.get("metadata")
    return dict(meta) if isinstance(meta, dict) else None


def get_cms_nav_xform_specs() -> List[dict]:
    if not cms_ticket_offices_active():
        return []
    return list(_nav_xform_specs)
