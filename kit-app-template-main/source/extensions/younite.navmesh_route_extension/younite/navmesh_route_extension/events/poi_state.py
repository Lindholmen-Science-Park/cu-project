"""POI data directory discovery, JSON loading, and route-flag data root."""

from __future__ import annotations

import json
import os

from .wiring import NavmeshWireContext

_MARKER_FILE = "elevator_data.json"


def find_data_dir() -> str | None:
    """Locate source/data/ using the same anchor strategy as interactions_extension."""
    from pathlib import Path

    probe = Path(__file__).resolve().parent.parent
    for _ in range(12):
        if probe.name.lower() == "source" and (probe / "data" / _MARKER_FILE).exists():
            return str(probe / "data")
        if probe.name.lower() == "kit-app-template-main" and (
            probe / "source" / "data" / _MARKER_FILE
        ).exists():
            return str(probe / "source" / "data")
        for sub in ("data", os.path.join("source", "data")):
            c = probe / sub
            if c.is_dir() and (c / _MARKER_FILE).exists():
                return str(c)
        if probe.parent == probe:
            break
        probe = probe.parent
    cwd_candidate = os.path.normpath(os.path.join(os.getcwd(), "source", "data"))
    if os.path.isfile(os.path.join(cwd_candidate, _MARKER_FILE)):
        return cwd_candidate
    return None


def discover_cms_restroom_pois() -> list[str]:
    """Restrooms come from CMS ``kind: toilet`` rows only (selected event)."""
    try:
        from younite.cms_extension.toilet_registry import (
            cms_toilets_active,
            get_cms_restroom_prim_paths,
        )

        if cms_toilets_active():
            return get_cms_restroom_prim_paths()
    except Exception as exc:
        print(f"[navmesh_route] CMS restroom discovery failed: {exc}")
    return []


def discover_cms_quiet_zone_pois() -> list[str]:
    """Quiet zones come from CMS ``kind: quietArea`` rows only (selected event)."""
    try:
        from younite.cms_extension.quiet_area_registry import (
            cms_quiet_areas_active,
            get_cms_quiet_zone_prim_paths,
        )

        if cms_quiet_areas_active():
            return get_cms_quiet_zone_prim_paths()
    except Exception as exc:
        print(f"[navmesh_route] CMS quiet-area discovery failed: {exc}")
    return []


def discover_cms_emergency_exit_pois() -> list[str]:
    """Emergency exits come from CMS ``kind: emergencyExit`` rows only (selected event)."""
    try:
        from younite.cms_extension.emergency_exit_registry import (
            cms_emergency_exits_active,
            get_cms_emergency_exit_prim_paths,
        )

        if cms_emergency_exits_active():
            return get_cms_emergency_exit_prim_paths()
    except Exception as exc:
        print(f"[navmesh_route] CMS emergency-exit discovery failed: {exc}")
    return []


def discover_cms_kiosk_pois() -> list[str]:
    """Kiosks come from CMS ``kind: kiosk`` rows only (selected event)."""
    try:
        from younite.cms_extension.kiosk_registry import (
            cms_kiosks_active,
            get_cms_kiosk_prim_paths,
        )

        if cms_kiosks_active():
            return get_cms_kiosk_prim_paths()
    except Exception as exc:
        print(f"[navmesh_route] CMS kiosk discovery failed: {exc}")
    return []


def discover_cms_ticket_office_pois() -> list[str]:
    """Ticket office comes from CMS ``kind: ticketOffice`` rows only (selected event)."""
    try:
        from younite.cms_extension.ticket_office_registry import (
            cms_ticket_offices_active,
            get_cms_ticket_office_prim_paths,
        )

        if cms_ticket_offices_active():
            return get_cms_ticket_office_prim_paths()
    except Exception as exc:
        print(f"[navmesh_route] CMS ticket office discovery failed: {exc}")
    return []


