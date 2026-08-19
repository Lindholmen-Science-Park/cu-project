"""CU static venue map — resolve amenity xform world XZ for web overlay pins."""

from __future__ import annotations

from typing import Any


def _restroom_pin_type_from_metadata(metadata: dict | None) -> str | None:
    if not metadata:
        return None
    if metadata.get("isAccessible") is True:
        return "accessible"
    if metadata.get("isUnisex") is True:
        return "unisex"
    if (
        metadata.get("forWomen") is True
        and metadata.get("forMen") is not True
        and metadata.get("isUnisex") is not True
    ):
        return "women"
    return None


def _append_markers(
    stage,
    prim_paths: list[str],
    data_lookup: dict | None,
    *,
    poi_type: str,
    pin_type: str | None = None,
    pin_type_from_metadata=None,
) -> list[dict[str, Any]]:
    from younite.navmesh_route_extension.scripts.navmesh_shortest_path import resolve_position

    markers: list[dict[str, Any]] = []
    for prim_path in prim_paths:
        poi_id = prim_path.rsplit("/", 1)[-1]
        metadata = data_lookup.get(poi_id) if data_lookup else None
        if metadata is None:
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

                metadata = get_cms_toilet_metadata_for_prim(prim_path)
                if metadata is None:
                    metadata = get_cms_emergency_exit_metadata_for_prim(prim_path)
                if metadata is None:
                    metadata = get_cms_kiosk_metadata_for_prim(prim_path)
                if metadata is None:
                    metadata = get_cms_ticket_office_metadata_for_prim(prim_path)
                if metadata is None:
                    metadata = get_cms_quiet_area_metadata_for_prim(prim_path)
            except Exception:
                metadata = None
        resolved_pin = pin_type
        if pin_type_from_metadata is not None:
            resolved_pin = pin_type_from_metadata(metadata)
        if resolved_pin is None:
            continue
        try:
            pos = resolve_position(stage, prim_path, use_ground=False)
            markers.append({
                "primPath": prim_path,
                "poiId": poi_id,
                "poiType": poi_type,
                "pinType": resolved_pin,
                "worldX": float(pos[0]),
                "worldZ": float(pos[2]),
                "metadata": dict(metadata) if metadata else {},
            })
        except Exception as exc:
            print(f"[venue_map] skip {prim_path}: {exc}")
    return markers


def collect_venue_map_markers() -> tuple[dict[str, float] | None, list[dict[str, Any]]]:
    """Collect restroom, emergency exit, kiosk, ticket office, and quiet_zone pins for the CU schematic."""
    from younite.navmesh_route_extension.events.poi_state import (
        discover_cms_emergency_exit_pois,
        discover_cms_kiosk_pois,
        discover_cms_quiet_zone_pois,
        discover_cms_restroom_pois,
        discover_cms_ticket_office_pois,
        find_data_dir,
    )
    from younite.navmesh_route_extension.services.kit_services.seat_lookup import (
        get_seat_positions_bbox_center_xz,
    )

    import omni.usd

    origin_xz: dict[str, float] | None = None
    center = get_seat_positions_bbox_center_xz()
    if center is not None:
        origin_xz = {"x": float(center[0]), "z": float(center[1])}

    ctx = omni.usd.get_context()
    stage = ctx.get_stage() if ctx else None
    if not stage:
        return origin_xz, []

    data_dir = find_data_dir()
    markers: list[dict[str, Any]] = []

    restroom_paths = discover_cms_restroom_pois()
    markers.extend(
        _append_markers(
            stage,
            restroom_paths,
            None,
            poi_type="restroom",
            pin_type_from_metadata=_restroom_pin_type_from_metadata,
        )
    )

    quiet_paths = discover_cms_quiet_zone_pois()
    markers.extend(
        _append_markers(
            stage,
            quiet_paths,
            None,
            poi_type="quiet_zone",
            pin_type="quiet",
        )
    )

    exit_paths = discover_cms_emergency_exit_pois()
    markers.extend(
        _append_markers(
            stage,
            exit_paths,
            None,
            poi_type="exit",
            pin_type="emergencyExit",
        )
    )

    kiosk_paths = discover_cms_kiosk_pois()
    markers.extend(
        _append_markers(
            stage,
            kiosk_paths,
            None,
            poi_type="kiosk",
            pin_type="kiosk",
        )
    )

    ticket_office_paths = discover_cms_ticket_office_pois()
    markers.extend(
        _append_markers(
            stage,
            ticket_office_paths,
            None,
            poi_type="ticket_office",
            pin_type="ticketOffice",
        )
    )

    return origin_xz, markers
