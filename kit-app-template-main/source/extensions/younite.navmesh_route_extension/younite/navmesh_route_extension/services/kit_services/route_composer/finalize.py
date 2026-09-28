"""Stitch composed legs into a flat polyline + segment metadata."""
from __future__ import annotations

from typing import List, Optional

from .types import (
    NAVMESH_SEGMENT_SPEED,
    OSM_SEGMENT_SPEED,
    SHORTCUT_SEGMENT_SPEED,
    ComposedLeg,
    ComposedRoute,
    Vec3,
)


def finalize_route(
    legs: List[ComposedLeg],
    start_island: Optional[str],
    end_island: Optional[str],
) -> ComposedRoute:
    """Concatenate leg polylines and build speed / class arrays."""
    polyline: List[Vec3] = []
    speeds: List[float] = []
    classes: List[str] = []
    prev_leg_kind: Optional[str] = None
    # Leaving the arena for the street (NavMesh before the OSM leg) stays
    # at street pace so the walk out to the plaza does not crawl. Once the
    # route has entered OSM and comes back onto the nodemap, those later
    # NavMesh legs are a normal indoor walk. Pure indoor routes stay at 1×.
    has_osm = any(leg.kind == "osm" and leg.points for leg in legs)
    seen_osm = False
    for i, leg in enumerate(legs):
        pts = leg.points
        if not pts:
            continue
        if i == 0:
            polyline.extend(pts)
        else:
            # Drop the shared boundary vertex between legs.
            polyline.extend(pts[1:])
        seg_count = max(0, len(pts) - 1)
        if leg.kind == "osm":
            speed = OSM_SEGMENT_SPEED
            seen_osm = True
        elif leg.kind == "navmesh" and has_osm and not seen_osm:
            speed = OSM_SEGMENT_SPEED
        elif leg.kind == "shortcut":
            speed = SHORTCUT_SEGMENT_SPEED
        else:
            speed = NAVMESH_SEGMENT_SPEED
        leg_speeds = [speed] * seg_count

        # Per-segment class. NavMesh legs emit a flat ``"navmesh"``
        # for every segment; OSM legs bring their own edge_classes
        # list (built in ``osm_leg_classes``). Cross-leg handover
        # segment (the first segment of a non-first leg) is the
        # one where the polyline crosses kinds — mark it ``"bridge"``
        # so listeners can fire transition affordances.
        leg_classes: List[str]
        if leg.kind == "navmesh":
            leg_classes = ["navmesh"] * seg_count
        elif leg.kind == "shortcut":
            leg_classes = ["shortcut"] * seg_count
        else:
            leg_classes = list(leg.edge_classes)[:seg_count]
            if len(leg_classes) < seg_count:
                leg_classes.extend(
                    ["bridge"] * (seg_count - len(leg_classes))
                )
        if i > 0 and prev_leg_kind != leg.kind and leg_classes:
            leg_classes[0] = "bridge"
        speeds.extend(leg_speeds)
        classes.extend(leg_classes)
        prev_leg_kind = leg.kind

    # Defensive: if lengths desync (empty legs, one-point legs),
    # drop the speed table — the auto-mover then defaults to 1.0.
    expected_segs = max(0, len(polyline) - 1)
    if len(speeds) != expected_segs:
        speeds = []
    if len(classes) != expected_segs:
        # Fall back to a best-effort kind tag per segment; consumers
        # that need a perfectly-aligned table degrade gracefully.
        classes = []

    return ComposedRoute(
        legs=legs,
        polyline=polyline,
        segment_speeds=speeds,
        segment_classes=classes,
        start_island=start_island,
        end_island=end_island,
    )


__all__ = ["finalize_route"]