def load_poi_state(ctx: NavmeshWireContext) -> None:
    """Populate ``ctx.poi_configs`` and ``ctx.waypoint_route_ids``; wire route-flag root."""
    data_dir = find_data_dir()
    if data_dir:
        print(f"[navmesh_route] POI data directory: {data_dir}")
    else:
        print(
            f"[navmesh_route] WARNING: Could not find POI data directory "
            f"(events package cwd={os.getcwd()})"
        )

    try:
        from ..scripts.navmesh_shortest_path import set_route_flag_data_root

        set_route_flag_data_root(data_dir)
    except Exception as _e:
        print(f"[navmesh_route] route flag data root wiring failed: {_e}")

    poi_configs = {
        "exit": {
            "route_id": "exit_nav",
            "max_results": 10,
        },
        "restroom": {
            "route_id": "poi_nav",
            "max_results": None,
            "use_waypoints": True,
        },
        "quiet_zone": {
            "route_id": "quiet_zone_nav",
            "max_results": 10,
            "use_waypoints": True,
        },
    }

    for cfg in poi_configs.values():
        df = cfg.get("data_file")
        if df:
            cfg["_data_lookup"] = _load_poi_data_file(data_dir, df)
        else:
            cfg["_data_lookup"] = {}

    ctx.poi_configs = poi_configs
    ctx.waypoint_route_ids = frozenset(
        cfg["route_id"]
        for cfg in poi_configs.values()
        if cfg.get("use_waypoints") and "route_id" in cfg
    )

    try:
        from ..services.kit_services.route_measure.corridor_graph_estimate import (
            load_corridor_map,
        )

        load_corridor_map(data_dir)
    except Exception as exc:
        print(f"[navmesh_route] corridor_map preload skipped: {exc}")


def _load_poi_data_file(data_dir: str | None, filename: str) -> dict:
    """Load source/data/<filename> -> {xformId: {full entry dict}} (accepts legacy ``xform_id``)."""
    if not data_dir:
        return {}
    path = os.path.join(data_dir, filename)
    if not os.path.isfile(path):
        print(f"[navmesh_route] POI data file not found: {path}")
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            entries = json.load(f)
        if not isinstance(entries, list):
            print(f"[navmesh_route] POI data file is not a JSON array: {path}")
            return {}
        lookup = {}
        for entry in entries:
            xid = entry.get("xformId") or entry.get("xform_id")
            if xid:
                lookup[str(xid)] = entry
        print(f"[navmesh_route] Loaded {len(lookup)} POI entries from {filename}")
        return lookup
    except Exception as e:
        print(f"[navmesh_route] Failed to load POI data {path}: {e}")
        return {}


def enrich_results(results: list, data_lookup: dict | None) -> list:
    """Attach metadata from data lookup to route result entries."""
    cms_meta_for_prim = None
    try:
        from younite.cms_extension.emergency_exit_registry import (
            get_cms_emergency_exit_metadata_for_prim,
        )
        from younite.cms_extension.kiosk_registry import (
            get_cms_kiosk_metadata_for_prim,
        )
        from younite.cms_extension.quiet_area_registry import (
            get_cms_quiet_area_metadata_for_prim,
        )
        from younite.cms_extension.ticket_office_registry import (
            get_cms_ticket_office_metadata_for_prim,
        )
        from younite.cms_extension.toilet_registry import (
            get_cms_toilet_metadata_for_prim,
        )

        def _cms_meta_for_prim(prim_path: str):
            meta = get_cms_toilet_metadata_for_prim(prim_path)
            if meta is not None:
                return meta
            meta = get_cms_emergency_exit_metadata_for_prim(prim_path)
            if meta is not None:
                return meta
            meta = get_cms_kiosk_metadata_for_prim(prim_path)
            if meta is not None:
                return meta
            meta = get_cms_ticket_office_metadata_for_prim(prim_path)
            if meta is not None:
                return meta
            return get_cms_quiet_area_metadata_for_prim(prim_path)

        cms_meta_for_prim = _cms_meta_for_prim
    except Exception:
        cms_meta_for_prim = None

    for entry in results:
        prim_path = entry.get("exitRef", "")
        prim_name = prim_path.rsplit("/", 1)[-1] if isinstance(prim_path, str) else ""
        meta = data_lookup.get(prim_name) if data_lookup else None
        if meta is None and cms_meta_for_prim is not None and isinstance(prim_path, str):
            meta = cms_meta_for_prim(prim_path)
        if meta:
            entry["metadata"] = dict(meta)
    return results
