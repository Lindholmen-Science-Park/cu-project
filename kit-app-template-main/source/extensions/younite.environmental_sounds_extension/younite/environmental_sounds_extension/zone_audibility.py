"""Per-group LOS audibility — nearest anchor first, strict raycast required."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .anchor_catalog import DEFAULT_LISTENER_HEIGHT_M
from .physx_query import get_physx_scene_query, has_line_of_sight

Vec3 = Tuple[float, float, float]
_PHYSX_WARNED = False
DEFAULT_Y_SLAB_PADDING_M = 1.75


def _listener_ear(player_pos: Vec3, listener_height_m: float) -> Vec3:
    return (
        float(player_pos[0]),
        float(player_pos[1]) + float(listener_height_m),
        float(player_pos[2]),
    )


def _anchor_ear(anchor: Dict[str, Any]) -> Optional[Vec3]:
    """Anchor USD positions are authored at ear height (see ``listenerHeightM`` in JSON)."""
    pos = anchor.get("position")
    if not isinstance(pos, (list, tuple)) or len(pos) < 3:
        return None
    return float(pos[0]), float(pos[1]), float(pos[2])


def resolve_listener_height_m(catalog: Dict[str, Any]) -> float:
    """Ear height in stage metres (tracks CU ``cameraHeight`` world state)."""
    fallback_m = float(catalog.get("listenerHeightM", DEFAULT_LISTENER_HEIGHT_M))
    try:
        from younite.usd_viewer_stage_core_extension.services.core_services.camera_height import (
            camera_height_to_m,
        )
        from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
            get_world_state_sync_service,
        )

        wss = get_world_state_sync_service()
        if wss:
            raw = wss.get_all().get("cameraHeight")
            if raw is not None:
                return camera_height_to_m(float(raw))
    except Exception:
        pass
    try:
        from younite.usd_viewer_stage_core_extension.services.core_services.camera_height import (
            read_first_person_camera_height_m,
        )

        return read_first_person_camera_height_m()
    except Exception:
        return fallback_m


def _anchor_floor_y(anchor_ear_y: float, listener_height_m: float) -> float:
    return float(anchor_ear_y) - float(listener_height_m)


def _xz_distance_sq(a: Vec3, b: Vec3) -> float:
    dx = a[0] - b[0]
    dz = a[2] - b[2]
    return dx * dx + dz * dz


def _distance_m(a: Vec3, b: Vec3) -> float:
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _falloff_gain(distance_m: float, start_m: float, end_m: float) -> float:
    if distance_m <= start_m:
        return 1.0
    if distance_m >= end_m:
        return 0.0
    span = max(1.0, end_m - start_m)
    return max(0.0, 1.0 - (distance_m - start_m) / span)


def evaluate_zone_audibility(
    catalog: Dict[str, Any],
    player_pos: Vec3,
    *,
    sqi=None,
) -> Dict[str, Dict[str, Any]]:
    """Return per-group audibility. Nearest anchor with clear LOS wins."""
    global _PHYSX_WARNED
    if sqi is None:
        sqi = get_physx_scene_query()
    if not sqi and not _PHYSX_WARNED:
        _PHYSX_WARNED = True
        print("[environmental_sounds] PhysX scene query unavailable — LOS audibility will stay silent")

    listener_height = resolve_listener_height_m(catalog)
    max_radius = float(catalog.get("losMaxRadiusM", 55.0))
    falloff_start = float(catalog.get("falloffStartM", 6.0))
    falloff_end = float(catalog.get("falloffEndM", 50.0))
    y_slab_padding = float(catalog.get("ySlabPaddingM", DEFAULT_Y_SLAB_PADDING_M))
    miss_clear_max = float(catalog.get("losMissClearMaxM", 20.0))
    lateral_skip_dist = float(catalog.get("losLateralSkipDistM", 20.0))
    max_radius_sq = max_radius * max_radius

    listener = _listener_ear(player_pos, listener_height)
    player_floor_y = float(player_pos[1])
    groups_out: Dict[str, Dict[str, Any]] = {}

    for zone in catalog.get("zones") or []:
        if not isinstance(zone, dict):
            continue
        group_id = str(zone.get("id", "")).strip()
        if not group_id:
            continue

        anchors: List[Dict[str, Any]] = [
            a for a in (zone.get("anchors") or []) if isinstance(a, dict)
        ]
        if not anchors:
            groups_out[group_id] = {
                "audible": False,
                "gain": 0.0,
                "anchorId": "",
                "distanceM": 0.0,
            }
            continue

        ranked: List[Tuple[float, Dict[str, Any], Vec3]] = []
        for anchor in anchors:
            origin = _anchor_ear(anchor)
            if origin is None:
                continue

            anchor_floor_y = _anchor_floor_y(origin[1], listener_height)
            if abs(anchor_floor_y - player_floor_y) > y_slab_padding:
                continue

            dist_sq = _xz_distance_sq(origin, listener)
            if dist_sq > max_radius_sq:
                continue
            ranked.append((dist_sq, anchor, origin))

        ranked.sort(key=lambda row: row[0])

        result = {
            "audible": False,
            "gain": 0.0,
            "anchorId": "",
            "distanceM": 0.0,
        }

        for _dist_sq, anchor, origin in ranked:
            dist = _distance_m(origin, listener)
            gain = _falloff_gain(dist, falloff_start, falloff_end)
            if gain <= 0.001:
                continue

            if not has_line_of_sight(
                sqi,
                origin,
                listener,
                miss_clear_max_m=miss_clear_max,
                lateral_skip_dist_m=lateral_skip_dist,
            ):
                continue

            result = {
                "audible": True,
                "gain": round(gain, 4),
                "anchorId": str(anchor.get("id", "")),
                "distanceM": round(dist, 1),
            }
            break

        groups_out[group_id] = result

    return groups_out
