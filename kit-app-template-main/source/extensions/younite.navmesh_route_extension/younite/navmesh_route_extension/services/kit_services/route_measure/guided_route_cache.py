"""In-memory cache of graph-phase guided route plans (seat / POI directions)."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from .guided_route_planner import GuidedRoutePlan
from .types import Vec3Ref

Point = Tuple[float, float, float]

_CACHE: Dict[str, GuidedRoutePlan] = {}

# Match tolerance when comparing cached world positions (metres).
_KEY_ROUND_M = 0.50


def _round_pos(pos: Point) -> Point:
    q = _KEY_ROUND_M
    return (
        round(float(pos[0]) / q) * q,
        round(float(pos[1]) / q) * q,
        round(float(pos[2]) / q) * q,
    )


def _ref_key(ref: Vec3Ref) -> str:
    if isinstance(ref, str):
        return f"path:{ref}"
    if isinstance(ref, (list, tuple)) and len(ref) >= 3:
        rp = _round_pos((float(ref[0]), float(ref[1]), float(ref[2])))
        return "pos:{:.0f},{:.0f},{:.0f}".format(rp[0], rp[1], rp[2])
    return str(ref)


def cache_key(route_id: str, start_ref: Vec3Ref, end_ref: Vec3Ref) -> str:
    return f"{route_id}|{_ref_key(start_ref)}|{_ref_key(end_ref)}"


def clear_route(route_id: str) -> None:
    prefix = f"{route_id}|"
    for key in list(_CACHE.keys()):
        if key.startswith(prefix):
            del _CACHE[key]


def store(
    route_id: str,
    start_ref: Vec3Ref,
    end_ref: Vec3Ref,
    plan: GuidedRoutePlan,
) -> None:
    _CACHE[cache_key(route_id, start_ref, end_ref)] = plan


def get(
    route_id: str,
    start_ref: Vec3Ref,
    end_ref: Vec3Ref,
) -> Optional[GuidedRoutePlan]:
    """Exact match only — never return a plan for a different destination."""
    return _CACHE.get(cache_key(route_id, start_ref, end_ref))
