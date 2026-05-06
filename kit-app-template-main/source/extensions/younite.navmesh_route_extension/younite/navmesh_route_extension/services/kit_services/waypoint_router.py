"""
Waypoint-guided corridor routing for arena navigation.

Three-tier graph:

* **Entrances** — auto-detected ``nav_waypoint_entrance_*`` prims outside
  the building.  Entrance vs ring decision uses pure NavMesh walking
  distance: whichever is closer wins.  When the entrance wins, the ring
  join point is the ring waypoint with shortest NavMesh walk from the
  entrance (``_nearest_ring_by_navmesh``).
* **Ring** — angular-sorted main-corridor waypoints.
* **Branches** — upper-level section chains via staircases (off-ring).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Set, Tuple

import omni.usd
from pxr import UsdGeom

from ...scripts.navmesh_shortest_path import navmesh_path_length_cm

# Waypoints closer than this to the player are skipped (stage units = cm).
SKIP_THRESHOLD_CM = 200.0

# Default "you've reached this waypoint" radius used by
# :func:`prune_passed_via_points` for the head-of-list short-circuit.
# Matches the historical ``VIA_POINT_REACHED_CM`` constant the route
# engine has always used; lifted here so the composer's auto-corridor
# branch shares the same semantics.
VIA_POINT_REACHED_CM = 300.0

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

# When ``plan_route`` runs after a vertical move (elevator exit), skip
# staircase branch prims that sit clearly *below* the current floor so
# the path does not descend back to landings the player already passed.
_DEFAULT_BRANCH_FLOOR_TOL_CM = 450.0

# If the elevator (or resume) position is within this 3D distance (cm) of
# the section anchor prim, treat the player as already at the corridor end
# and use that waypoint alone.  Larger than skip-threshold so we do not
# mis-detect when the anchor wins 3D distance only because of vertical layout.
_JOIN_AT_SECTION_ANCHOR_MAX_CM = 700.0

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


def prune_passed_via_points(
    player_pos: Tuple[float, float, float],
    via_points: List[Tuple[float, float, float]],
    end_pos: Optional[Tuple[float, float, float]] = None,
    *,
    reached_threshold_cm: float = VIA_POINT_REACHED_CM,
) -> List[Tuple[float, float, float]]:
    """Drop via-points the player has already walked past.

    Pure geometric helper shared by every route surface that consumes
    corridor via-points:

    * :class:`RouteInstance` (``route_engine`` package) calls this on every
      ``_compute_path`` so a mid-route recalc does not loop the player
      back through waypoints they already passed.
    * :meth:`RouteComposer._plan_intra_island_via` (``route_composer``)
      calls this on auto-derived corridor via-points so the **bird-eye
      preview** route matches the engine's behaviour (without it the
      preview re-introduces a passed ring waypoint as an "extra arm",
      most visible when the player is already inside the corridor and
      asks for directions to an outdoor map-marker spawn).

    Algorithm: sequential dot-product direction test from the front of
    the via-list. If the player is "ahead" of ``wp[i]`` along the route
    direction (``wp[i] → wp[i+1]`` — or ``wp[-1] → end_pos`` for the
    last waypoint), drop ``wp[i]``. Stops at the first waypoint not yet
    passed. After pruning, also drops the new head waypoint when the
    player is within ``reached_threshold_cm`` of it (XZ).
    """
    if not via_points:
        return []

    n = len(via_points)
    prune_to = 0

    successors = list(via_points[1:])
    if end_pos is not None:
        successors.append(end_pos)

    for i in range(len(successors)):
        wp_curr = via_points[i]
        wp_next = successors[i]
        rdx = wp_next[0] - wp_curr[0]
        rdz = wp_next[2] - wp_curr[2]
        pdx = player_pos[0] - wp_curr[0]
        pdz = player_pos[2] - wp_curr[2]
        dot = rdx * pdx + rdz * pdz
        if dot > 0:
            prune_to = i + 1
        else:
            break

    if prune_to < n:
        if _dist_xz(player_pos, via_points[prune_to]) < reached_threshold_cm:
            prune_to += 1

    return via_points[prune_to:]


def _dist_3d(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    dx = float(a[0]) - float(b[0])
    dy = float(a[1]) - float(b[1])
    dz = float(a[2]) - float(b[2])
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _is_behind_ring_candidate(
    anchor_pos: Tuple[float, float, float],
    cand_idx: int,
    other_idx: int,
    ring: List[Tuple[str, Tuple[float, float, float]]],
) -> bool:
    """True if ``anchor_pos`` is geometrically past ``ring[cand_idx]``
    along the shorter-arc toward ``ring[other_idx]``.

    Why this matters: during pause/recalc the player has typically walked
    *along* the ring. The cost function
    (``XZ(anchor → cand) + ring_travel(cand → other_idx)``) will often
    happily pick a candidate just behind the player because its XZ term
    is tiny — producing a "walk forward, turn 180, walk back" route. A
    forward bias drops those candidates when a legitimate forward option
    exists.

    Test: ``dot((anchor - cand), (next_on_shorter_arc - cand)) > 0``.
    If ``cand_idx == other_idx`` the candidate IS the goal — never
    "behind".
    """
    if cand_idx == other_idx:
        return False
    path = _ring_path(len(ring), cand_idx, other_idx)
    if not path:
        return False
    next_idx = path[0]
    cand = ring[cand_idx][1]
    nxt = ring[next_idx][1]
    fwd_x = nxt[0] - cand[0]
    fwd_z = nxt[2] - cand[2]
    ax = anchor_pos[0] - cand[0]
    az = anchor_pos[2] - cand[2]
    return (fwd_x * ax + fwd_z * az) > 0.0


def _is_past_entrance(
    anchor_pos: Tuple[float, float, float],
    ent_pos: Tuple[float, float, float],
    ring_join_pos: Tuple[float, float, float],
) -> bool:
    """True if ``anchor_pos`` has crossed ``ent_pos`` into the ring area.

    The entrance-to-ring-join vector is the inward direction. If the
    anchor's offset from the entrance projects positively onto it, the
    anchor has already passed through — routing them back through the
    entrance is a pure detour.
    """
    dx = ring_join_pos[0] - ent_pos[0]
    dz = ring_join_pos[2] - ent_pos[2]
    px = anchor_pos[0] - ent_pos[0]
    pz = anchor_pos[2] - ent_pos[2]
    return (dx * px + dz * pz) > 0.0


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

# NavMesh walk / XZ straight-line ratio used to reject ring candidates that
# would pierce geometry.  Real corridor detours (stairs, floor changes) can
# exceed 3× the planar span without being invalid — 6.0 avoids false rejects
# (e.g. ``nav_waypoint_UA`` at ~5.9×) that collapsed POI via-lists when
# shortcuts were off.  Used for ring-start validation and inside/outside
# heuristics.
_WALL_CHECK_RATIO = 6.0

# Max NavMesh queries spent validating ring-start candidates (cap latency).
_MAX_VALIDATION_QUERIES = 3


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


def _nearest_ring_by_navmesh(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    pos: Tuple[float, float, float],
) -> Tuple[int, float]:
    """Find the ring waypoint with shortest **NavMesh** walk from ``pos``.

    Evaluates the ``_START_CANDIDATES`` nearest candidates by XZ, then
    picks the one with the lowest actual walkable distance.  Used to
    determine where to *join* the ring from an off-ring position
    (entrance waypoint) without destination bias.

    Returns ``(ring_index, navmesh_distance_cm)``.
    """
    n = len(ring)
    scored = sorted(range(n), key=lambda i: _dist_xz(pos, ring[i][1]))
    candidates = scored[: min(_START_CANDIDATES, n)]

    best_idx = candidates[0]
    best_nm = float("inf")
    for idx in candidates[: _MAX_VALIDATION_QUERIES]:
        nm = _navmesh_distance(pos, ring[idx][1])
        if nm < best_nm:
            best_nm = nm
            best_idx = idx
    if best_nm < float("inf"):
        print(
            f"[waypoint_router] Ring join from pos: "
            f"'{ring[best_idx][0]}' (NavMesh {best_nm:.0f} cm)"
        )
    return best_idx, best_nm


def _best_ring_index(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    anchor_pos: Tuple[float, float, float],
    other_idx: int,
) -> Tuple[int, float]:
    """Pick the cost-optimised ring node near ``anchor_pos`` toward ``other_idx``.

    Scores by ``XZ(anchor → candidate) + ring_travel(candidate → other_idx)``,
    then validates the top candidates with a NavMesh ratio check: if the
    walkable distance is much longer than the XZ straight line
    (``> _WALL_CHECK_RATIO``), the path likely crosses a wall and the
    candidate is skipped.

    Direction-agnostic: ``_ring_travel_distance`` returns the shorter arc,
    so the same cost function works for the start side
    (``anchor = player``, ``other_idx = end_idx``) and the end side
    (``anchor = target``, ``other_idx = start_idx``). Called by
    ``_pick_endpoint`` only when the anchor is already inside the ring
    (ring is closer than any entrance).

    Returns ``(ring_index, navmesh_approach_distance)``.
    """
    n = len(ring)
    scored = sorted(range(n), key=lambda i: _dist_xz(anchor_pos, ring[i][1]))
    candidates = scored[: min(_START_CANDIDATES, n)]

    by_cost = sorted(
        candidates,
        key=lambda i: _dist_xz(anchor_pos, ring[i][1]) + _ring_travel_distance(ring, i, other_idx),
    )

    # Forward bias: drop candidates the anchor has already passed along
    # the shorter-arc toward ``other_idx``. Keeps the legacy behaviour
    # when no forward candidate exists (rare — degenerate geometry /
    # anchor sitting on ``other_idx``).
    forward_cost = [
        i for i in by_cost
        if not _is_behind_ring_candidate(anchor_pos, i, other_idx, ring)
    ]
    if forward_cost:
        dropped = [ring[i][0] for i in by_cost if i not in forward_cost]
        if dropped:
            print(
                f"[waypoint_router] Forward bias dropped behind-anchor "
                f"candidates: {dropped}"
            )
        by_cost = forward_cost

    queries = 0
    for idx in by_cost:
        if queries >= _MAX_VALIDATION_QUERIES:
            break
        xz = _dist_xz(anchor_pos, ring[idx][1])
        nm = _navmesh_distance(anchor_pos, ring[idx][1])
        queries += 1
        if xz < SKIP_THRESHOLD_CM or (xz > 0 and nm / xz <= _WALL_CHECK_RATIO):
            chosen = ring[idx][0]
            nearest = ring[candidates[0]][0]
            if idx != candidates[0]:
                print(
                    f"[waypoint_router] Ring node '{chosen}' beats nearest "
                    f"'{nearest}' (XZ cost, NavMesh validated)"
                )
            return idx, nm
        print(
            f"[waypoint_router] Skipping '{ring[idx][0]}' — "
            f"NavMesh/XZ ratio {nm / xz:.1f} suggests wall"
        )

    fallback = by_cost[0]
    print(f"[waypoint_router] All candidates behind walls, fallback '{ring[fallback][0]}'")
    return fallback, float("inf")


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

    Uses ``navmesh_path_length_cm`` (lightweight query, no full
    ``calculate_path_points`` pipeline).  Returns ``float('inf')``
    on failure.
    """
    return navmesh_path_length_cm(a, b)


