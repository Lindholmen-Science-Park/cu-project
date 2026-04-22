"""
Route composer — unified A → B walkable path planning.

Public surface (re-exported from submodules):

* :class:`RouteComposer` — orchestrates the compose() flow
* :class:`ComposedLeg`, :class:`ComposedRoute` — result data types
* :func:`set_route_composer` / :func:`get_route_composer` — cross-
  extension singleton access for the composer
* :func:`set_route_service` / :func:`get_route_service` — same, for
  the ``NavMeshRouteService`` preset installer

Internal layout:

* ``types`` — dataclasses + tunables (speeds, tolerances)
* ``geometry`` — pure polyline / sampling helpers
* ``composer`` — the :class:`RouteComposer` class body
* ``registry`` — singleton accessors
"""
from __future__ import annotations

from .composer import RouteComposer
from .registry import (
    get_route_composer,
    get_route_service,
    set_route_composer,
    set_route_service,
)
from .types import (
    DEFAULT_ISLAND,
    DEFAULT_WALK_SPEED_M_PER_S,
    NAVMESH_SEGMENT_SPEED,
    NAVMESH_TOLERANCE_CM,
    OSM_SEGMENT_SPEED,
    ComposedLeg,
    ComposedRoute,
)


__all__ = [
    "ComposedLeg",
    "ComposedRoute",
    "RouteComposer",
    "NAVMESH_TOLERANCE_CM",
    "DEFAULT_ISLAND",
    "OSM_SEGMENT_SPEED",
    "NAVMESH_SEGMENT_SPEED",
    "DEFAULT_WALK_SPEED_M_PER_S",
    "set_route_composer",
    "get_route_composer",
    "set_route_service",
    "get_route_service",
]
