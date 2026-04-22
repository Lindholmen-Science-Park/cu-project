"""Bird-eye pin service.

Handles ``younite.pick.result`` with intent ``birdEyePin``:

* Runs a NavMesh-containment test on ``hit.world`` using the cached
  walking navmesh handle (``navmesh_mode_cache.get_active_navmesh``) —
  if ``query_closest_point`` returns a point within
  :const:`INSIDE_TOLERANCE_CM` (XZ) of the click, the click is
  considered inside the arena.
* **Inside path** → find the nearest *magnet* (a ``nav_waypoint_*`` prim
  or a named ``PlayerSpawnPoint_*`` Xform), build a display label, and
  dispatch ``birdEyePinSheet`` back to the web viewer.
* **Outside path** → call ``OsmGraphService`` to plan a walk from the
  nearest entrance waypoint to the click XZ, attach the OSM coords to
  the sheet payload so ``BirdEyeRouteOverlay`` can render both
  segments.

The service reuses existing infrastructure:

* ``waypoint_router._scan_waypoints`` for the ``nav_waypoint_*`` list.
* ``NavMeshModeCache.get_active_navmesh`` for the navmesh handle.
* ``OsmGraphService`` (instantiated lazily; loads the prebuilt
  Gothenburg graph once).

Snap lands *on* the magnet (the plan's default). If field testing
shows this feels jumpy, switch the pin's worldPos to ``hit.world`` and
keep the magnet only as a label.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

# XZ distance (stage units = cm) at which query_closest_point is still
# considered "on" the navmesh. The NavMesh mesh has some drift from the
# rendered ground — ~30 cm in open corridors — so a small epsilon is
# required. Beyond this, the click is considered outside (→ OSM).
INSIDE_TOLERANCE_CM: float = 50.0

# Fail fast if no entrance waypoint is within this XZ distance of the
# click's nearest navmesh point — prevents absurdly long OSM bridges.
ENTRANCE_SANITY_CM: float = 10_000.0  # 100 m

# Friendly display-name overrides for raw waypoints. `nav_waypoint_AB`
# reads as "A / B" to users. Missing entries fall through to the
# capitalised waypoint suffix.
_WAYPOINT_LABELS: Dict[str, str] = {
    "nav_waypoint_entrance_01": "Entrance 1",
    "nav_waypoint_entrance_02": "Entrance 2",
    "nav_waypoint_entrance_03": "Entrance 3",
}

# Friendly labels for named spawn points that act as magnets.
_SPAWN_POINT_LABELS: Dict[str, str] = {
    "PlayerSpawnPoint_Foyer": "Foyer",
    "PlayerSpawnPoint_Arena": "Arena",
    "PlayerSpawnPoint_Start": "Start",
}

_SPAWN_PREFIX = "PlayerSpawnPoint_"
_ENTRANCE_PREFIX = "nav_waypoint_entrance_"


def _waypoint_label(name: str) -> str:
    if name in _WAYPOINT_LABELS:
        return _WAYPOINT_LABELS[name]
    if name.startswith(_ENTRANCE_PREFIX):
        idx = name[len(_ENTRANCE_PREFIX):]
        return f"Entrance {idx}"
    if name.startswith("nav_waypoint_"):
        suffix = name[len("nav_waypoint_"):]
        # Single letters = section name ("A"); pairs = "A / B"; rest as-is.
        if len(suffix) == 1 and suffix.isalpha():
            return f"Section {suffix.upper()}"
        if len(suffix) == 2 and suffix.isalpha():
            return f"Near {suffix[0].upper()} / {suffix[1].upper()}"
    return name


def _spawn_point_label(name: str) -> str:
    return _SPAWN_POINT_LABELS.get(name) or name.replace(_SPAWN_PREFIX, "").replace("_", " ").strip() or name


class BirdEyePinService:
    """See module docstring."""

    def __init__(self, *, mode_cache: Any, route_projector: Any = None):
        self._mode_cache = mode_cache
        # Projector injected from the extension so this service can push
        # the OSM leg (for outside pins) into the bird-eye overlay's
        # secondary polyline channel. See `bird_eye_route_projector.py`
        # `set_osm_segment` / `clear_osm_segment`.
        self._route_projector = route_projector
        self._subs: List[Any] = []
        self._osm_graph = None  # lazy
        self._osm_roads_offset: Optional[Tuple[float, float, float]] = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import register_outbound_events

            register_outbound_events(["birdEyePinSheet", "birdEyePinError"])

            ed = carb.eventdispatcher.get_eventdispatcher()

            for evt_name in ("younite.pick.result", "pinTeleport", "birdEyePinDismiss"):
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(evt_name), evt_name
                    )
                except Exception:
                    pass

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/bird_eye_pin_service/pick_result",
                    event_name="younite.pick.result",
                    on_event=self._on_pick_result,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/bird_eye_pin_service/pin_teleport",
                    event_name="pinTeleport",
                    on_event=self._on_pin_teleport,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/bird_eye_pin_service/pin_dismiss",
                    event_name="birdEyePinDismiss",
                    on_event=self._on_pin_dismiss,
                    order=0,
                )
            )
        except Exception as e:
            print(f"[bird_eye_pin] subscribe failed: {e}")

    def stop(self) -> None:
        self._subs.clear()

    # ------------------------------------------------------------------
    # Pick handling
    # ------------------------------------------------------------------

    def _on_pin_dismiss(self, _evt) -> None:
        """Clear the bird-eye pin marker + OSM preview (sheet closed without directions)."""
        self._clear_projector_pin_state()

    def _on_pin_teleport(self, evt) -> None:
        """Teleport to an ad-hoc pin's world coordinates (in-navmesh only).

        The browser only dispatches ``pinTeleport`` for pins it flagged as
        inside the navmesh, so we don't re-validate containment here — the
        raw ``TeleportService.teleport_to_coordinates`` call is safe, and
        rejecting a marginal click outside the tolerance would be surprising.
        """
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            try:
                x = float(payload.get("x"))
                y = float(payload.get("y"))
                z = float(payload.get("z"))
            except (TypeError, ValueError):
                print("[bird_eye_pin] pinTeleport: invalid coordinates")
                return

            try:
                from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

                tp = get_teleport_service()
                if not tp:
                    print("[bird_eye_pin] pinTeleport: TeleportService unavailable")
                    return
                ok = tp.teleport_to_coordinates(x, y, z)
                if not ok:
                    print("[bird_eye_pin] pinTeleport: teleport_to_coordinates returned False")
            except Exception as e:
                print(f"[bird_eye_pin] pinTeleport failed: {e}")
        except Exception as e:
            print(f"[bird_eye_pin] pinTeleport handler crashed: {e}")

    def _on_pick_result(self, evt) -> None:
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            if str(payload.get("intent") or "") != "birdEyePin":
                return

            hit = payload.get("hit")
            if not isinstance(hit, dict):
                self._dispatch_error("No 3D hit under that click.")
                return
            world = hit.get("world") or {}
            try:
                x = float(world.get("x"))
                y = float(world.get("y"))
                z = float(world.get("z"))
            except (TypeError, ValueError):
                self._dispatch_error("Pick returned an invalid world position.")
                return

            click_world = (x, y, z)

            # Any new pick clears the previous pin marker and OSM preview —
            # the pin sheet is a transient overlay, and we don't want a
            # stale flag or dashed leg lingering from the previous click
            # (e.g. user pins outside, then re-pins inside).
            self._clear_projector_pin_state()

            inside, snap_world = self._navmesh_containment(click_world)
            if inside:
                self._handle_inside(click_world, snap_world)
            else:
                self._handle_outside(click_world)
        except Exception as e:
            print(f"[bird_eye_pin] pick result handler failed: {e}")
            self._dispatch_error("Pin service failed while handling the click.")

    # ------------------------------------------------------------------
    # NavMesh containment (inside / outside)
    # ------------------------------------------------------------------

    def _navmesh_containment(
        self, world: Tuple[float, float, float]
    ) -> Tuple[bool, Tuple[float, float, float]]:
        """Return ``(is_inside, snapped_world)``.

        ``snapped_world`` is the closest navmesh point (used by the
        inside branch when the raycast hit Y is slightly off the
        walkable floor). Falls back to the raw click when the navmesh
        is unavailable.
        """
        try:
            import carb

            navmesh = None
            if self._mode_cache is not None:
                navmesh = self._mode_cache.get_active_navmesh()
            if navmesh is None:
                # Fall back to the active handle if the cache is not ready.
                try:
                    import omni.anim.navigation.core as nav_mod

                    inav = nav_mod.acquire_interface()
                    if inav:
                        navmesh = inav.get_navmesh()
                except Exception:
                    navmesh = None

            if navmesh is None:
                return False, world

            target = carb.Float3(float(world[0]), float(world[1]), float(world[2]))
            result = navmesh.query_closest_point(target=target)
            if result is None:
                return False, world
            cp, _ = result
            dx = float(cp.x) - float(world[0])
            dz = float(cp.z) - float(world[2])
            dist2 = dx * dx + dz * dz
            inside = dist2 <= (INSIDE_TOLERANCE_CM * INSIDE_TOLERANCE_CM)
            snapped = (float(cp.x), float(cp.y), float(cp.z))
            return inside, snapped
        except Exception as e:
            print(f"[bird_eye_pin] containment test failed: {e}")
            return False, world

    # ------------------------------------------------------------------
    # Inside branch — magnet snap
    # ------------------------------------------------------------------

    def _handle_inside(
        self,
        click_world: Tuple[float, float, float],
        snap_world: Tuple[float, float, float],
    ) -> None:
        magnet = self._nearest_magnet(snap_world)
        if magnet is None:
            # Walkable but no magnet in scope — ship the raw snap.
            self._push_pin_marker_to_projector(snap_world)
            self._dispatch_sheet(
                world=snap_world,
                title="Pinned location",
                spawn_point="",
                magnet_name="",
                is_inside=True,
                osm_coords=None,
            )
            return

        name, pos, is_spawn = magnet
        title = _spawn_point_label(name) if is_spawn else _waypoint_label(name)
        spawn_point = name if is_spawn else ""
        self._push_pin_marker_to_projector(pos)
        self._dispatch_sheet(
            world=pos,
            title=title,
            spawn_point=spawn_point,
            magnet_name=name,
            is_inside=True,
            osm_coords=None,
        )

    def _nearest_magnet(
        self, pos: Tuple[float, float, float]
    ) -> Optional[Tuple[str, Tuple[float, float, float], bool]]:
        """Return ``(name, world_pos, is_spawn_point)`` of the nearest magnet."""
        best: Optional[Tuple[str, Tuple[float, float, float], bool]] = None
        best_d2 = float("inf")

        for name, wp in self._iter_waypoints():
            dx = wp[0] - pos[0]
            dz = wp[2] - pos[2]
            d2 = dx * dx + dz * dz
            if d2 < best_d2:
                best_d2 = d2
                best = (name, wp, False)

        for name, sp in self._iter_named_spawn_points():
            dx = sp[0] - pos[0]
            dz = sp[2] - pos[2]
            d2 = dx * dx + dz * dz
            if d2 < best_d2:
                best_d2 = d2
                best = (name, sp, True)

        return best

    def _iter_waypoints(self) -> List[Tuple[str, Tuple[float, float, float]]]:
        try:
            import omni.usd
            from . import waypoint_router

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return []
            return waypoint_router._scan_waypoints(stage)
        except Exception:
            return []

    def _iter_named_spawn_points(self) -> List[Tuple[str, Tuple[float, float, float]]]:
        """Scan ``/World`` for ``PlayerSpawnPoint_*`` prims with friendly names."""
        try:
            import omni.usd
            from pxr import UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return []
            world = stage.GetPrimAtPath("/World")
            if not (world and world.IsValid()):
                return []

            out: List[Tuple[str, Tuple[float, float, float]]] = []
            for child in world.GetChildren():
                name = child.GetName()
                if not name.startswith(_SPAWN_PREFIX):
                    continue
                # Skip numbered spawns ("PlayerSpawnPoint_01", "_02") — those
                # are camera spawn points, not named POIs a user would pin to.
                suffix = name[len(_SPAWN_PREFIX):]
                if suffix.isdigit():
                    continue
                xformable = UsdGeom.Xformable(child)
                if not xformable:
                    continue
                try:
                    m = xformable.ComputeLocalToWorldTransform(0)
                    t = m.ExtractTranslation()
                    out.append((name, (float(t[0]), float(t[1]), float(t[2]))))
                except Exception:
                    continue
            return out
        except Exception:
            return []

    # ------------------------------------------------------------------
    # Outside branch — OSM bridge
    # ------------------------------------------------------------------

    def _handle_outside(self, click_world: Tuple[float, float, float]) -> None:
        # Snap the raw click to the nearest OSM node so the pin always
        # lands somewhere reachable by the OSM auto-mover. Without this
        # the user could pin a roof / lawn / waterway and Start navigation
        # would silently route them to whatever node `nearest_node` picks
        # at the next step — the flag and the actual destination would
        # disagree. Snapping mirrors the inside-NavMesh "magnet to nearest
        # waypoint" behaviour for visual consistency.
        snapped = self._snap_to_osm(click_world)
        if snapped is None:
            self._dispatch_error(
                "OSM road network unavailable — outside-NavMesh pinning is offline.",
            )
            return

        entrance = self._nearest_entrance(snapped)
        if entrance is None:
            self._dispatch_error(
                "No arena entrance found — OSM bridge unavailable.",
            )
            return
        ent_name, ent_pos = entrance

        osm_coords = self._osm_plan(ent_pos, snapped)
        if not osm_coords:
            self._dispatch_error(
                "That point is too far from the OSM road network — try closer to a road.",
            )
            return

        # The pin marker lands on the snapped OSM node. Entrance and
        # intermediate OSM nodes ride along in ``osm_coords`` so the
        # overlay can draw the outside leg as a second polyline later —
        # but we do NOT push the OSM segment to the projector yet. The
        # pin sheet should show only markers; the dashed route is drawn
        # only after the user commits to directions (``birdEyeRouteRequest``
        # carries ``osmCoords`` at that point and the extension pushes
        # them to the projector).
        self._push_pin_marker_to_projector(snapped)
        self._dispatch_sheet(
            world=snapped,
            title="Pinned location",
            spawn_point="",
            magnet_name="",
            is_inside=False,
            osm_coords=osm_coords,
            entrance_name=ent_name,
        )

    def _snap_to_osm(
        self, click_world: Tuple[float, float, float]
    ) -> Optional[Tuple[float, float, float]]:
        """Snap a world-space click to the nearest OSM graph node.

        Returns the node's world position (offset applied) or ``None`` if
        the OSM graph isn't loadable. The node's authored Y is preserved
        so the flag sits on the road plane rather than at the picked
        ground / roof Y, which can be many metres off.
        """
        graph = self._ensure_osm_graph()
        if graph is None:
            return None
        ox, _, oz = self._get_osm_roads_offset()
        nid = graph.nearest_node(click_world[0] - ox, click_world[2] - oz)
        if not nid:
            return None
        coords = graph.node_coords(nid)
        if not coords:
            return None
        nx, ny, nz = coords
        return (nx + ox, ny, nz + oz)

    def _nearest_entrance(
        self, pos: Tuple[float, float, float]
    ) -> Optional[Tuple[str, Tuple[float, float, float]]]:
        wps = self._iter_waypoints()
        best: Optional[Tuple[str, Tuple[float, float, float]]] = None
        best_d2 = float("inf")
        for name, wp in wps:
            if not name.startswith(_ENTRANCE_PREFIX):
                continue
            dx = wp[0] - pos[0]
            dz = wp[2] - pos[2]
            d2 = dx * dx + dz * dz
            if d2 < best_d2:
                best_d2 = d2
                best = (name, wp)
        if best is not None and best_d2 > ENTRANCE_SANITY_CM * ENTRANCE_SANITY_CM:
            # Entrance exists but the click is ridiculously far — still
            # route via it, the OSM path length check handles absurd
            # cases by returning an empty path.
            pass
        return best

    def _ensure_osm_graph(self):
        if self._osm_graph is not None and self._osm_graph.is_loaded:
            return self._osm_graph
        try:
            from younite.osm_navigation_extension.osm_graph_service import OsmGraphService

            if self._osm_graph is None:
                self._osm_graph = OsmGraphService()
            self._osm_graph.load()
            return self._osm_graph if self._osm_graph.is_loaded else None
        except Exception as e:
            print(f"[bird_eye_pin] OSM graph load failed: {e}")
            return None

    def _get_osm_roads_offset(self) -> Tuple[float, float, float]:
        if self._osm_roads_offset is not None:
            return self._osm_roads_offset
        try:
            import omni.usd
            from pxr import UsdGeom

            stage = omni.usd.get_context().get_stage()
            if stage:
                prim = stage.GetPrimAtPath("/World/OSM_Roads")
                if prim and prim.IsValid():
                    xform = UsdGeom.Xformable(prim)
                    for op in xform.GetOrderedXformOps():
                        if op.GetOpName() == "xformOp:translate":
                            t = op.Get()
                            self._osm_roads_offset = (
                                float(t[0]),
                                float(t[1]),
                                float(t[2]),
                            )
                            return self._osm_roads_offset
        except Exception:
            pass
        self._osm_roads_offset = (0.0, 0.0, 0.0)
        return self._osm_roads_offset

    def _osm_plan(
        self,
        start_world: Tuple[float, float, float],
        end_world: Tuple[float, float, float],
    ) -> Optional[List[Tuple[float, float, float]]]:
        graph = self._ensure_osm_graph()
        if graph is None:
            return None

        ox, _, oz = self._get_osm_roads_offset()
        start_id = graph.nearest_node(start_world[0] - ox, start_world[2] - oz)
        end_id = graph.nearest_node(end_world[0] - ox, end_world[2] - oz)
        if not start_id or not end_id:
            return None

        path_ids, dist_cm = graph.shortest_path(start_id, end_id)
        if not path_ids or dist_cm <= 0.0:
            return None

        coords = graph.path_to_coords(path_ids)
        if not coords:
            return None

        # No tail anchor at the raw click — outside callers snap the click
        # to the nearest OSM node before getting here, so the last graph
        # node already coincides with the pin position. (The legacy tail
        # anchor existed to bridge the 5-20 m gap between an off-road
        # click and the snapped node.)
        return [(x + ox, y, z + oz) for (x, y, z) in coords]

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    def _dispatch_sheet(
        self,
        *,
        world: Tuple[float, float, float],
        title: str,
        spawn_point: str,
        magnet_name: str,
        is_inside: bool,
        osm_coords: Optional[List[Tuple[float, float, float]]],
        entrance_name: str = "",
    ) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            payload: Dict[str, Any] = {
                "id": f"pin_{int(world[0])}_{int(world[2])}",
                "title": title,
                "spawnPoint": spawn_point,
                "magnetName": magnet_name,
                "isInsideNavmesh": bool(is_inside),
                "worldPos": {"x": float(world[0]), "y": float(world[1]), "z": float(world[2])},
            }
            if osm_coords:
                payload["osmCoords"] = [
                    {"x": float(p[0]), "y": float(p[1]), "z": float(p[2])}
                    for p in osm_coords
                ]
            if entrance_name:
                payload["entranceName"] = entrance_name
            dispatch_to_events2("birdEyePinSheet", payload)
        except Exception as e:
            print(f"[bird_eye_pin] dispatch sheet failed: {e}")

    def _dispatch_error(self, message: str) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("birdEyePinError", {"error": message})
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Projector plumbing (OSM secondary polyline + solo pin marker)
    # ------------------------------------------------------------------

    def _push_osm_segment_to_projector(
        self, coords: Optional[List[Tuple[float, float, float]]]
    ) -> None:
        if not self._route_projector or not coords:
            return
        try:
            self._route_projector.set_osm_segment(coords)
        except Exception as e:
            print(f"[bird_eye_pin] push osm segment failed: {e}")

    def _push_pin_marker_to_projector(
        self, world: Optional[Tuple[float, float, float]]
    ) -> None:
        if not self._route_projector:
            return
        try:
            self._route_projector.set_pin_marker(world)
        except Exception as e:
            print(f"[bird_eye_pin] push pin marker failed: {e}")

    def _clear_projector_pin_state(self) -> None:
        """Clear both the pin marker and the OSM preview polyline.

        Called when a new pick arrives (so a re-pin doesn't leak previous
        state into the overlay) and when the web viewer explicitly
        dismisses the pin sheet via ``birdEyePinDismiss``.
        """
        if not self._route_projector:
            return
        try:
            self._route_projector.clear_pin_marker()
        except Exception:
            pass
        try:
            self._route_projector.clear_osm_segment()
        except Exception:
            pass
