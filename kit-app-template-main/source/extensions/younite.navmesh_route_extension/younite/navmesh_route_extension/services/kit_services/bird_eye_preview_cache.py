"""Last finished bird-eye seat preview, for a matching first-person commit.

Overview and first person both build the route in ``RouteInstance._compute_path``
(graph stitch, straight graph edges, OSM bridge). When the commit asks for
that same seat, start, and mesh mode, first person draws the preview polyline
instead of planning it again.

A new preview replaces this. Clearing the dashed overlay does not: Start
navigation sends ``birdEyeRouteClear`` immediately before the commit.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .route_measure.types import RouteMeasure

Point = Tuple[float, float, float]

# Same world positions. Larger than float noise, smaller than a step.
_MATCH_M = 0.05


@dataclass
class SeatPreview:
    seat_id: str
    mode: Optional[str]
    start: Point
    end: Point
    points: List[Point]
    segment_speeds: List[float]
    segment_classes: List[str]
    navmesh_area: str
    measure: Optional[RouteMeasure]
    via_points: List[Point]
    corridor_section: Optional[str]


_pending: Optional[dict] = None
_ready: Optional[SeatPreview] = None


def clear() -> None:
    """Drop the preview. Used when a different bird-eye route is requested."""
    global _pending, _ready
    _pending = None
    _ready = None


def begin_seat(seat_id: str, start: Point, end: Point) -> None:
    """Arm a seat preview. The polyline arrives with the bird-eye waypoints."""
    global _pending, _ready
    _ready = None
    _pending = {
        "seat_id": str(seat_id),
        "start": (float(start[0]), float(start[1]), float(start[2])),
        "end": (float(end[0]), float(end[1]), float(end[2])),
    }


def publish(route, mode: Optional[str], measure: Optional[RouteMeasure]) -> None:
    """Store the polyline ``route`` just finished, if a seat preview is armed."""
    global _ready
    if _pending is None or route is None:
        return
    try:
        pts = list(route.get_last_path_points() or [])
    except Exception:
        return
    if len(pts) < 2:
        return
    n_seg = len(pts) - 1
    speeds = list(getattr(route, "_last_segment_speeds", []) or [])
    classes = list(getattr(route, "_last_segment_classes", []) or [])
    if len(speeds) != n_seg:
        speeds = []
    if len(classes) != n_seg:
        classes = []
    cfg = getattr(route, "_cfg", None)
    vias = list(getattr(cfg, "via_points", None) or []) if cfg is not None else []
    section = getattr(cfg, "corridor_section", None) if cfg is not None else None
    _ready = SeatPreview(
        seat_id=str(_pending["seat_id"]),
        mode=mode,
        start=_pending["start"],
        end=_pending["end"],
        points=[(float(p[0]), float(p[1]), float(p[2])) for p in pts],
        segment_speeds=speeds,
        segment_classes=classes,
        navmesh_area=str(getattr(route, "_navmesh_area_label", "") or ""),
        measure=measure,
        via_points=[(float(p[0]), float(p[1]), float(p[2])) for p in vias],
        corridor_section=str(section).strip() or None if section else None,
    )


def take_if_same(
    *,
    seat_id: str,
    start: Point,
    end: Point,
    mode: Optional[str],
    swapped: bool,
) -> Optional[SeatPreview]:
    """Return a copy when this commit is the preview. Swap and mode changes miss."""
    if swapped or _ready is None:
        return None
    if _ready.seat_id != str(seat_id):
        return None
    if (_ready.mode or "") != (mode or ""):
        return None
    if not _near(_ready.start, start) or not _near(_ready.end, end):
        return None
    return SeatPreview(
        seat_id=_ready.seat_id,
        mode=_ready.mode,
        start=_ready.start,
        end=_ready.end,
        points=list(_ready.points),
        segment_speeds=list(_ready.segment_speeds),
        segment_classes=list(_ready.segment_classes),
        navmesh_area=_ready.navmesh_area,
        measure=_ready.measure,
        via_points=list(_ready.via_points),
        corridor_section=_ready.corridor_section,
    )


def _near(a: Point, b: Point) -> bool:
    return (
        abs(float(a[0]) - float(b[0])) <= _MATCH_M
        and abs(float(a[1]) - float(b[1])) <= _MATCH_M
        and abs(float(a[2]) - float(b[2])) <= _MATCH_M
    )
