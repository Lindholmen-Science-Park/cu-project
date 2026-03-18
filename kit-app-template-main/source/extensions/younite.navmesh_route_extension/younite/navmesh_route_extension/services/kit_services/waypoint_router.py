"""
Waypoint-guided corridor routing for arena navigation.

Three-tier graph:

* **Entrances** — auto-detected ``nav_waypoint_entrance_*`` prims outside
  the building.  When the player is outside and an entrance is ahead of them
  (direction gate) *and* NavMesh-closer than the nearest ring waypoint, the
  route starts at that entrance before entering the corridor ring.
* **Ring** — angular-sorted main-corridor waypoints.
* **Branches** — upper-level section chains via staircases (off-ring).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Set, Tuple

import omni.usd
from pxr import UsdGeom

from ...scripts.navmesh_shortest_path import calculate_path_points, path_length_cm

# Waypoints closer than this to the player are skipped (stage units = cm).
SKIP_THRESHOLD_CM = 200.0

# Prefix used to auto-detect entrance waypoints (excluded from ring).
_ENTRANCE_PREFIX = "nav_waypoint_entrance_"

# Upper-level sections: ordered branch chain from main corridor to section.
# All names listed here are excluded from the corridor ring.
UPPER_SECTION_BRANCH: Dict[str, List[str]] = {
    "E": ["nav_waypoint_DEF", "nav_waypoint_DEF_2", "nav_waypoint_DE_1", "nav_waypoint_E"],
    "F": ["nav_waypoint_DEF", "nav_waypoint_DEF_2", "nav_waypoint_DF_1", "nav_waypoint_F"],
    "H": ["nav_waypoint_GH", "nav_waypoint_GH_2", "nav_waypoint_GH_3", "nav_waypoint_H"],
    "P": ["nav_waypoint_OP", "nav_waypoint_OP_2", "nav_waypoint_OP_3", "nav_waypoint_P"],
    "S": ["nav_waypoint_RS", "nav_waypoint_RS_2", "nav_waypoint_RS_3", "nav_waypoint_S"],
}

# Branch waypoint names excluded from the corridor ring (static).
_BRANCH_OFF_RING: Set[str] = set()
for _chain in UPPER_SECTION_BRANCH.values():
    _BRANCH_OFF_RING.update(_chain)

# Module-level caches; cleared on ``invalidate()``.
_ring: Optional[List[Tuple[str, Tuple[float, float, float]]]] = None
_all_waypoints: Optional[Dict[str, Tuple[float, float, float]]] = None
_entrances: Optional[List[Tuple[str, Tuple[float, float, float]]]] = None


def invalidate() -> None:
    """Clear cached data so the next call rescans the stage."""
    global _ring, _all_waypoints, _entrances
    _ring = None
    _all_waypoints = None
    _entrances = None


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


def _build_caches(stage) -> None:
    """Build the corridor ring, entrance list, and full waypoint lookup."""
    global _ring, _all_waypoints, _entrances
    if _ring is not None:
        return

    all_wps = _scan_waypoints(stage)
    _all_waypoints = {name: pos for name, pos in all_wps}

    # Auto-detect entrance waypoints by prefix.
    _entrances = [(n, p) for n, p in all_wps if n.startswith(_ENTRANCE_PREFIX)]
    entrance_names = {n for n, _ in _entrances}

    # Exclude branches AND entrances from the ring.
    off_ring = _BRANCH_OFF_RING | entrance_names
    ring_wps = [(n, p) for n, p in all_wps if n not in off_ring]

    if len(ring_wps) < 2:
        _ring = ring_wps
        return

    cx = sum(p[0] for _, p in ring_wps) / len(ring_wps)
    cz = sum(p[2] for _, p in ring_wps) / len(ring_wps)

    def angle(wp):
        _, pos = wp
        return math.atan2(pos[2] - cz, pos[0] - cx)

    _ring = sorted(ring_wps, key=angle)
    names = [n for n, _ in _ring]
    off_names = [n for n in _all_waypoints if n in off_ring]
    print(f"[waypoint_router] Ring built: {len(_ring)} corridor waypoints, order: {names}")
    if _entrances:
        print(f"[waypoint_router] Entrance waypoints: {[n for n, _ in _entrances]}")
    if off_names:
        print(f"[waypoint_router] Off-ring waypoints: {off_names}")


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
    all_wps: Dict[str, Tuple[float, float, float]],
) -> Optional[int]:
    """
    Find the ring index to exit at for ``section``.

    For upper-level sections, finds the nearest ring waypoint to the
    staircase access point (which is off-ring).  For main corridor sections,
    finds ``nav_waypoint_{section}`` directly on the ring.
    """
    upper = section.upper()

    if upper in UPPER_SECTION_BRANCH:
        staircase_name = UPPER_SECTION_BRANCH[upper][0]
        staircase_pos = all_wps.get(staircase_name)
        if not staircase_pos:
            print(f"[waypoint_router] Staircase waypoint '{staircase_name}' not found on stage")
            return None
        idx = _nearest_index(ring, staircase_pos)
        print(f"[waypoint_router] Section '{section}' -> staircase '{staircase_name}' -> nearest ring '{ring[idx][0]}' (index {idx})")
        return idx

    target_name = f"nav_waypoint_{upper}"
    for i, (name, _) in enumerate(ring):
        if name == target_name:
            print(f"[waypoint_router] Section '{section}' -> ring exit '{target_name}' (index {i})")
            return i

    print(f"[waypoint_router] No waypoint found for section '{section}' (looked for '{target_name}')")
    return None


# How many nearby ring waypoints to evaluate when picking the start.
_START_CANDIDATES = 5


def _ring_travel_distance(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    from_idx: int,
    to_idx: int,
) -> float:
    """Sum of XZ distances along the shorter ring traversal."""
    path = _ring_path(len(ring), from_idx, to_idx)
    if not path:
        return 0.0
    total = _dist_xz(ring[from_idx][1], ring[path[0]][1])
    for i in range(1, len(path)):
        total += _dist_xz(ring[path[i - 1]][1], ring[path[i]][1])
    return total


def _best_start_index(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    player_pos: Tuple[float, float, float],
    end_idx: int,
) -> int:
    """Pick the ring start that minimises total estimated travel.

    Evaluates the top ``_START_CANDIDATES`` nearest waypoints and scores
    each as ``XZ(player → candidate) + ring_travel(candidate → exit)``.
    This avoids starting from a waypoint that is XZ-closest but requires
    a long backtrack along the ring.
    """
    n = len(ring)
    scored = sorted(range(n), key=lambda i: _dist_xz(player_pos, ring[i][1]))
    candidates = scored[: min(_START_CANDIDATES, n)]

    best_idx = candidates[0]
    best_cost = float("inf")
    for idx in candidates:
        approach = _dist_xz(player_pos, ring[idx][1])
        ring_dist = _ring_travel_distance(ring, idx, end_idx)
        cost = approach + ring_dist
        if cost < best_cost:
            best_cost = cost
            best_idx = idx

    chosen = ring[best_idx][0]
    nearest = ring[candidates[0]][0]
    if best_idx != candidates[0]:
        print(
            f"[waypoint_router] Start '{chosen}' beats nearest '{nearest}' "
            f"(total cost {best_cost:.0f} cm)"
        )
    return best_idx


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


def _resolve_name(pos: Tuple[float, float, float]) -> str:
    """Best-effort reverse lookup of a position to a waypoint name."""
    if _all_waypoints:
        for wn, wp in _all_waypoints.items():
            if wp == pos:
                return wn
    return f"({pos[0]:.0f},{pos[2]:.0f})"


def _navmesh_distance(
    a: Tuple[float, float, float],
    b: Tuple[float, float, float],
) -> float:
    """Actual NavMesh path distance between two world positions (cm).

    Returns ``float('inf')`` when the NavMesh query fails.
    """
    ok, pts, _ = calculate_path_points(a, b, start_use_ground=False)
    if ok and len(pts) >= 2:
        return path_length_cm(pts)
    return float("inf")


def _pick_start_point(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    entrances: List[Tuple[str, Tuple[float, float, float]]],
    player_pos: Tuple[float, float, float],
    seat_pos: Tuple[float, float, float],
    end_idx: int,
) -> Tuple[int, Optional[Tuple[float, float, float]]]:
    """Decide whether to start from an entrance or from the ring.

    Returns ``(ring_start_idx, entrance_pos_or_None)``.  When
    ``entrance_pos`` is not ``None`` the caller should prepend it to the
    via-point list before the ring waypoints.

    Decision flow (single path, no fallback):
      1. Find nearest entrance waypoint (XZ).
      2. Direction gate — skip entrance if it is behind the player
         relative to the seat destination (dot product < 0).
      3. NavMesh-distance comparison (2 queries) — use whichever is
         actually closer by walkable distance.
    """
    ring_start = _best_start_index(ring, player_pos, end_idx)

    if not entrances:
        return ring_start, None

    # Nearest entrance by XZ.
    best_ent_i = 0
    best_ent_d = float("inf")
    for i, (_, epos) in enumerate(entrances):
        d = _dist_xz(player_pos, epos)
        if d < best_ent_d:
            best_ent_d = d
            best_ent_i = i
    ent_name, ent_pos = entrances[best_ent_i]

    # Direction gate: entrance must be in the forward direction.
    to_seat = (seat_pos[0] - player_pos[0], 0.0, seat_pos[2] - player_pos[2])
    to_ent = (ent_pos[0] - player_pos[0], 0.0, ent_pos[2] - player_pos[2])
    if _dot_xz(to_seat, to_ent) < 0:
        print(f"[waypoint_router] Entrance '{ent_name}' behind player, using ring start")
        return ring_start, None

    # NavMesh distance comparison.
    ring_pos = ring[ring_start][1]
    nm_ring = _navmesh_distance(player_pos, ring_pos)
    nm_ent = _navmesh_distance(player_pos, ent_pos)

    print(
        f"[waypoint_router] NavMesh distances — ring '{ring[ring_start][0]}': "
        f"{nm_ring:.0f} cm, entrance '{ent_name}': {nm_ent:.0f} cm"
    )

    if nm_ent < nm_ring:
        # Entrance is closer — find ring start from entrance position.
        ring_from_ent = _nearest_index(ring, ent_pos)
        print(
            f"[waypoint_router] Using entrance '{ent_name}', "
            f"ring entry '{ring[ring_from_ent][0]}'"
        )
        return ring_from_ent, ent_pos

    return ring_start, None


def plan_route(
    player_pos: Tuple[float, float, float],
    seat_pos: Tuple[float, float, float],
    section: str,
) -> List[Tuple[float, float, float]]:
    """
    Return ordered via-point positions for corridor-guided routing.

    ``section`` is the seat's section letter (e.g. ``"N"``).  For upper-level
    sections the route goes along the corridor ring to the nearest ring
    waypoint to the staircase, then through the branch chain to the section.

    Returns an empty list when waypoints are unavailable or no matching
    entrance waypoint is found.
    """
    ctx = omni.usd.get_context()
    stage = ctx.get_stage() if ctx else None
    if not stage:
        return []

    _build_caches(stage)
    ring = _ring
    all_wps = _all_waypoints
    entrances = _entrances or []
    if not ring or len(ring) < 2 or not all_wps:
        return []

    end_idx = _exit_index_for_section(ring, section, all_wps)
    if end_idx is None:
        return []

    start_idx, entrance_pos = _pick_start_point(
        ring, entrances, player_pos, seat_pos, end_idx,
    )

    via: List[Tuple[float, float, float]] = []

    # Prepend entrance waypoint when the player is outside.
    if entrance_pos is not None:
        via.append(entrance_pos)

    # Build ring portion of the path.
    if start_idx == end_idx:
        wp_pos = ring[start_idx][1]
        if _dist_xz(player_pos, wp_pos) >= SKIP_THRESHOLD_CM:
            via.append(wp_pos)
    else:
        indices = _ring_path(len(ring), start_idx, end_idx)
        start_wp_pos = ring[start_idx][1]
        if _dist_xz(player_pos, start_wp_pos) >= SKIP_THRESHOLD_CM:
            via.append(start_wp_pos)
        for idx in indices:
            via.append(ring[idx][1])

    # For upper-level sections, append the branch chain (staircase → section).
    upper = section.upper()
    if upper in UPPER_SECTION_BRANCH:
        for wp_name in UPPER_SECTION_BRANCH[upper]:
            pos = all_wps.get(wp_name)
            if pos:
                via.append(pos)

    if via:
        names = [_resolve_name(v) for v in via]
        print(f"[waypoint_router] Planned route via {len(via)} waypoints: {names}")

    return via
