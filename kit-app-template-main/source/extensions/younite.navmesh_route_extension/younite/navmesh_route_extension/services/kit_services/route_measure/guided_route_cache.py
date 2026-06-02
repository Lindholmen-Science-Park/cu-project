"""In-memory cache of graph-phase guided route plans (seat / POI directions)."""

from __future__ import annotations

from typing import Dict, Optional

from .guided_route_planner import GuidedRoutePlan
from .types import Vec3Ref

_CACHE: Dict[str, GuidedRoutePlan] = {}


def _player_key(player_ref: Vec3Ref) -> str:
    if isinstance(player_ref, str):
        return f"path:{player_ref}"
    if isinstance(player_ref, (list, tuple)) and len(player_ref) >= 3:
        return "pos:{:.2f},{:.2f},{:.2f}".format(
            float(player_ref[0]), float(player_ref[1]), float(player_ref[2]),
        )
    return str(player_ref)


def _endpoint_key(end_ref: Vec3Ref) -> str:
    if isinstance(end_ref, str):
        return end_ref
    if isinstance(end_ref, (list, tuple)) and len(end_ref) >= 3:
        return "pos:{:.2f},{:.2f},{:.2f}".format(
            float(end_ref[0]), float(end_ref[1]), float(end_ref[2]),
        )
    return str(end_ref)


def cache_key(route_id: str, player_ref: Vec3Ref, end_ref: Vec3Ref) -> str:
    return f"{route_id}|{_player_key(player_ref)}|{_endpoint_key(end_ref)}"


def clear_route(route_id: str) -> None:
    prefix = f"{route_id}|"
    for key in list(_CACHE.keys()):
        if key.startswith(prefix):
            del _CACHE[key]


def store(
    route_id: str,
    player_ref: Vec3Ref,
    end_ref: Vec3Ref,
    plan: GuidedRoutePlan,
) -> None:
    _CACHE[cache_key(route_id, player_ref, end_ref)] = plan


def get(
    route_id: str,
    player_ref: Vec3Ref,
    end_ref: Vec3Ref,
) -> Optional[GuidedRoutePlan]:
    return _CACHE.get(cache_key(route_id, player_ref, end_ref))
