"""Recover OSM edge classes after polyline stitch / trim."""
from __future__ import annotations

from typing import List, Optional

from .geometry import xz_dist2
from .types import Vec3

# XZ tolerance (cm²) for matching a stitched-polyline point back to the
# raw OSM path to recover its edge class. 25 cm matches the dedupe_close
# floor — below that threshold dedupe would have collapsed the points.
_OSM_CLASS_MATCH_TOL2 = 25.0 * 25.0


def match_osm_index(p: Vec3, raw: List[Vec3]) -> Optional[int]:
    """Return the index of ``p`` in ``raw`` by XZ closeness, or None."""
    best_i = None
    best_d = _OSM_CLASS_MATCH_TOL2
    for i, q in enumerate(raw):
        d = xz_dist2(p, q)
        if d < best_d:
            best_d = d
            best_i = i
    return best_i


def osm_leg_classes(
    stitched: List[Vec3],
    raw_osm_pts: List[Vec3],
    raw_osm_classes: List[str],
) -> List[str]:
    """Return a class string for every segment in ``stitched``.

    Padding + trim + dedupe can insert synthetic endpoints (bridge /
    start / end) and drop interior ones; we recover each segment's
    class by looking its endpoints up in the original Dijkstra output.
    Synthetic edges — where either endpoint fails to match a raw OSM
    node — are tagged ``"bridge"`` so consumers can style the handover
    specially.
    """
    if len(stitched) < 2:
        return []
    out: List[str] = []
    for a, b in zip(stitched, stitched[1:]):
        ia = match_osm_index(a, raw_osm_pts)
        ib = match_osm_index(b, raw_osm_pts)
        if ia is not None and ib is not None and ib == ia + 1 and ia < len(raw_osm_classes):
            out.append(raw_osm_classes[ia])
        else:
            out.append("bridge")
    return out


__all__ = ["osm_leg_classes", "match_osm_index"]