def _pick_endpoint(
    ring: List[Tuple[str, Tuple[float, float, float]]],
    entrances: List[Tuple[str, Tuple[float, float, float]]],
    pos: Tuple[float, float, float],
    other_idx: int,
    *,
    label: str = "Start",
) -> Tuple[int, Optional[Tuple[float, float, float]]]:
    """Decide whether ``pos`` joins the ring directly or via an entrance.

    Direction-agnostic: works for both the **start** side (``pos = player``,
    entrance prepended to via-list) and the **end** side (``pos = target``,
    entrance appended to via-list). The cost function in ``_best_ring_index``
    is symmetric (``XZ(pos → cand) + ring_travel(cand → other_idx)``) and
    ``_ring_travel_distance`` returns the shorter arc, so the same selection
    logic produces the right answer in both directions.

    Returns ``(ring_idx, entrance_pos_or_None)``.  When ``entrance_pos`` is
    not ``None`` the caller pre/appends it around the ring portion of the
    via-list.

    Decision model (all by NavMesh walking distance):

    1. What is the nearest ring waypoint I can walk to from ``pos``?
    2. What is the nearest entrance waypoint I can walk to from ``pos``?
    3. If the entrance is closer → go via entrance, then join the ring
       from the entrance (``_nearest_ring_by_navmesh``).
    4. If the ring is closer → ``pos`` is already inside (or past the
       entrance), use cost-optimised ring node directly.

    ``label`` is purely for log clarity (e.g. ``"Start"`` / ``"End"``).
    """
    if not entrances:
        ring_idx, _ = _best_ring_index(ring, pos, other_idx)
        return ring_idx, None

    # Nearest ring waypoint by NavMesh walk (no destination bias).
    ring_join_idx, nm_ring = _nearest_ring_by_navmesh(ring, pos)

    # Nearest entrance by NavMesh walk.
    best_ent_i = 0
    best_ent_nm = float("inf")
    for i, (_, epos) in enumerate(entrances):
        nm = _navmesh_distance(pos, epos)
        if nm < best_ent_nm:
            best_ent_nm = nm
            best_ent_i = i
    ent_name, ent_pos = entrances[best_ent_i]

    print(
        f"[waypoint_router] {label}: NavMesh walk — nearest ring "
        f"'{ring[ring_join_idx][0]}': {nm_ring:.0f} cm, "
        f"entrance '{ent_name}': {best_ent_nm:.0f} cm"
    )

    # Entrance closer → go via entrance, join ring from there —
    # UNLESS the anchor has already crossed the entrance. During mid-
    # route recalc the player has often just stepped past the door
    # while the entrance is still the NavMesh-nearest point (short
    # wall hug). Prepending it would route them 180° back out.
    if best_ent_nm < nm_ring:
        ring_from_ent, _ = _nearest_ring_by_navmesh(ring, ent_pos)
        if _is_past_entrance(pos, ent_pos, ring[ring_from_ent][1]):
            print(
                f"[waypoint_router] {label}: entrance '{ent_name}' is "
                f"behind anchor — skipping, routing via ring instead."
            )
        else:
            print(
                f"[waypoint_router] {label}: using entrance '{ent_name}', "
                f"ring node '{ring[ring_from_ent][0]}'"
            )
            return ring_from_ent, ent_pos

    # Ring closer (or entrance behind) → already inside / past entrance.
    # Use cost-optimised ring node (considers the other endpoint).
    ring_idx, _ = _best_ring_index(ring, pos, other_idx)
    print(
        f"[waypoint_router] {label}: ring closer — using cost-optimised "
        f"node '{ring[ring_idx][0]}'"
    )
    return ring_idx, None


