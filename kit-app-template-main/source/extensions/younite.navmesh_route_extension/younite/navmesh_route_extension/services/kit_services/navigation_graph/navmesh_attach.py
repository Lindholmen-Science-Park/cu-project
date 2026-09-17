"""NavMesh-validated attachment to navigation-graph nodes."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from .loader import NavGraph, Point, dist_xz
from .schema import CORRIDOR_KINDS, OUTSIDE_KINDS
from .spatial_index import is_near_bowl_graph, nearest_nodes

_START_CANDIDATES = 8
_MAX_NAVMESH_QUERIES = 6
_WALL_CHECK_RATIO = 6.0
_SKIP_THRESHOLD_M = 2.0
_OUTSIDE_BOWL_PROXIMITY_M = 15.0
_RING_KINDS = frozenset({"corridor"})


def is_outside_arena_bowl(pos: Point) -> bool:
    """True when the player is not on bowl seating / pitch.

    Uses arena rings when loaded (plaza + concourse/foyer). Falls back to
    15 m XZ proximity to a bowl graph node if rings are missing.
    """
    try:
        from .arena_rings import is_bowl_or_seating_zone

        seated = is_bowl_or_seating_zone(pos)
        if seated is not None:
            return not seated
    except Exception:
        pass
    try:
        return not is_near_bowl_graph(pos, max_dist_m=_OUTSIDE_BOWL_PROXIMITY_M)
    except Exception:
        return True


def start_kind_filter(outside_bowl: bool) -> Optional[Set[str]]:
    """Kinds allowed when picking a start node."""
    if outside_bowl:
        return set(CORRIDOR_KINDS) | set(OUTSIDE_KINDS) | {"stair", "transfer"}
    return None


def _navmesh_walk_len(a: Point, b: Point) -> Optional[float]:
    from ..route_measure.graph_navmesh_probe import navmesh_walk_len_m

    return navmesh_walk_len_m(a, b)


def _node_point(g: NavGraph, nid: str) -> Optional[Point]:
    pt = g.node_pos(nid)
    if pt is None:
        return None
    return (float(pt[0]), float(pt[1]), float(pt[2]))


def _is_past_entrance(
    anchor_pos: Point,
    ent_pos: Point,
    ring_join_pos: Point,
) -> bool:
    """True when ``anchor_pos`` has crossed ``ent_pos`` toward the ring."""
    dx = ring_join_pos[0] - ent_pos[0]
    dz = ring_join_pos[2] - ent_pos[2]
    px = anchor_pos[0] - ent_pos[0]
    pz = anchor_pos[2] - ent_pos[2]
    return (dx * px + dz * pz) > 0.0


def _nearest_ring_by_navmesh(
    g: NavGraph,
    pos: Point,
    *,
    limit: int = _START_CANDIDATES,
) -> Tuple[Optional[str], float]:
    """Shortest NavMesh walk from ``pos`` to a pure ring (``corridor``) node."""
    raw = nearest_nodes(
        pos,
        g,
        kinds=set(_RING_KINDS),
        max_dist_m=150.0,
        limit=limit,
    )
    if not raw:
        return None, float("inf")

    best_id: Optional[str] = None
    best_nm = float("inf")
    queries = 0
    for nid, xz_d, _node in raw:
        if queries >= _MAX_NAVMESH_QUERIES:
            break
        npt = _node_point(g, nid)
        if npt is None:
            continue
        queries += 1
        nm = _navmesh_walk_len(pos, npt)
        if nm is None:
            continue
        if xz_d < _SKIP_THRESHOLD_M or (xz_d > 0 and nm / xz_d <= _WALL_CHECK_RATIO):
            if nm < best_nm:
                best_nm = nm
                best_id = nid
    if best_id is not None:
        return best_id, best_nm
    # NavMesh unavailable — fall back to nearest XZ ring node.
    return raw[0][0], float(raw[0][1])


def _nearest_outside_by_navmesh(
    g: NavGraph,
    pos: Point,
    *,
    limit: int = _START_CANDIDATES,
) -> List[Tuple[str, float]]:
    """Rank outdoor ``outside`` nodes by NavMesh walk (exterior approach)."""
    raw = nearest_nodes(
        pos,
        g,
        kinds=set(OUTSIDE_KINDS),
        max_dist_m=200.0,
        limit=limit,
    )
    if not raw:
        return []
    ranked = rank_nodes_by_navmesh(pos, g, raw)
    if ranked:
        return ranked
    return [(raw[0][0], float(raw[0][1]))]


def _nearest_main_entrance_by_navmesh(
    g: NavGraph,
    pos: Point,
) -> Tuple[Optional[str], float, Optional[Point]]:
    """Nearest ``main_entrance`` node by NavMesh walk (outdoor approach)."""
    from .graph_scan import iter_main_entrances

    entrances = iter_main_entrances(g)
    if not entrances:
        return None, float("inf"), None

    best_id: Optional[str] = None
    best_nm = float("inf")
    best_pos: Optional[Point] = None
    for nid, epos in entrances:
        nm = _navmesh_walk_len(pos, epos)
        if nm is None:
            xz = dist_xz(pos, epos)
            if xz < best_nm:
                best_nm = xz
                best_id = nid
                best_pos = epos
            continue
        if nm < best_nm:
            best_nm = nm
            best_id = nid
            best_pos = epos
    return best_id, best_nm, best_pos


def resolve_outside_start_attach(
    pos: Point,
    g: NavGraph,
    *,
    limit: int = _START_CANDIDATES,
) -> List[Tuple[str, float]]:
    """Pick start node for outdoor / foyer players.

  1. Nearest ``outside`` node when it beats ring/entrance NavMesh distance
     (player on the exterior walkway network).
    2. Else legacy entrance-vs-ring decision (foyer / just inside doors).
    """
    outside_ranked = _nearest_outside_by_navmesh(g, pos, limit=limit)
    ring_id, nm_ring = _nearest_ring_by_navmesh(g, pos, limit=limit)
    ent_id, nm_ent, ent_pos = _nearest_main_entrance_by_navmesh(g, pos)

    if outside_ranked:
        out_id, nm_out = outside_ranked[0]
        best_indoor = min(
            nm for nm in (nm_ring, nm_ent) if nm < float("inf")
        ) if (nm_ring < float("inf") or nm_ent < float("inf")) else float("inf")
        if nm_out <= best_indoor * 1.08:
            print(
                f"[nav_graph] Outside start: walkway '{out_id}' "
                f"({nm_out:.1f} m NavMesh) beats indoor "
                f"(ring={nm_ring:.1f} entrance={nm_ent:.1f})"
            )
            return outside_ranked[:limit]

    if ent_id and ent_pos and ring_id:
        ring_pos = _node_point(g, ring_id)
        if ring_pos and nm_ent < nm_ring:
            if not _is_past_entrance(pos, ent_pos, ring_pos):
                print(
                    f"[nav_graph] Outside start: entrance '{ent_id}' "
                    f"({nm_ent:.1f} m NavMesh) beats ring '{ring_id}' "
                    f"({nm_ring:.1f} m) — route via main entrance first"
                )
                return [(ent_id, nm_ent)]
            print(
                f"[nav_graph] Outside start: past entrance '{ent_id}' — "
                f"using ring '{ring_id}' instead"
            )
        elif ent_id and ring_id:
            print(
                f"[nav_graph] Outside start: ring '{ring_id}' "
                f"({nm_ring:.1f} m) closer than entrance '{ent_id}' "
                f"({nm_ent:.1f} m)"
            )

    kinds = start_kind_filter(True)
    return resolve_attach_nodes(
        pos,
        g,
        prefer_section="",
        kinds=kinds,
        limit=limit,
        validate_navmesh=True,
    )


def rank_nodes_by_navmesh(
    pos: Point,
    g: NavGraph,
    candidates: List[Tuple[str, float, Dict[str, Any]]],
) -> List[Tuple[str, float]]:
    """Return node ids sorted by NavMesh walk distance; drop through-wall XZ snaps."""
    if not candidates:
        return []

    validated: List[Tuple[str, float]] = []
    fallback: List[Tuple[str, float]] = []
    queries = 0
    skipped_wall: List[str] = []

    for nid, xz_d, _node in candidates:
        npt = _node_point(g, nid)
        if npt is None:
            continue
        if queries >= _MAX_NAVMESH_QUERIES:
            fallback.append((nid, xz_d))
            continue
        queries += 1
        nm = _navmesh_walk_len(pos, npt)
        if nm is None:
            fallback.append((nid, xz_d))
            continue
        if xz_d < _SKIP_THRESHOLD_M or (xz_d > 0 and nm / xz_d <= _WALL_CHECK_RATIO):
            validated.append((nid, nm))
        else:
            skipped_wall.append(nid)

    if skipped_wall:
        sample = ", ".join(skipped_wall[:4])
        extra = f" +{len(skipped_wall) - 4} more" if len(skipped_wall) > 4 else ""
        print(
            f"[nav_graph] attach: skipped {len(skipped_wall)} through-wall "
            f"candidate(s): {sample}{extra}"
        )

    if validated:
        validated.sort(key=lambda x: x[1])
        return validated
    fallback.sort(key=lambda x: x[1])
    return fallback


def resolve_attach_nodes(
    pos: Point,
    g: NavGraph,
    *,
    prefer_section: str = "",
    kinds: Optional[Set[str]] = None,
    max_dist_m: float = 120.0,
    limit: int = _START_CANDIDATES,
    validate_navmesh: bool = False,
) -> List[Tuple[str, float]]:
    """XZ-shortlist graph nodes near ``pos``.

    Set ``validate_navmesh=True`` for start attach (filters through-wall XZ
    snaps).  Goal attach can stay XZ-only for speed.
    """
    raw = nearest_nodes(
        pos,
        g,
        kinds=kinds,
        prefer_section=prefer_section or None,
        max_dist_m=max_dist_m,
        limit=limit,
    )
    if not raw:
        return []
    if not validate_navmesh:
        return [(nid, float(d)) for nid, d, _node in raw]
    return rank_nodes_by_navmesh(pos, g, raw)
