"""OSM graph routing and terrain height for transit vehicle blends."""

from __future__ import annotations

import math
import os
from typing import Any, Dict, List, Optional, Tuple

from .math_utils import polyline_cumulative_len


class TransitOsmMixin:
    """OSM graph load, spatial index, and polyline construction."""

    def _invalidate_osm_spatial_index(self) -> None:
        self._osm_spatial_by_mode = {}
        self._osm_spatial_key_by_mode = {}

    def _transit_osm_routing_enabled(self) -> bool:
        raw = (os.environ.get("TRANSIT_LIVE_OSM_ROUTE_BETWEEN_UPDATES") or "1").strip().lower()
        return raw not in ("0", "false", "no", "off")

    def _transit_osm_route_mode(self) -> str:
        m = (os.environ.get("TRANSIT_LIVE_OSM_ROUTE_MODE") or "car").strip().lower()
        if m not in ("walking", "wheelchair", "car", "tram", "train"):
            return "car"
        return m

    def _transit_osm_route_mode_for_vehicle(self, is_tram: bool) -> str:
        if not is_tram:
            return self._transit_osm_route_mode()
        raw = (os.environ.get("TRANSIT_LIVE_OSM_ROUTE_MODE_TRAM") or "tram").strip().lower()
        if raw in ("walking", "wheelchair", "car", "tram", "train"):
            return raw
        return "tram"

    def _osm_route_max_per_poll(self) -> int:
        raw = os.environ.get("TRANSIT_LIVE_OSM_ROUTE_MAX_PER_POLL", "").strip()
        if raw:
            return max(0, int(raw))
        return 24

    def _osm_main_component_only(self) -> bool:
        raw = (os.environ.get("TRANSIT_LIVE_OSM_MAIN_COMPONENT_ONLY") or "1").strip().lower()
        return raw not in ("0", "false", "no", "off")

    def _ensure_osm_graph(self) -> bool:
        if self._osm_graph is not None and bool(getattr(self._osm_graph, "is_loaded", False)):
            return True
        if self._osm_graph_load_failed:
            return False
        try:
            from younite.osm_navigation_extension.osm_graph_service import OsmGraphService

            g = OsmGraphService()
            gp = os.environ.get("TRANSIT_LIVE_OSM_GRAPH_PATH", "").strip()
            if not g.load(gp or None):
                self._osm_graph_load_failed = True
                self._invalidate_osm_spatial_index()
                print(
                    "[transit_live] OSM graph not found or invalid — "
                    "using straight blends (see gothenburg_graph.json / TRANSIT_LIVE_OSM_GRAPH_PATH)."
                )
                return False
            self._osm_graph = g
            self._invalidate_osm_spatial_index()
            self._build_osm_spatial_index()
            print("[transit_live] OSM graph loaded for road-following blends (+ spatial index)")
            return True
        except Exception as e:
            self._osm_graph_load_failed = True
            self._invalidate_osm_spatial_index()
            print(f"[transit_live] OSM graph unavailable ({e}) — straight blends")
            return False

    def _build_osm_spatial_index(self, mode: Optional[str] = None) -> None:
        if not self._osm_graph or not getattr(self._osm_graph, "is_loaded", False):
            return
        if mode is None:
            mode = self._transit_osm_route_mode()
        g = self._osm_graph
        valid = getattr(g, "_valid_nodes_by_mode", {}).get(mode) or set()
        nodes: Dict[str, Any] = getattr(g, "_nodes", {}) or {}
        try:
            cell = float(os.environ.get("TRANSIT_LIVE_OSM_GRID_CELL_CM", "").strip() or "30000")
        except (TypeError, ValueError):
            cell = 30_000.0
        self._osm_grid_cell_cm = max(8000.0, min(cell, 120_000.0))
        main_comp: Optional[int] = None
        comps: Optional[Dict[str, int]] = None
        if self._osm_main_component_only():
            try:
                main_comp = g.main_component_id(mode)
            except Exception:
                main_comp = None
            if main_comp is not None:
                comps = getattr(g, "_components_by_mode", {}).get(mode)
        key = f"{mode}|{main_comp}|{self._osm_grid_cell_cm}"
        if self._osm_spatial_key_by_mode.get(mode) == key and mode in self._osm_spatial_by_mode:
            return
        if not valid or not nodes:
            self._osm_spatial_by_mode[mode] = {}
            self._osm_spatial_key_by_mode[mode] = key
            return
        bins: Dict[Tuple[int, int], List[Tuple[str, float, float, float]]] = {}
        for nid in valid:
            if comps is not None and main_comp is not None:
                if comps.get(nid) != main_comp:
                    continue
            c = nodes.get(nid)
            if not c or len(c) < 3:
                continue
            gx, gy, gz = float(c[0]), float(c[1]), float(c[2])
            ix = int(gx // self._osm_grid_cell_cm)
            iz = int(gz // self._osm_grid_cell_cm)
            bins.setdefault((ix, iz), []).append((str(nid), gx, gy, gz))
        self._osm_spatial_by_mode[mode] = bins
        self._osm_spatial_key_by_mode[mode] = key

    def _osm_nearest_node_id_fast(
        self,
        graph: Any,
        gx: float,
        gz: float,
        mode: str,
        main_comp: Optional[int],
    ) -> Optional[str]:
        want = f"{mode}|{main_comp}|{self._osm_grid_cell_cm}"
        if self._osm_spatial_key_by_mode.get(mode) != want:
            self._build_osm_spatial_index(mode)
        bins = self._osm_spatial_by_mode.get(mode) or {}
        if not bins:
            if main_comp is not None:
                return graph.nearest_node(gx, gz, mode=mode, component=main_comp)
            return graph.nearest_node(gx, gz, mode=mode)
        cell = self._osm_grid_cell_cm
        ix, iz = int(gx // cell), int(gz // cell)
        best_id: Optional[str] = None
        best_d2 = float("inf")
        for dix in (-1, 0, 1):
            for diz in (-1, 0, 1):
                for row in bins.get((ix + dix, iz + diz), ()):
                    nid, nx, _ny, nz = row
                    dd = (nx - gx) ** 2 + (nz - gz) ** 2
                    if dd < best_d2:
                        best_d2 = dd
                        best_id = nid
        if best_id is None:
            if main_comp is not None:
                return graph.nearest_node(gx, gz, mode=mode, component=main_comp)
            return graph.nearest_node(gx, gz, mode=mode)
        if best_d2 > (2.2 * cell) ** 2:
            if main_comp is not None:
                return graph.nearest_node(gx, gz, mode=mode, component=main_comp)
            return graph.nearest_node(gx, gz, mode=mode)
        return best_id

    def _get_osm_roads_offset(self, stage) -> Tuple[float, float, float]:
        try:
            from pxr import UsdGeom

            prim = stage.GetPrimAtPath("/World/OSM_Roads")
            if not prim or not prim.IsValid():
                return (0.0, 0.0, 0.0)
            xform = UsdGeom.Xformable(prim)
            for op in xform.GetOrderedXformOps():
                if op.GetOpName() == "xformOp:translate":
                    t = op.Get()
                    return (float(t[0]), float(t[1]), float(t[2]))
        except Exception:
            pass
        return (0.0, 0.0, 0.0)

    def _transit_osm_y_from_road_enabled(self) -> bool:
        raw = (os.environ.get("TRANSIT_LIVE_VEHICLE_Y_FROM_OSM") or "1").strip().lower()
        return raw not in ("0", "false", "no", "off")

    def _osm_y_offset_cm(self) -> float:
        raw = os.environ.get("TRANSIT_LIVE_VEHICLE_OSM_Y_OFFSET_CM", "").strip()
        if raw:
            return float(raw)
        return 90.0

    def _osm_terrain_y_at_world(self, stage, wx: float, wz: float) -> Optional[float]:
        if not self._ensure_osm_graph() or self._osm_graph is None:
            return None
        graph = self._osm_graph
        ox, oy, oz = self._get_osm_roads_offset(stage)
        gx = float(wx) - ox
        gz = float(wz) - oz
        mode = self._transit_osm_route_mode()
        main_comp: Optional[int] = None
        if self._osm_main_component_only():
            try:
                main_comp = graph.main_component_id(mode)
            except Exception:
                main_comp = None
        try:
            nid = self._osm_nearest_node_id_fast(graph, gx, gz, mode, main_comp)
            if not nid:
                return None
            nc = graph.node_coords(nid)
            if not nc:
                return None
            return float(nc[1]) + oy
        except Exception:
            return None

    def _try_build_osm_polyline_world(
        self,
        graph: Any,
        ox: float,
        oz: float,
        mode: str,
        p0: Tuple[float, float, float],
        p1: Tuple[float, float, float],
        main_comp: Optional[int],
    ) -> Optional[Tuple[List[Tuple[float, float, float]], List[float]]]:
        x0, y0, z0 = p0
        x1, y1, z1 = p1
        gx0, gz0 = x0 - ox, z0 - oz
        gx1, gz1 = x1 - ox, z1 - oz
        n0 = self._osm_nearest_node_id_fast(graph, gx0, gz0, mode, main_comp)
        n1 = self._osm_nearest_node_id_fast(graph, gx1, gz1, mode, main_comp)
        if not n0 or not n1:
            return None
        path, _ = graph.shortest_path(n0, n1, mode=mode)
        if len(path) < 2:
            return None
        coords = graph.path_to_coords(path)
        if len(coords) < 2:
            return None
        shifted = [(float(x) + ox, float(y), float(z) + oz) for x, y, z in coords]
        poly: List[Tuple[float, float, float]] = [p0]
        if shifted:
            s0x, s0y, s0z = shifted[0]
            if (s0x - x0) ** 2 + (s0z - z0) ** 2 > 400.0:
                poly.append((s0x, s0y, s0z))
            for sx, sy, sz in shifted[1:]:
                poly.append((sx, sy, sz))
        if poly:
            lx, ly, lz = poly[-1]
            if (lx - x1) ** 2 + (lz - z1) ** 2 > 400.0:
                poly.append((x1, y1, z1))
        dedup: List[Tuple[float, float, float]] = [poly[0]]
        for pt in poly[1:]:
            px, py, pz = pt
            qx, qy, qz = dedup[-1]
            if (px - qx) ** 2 + (py - qy) ** 2 + (pz - qz) ** 2 > 25.0:
                dedup.append(pt)
        if len(dedup) < 2:
            return None
        return (dedup, polyline_cumulative_len(dedup))

    def _subdivide_straight_with_osm_y(
        self,
        stage,
        p0: Tuple[float, float, float],
        p1: Tuple[float, float, float],
    ) -> Optional[Tuple[List[Tuple[float, float, float]], List[float]]]:
        if not self._ensure_osm_graph():
            return None
        x0, y0, z0 = p0
        x1, y1, z1 = p1
        dx = x1 - x0
        dz = z1 - z0
        horiz_sq = dx * dx + dz * dz
        if horiz_sq < 4000.0 * 4000.0:
            return None
        horiz = math.sqrt(horiz_sq)
        n_steps = int(min(8, max(2, horiz / 2000.0)))
        out: List[Tuple[float, float, float]] = [(x0, y0, z0)]
        offset = self._osm_y_offset_cm()
        for k in range(1, n_steps):
            t = k / float(n_steps)
            ix = x0 + t * dx
            iz = z0 + t * dz
            iy = self._osm_terrain_y_at_world(stage, ix, iz)
            if iy is None:
                iy = y0 + t * (y1 - y0)
            else:
                iy = iy + offset
            out.append((ix, iy, iz))
        out.append((x1, y1, z1))
        return out, polyline_cumulative_len(out)