def plan_route_to_position(
    player_pos: Tuple[float, float, float],
    target_pos: Tuple[float, float, float],
) -> List[Tuple[float, float, float]]:
    """Return via-points for corridor-guided routing to an arbitrary position.

    Unlike ``plan_route`` this does **not** use a section letter or branch
    chains.  Both endpoints are picked symmetrically by ``_pick_endpoint``
    (NavMesh-distance entrance vs ring decision), so the route enters AND
    exits the corridor structure through the best available entrance —
    forward (outdoor → POI) and reverse (POI → outdoor) routes are
    handled the same way.

    Used for restrooms, quiet zones, exits, or any non-seat POI that sits
    on the main corridor level.

    Returns an empty list when waypoints are unavailable or the
    skip-entirely shortcut fires (target is closer than the ring entry
    point and neither side needs an entrance).
    """
    ctx = omni.usd.get_context()
    stage = ctx.get_stage() if ctx else None
    if not stage:
        return []

    _build_caches(stage)
    ring = _ring
    entrances = _entrances or []
    if not ring or len(ring) < 2:
        return []

    # Chicken-and-egg: `_best_ring_index` cost uses `ring_travel(cand →
    # other_idx)`, so each pick needs the other endpoint's ring index.
    # Pick the start with a cheap XZ-nearest end anchor, then recompute
    # the end properly once `start_idx` is locked. One pass — no
    # convergence loop.
    end_anchor = _nearest_index(ring, target_pos)
    start_idx, entrance_in = _pick_endpoint(
        ring, entrances, player_pos, end_anchor, label="Start",
    )
    end_idx, entrance_out = _pick_endpoint(
        ring, entrances, target_pos, start_idx, label="End",
    )

    # Edge case: both endpoints route through the SAME entrance (e.g.
    # POI just inside E1, FP just outside E1). The ring portion would
    # be a wasted loop — collapse to a single via through the shared
    # entrance and let raw NavMesh handle the legs on either side.
    if (
        entrance_in is not None
        and entrance_out is not None
        and entrance_in == entrance_out
    ):
        ent_name = _resolve_name(entrance_in)
        print(
            f"[waypoint_router] Both ends share entrance '{ent_name}', "
            f"collapsing to single via point"
        )
        return [entrance_in]

    via: List[Tuple[float, float, float]] = []

    if entrance_in is not None:
        via.append(entrance_in)

    if start_idx == end_idx:
        # Single shared ring node. Three sub-cases:
        #   - Neither side has an entrance: pure-inside ring hop. Keep
        #     the ring node unless it's redundantly close to both
        #     endpoints (symmetric trailing-skip logic).
        #   - Exactly one side has an entrance: the shared ring node
        #     IS that entrance's ring join. Forcing it as an explicit
        #     via would route ``entrance → ring_join → target`` — a
        #     pure detour whenever NavMesh ``entrance → target`` is
        #     already a valid corridor walk (which it is on the same
        #     island). Drop the ring node and let the NavMesh leg
        #     hug the corridor naturally (it will pass near the ring
        #     join anyway, just without the forced exact-hit).
        #   - Both sides have entrances: they've already been
        #     collapsed to a single via above if they're the same
        #     entrance; if they're *different* entrances the ring
        #     node is the legitimate bridge — keep it.
        wp_pos = ring[start_idx][1]
        both_entrances = entrance_in is not None and entrance_out is not None
        no_entrance = entrance_in is None and entrance_out is None
        if no_entrance:
            too_close_to_player = _dist_xz(player_pos, wp_pos) < SKIP_THRESHOLD_CM
            too_close_to_target = _dist_xz(target_pos, wp_pos) < SKIP_THRESHOLD_CM
            if not (too_close_to_player and too_close_to_target):
                via.append(wp_pos)
        elif both_entrances:
            via.append(wp_pos)
        else:
            # Single-entrance case: drop the redundant ring join.
            ent_name = _resolve_name(entrance_in if entrance_in is not None else entrance_out)
            print(
                f"[waypoint_router] Shared ring node '{ring[start_idx][0]}' "
                f"is entrance '{ent_name}'s join — dropping to avoid "
                f"entrance→ring→target detour"
            )
    else:
        indices = _ring_path(len(ring), start_idx, end_idx)
        # Leading start ring waypoint: skip if player is already near it
        # (entry shortcut). Always emit when we came in via an entrance —
        # that's the entrance's ring join point.
        start_wp_pos = ring[start_idx][1]
        if entrance_in is not None or _dist_xz(player_pos, start_wp_pos) >= SKIP_THRESHOLD_CM:
            via.append(start_wp_pos)
        # Intermediate ring waypoints (everything except `end_idx`).
        for idx in indices[:-1]:
            via.append(ring[idx][1])
        # Trailing end ring waypoint: skip if target is already near it
        # (mirror of the leading skip). Always emit when we exit via an
        # entrance — that's the entrance's ring join point.
        end_wp_pos = ring[end_idx][1]
        if entrance_out is not None or _dist_xz(target_pos, end_wp_pos) >= SKIP_THRESHOLD_CM:
            via.append(end_wp_pos)

    if entrance_out is not None:
        # Defensive dedup: if the previous append already produced this
        # exact position (degenerate equality), don't repeat.
        if not via or via[-1] != entrance_out:
            via.append(entrance_out)

    # Skip-entirely shortcut: only fires when NEITHER side routes
    # through an entrance (pure inside-the-ring hop). When an entrance
    # is involved on either side, the player must visit it regardless
    # of straight-line distance.
    if via and entrance_in is None and entrance_out is None:
        dist_to_target = _dist_xz(player_pos, target_pos)
        dist_to_ring_entry = _dist_xz(player_pos, via[0])
        if dist_to_target < dist_to_ring_entry:
            print(
                f"[waypoint_router] Target ({dist_to_target:.0f} cm) closer than "
                f"ring entry ({dist_to_ring_entry:.0f} cm), skipping waypoints"
            )
            return []

    if via:
        names = [_resolve_name(v) for v in via]
        print(f"[waypoint_router] Planned POI route via {len(via)} waypoints: {names}")

    return via


