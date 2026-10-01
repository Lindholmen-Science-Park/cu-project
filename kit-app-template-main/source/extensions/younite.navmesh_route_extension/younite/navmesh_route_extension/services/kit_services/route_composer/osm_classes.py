"""Recover OSM edge classes after polyline stitch / trim."""
from __future__ import annotations

from typing import List, Optional

from .geometry import (
    dedupe_close,
    drop_immediate_backtrack,
    trim_leading_backtrack,
    trim_trailing_backtrack,
    xz_dist2,
)
from .types import ComposedLeg, Vec3

# XZ tolerance (m²) for matching a stitched-polyline point back to the
# raw OSM path to recover its edge class. 0.25 m matches the dedupe_close
# floor — below that threshold dedupe would have collapsed the points.
_OSM_CLASS_MATCH_TOL2 = 0.25 * 0.25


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


def stitch_osm_leg(
    raw_pts: List[Vec3],
    raw_classes: List[str],
    head: Vec3,
    tail: Vec3,
    *,
    trim: str,
    trim_gate: bool = True,
) -> Optional[ComposedLeg]:
    """Bookend a Dijkstra polyline and tag synthetic ends as ``bridge``.

    ``trim="trailing"`` is city → outside node. ``trim="leading"`` is
    outside node → city. ``trim_gate=False`` keeps the gate-side OSM node
    (a scored gateway street node) so the jump stays the short one.
    ``None`` when the stitched leg has no segment.
    """
    if trim == "trailing":
        trimmed = (
            trim_trailing_backtrack(raw_pts, tail) if trim_gate else list(raw_pts)
        )
    elif trim == "leading":
        trimmed = (
            trim_leading_backtrack(raw_pts, tail) if trim_gate else list(raw_pts)
        )
    else:
        raise ValueError(f"unknown OSM trim {trim!r}")
    stitched = dedupe_close([head] + list(trimmed) + [tail])
    if trim == "trailing":
        # Head is the live player. Drop a 1–2 node hook back toward the
        # previous snap so resume continues toward ``tail``. Not on
        # ``leading`` — there the head is the NavMesh gate, and dropping
        # nodes would stretch the bridge across the building.
        stitched = drop_immediate_backtrack(stitched, tail)
        stitched = dedupe_close(stitched)
    if len(stitched) < 2:
        return None
    return ComposedLeg(
        "osm", None, stitched, osm_leg_classes(stitched, raw_pts, raw_classes),
    )


__all__ = ["osm_leg_classes", "match_osm_index", "stitch_osm_leg"]
