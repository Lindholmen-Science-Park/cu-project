"""
OSM leg planner — wraps :class:`OsmGraphService` for the composer.

Split out of :mod:`composer` so the composer file stays focused on the
A→B orchestration. Owns the cached ``OsmGraphService`` instance and
the ``/World/OSM_Roads`` translate offset (both reused across calls
to avoid reloading the city graph for every route compute).

Usage from inside the composer:

    self._osm = OsmLegPlanner(forward_bias_cm=500.0)
    osm_pts = self._osm.plan(start_world, end_world, ctx.is_stale)

Returns a list of world-space polyline vertices, or ``None`` on any
failure (graph unavailable, endpoints in disconnected sub-components,
stale cancellation).
"""
from __future__ import annotations

from typing import Callable, List, Optional

from .types import Vec3


class OsmLegPlanner:
    """Plan a single OSM leg between two world positions.

    Holds a singleton ``OsmGraphService`` instance + cached offset so
    the city graph is loaded once per process (the graph is large and
    the load is non-trivial).

    The forward-bias probe (``forward_bias_cm``) compensates for the
    ``nearest_node`` snap landing slightly behind the bridge relative
    to the destination — without the bias Dijkstra retraces a segment
    before turning forward, which shows as a 180° hook in the
    composed polyline.
    """

    def __init__(self, *, forward_bias_cm: float = 500.0):
        self._forward_bias_cm = float(forward_bias_cm)
        self._graph = None
        self._offset: Optional[Vec3] = None

    # ────────────────────────────────────────────────────────────
    # Lazy graph + offset accessors
    # ────────────────────────────────────────────────────────────

    def _ensure_graph(self):
        if self._graph is not None and getattr(self._graph, "is_loaded", False):
            return self._graph
        try:
            from younite.osm_navigation_extension.osm_graph_service import (
                OsmGraphService,
            )

            if self._graph is None:
                self._graph = OsmGraphService()
            self._graph.load()
            return self._graph if self._graph.is_loaded else None
        except Exception as exc:
            print(f"[route_composer.osm] graph load failed: {exc}")
            return None

    def _osm_roads_offset(self) -> Vec3:
        if self._offset is not None:
            return self._offset
        try:
            import omni.usd
            from pxr import UsdGeom

            stage = omni.usd.get_context().get_stage()
            if stage is not None:
                prim = stage.GetPrimAtPath("/World/OSM_Roads")
                if prim and prim.IsValid():
                    xform = UsdGeom.Xformable(prim)
                    for op in xform.GetOrderedXformOps():
                        if op.GetOpName() == "xformOp:translate":
                            t = op.Get()
                            self._offset = (
                                float(t[0]),
                                float(t[1]),
                                float(t[2]),
                            )
                            return self._offset
        except Exception:
            pass
        self._offset = (0.0, 0.0, 0.0)
        return self._offset

    # ────────────────────────────────────────────────────────────
    # Public planning entry point
    # ────────────────────────────────────────────────────────────

    def plan(
        self,
        start: Vec3,
        end: Vec3,
        is_stale: Optional[Callable[[], bool]] = None,
    ) -> Optional[List[Vec3]]:
        """Plan an OSM polyline from ``start`` to ``end`` in world space.

        ``is_stale`` is checked before the (potentially slow) Dijkstra
        run — used by the player-route threading wrapper to bail out
        when a newer click has arrived.
        """
        if is_stale is not None:
            try:
                if is_stale():
                    return None
            except Exception:
                pass

        graph = self._ensure_graph()
        if graph is None:
            return None
        ox, _, oz = self._osm_roads_offset()
        try:
            # Bias BOTH endpoint probes inward along the start→end
            # axis so `nearest_node` picks OSM nodes on the "forward"
            # side of each terminal. Mirror application avoids the
            # backtrack hook at either the navmesh→OSM or OSM→navmesh
            # handover.
            dx = end[0] - start[0]
            dz = end[2] - start[2]
            dist_se = (dx * dx + dz * dz) ** 0.5
            if dist_se > self._forward_bias_cm * 2.0:
                ux = dx / dist_se
                uz = dz / dist_se
                bias = self._forward_bias_cm
                sx = start[0] + ux * bias
                sz = start[2] + uz * bias
                ex = end[0] - ux * bias
                ez = end[2] - uz * bias
            else:
                # Endpoints are too close to bias — use them as-is.
                sx, sz = start[0], start[2]
                ex, ez = end[0], end[2]
            sid = graph.nearest_node(sx - ox, sz - oz)
            eid = graph.nearest_node(ex - ox, ez - oz)
            if not sid or not eid:
                return None
            path_ids, dist_cm = graph.shortest_path(sid, eid)
            # No component-fallback. The OSM data contains small,
            # isolated sub-graphs (e.g. a parking lot loop disconnected
            # from the main road network); if either endpoint falls
            # closest to one of those, an honest "no route" is the
            # right answer.
            if not path_ids or dist_cm <= 0.0:
                return None
            coords = graph.path_to_coords(path_ids)
            if not coords:
                return None
            return [
                (float(x + ox), float(y), float(z + oz))
                for (x, y, z) in coords
            ]
        except Exception as exc:
            print(f"[route_composer.osm] plan failed: {exc}")
            return None


__all__ = ["OsmLegPlanner"]
