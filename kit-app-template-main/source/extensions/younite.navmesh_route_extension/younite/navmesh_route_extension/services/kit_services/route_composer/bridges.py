"""NavMesh ↔ OSM bridge candidate selection."""
from __future__ import annotations

from typing import List, Optional, Set, Tuple

from .geometry import xz_dist2
from .types import Vec3


class BridgesMixin:
    """Bridge candidates for NavMesh ↔ OSM handover."""

    # When the player's NavMesh start position is at least this far (XZ,
    # cm) from every island entrance, we treat them as "outdoor city
    # walker" and prefer a direct NavMesh→OSM bridge near them over the
    # entrance handover.
    _OUTDOOR_BRIDGE_DIST_CM = 3000.0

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

        def _add(label: str, pt: Vec3) -> None:
            key = (
                int(round(pt[0])),
                int(round(pt[1])),
                int(round(pt[2])),
            )
            if key in seen_pts:
                return
            seen_pts.add(key)
            cands.append((label, pt))

        if start_pos is not None:
            nearest_ent = self._nearest_entrance(start_pos, island=island)
            outdoor = nearest_ent is None
            if nearest_ent is not None:
                _, _, ent_pos = nearest_ent
                if xz_dist2(ent_pos, start_pos) > (
                    self._OUTDOOR_BRIDGE_DIST_CM * self._OUTDOOR_BRIDGE_DIST_CM
                ):
                    outdoor = True
            if outdoor:
                start_nm = self._nearest_navmesh_point(start_pos)
                if start_nm is not None:
                    pt_island = self._identify_island(start_nm)
                    if pt_island == island or pt_island is None:
                        _add("nm_closest_start", start_nm)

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
