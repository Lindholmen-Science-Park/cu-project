"""NavMesh ↔ OSM bridge candidate selection."""
from __future__ import annotations

from typing import List, Optional, Set, Tuple

from .geometry import xz_dist2
from .types import DEFAULT_ISLAND, Vec3


class BridgesMixin:
    """Bridge candidates for NavMesh ↔ OSM handover.

    The handover is the closest ``outside`` nodemap node (plaza
    ``scandinavium_outside_*``) to the off-mesh point. Main entrances
    are only a fallback when every outside node fails. A plaza start
    that is already closer to the city click than those nodes bridges
    from the player instead of walking back to the doors.
    """

    def _candidate_bridges(
        self,
        outside_pos: Vec3,
        *,
        island: str,
        start_pos: Optional[Vec3] = None,
    ) -> List[Tuple[str, Vec3]]:
        """Bridge candidates (best-first) for NavMesh↔OSM handover."""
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


__all__ = ["BridgesMixin"]
