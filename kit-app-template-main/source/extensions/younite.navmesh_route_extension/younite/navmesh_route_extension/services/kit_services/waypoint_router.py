"""
Waypoint-guided corridor routing for arena navigation.

Scans the stage for ``nav_waypoint_*`` prims (Xform markers placed in the
middle of corridors) and builds a ring graph.  Given a start position (player)
and a destination section, ``plan_route`` returns an ordered list of via-point
world positions that keep the player in the corridor center.

Exit waypoint is determined by a section-letter-to-entrance mapping (inner
sections map to their parent entrance).  The ring order is determined by
sorting waypoints by their angular position (atan2) around the centroid.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import omni.usd
from pxr import UsdGeom

# Waypoints closer than this to the player are skipped (stage units = cm).
SKIP_THRESHOLD_CM = 200.0

# Inner sections that share an entrance with a main section.
# All other section letters map to ``nav_waypoint_{letter}`` directly.
SECTION_TO_ENTRANCE: Dict[str, str] = {
    "E": "D",
    "F": "D",
    "H": "G",
    "P": "O",
    "S": "R",
}

# Module-level cache; cleared on ``invalidate()``.
_ring: Optional[List[Tuple[str, Tuple[float, float, float]]]] = None


def invalidate() -> None:
    """Clear the cached ring so the next call rescans the stage."""
    global _ring
    _ring = None


def _dist_xz(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    dx = a[0] - b[0]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dz * dz)


def _dot_xz(
    a: Tuple[float, float, float],
    b: Tuple[float, float, float],
) -> float:
    """XZ dot product of two direction vectors (ignoring Y)."""
    return a[0] * b[0] + a[2] * b[2]


def _scan_waypoints(stage) -> List[Tuple[str, Tuple[float, float, float]]]:
    """Return ``[(name, (x,y,z)), ...]`` for every ``/World/nav_waypoint_*`` prim."""
    world = stage.GetPrimAtPath("/World")
    if not world or not world.IsValid():
        return []
    results: List[Tuple[str, Tuple[float, float, float]]] = []
    for child in world.GetChildren():
        name = child.GetName()
        if not name.startswith("nav_waypoint_"):
            continue
        xformable = UsdGeom.Xformable(child)
        if not xformable:
            continue
        try:
            xform = xformable.ComputeLocalToWorldTransform(0)
            t = xform.ExtractTranslation()
            results.append((name, (float(t[0]), float(t[1]), float(t[2]))))
        except Exception:
            continue
    return results


def _build_ring(stage) -> List[Tuple[str, Tuple[float, float, float]]]:
    """Build or return the cached angular-sorted waypoint ring."""
    global _ring
    if _ring is not None:
        return _ring

    waypoints = _scan_waypoints(stage)
    if len(waypoints) < 2:
        _ring = waypoints
        return _ring

    cx = sum(p[0] for _, p in waypoints) / len(waypoints)
    cz = sum(p[2] for _, p in waypoints) / len(waypoints)

    def angle(wp):
        _, pos = wp
        return math.atan2(pos[2] - cz, pos[0] - cx)

    _ring = sorted(waypoints, key=angle)
    names = [n for n, _ in _ring]
    print(f"[waypoint_router] Ring built: {len(_ring)} waypoints, order: {names}")
    return _ring


def _nearest_index(ring: List[Tuple[str, Tuple[float, float, float]]], pos: Tuple[float, float, float]) -> int:
    """Return the index of the nearest waypoint (XZ distance)."""
    best_i = 0
    best_d = float("inf")
    for i, (_, wp_pos) in enumerate(ring):
        d = _dist_xz(pos, wp_pos)
        if d < best_d:
            best_d = d
            best_i = i
    return best_i


def _exit_index_for_section(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    section: str,
) -> Optional[int]:
    """
    Find the ring index for the entrance waypoint that serves ``section``.

    Resolves inner sections (E->D, F->D, H->G, P->O, S->R) via
    ``SECTION_TO_ENTRANCE``, then searches for ``nav_waypoint_{letter}`` in
    the ring by name.
    """
    entrance = SECTION_TO_ENTRANCE.get(section.upper(), section.upper())
    target_name = f"nav_waypoint_{entrance}"

    for i, (name, _) in enumerate(ring):
        if name == target_name:
            print(f"[waypoint_router] Section '{section}' -> entrance '{target_name}' (ring index {i})")
            return i

    print(f"[waypoint_router] No waypoint found for section '{section}' (looked for '{target_name}')")
    return None


def _direction_aware_start_index(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    player_pos: Tuple[float, float, float],
    end_idx: int,
) -> int:
    """
    Find the best start waypoint for the player that avoids 180-degree turns.

    If the geometrically nearest waypoint is behind the player (relative to the
    direction toward the destination exit waypoint), pick one of its ring
    neighbours that is in the correct general direction instead.
    """
    nearest_idx = _nearest_index(ring, player_pos)
    nearest_pos = ring[nearest_idx][1]
    nearest_dist = _dist_xz(player_pos, nearest_pos)

    if nearest_dist < SKIP_THRESHOLD_CM:
        return nearest_idx

    end_pos = ring[end_idx][1]
    to_end = (end_pos[0] - player_pos[0], 0.0, end_pos[2] - player_pos[2])
    to_nearest = (nearest_pos[0] - player_pos[0], 0.0, nearest_pos[2] - player_pos[2])

    if _dot_xz(to_end, to_nearest) >= 0:
        return nearest_idx

    n = len(ring)
    prev_idx = (nearest_idx - 1) % n
    next_idx = (nearest_idx + 1) % n

    prev_pos = ring[prev_idx][1]
    next_pos = ring[next_idx][1]

    to_prev = (prev_pos[0] - player_pos[0], 0.0, prev_pos[2] - player_pos[2])
    to_next = (next_pos[0] - player_pos[0], 0.0, next_pos[2] - player_pos[2])

    prev_forward = _dot_xz(to_end, to_prev) >= 0
    next_forward = _dot_xz(to_end, to_next) >= 0

    if prev_forward and not next_forward:
        return prev_idx
    if next_forward and not prev_forward:
        return next_idx
    if prev_forward and next_forward:
        return prev_idx if _dist_xz(player_pos, prev_pos) < _dist_xz(player_pos, next_pos) else next_idx

    return nearest_idx


def _ring_path(ring_len: int, from_idx: int, to_idx: int) -> List[int]:
    """
    Return the shorter traversal around the ring (excluding ``from_idx``
    itself but including ``to_idx``).  If both directions are equal length,
    prefers the forward (CW) direction.
    """
    if from_idx == to_idx:
        return [from_idx]

    fwd: List[int] = []
    i = (from_idx + 1) % ring_len
    while True:
        fwd.append(i)
        if i == to_idx:
            break
        i = (i + 1) % ring_len

    bwd: List[int] = []
    i = (from_idx - 1) % ring_len
    while True:
        bwd.append(i)
        if i == to_idx:
            break
        i = (i - 1) % ring_len

    return fwd if len(fwd) <= len(bwd) else bwd


def plan_route(
    player_pos: Tuple[float, float, float],
    seat_pos: Tuple[float, float, float],
    section: str,
) -> List[Tuple[float, float, float]]:
    """
    Return ordered via-point positions for corridor-guided routing.

    ``section`` is the seat's section letter (e.g. ``"N"``).  Inner sections
    are mapped to their parent entrance automatically.

    Returns an empty list when waypoints are unavailable or no matching
    entrance waypoint is found.
    """
    ctx = omni.usd.get_context()
    stage = ctx.get_stage() if ctx else None
    if not stage:
        return []

    ring = _build_ring(stage)
    if len(ring) < 2:
        return []

    end_idx = _exit_index_for_section(ring, section)
    if end_idx is None:
        return []

    start_idx = _direction_aware_start_index(ring, player_pos, end_idx)

    if start_idx == end_idx:
        wp_pos = ring[start_idx][1]
        if _dist_xz(player_pos, wp_pos) < SKIP_THRESHOLD_CM:
            return []
        return [wp_pos]

    indices = _ring_path(len(ring), start_idx, end_idx)

    start_wp_pos = ring[start_idx][1]
    via: List[Tuple[float, float, float]] = []
    if _dist_xz(player_pos, start_wp_pos) >= SKIP_THRESHOLD_CM:
        via.append(start_wp_pos)

    for idx in indices:
        via.append(ring[idx][1])

    names = []
    if _dist_xz(player_pos, start_wp_pos) >= SKIP_THRESHOLD_CM:
        names.append(ring[start_idx][0])
    for idx in indices:
        names.append(ring[idx][0])
    print(f"[waypoint_router] Planned route via {len(via)} waypoints: {names}")
    return via
