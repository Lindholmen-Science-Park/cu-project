"""CU static venue map — resolve restroom xform world XZ for web overlay pins."""

from __future__ import annotations

from typing import Any


def _pin_type_from_metadata(metadata: dict | None) -> str | None:
    if not metadata:
        return None
    if metadata.get("is_accessible") is True:
        return "accessible"
    if metadata.get("is_unisex") is True:
        return "unisex"
    return None


def collect_restroom_venue_map_markers() -> tuple[dict[str, float] | None, list[dict[str, Any]]]:
    from younite.navmesh_route_extension.events.poi_state import (
        _load_poi_data_file,
        discover_pois,
        find_data_dir,
    )
    from younite.navmesh_route_extension.scripts.navmesh_shortest_path import resolve_position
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
    data_lookup = _load_poi_data_file(data_dir, "restroom_data.json")
    prim_paths = discover_pois("restroom_", data_lookup)

    markers: list[dict[str, Any]] = []
    for prim_path in prim_paths:
        poi_id = prim_path.rsplit("/", 1)[-1]
        metadata = data_lookup.get(poi_id) if data_lookup else None
        pin_type = _pin_type_from_metadata(metadata)
        if pin_type is None:
            continue
        try:
            pos = resolve_position(stage, prim_path, use_ground=False)
            markers.append({
                "primPath": prim_path,
                "poiId": poi_id,
                "poiType": "restroom",
                "pinType": pin_type,
                "worldX": float(pos[0]),
                "worldZ": float(pos[2]),
                "metadata": dict(metadata) if metadata else {},
            })
        except Exception as exc:
            print(f"[venue_map] skip {prim_path}: {exc}")

    return origin_xz, markers