def _filter_upper_branch_for_floor(
    branch_names: List[str],
    all_wps: Dict[str, Tuple[float, float, float]],
    floor_y: float,
    *,
    tol_cm: float = _DEFAULT_BRANCH_FLOOR_TOL_CM,
) -> List[str]:
    """Return branch waypoint names at or above ``floor_y - tol_cm``."""
    out: List[str] = []
    cutoff = float(floor_y) - float(tol_cm)
    for wp_name in branch_names:
        pos = all_wps.get(wp_name)
        if not pos:
            continue
        if float(pos[1]) < cutoff:
            continue
        out.append(wp_name)
    return out


def _suffix_upper_branch_from_join_pos(
    branch_names: List[str],
    all_wps: Dict[str, Tuple[float, float, float]],
    join_pos: Tuple[float, float, float],
) -> List[str]:
    """Drop leading branch names so the first kept waypoint matches *join_pos*.

    * If *join_pos* is within ``_JOIN_AT_SECTION_ANCHOR_MAX_CM`` of the section
      anchor (last chain prim), the suffix is that anchor alone — the player
      is already at the corridor end (e.g. lift opens at ``nav_waypoint_P``).
    * Otherwise the anchor is excluded from the nearest-neighbour search: it
      can win 3D distance from upper exits while OP_2/OP_3 are still required
      for a sensible corridor path.
    """
    if not branch_names:
        return branch_names
    if len(branch_names) <= 1:
        return branch_names
    anchor_name = branch_names[-1]
    anchor_pos = all_wps.get(anchor_name)
    if anchor_pos is not None:
        if _dist_3d(join_pos, anchor_pos) <= _JOIN_AT_SECTION_ANCHOR_MAX_CM:
            return branch_names[-1:]
    # Nearest staircase / intermediate only (indices 0 .. n-2).
    best_i = 0
    best_d2 = float("inf")
    last_exclusive = len(branch_names) - 1
    for i in range(last_exclusive):
        pos = all_wps.get(branch_names[i])
        if not pos:
            continue
        dx = float(join_pos[0]) - float(pos[0])
        dy = float(join_pos[1]) - float(pos[1])
        dz = float(join_pos[2]) - float(pos[2])
        d2 = dx * dx + dy * dy + dz * dz
        if d2 < best_d2:
            best_d2 = d2
            best_i = i
    return branch_names[best_i:]


