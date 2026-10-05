"""NavMesh ↔ OSM bridge candidate selection."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Set, Tuple

from .geometry import xz_dist2
from .types import DEFAULT_ISLAND, Vec3

# Gate → street node jump. Longer means the gate does not touch the street.
_GATEWAY_MAX_BRIDGE_M = 30.0
# Off-network walking costs more than the same metres on a footway.
_GATEWAY_BRIDGE_WEIGHT = 1.5
# Off-mesh point this close to the plaza mesh steps straight onto it.
_DIRECT_BRIDGE_MAX_M = 15.0

GATEWAY_LABEL = "gateway:"
DIRECT_LABEL = "nm_direct"


class BridgesMixin:
    """Bridge candidates for NavMesh ↔ OSM handover.

    Flagged ``osm_gateway`` plaza nodes are the joins. Each is scored on
    the whole route: nodemap metres from the arena-ring-gated attach to the
    gate (indoor starts leave via an entrance, never through a wall) +
    weighted jump to its street node + street cost to the off-mesh point.
    Other islands (no gateways) fall back to the closest ``outside`` node,
    main entrances, then the nearest NavMesh point.
    """

    def _ranked_gateways(
        self,
        off_mesh: Vec3,
        on_mesh: Vec3,
        *,
        mode: str,
        is_stale: Optional[Callable[[], bool]] = None,
    ) -> List[Tuple[str, Vec3, str]]:
        """``(label, gate_pos, osm_node_id)`` best-first. Empty when unflagged."""
        try:
            from ..navigation_graph.graph_scan import iter_osm_gateway_nodes

            gates = iter_osm_gateway_nodes()
        except Exception:
            gates = []
        if not gates:
            return []
        street = self._osm.gateway_street_costs(off_mesh, gates, mode=mode)
        if not street or _stale(is_stale):
            return []
        usable = [
            (gid, gpos) for gid, gpos in gates
            if gid in street and street[gid][1] <= _GATEWAY_MAX_BRIDGE_M
        ]
        walks = self._gateway_walks(on_mesh, usable, mode=mode)
        scored: List[Tuple[float, str, Vec3, str, float, float, float]] = []
        for gid, gpos in usable:
            walk_m = walks.get(gid)
            if walk_m is None:
                continue
            nid, bridge_m, street_cost = street[gid]
            total = walk_m + bridge_m * _GATEWAY_BRIDGE_WEIGHT + street_cost
            scored.append((total, gid, gpos, nid, walk_m, bridge_m, street_cost))
        scored.sort(key=lambda t: t[0])
        if scored:
            best = scored[0]
            print(
                f"[route_composer] gateway={best[1]} total={best[0]:.0f} "
                f"walk={best[4]:.0f} bridge={best[5]:.0f} street={best[6]:.0f} "
                f"({len(scored)}/{len(gates)} usable)"
            )
        return [(f"{GATEWAY_LABEL}{gid}", gpos, nid) for _, gid, gpos, nid, *_ in scored]

    def _direct_bridge_point(
        self, off_mesh: Vec3, on_mesh: Vec3, *, island: str,
    ) -> Optional[Vec3]:
        """Nearest plaza NavMesh point when a short outdoor step reaches it.

        Both the street point and the on-mesh endpoint must be within
        ``_DIRECT_BRIDGE_MAX_M``. A city click that merely lands near the
        mesh edge is not a step-on — the walk across the venue belongs
        to a gateway.
        """
        nm_pt = self._nearest_navmesh_point(off_mesh)
        if nm_pt is None:
            return None
        limit2 = _DIRECT_BRIDGE_MAX_M * _DIRECT_BRIDGE_MAX_M
        if xz_dist2(nm_pt, off_mesh) > limit2 or xz_dist2(nm_pt, on_mesh) > limit2:
            return None
        if self._identify_island(nm_pt) not in (island, None):
            return None
        try:
            from ..navigation_graph.arena_rings import segment_stays_outdoor

            if not segment_stays_outdoor(off_mesh, nm_pt):
                return None
        except Exception:
            return None
        return nm_pt

    def _gateway_walks(
        self,
        on_mesh: Vec3,
        gates: List[Tuple[str, Vec3]],
        *,
        mode: str,
    ) -> Dict[str, float]:
        """Walk metres from ``on_mesh`` to each reachable gate.

        Nodemap first (same attach + graph as the drawn route); NavMesh
        path length only when the graph cannot attach ``on_mesh``.
        """
        walks = _nodemap_walks(on_mesh, [gid for gid, _ in gates], mode=mode)
        if walks is not None:
            return walks
        try:
            from ....scripts.navmesh_shortest_path import navmesh_path_length_m
        except Exception:
            return {}
        navmesh = self._active_navmesh()
        out: Dict[str, float] = {}
        for gid, gpos in gates:
            try:
                d = float(navmesh_path_length_m(on_mesh, gpos, navmesh_override=navmesh))
            except Exception:
                continue
            if d != float("inf"):
                out[gid] = d
        return out

    def _bridge_plan(
        self,
        off_mesh: Vec3,
        on_mesh: Vec3,
        *,
        island: str,
        mode: str,
        is_stale: Optional[Callable[[], bool]] = None,
    ) -> List[Tuple[str, Vec3, Optional[str]]]:
        """Direct step-on, else the single best gateway, else legacy."""
        out: List[Tuple[str, Vec3, Optional[str]]] = []
        if island == DEFAULT_ISLAND:
            direct = self._direct_bridge_point(off_mesh, on_mesh, island=island)
            if direct is not None:
                out.append((DIRECT_LABEL, direct, None))
            else:
                ranked = self._ranked_gateways(
                    off_mesh, on_mesh, mode=mode, is_stale=is_stale,
                )
                if ranked:
                    out.append(ranked[0])
        if out:
            return out
        for label, pt in self._candidate_bridges(
            off_mesh, island=island, start_pos=on_mesh,
        ):
            out.append((label, pt, None))
        return out

    def _candidate_bridges(
        self,
        outside_pos: Vec3,
        *,
        island: str,
        start_pos: Optional[Vec3] = None,
    ) -> List[Tuple[str, Vec3]]:
        """Legacy bridge candidates (best-first) when no gateway is flagged."""
        cands: List[Tuple[str, Vec3]] = []
        seen_pts: Set[Tuple[int, int, int]] = set()

        def _add(label: str, pt: Vec3, *, front: bool = False) -> None:
            key = (
                int(round(pt[0])),
                int(round(pt[1])),
                int(round(pt[2])),
            )
            if key in seen_pts:
                return
            seen_pts.add(key)
            if front:
                cands.insert(0, (label, pt))
            else:
                cands.append((label, pt))

        outside_ranked: List[Tuple[float, str, Vec3]] = []
        if island == DEFAULT_ISLAND:
            try:
                from ..navigation_graph.graph_scan import iter_outside_nodes

                outside_nodes = iter_outside_nodes()
            except Exception:
                outside_nodes = []
            for name, pos in outside_nodes:
                outside_ranked.append((xz_dist2(pos, outside_pos), name, pos))
            outside_ranked.sort(key=lambda t: t[0])
            for _, name, pos in outside_ranked:
                _add(f"outside:{name}", pos)

        if start_pos is not None and outside_ranked:
            zone = None
            try:
                from ..navigation_graph.arena_rings import player_zone

                zone = player_zone(start_pos)
            except Exception:
                zone = None
            # Already on the plaza and at least 1 m closer to the click
            # than any outside node — don't walk back to the door ring.
            if zone == "outside":
                start_d = xz_dist2(start_pos, outside_pos) ** 0.5
                best_d = outside_ranked[0][0] ** 0.5
                plaza_closer = (best_d - start_d) > 1.0
            else:
                plaza_closer = False
            if plaza_closer:
                start_nm = self._nearest_navmesh_point(start_pos)
                if start_nm is not None:
                    pt_island = self._identify_island(start_nm)
                    if pt_island == island or pt_island is None:
                        _add("nm_plaza_start", start_nm, front=True)

        entrances: List[Tuple[float, str, Vec3]] = []
        for item_island, name, epos in self._scan_entrances():
            if item_island != island:
                continue
            d2 = xz_dist2(epos, outside_pos)
            entrances.append((d2, name, epos))
        entrances.sort(key=lambda t: t[0])
        for _, name, epos in entrances:
            _add(f"entrance:{name}", epos)

        nm_pt = self._nearest_navmesh_point(outside_pos)
        if nm_pt is not None:
            pt_island = self._identify_island(nm_pt)
            if pt_island == island or pt_island is None:
                _add("nm_closest", nm_pt)

        return cands


def _stale(is_stale: Optional[Callable[[], bool]]) -> bool:
    if is_stale is None:
        return False
    try:
        return bool(is_stale())
    except Exception:
        return False


def _nodemap_walks(
    on_mesh: Vec3, gate_ids: List[str], *, mode: str,
) -> Optional[Dict[str, float]]:
    """Nodemap metres from the zone-gated attach at ``on_mesh`` to each gate.

    ``None`` when the graph or attach is unavailable (caller falls back to
    NavMesh path length).
    """
    try:
        from ..navigation_graph.loader import load_navigation_graph
        from ..navigation_graph.nodemap_attach import attach_start
        from ..navigation_graph.planner import costs_to_targets

        g = load_navigation_graph()
        if g is None:
            return None
        starts = attach_start(on_mesh, g)
        if not starts:
            return None
        return costs_to_targets(
            g, list(starts), gate_ids, wheelchair=(mode == "wheelchair"),
        )
    except Exception as exc:
        print(f"[route_composer] gateway nodemap walk failed: {exc}")
        return None


def follows_nodemap(label: str) -> bool:
    """Walk the plaza graph to this bridge (not a raw NavMesh chord)."""
    return label.startswith(("outside:", "entrance:", GATEWAY_LABEL))


__all__ = ["BridgesMixin", "DIRECT_LABEL", "GATEWAY_LABEL", "follows_nodemap"]
