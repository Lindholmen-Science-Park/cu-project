"""In-memory CMS elevator nav registry — per-floor ``/World/CmsPlacements/`` prims when an event is selected."""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Set

_active: bool = False
_floors: List[Dict[str, Any]] = []
_lookup_by_id: Dict[str, Dict[str, Any]] = {}
_lookup_by_prim: Dict[str, Dict[str, Any]] = {}
_nav_xform_specs: List[dict] = []
_active_group_ids: Set[str] = set()
_active_xform_ids: Set[str] = set()


def clear_cms_elevators() -> None:
    global _active, _floors, _lookup_by_id, _lookup_by_prim, _nav_xform_specs
    global _active_group_ids, _active_xform_ids
    _active = False
    _floors = []
    _lookup_by_id = {}
    _lookup_by_prim = {}
    _nav_xform_specs = []
    _active_group_ids = set()
    _active_xform_ids = set()


def set_cms_elevators(
    floors: List[Dict[str, Any]],
    *,
    nav_xform_specs: List[dict] | None = None,
    active_group_ids: Set[str] | None = None,
) -> None:
    """Publish CMS elevator floor nav targets for the current manifest merge."""
    global _active, _floors, _lookup_by_id, _lookup_by_prim, _nav_xform_specs
    global _active_group_ids, _active_xform_ids
    _floors = list(floors)
    _lookup_by_id = {}
    _lookup_by_prim = {}
    for entry in _floors:
        row_id = str(entry.get("id") or "").strip()
        prim_path = str(entry.get("prim_path") or "").strip()
        if row_id:
            _lookup_by_id[row_id] = entry
        if prim_path:
            _lookup_by_prim[prim_path] = entry
    _nav_xform_specs = list(nav_xform_specs or [])
    _active_group_ids = {str(g).strip() for g in (active_group_ids or set()) if str(g).strip()}
    _active_xform_ids = {
        str(entry.get("id") or "").strip()
        for entry in _floors
        if str(entry.get("id") or "").strip()
    }
    _active = bool(_floors)


def cms_elevators_active() -> bool:
    return bool(_active and _floors)


def get_active_shortcut_group_ids() -> frozenset[str]:
    if not cms_elevators_active():
        return frozenset()
    return frozenset(_active_group_ids)


def get_active_elevator_xform_ids() -> frozenset[str]:
    if not cms_elevators_active():
        return frozenset()
    return frozenset(_active_xform_ids)


def cms_elevator_group_routable(group_id: str) -> bool:
    gid = str(group_id or "").strip()
    if not gid or not cms_elevators_active():
        return False
    return gid in _active_group_ids


def get_cms_elevator_prim_paths() -> List[str]:
    if not cms_elevators_active():
        return []
    paths = sorted(str(k.get("prim_path") or "") for k in _floors if k.get("prim_path"))
    return paths


def get_cms_elevator_metadata_for_prim(prim_path: str) -> Dict[str, Any] | None:
    entry = _lookup_by_prim.get(str(prim_path or "").strip())
    if not entry:
        return None
    meta = entry.get("metadata")
    return dict(meta) if isinstance(meta, dict) else None


def get_cms_nav_xform_specs() -> List[dict]:
    if not cms_elevators_active():
        return []
    return list(_nav_xform_specs)


def filter_corridor_map_for_cms_elevators(cmap: Dict[str, Any]) -> Dict[str, Any]:
    """Drop elevator POIs/transfers that are not enabled in the current CMS event."""
    if not isinstance(cmap, dict):
        return {}
    out = copy.deepcopy(cmap)
    allowed_groups = get_active_shortcut_group_ids()
    allowed_xforms = get_active_elevator_xform_ids()
    cms_active = cms_elevators_active()

    graph = out.get("graph")
    if isinstance(graph, dict):
        graph = dict(graph)
        transfers = graph.get("transfers")
        if isinstance(transfers, list):
            filtered_transfers = []
            for row in transfers:
                if not isinstance(row, dict):
                    continue
                if str(row.get("type") or "").strip() == "elevator":
                    if not cms_active:
                        continue
                    if str(row.get("group_id") or "").strip() not in allowed_groups:
                        continue
                filtered_transfers.append(row)
            graph["transfers"] = filtered_transfers
        out["graph"] = graph

    pois = out.get("pois")
    if isinstance(pois, dict):
        filtered_pois: Dict[str, Any] = {}
        for xform_id, row in pois.items():
            if not isinstance(row, dict):
                continue
            if str(row.get("type") or "").strip() == "elevator":
                if not cms_active or str(xform_id) not in allowed_xforms:
                    continue
            filtered_pois[str(xform_id)] = row
        out["pois"] = filtered_pois

    by_section = out.get("by_section")
    if isinstance(by_section, dict):
        filtered_sections: Dict[str, Any] = {}
        for section, buckets in by_section.items():
            if not isinstance(buckets, dict):
                continue
            section_out = dict(buckets)
            elev_ids = section_out.get("elevator")
            if isinstance(elev_ids, list):
                if cms_active:
                    section_out["elevator"] = [
                        xid for xid in elev_ids if str(xid) in allowed_xforms
                    ]
                else:
                    section_out.pop("elevator", None)
            filtered_sections[str(section)] = section_out
        out["by_section"] = filtered_sections

    return out