def plan_route(
    player_pos: Tuple[float, float, float],
    seat_pos: Tuple[float, float, float],
    section: str,
    *,
    floor_hint_y: Optional[float] = None,
    branch_join_pos: Optional[Tuple[float, float, float]] = None,
) -> List[Tuple[float, float, float]]:
    """
    Return ordered via-point positions for corridor-guided routing to a seat.

    ``section`` is the seat's section letter (e.g. ``"N"``).  For upper-level
    sections the route goes along the corridor ring to the nearest ring
    waypoint to the staircase, then through the branch chain to the section.

    ``floor_hint_y`` (optional, stage units = cm) trims the upper-section
    branch chain to waypoints at or above roughly that elevation — used
    when the player is already partway up the stairs (e.g. after an
    elevator hop) so ``plan_route`` does not send them back down to lower
    landings.

    ``branch_join_pos`` (optional) is the player's world position when
    rejoining the branch after vertical transport (same units).  After any
    floor trim, the branch suffix starts at the chain waypoint closest to
    this position among staircase and intermediate prims.  If the player is
    within ``_JOIN_AT_SECTION_ANCHOR_MAX_CM`` (3D, cm) of the section anchor,
    only that anchor is used — otherwise the anchor is ignored for nearest
    picking so it cannot skip corridor nodes like ``OP_2`` / ``OP_3`` when
    it only wins on vertical layout.
    When that first waypoint is not the staircase prim, the main ring segment
    is omitted so the path does not walk the concourse back to the lower
    landing first.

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

    # Seat path stays start-side-asymmetric for now: the seat itself is
    # the canonical exit (always inside, branch-chained), so an end-side
    # entrance has no meaning. Forward sanity unchanged.
    start_idx, entrance_pos = _pick_endpoint(
        ring, entrances, player_pos, end_idx, label="Start",
    )

    # For upper sections, optimise the ring exit by checking ±1 neighbours.
    # The initial exit is the ring waypoint nearest the staircase, but a
    # neighbour may give a shorter total (ring travel + walk to staircase).
    upper = section.upper()
    if upper in UPPER_SECTION_BRANCH:
        staircase_name = UPPER_SECTION_BRANCH[upper][0]
        staircase_pos = all_wps.get(staircase_name)
        if staircase_pos:
            best_end = end_idx
            best_total = (
                _ring_travel_distance(ring, start_idx, end_idx)
                + _dist_xz(ring[end_idx][1], staircase_pos)
            )
            for offset in (-1, 1):
                alt = (end_idx + offset) % len(ring)
                alt_total = (
                    _ring_travel_distance(ring, start_idx, alt)
                    + _dist_xz(ring[alt][1], staircase_pos)
                )
                if alt_total < best_total:
                    best_total = alt_total
                    best_end = alt
            if best_end != end_idx:
                print(
                    f"[waypoint_router] Optimised exit: '{ring[best_end][0]}' "
                    f"beats '{ring[end_idx][0]}' for approach from "
                    f"'{ring[start_idx][0]}'"
                )
                end_idx = best_end

    skip_ring = False
    branch_names_final: List[str] = []
    if upper in UPPER_SECTION_BRANCH:
        staircase_name = UPPER_SECTION_BRANCH[upper][0]
        branch_names_final = list(UPPER_SECTION_BRANCH[upper])
        if floor_hint_y is not None:
            branch_names_final = _filter_upper_branch_for_floor(
                branch_names_final, all_wps, float(floor_hint_y),
            )
        if branch_join_pos is not None and branch_names_final:
            branch_names_final = _suffix_upper_branch_from_join_pos(
                branch_names_final, all_wps, branch_join_pos,
            )
        if (
            branch_join_pos is not None
            and branch_names_final
            and branch_names_final[0] != staircase_name
        ):
            skip_ring = True
            print(
                "[waypoint_router] Mid-branch rejoin after vertical move: "
                f"skipping ring, branch starts at '{branch_names_final[0]}'"
            )

    via: List[Tuple[float, float, float]] = []

    # Prepend entrance waypoint when the player is outside.
    if entrance_pos is not None:
        via.append(entrance_pos)

    # Build ring portion of the path (skipped when rejoining above the staircase).
    if not skip_ring:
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
    if upper in UPPER_SECTION_BRANCH:
        for wp_name in branch_names_final:
            pos = all_wps.get(wp_name)
            if pos:
                via.append(pos)

    # Skip waypoints when the seat is closer than the ring entry point.
    # If the nearest ring waypoint is farther away than the seat itself,
    # joining the ring is a detour — go directly to the seat instead.
    if via and entrance_pos is None:
        dist_to_seat = _dist_xz(player_pos, seat_pos)
        dist_to_ring_entry = _dist_xz(player_pos, via[0])
        if dist_to_seat < dist_to_ring_entry:
            print(
                f"[waypoint_router] Seat ({dist_to_seat:.0f} cm) closer than "
                f"ring entry ({dist_to_ring_entry:.0f} cm), skipping waypoints"
            )
            return []

    if via:
        names = [_resolve_name(v) for v in via]
        print(f"[waypoint_router] Planned route via {len(via)} waypoints: {names}")

    return via
