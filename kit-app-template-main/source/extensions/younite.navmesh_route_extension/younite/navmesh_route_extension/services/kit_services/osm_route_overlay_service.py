"""Dev-only OSM route overlay.

Draws a flat, translucent route overlay of the walkable OSM graph
on top of the world on the session layer — no permanent stage edits.
Reuses ``OsmGraphService`` for graph data; we never duplicate the
graph, only visualise a per-mode filter of it.

The overlay is built as a single ``UsdGeom.Mesh`` of horizontal quads
(one quad per OSM edge) with ``UsdPhysics.CollisionAPI`` attached so
PhysX raycasts land directly on the route surface.

Movement model — click for state, Play for motion
--------------------------------------------------

Clicks on the route are **state changes** (attach / detach / lane
change), not progression along a route. Walking *along* a route is
the Play FAB's job — the auto-advance planner walks the player to
the next junction or dead-end based on the camera-look direction.

Click resolution (the user's mental model):

* **Click on the route mesh** → OSM action, always. Either:
    - Initial attach (player wasn't on a route) → walk to the
      projected route point.
    - Lane change (attached to a different chain) → walk to the
      new chain's projected point.
    - Same chain (attached, click projects to an edge on the
      player's current degree-2 chain) → **no-op**. Quiet hint:
      "use Play to keep going along this route".
* **Click on terrain that has NavMesh** → re-emit
  ``younite.navigation.requestPoint`` so the orchestrator handles
  it as a normal point-click. NavMesh always wins; the player
  detaches via ``_on_nav_request → _set_attached(False)``.
* **Click that returns no prim ("world" hit) or terrain off the
  NavMesh** → off-NavMesh territory by definition (bridge, elevated
  walkway, plaza outside the bake, background hit). Snap to the
  nearest visible OSM route within ``SNAP_PROXIMITY_CM``, else
  the broader ``_snap_off_navmesh`` fallback.

Direct dispatch pipeline (when a click results in a route walk):

1. ``_plan_visible_polyline`` runs Dijkstra over the cached
   visible-edge subgraph between the player's projection on the
   nearest visible edge and the click's projection on the nearest
   visible edge. The polyline starts at the player's actual
   position, traverses the visible road network through real
   route vertices, and ends at the projected click point.
2. The route engine's ``player`` route (if any) is stopped so it
   stops periodically recalculating and overwriting our waypoints.
3. We dispatch ``navmeshRouteWaypoints`` directly with our polyline
   + ``segmentSpeeds = OSM_ROUTE_WALK_SPEED`` for the city-flyover
   pacing. The auto-mover walks it with the same look-ahead /
   yaw-smoothing it uses for any other route.

Edge-projection (not nearest-node) is critical: OSM nodes are
typically 10–50 m apart along a segment, so a node-only proximity
test would miss every click landing in the middle of a long route.
Same-chain detection (``_player_chain_edges``) walks the degree-2
chain in both directions from the player's edge to gather every
edge between the bracketing junctions — any click projecting to
one of those edges is recognised as "same continuous run" and
ignored.
"""
from __future__ import annotations

import heapq
import math
from typing import Any, Dict, List, Optional, Set, Tuple

OSM_ROADS_PRIM = "/World/OSM_Roads"
OVERLAY_ROOT = "/World/OsmRouteDevOverlay"
OVERLAY_MESH_PATH = f"{OVERLAY_ROOT}/Walking"
OVERLAY_MATERIAL_PATH = f"{OVERLAY_ROOT}/Looks/RouteMaterial"
OVERLAY_SHADER_PATH = f"{OVERLAY_MATERIAL_PATH}/Shader"

# Visual edge classes to draw — every class the active mode can
# actually walk on. We let ``_parse_osm_edge`` reject classes that
# are mode-impassable (``_edge_cost`` returns None for stairs in
# wheelchair mode etc.), so the on-screen routes match exactly what
# Dijkstra would consider. Showing only the cheap ones (pedestrian /
# steps) hid useful sidewalks down residential streets that the
# router happily uses, leaving "phantom" gaps the user couldn't tap.
VISUAL_EDGE_CLASSES: Set[str] = {
    "pedestrian", "steps", "residential", "arterial", "service"
}

# Hover the route noticeably above the ground so PhysX rays hit the
# overlay before the world below it, and so visually the route reads
# as a glowing road on top of the world rather than a paint stripe
# fighting with shadows/decals on the actual ground. Stays above the
# player's CCT capsule top (~22 cm) but below the CCT stepOffset
# (40 cm), so the controller's auto-step would resolve any rare
# contact rather than getting stuck.
OVERLAY_HOVER_CM = 35.0
# Route width — wide enough to be a comfortable touch target on
# mobile (~1 m at world scale) without flooding narrow alleys.
OVERLAY_WIDTH_CM = 110.0
# Dim blue glass tint. Stays cool / slightly desaturated so the
# overlay reads as "tinted glass laid on the world" rather than a
# saturated paint stripe.
OVERLAY_COLOR = (0.32, 0.62, 0.95)
# Glass-like translucency. Hydra/RTX honors ``UsdPreviewSurface``'s
# ``inputs:opacity`` reliably **only** when ``opacityThreshold`` is 0
# (explicit, not just defaulted) — otherwise RTX falls back to alpha
# cutout (binary masking), which renders this mesh as fully opaque
# matte. Lower than 0.25 starts to disappear over bright pavement;
# higher than 0.35 starts to read opaque again.
OVERLAY_OPACITY = 0.22
# Tiny emissive boost — just enough that the glass reads as faintly
# self-lit in deep shadow (e.g. inside the stadium concourses), not a
# "glowing neon stripe". Emissive in ``UsdPreviewSurface`` is **not**
# modulated by opacity, so high values dominate the pixel and read as
# matte regardless of how low ``inputs:opacity`` goes — this was the
# main culprit behind the previous "smoky-grey matte" look.
OVERLAY_EMISSIVE_GAIN = 0.06
# Sharp specular for glass-like sheen. Glass has a **tight** specular
# highlight; high roughness (>0.5) produces a chalk/matte look. 0.18
# gives a clear glancing highlight without going so mirror-sharp the
# overlay flickers as the player moves. Pairs with the metal-workflow
# ``metallic = 0`` so the specular reads as a dielectric reflection,
# not a chrome stripe.
OVERLAY_ROUGHNESS = 0.18

# A ground click (PhysX missed our route mesh) still snaps onto the
# nearest visible OSM edge if its perpendicular XZ distance is within
# this threshold. Slightly wider than the route half-width
# (``OVERLAY_WIDTH_CM / 2``) so taps that *just* miss the visible
# route still bridge — but small enough that a click in the gap
# between two parallel routes falls through to a regular ground
# click (jump off) instead of silently snapping to whichever route
# happens to be marginally closer.
SNAP_PROXIMITY_CM = 90.0

# Route walking speed multiplier applied to the auto-mover's
# ``base_speed`` (300 cm/s). Matches the bird-eye / OSM bridge
# crossing pace so direct route traversal feels identical to clicking
# Play on a composer route — the user explicitly asked for this
# parity and confirmed it reads well in-world.
OSM_ROUTE_WALK_SPEED = 12.0

# Auto-advance ("Play" button on the route overlay):
# ``AT_JUNCTION_RADIUS_CM`` — if the player is standing within this many
# centimetres of a visible junction node (degree ≥ 3), skip the
# edge-projection step and pick an outgoing edge directly. Without this
# the planner would project to the junction's incident edge and try to
# walk the player ~1 m back to the projection foot first, which the
# user reads as a hesitation/jitter when pressing Play at a crossing.
# 200 cm is roughly one street-width and avoids false hits on adjacent
# junctions in dense crossings.
AT_JUNCTION_RADIUS_CM = 200.0
# ``NEAR_ROUTE_RADIUS_CM`` — if the player's projection onto the
# nearest visible edge is further than this, refuse to auto-advance.
# Press-Play with the player off the route network is a no-op (we
# don't try to drag them onto a faraway road); the user must click a
# route manually first to attach.
NEAR_ROUTE_RADIUS_CM = 250.0
# Max nodes the chain walker will hop through while looking for the
# next junction. Visible-graph degree-2 chains in this stadium stay
# well under 20 hops; cap is purely a runaway-loop guard.
MAX_AUTO_ADVANCE_HOPS = 64


class OsmRouteOverlayService:
    def __init__(
        self,
        *,
        mode_cache: Any,
        navmesh_route_service: Any = None,
    ):
        self._mode_cache = mode_cache
        # Direct handle to the NavMeshRouteService so route clicks can
        # call ``stop_route("player")`` synchronously before dispatching
        # our own waypoints. Going through ``navmeshRouteStop`` events
        # would force an extra round-trip + allow the engine to dispatch
        # a transient ``success=False`` waypoints event between the stop
        # and our re-dispatch — harmless on web but still noisy.
        self._navmesh_route_service = navmesh_route_service
        self._subs: List[Any] = []
        self._visible = False
        self._road_snap = False
        self._osm_graph = None
        self._osm_roads_offset: Optional[Tuple[float, float, float]] = None
        self._last_built_mode: Optional[str] = None
        # Visible-edge subgraph: a per-mode filter of the OSM graph
        # restricted to ``VISUAL_EDGE_CLASSES``. Built once when the
        # overlay mesh is generated; reused by ``_plan_visible_polyline``
        # for direct route-to-route Dijkstra. Stored in OSM-graph
        # local space (offset by ``_get_osm_roads_offset`` lazily).
        self._visible_node_pos: Dict[str, Tuple[float, float, float]] = {}
        self._visible_adj: Dict[str, List[Tuple[str, float]]] = {}
        # True while the auto-mover is currently following a route
        # polyline we dispatched. Flipped True on every successful
        # ``_dispatch_polyline_directly`` and cleared when the walk
        # ends (via ``autoMoveStatus`` or a jump-off NavMesh request).
        # Used to suppress ``faceDirection`` on follow-up route taps
        # so the camera doesn't snap-blink between adjacent segments
        # of a continuous walk.
        self._direct_walk_active: bool = False
        # Whether the player is currently "bound" to the route overlay —
        # i.e. they just attached to a visible route via a click and
        # haven't jumped off yet. Drives the web FAB's visibility (the
        # auto-advance Play button only makes sense when the player is
        # actually on a route). Flipped True on every successful direct
        # dispatch, False on any ``younite.navigation.requestPoint``
        # (the click router emits this for every NavMesh jump-off and
        # we self-emit it from the off-route fallback path), and False
        # whenever the overlay is torn down. Single source of truth
        # mirrored to the web via ``osmRouteOverlayAttached``.
        self._player_attached: bool = False

    def is_overlay_visible(self) -> bool:
        """True while the dev OSM route mesh is built and active."""
        return bool(self._visible)

    # ------------------------------------------------------------------
    def start(self) -> None:
        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import (
                register_outbound_events,
            )

            register_outbound_events([
                "osmRouteOverlayStatus",
                "osmRouteOverlayAttached",
            ])

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _alias(name: str) -> None:
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass

            _alias("osmRouteOverlaySet")
            _alias("younite.osm_route_overlay.click")
            _alias("younite.navigation.requestPoint")
            _alias("navmeshModeSet")
            _alias("autoMoveStatus")
            _alias("osmRouteOverlayAutoMove")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/osm_route_overlay/overlay_set",
                    event_name="osmRouteOverlaySet",
                    on_event=self._on_overlay_set,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/osm_route_overlay/click",
                    event_name="younite.osm_route_overlay.click",
                    on_event=self._on_osm_route_overlay_click,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/osm_route_overlay/mode_changed",
                    event_name="navmeshModeSet",
                    on_event=self._on_mode_changed,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/osm_route_overlay/auto_move_status",
                    event_name="autoMoveStatus",
                    on_event=self._on_auto_move_status,
                    order=0,
                )
            )
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/osm_route_overlay/route_auto_move",
                    event_name="osmRouteOverlayAutoMove",
                    on_event=self._on_route_auto_move,
                    order=0,
                )
            )
            # Listen for *any* NavMesh point-click — both the click
            # router's normal jump-off path and our own off-route
            # fallback dispatch from ``_on_osm_route_overlay_click``
            # emit this event. Either way it means the player is no
            # longer being driven by the OSM route overlay, so the
            # web FAB should hide. Sticky until the next successful
            # OSM dispatch re-attaches.
            self._subs.append(
                ed.observe_event(
                    observer_name="younite.navmesh_route_extension/osm_route_overlay/nav_request",
                    event_name="younite.navigation.requestPoint",
                    on_event=self._on_nav_request,
                    order=0,
                )
            )
        except Exception as e:
            print(f"[osm_route_overlay] start failed: {e}")

    def stop(self) -> None:
        self._subs.clear()
        try:
            self._teardown_overlay()
        except Exception:
            pass
        self._visible = False

    # ------------------------------------------------------------------
    def _on_overlay_set(self, evt: Any) -> None:
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            if "visible" in payload:
                self._visible = bool(payload.get("visible"))
            if "roadSnap" in payload:
                self._road_snap = bool(payload.get("roadSnap"))

            if self._visible:
                self._setup_overlay()
            else:
                self._teardown_overlay()
        except Exception as e:
            print(f"[osm_route_overlay] overlay set failed: {e}")

    def _on_auto_move_status(self, evt: Any) -> None:
        """Clear the ``_direct_walk_active`` flag when the player route's
        auto-move ends. Without this, a user that finishes a route walk
        and later taps a fresh route would still be treated as
        "mid-walk" and skip the camera face-snap, leaving the camera
        pointing in the previous walk's direction.

        Note: ``_player_attached`` is **not** cleared here. The player
        finishing a route walk just means the polyline ran out — they
        are still standing on the route and pressing Play should
        continue them along it. The attached flag only flips off when
        the user explicitly clicks NavMesh (jump-off) or the overlay
        is hidden.
        """
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            rid = str(payload.get("routeId") or "")
            active = bool(payload.get("active"))
            if rid == "player" and not active:
                self._direct_walk_active = False
        except Exception:
            pass

    def _on_nav_request(self, evt: Any) -> None:
        """Detach the player from the route overlay whenever a normal
        NavMesh point-click arrives. The click router fires this for
        every ground click that **wasn't** a route hit, and our own
        fallback in ``_on_osm_route_overlay_click`` re-emits it for
        clicks that landed on the route mesh but failed planning.
        Either way the player is no longer being driven by us.

        Idempotent (``_set_attached`` skips no-op flips), so the
        many NavMesh-only clicks made before the overlay was ever
        used don't generate spurious events.
        """
        self._set_attached(False)

    def _set_attached(self, value: bool) -> None:
        """Single source of truth for the player↔route-overlay
        attachment flag. Skips no-op flips (the FAB doesn't care
        about repeated False signals from the long stream of plain
        NavMesh clicks) and emits ``osmRouteOverlayAttached`` to the
        web on every real change.
        """
        if bool(value) == bool(self._player_attached):
            return
        self._player_attached = bool(value)
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(
                "osmRouteOverlayAttached",
                {"attached": bool(value)},
            )
            print(
                f"[osm_route_overlay] player attached={bool(value)}"
            )
        except Exception as e:
            print(f"[osm_route_overlay] attached dispatch failed: {e}")

    # ------------------------------------------------------------------
    # Auto-advance ("Play" button) — walk the player along the route
    # they're currently standing on/near, biased to their camera-look
    # direction, stopping at the next junction or dead-end so they can
    # decide where to turn next.
    # ------------------------------------------------------------------
    def _on_route_auto_move(self, evt: Any) -> None:
        """Web-side ``osmRouteOverlayAutoMove`` toggle — ``action: "play"``
        plans + dispatches the next leg, ``action: "stop"`` cancels the
        current player auto-move (same outcome as arriving at a
        junction)."""
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            action = str(payload.get("action") or "play").lower()

            if action == "stop":
                self._stop_player_auto_move()
                return

            if not self._visible:
                print("[osm_route_overlay] auto-move ignored: overlay not visible")
                return

            player_xyz = self._get_player_xyz()
            if player_xyz is None:
                print("[osm_route_overlay] auto-move ignored: no player pose")
                return

            forward_xz = self._get_player_forward_xz()
            if forward_xz is None:
                # No camera transform yet (very early frame). Falling
                # back to (0, 1) would arbitrarily pick world +Z as
                # "forward" — instead just refuse so the user retries
                # when the camera is settled.
                print("[osm_route_overlay] auto-move ignored: camera forward unavailable")
                return

            polyline = self._plan_auto_advance_polyline(player_xyz, forward_xz)
            if not polyline or len(polyline) < 2:
                print("[osm_route_overlay] auto-move: no forward path found")
                return

            self._dispatch_polyline_directly(polyline)
        except Exception as e:
            print(f"[osm_route_overlay] auto_move handler failed: {e}")

    def _stop_player_auto_move(self) -> None:
        """Cancel the player's current auto-move, mirroring what the
        seat/exit/POI flows do when the user taps Pause: clear the
        local "direct walk" flag, stop the route engine for the player
        route, and tell the orchestrator the auto-move ended so the
        auto-mover disengages cleanly."""
        self._direct_walk_active = False
        try:
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
            )

            dispatch_to_events2(
                "navigationStateSet",
                {
                    "movementMode": "pointClick",
                    "autoMove": False,
                    "routeId": "player",
                    "endPos": None,
                    "endpointPath": None,
                    # Match ground-click reset in NavigationOrchestratorService
                    # (_ensure_auto_move): partial payloads must not leave
                    # poi_nav bird-eye stickies (drawPath/useComposer) applied.
                    "drawPath": False,
                    "useComposer": False,
                },
            )
        except Exception as e:
            print(f"[osm_route_overlay] stop dispatch failed: {e}")
        self._stop_player_route_engine()

    def _on_mode_changed(self, _evt: Any) -> None:
        if not self._visible:
            return
        try:
            self._setup_overlay()
        except Exception as e:
            print(f"[osm_route_overlay] rebuild on mode change failed: {e}")

    # ------------------------------------------------------------------
    # Build / clear translucent walking-mode route overlay on the
    # session layer. No material binding — relies on displayColor +
    # displayOpacity (Gprim primvars) so the renderer alpha-blends.
    # ------------------------------------------------------------------
    def _setup_overlay(self) -> None:
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            graph = self._ensure_osm_graph()
            if graph is None:
                self._dispatch_status(False, "OSM graph not loaded")
                return

            mode = self._active_osm_mode()
            verts, face_counts, face_indices = self._build_mesh_data(
                graph, mode
            )
            if not verts:
                self._dispatch_status(False, "No walking edges to draw")
                return

            self._purge_overlay_prims(stage)
            self._write_mesh(stage, verts, face_counts, face_indices)
            self._build_visible_subgraph(graph, mode)
            self._last_built_mode = mode
            self._dispatch_status(True, "")
        except Exception as e:
            print(f"[osm_route_overlay] setup overlay failed: {e}")

    def _teardown_overlay(self) -> None:
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            self._purge_overlay_prims(stage)
            self._last_built_mode = None
            self._visible_node_pos = {}
            self._visible_adj = {}
            # Hiding the overlay implicitly detaches the player —
            # there's no longer anything for them to be bound to.
            self._set_attached(False)
        except Exception as e:
            print(f"[osm_route_overlay] teardown failed: {e}")

    # ------------------------------------------------------------------
    def _build_visible_subgraph(self, graph: Any, mode: str) -> None:
        """Cache the per-mode visible-edge subgraph for direct route
        traversal.

        Mirrors the iteration in :meth:`_build_mesh_data` so the in-memory
        adjacency matches *exactly* the polylines the user can see — any
        click that lands on a visible quad has a corresponding edge in
        ``_visible_adj`` and Dijkstra cannot wander onto an invisible
        side-street the user did not see.
        """
        nodes = getattr(graph, "_nodes", {}) or {}
        adj = getattr(graph, "_adj", {}) or {}

        node_pos: Dict[str, Tuple[float, float, float]] = {}
        sub_adj: Dict[str, List[Tuple[str, float]]] = {}
        seen: Set[Tuple[str, str]] = set()

        for nid, neighbors in adj.items():
            ac = nodes.get(nid)
            if not ac or len(ac) < 3:
                continue
            for e in neighbors:
                pe = self._parse_osm_edge(e, mode)
                if pe is None:
                    continue
                nb, dist_cm, ecls, _acc = pe
                if ecls not in VISUAL_EDGE_CLASSES:
                    continue
                bc = nodes.get(nb)
                if not bc or len(bc) < 3:
                    continue
                key = (nid, nb) if nid < nb else (nb, nid)
                if key in seen:
                    continue
                seen.add(key)

                if nid not in node_pos:
                    node_pos[nid] = (float(ac[0]), float(ac[1]), float(ac[2]))
                if nb not in node_pos:
                    node_pos[nb] = (float(bc[0]), float(bc[1]), float(bc[2]))

                d = float(dist_cm)
                sub_adj.setdefault(nid, []).append((nb, d))
                sub_adj.setdefault(nb, []).append((nid, d))

        self._visible_node_pos = node_pos
        self._visible_adj = sub_adj
        print(
            f"[osm_route_overlay] visible subgraph built mode={mode} "
            f"nodes={len(node_pos)} edges={len(seen)}"
        )

    @staticmethod
    def _purge_overlay_prims(stage: Any) -> None:
        try:
            from pxr import Usd

            session = stage.GetSessionLayer()
            with Usd.EditContext(stage, session):
                root = stage.GetPrimAtPath(OVERLAY_ROOT)
                if root and root.IsValid():
                    try:
                        stage.RemovePrim(OVERLAY_ROOT)
                    except Exception:
                        pass
        except Exception:
            pass

    def _build_mesh_data(
        self, graph: Any, mode: str
    ) -> Tuple[
        List[Tuple[float, float, float]],
        List[int],
        List[int],
    ]:
        """Build a flat-quad mesh covering every walkable OSM edge.

        Returns ``(vertices, face_vertex_counts, face_vertex_indices)``
        ready for ``UsdGeom.Mesh``. Each edge contributes one quad
        (4 vertices, 1 face of 4 indices) lying horizontally at
        ``OVERLAY_HOVER_CM`` above the segment endpoints' Y values.
        """
        ox, _, oz = self._get_osm_roads_offset()
        nodes = getattr(graph, "_nodes", {}) or {}
        adj = getattr(graph, "_adj", {}) or {}
        half_w = OVERLAY_WIDTH_CM * 0.5

        seen: Set[Tuple[str, str]] = set()
        verts: List[Tuple[float, float, float]] = []
        face_counts: List[int] = []
        face_indices: List[int] = []

        for nid, neighbors in adj.items():
            ac = nodes.get(nid)
            if not ac or len(ac) < 3:
                continue
            for e in neighbors:
                pe = self._parse_osm_edge(e, mode)
                if pe is None:
                    continue
                nb, _dist, ecls, _acc = pe
                if ecls not in VISUAL_EDGE_CLASSES:
                    continue
                key = (nid, nb) if nid < nb else (nb, nid)
                if key in seen:
                    continue
                seen.add(key)
                bc = nodes.get(nb)
                if not bc or len(bc) < 3:
                    continue

                ax = float(ac[0]) + ox
                ay = float(ac[1]) + OVERLAY_HOVER_CM
                az = float(ac[2]) + oz
                bx = float(bc[0]) + ox
                by = float(bc[1]) + OVERLAY_HOVER_CM
                bz = float(bc[2]) + oz

                dx = bx - ax
                dz = bz - az
                seg_len = math.sqrt(dx * dx + dz * dz)
                if seg_len < 1.0:
                    continue
                # Right-perpendicular in XZ plane (rotate +90°).
                rx = dz / seg_len
                rz = -dx / seg_len
                ohx = rx * half_w
                ohz = rz * half_w

                base = len(verts)
                verts.append((ax - ohx, ay, az - ohz))  # V0 left-A
                verts.append((ax + ohx, ay, az + ohz))  # V1 right-A
                verts.append((bx + ohx, by, bz + ohz))  # V2 right-B
                verts.append((bx - ohx, by, bz - ohz))  # V3 left-B
                # CCW winding viewed from above so the up-facing normal
                # is +Y — picks coming from camera above hit the front.
                face_counts.append(4)
                face_indices.extend((base, base + 1, base + 2, base + 3))

        return verts, face_counts, face_indices

    @staticmethod
    def _parse_osm_edge(e: Any, mode: str):
        """Accept 2-, 3-, or 4-tuple OSM adjacency edges (legacy graphs)."""
        try:
            from younite.osm_navigation_extension.osm_graph_service import _edge_cost
        except Exception:
            return None
        if len(e) >= 4:
            nb, dist_cm = e[0], float(e[1])
            ecls = e[2] or "residential"
            access = e[3] if e[3] in ("yes", "no", "limited") else None
        elif len(e) == 3:
            nb, dist_cm, ecls = e[0], float(e[1]), (e[2] or "residential")
            access = None
        elif len(e) == 2:
            nb, dist_cm = e[0], float(e[1])
            ecls, access = "residential", None
        else:
            return None
        if _edge_cost(dist_cm, ecls, access, mode) is None:
            return None
        return nb, dist_cm, ecls, access

    @staticmethod
    def _write_mesh(
        stage: Any,
        verts: List[Tuple[float, float, float]],
        face_counts: List[int],
        face_indices: List[int],
    ) -> None:
        """Author the flat-quad route mesh + collider + translucent
        material on the session layer.

        ``UsdPhysics.CollisionAPI`` is what makes the overlay clickable:
        without it PhysX raycasts pass through to the ground (or
        whatever solid is behind the mesh) and the snap loses XZ
        accuracy whenever routes run close together. With the API
        applied, ``raycast_closest`` lands on the route top so the
        click world coord is exactly where the user aimed.

        Translucency requires three things together:

        * ``inputs:opacity`` < 1 on a ``UsdPreviewSurface``.
        * ``inputs:opacityThreshold = 0`` set **explicitly** — RTX
          falls back to alpha-cutout (binary masking, looks fully
          opaque) when the threshold attr is unauthored on some
          driver paths even though the spec default is 0.
        * ``subdivisionScheme = "none"`` on the mesh so it's treated
          as a flat polygon mesh, not a subdivision surface; the
          subdiv path goes through a different shader cache that has
          historically dropped translucency on the first sync.

        The ``rain_service`` material in this codebase (raindrops at
        opacity 0.3) uses exactly this minimal recipe and renders
        translucent — we mirror it here.
        """
        from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt

        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, session):
            UsdGeom.Xform.Define(stage, OVERLAY_ROOT)
            mesh = UsdGeom.Mesh.Define(stage, OVERLAY_MESH_PATH)
            mesh.CreatePointsAttr(
                Vt.Vec3fArray([Gf.Vec3f(*v) for v in verts])
            )
            mesh.CreateFaceVertexCountsAttr(Vt.IntArray(face_counts))
            mesh.CreateFaceVertexIndicesAttr(Vt.IntArray(face_indices))
            # Treat as flat polygon mesh, NOT a subdivision surface —
            # the catmullClark default routes the mesh through a
            # different RTX shader path that drops translucency for
            # session-layer prims authored after stage load.
            mesh.CreateSubdivisionSchemeAttr().Set(UsdGeom.Tokens.none)
            # Intentionally **no displayColor** — RTX's gprim sync path
            # picks up ``displayColor`` and uses it as the surface
            # albedo, bypassing the bound translucent material. The
            # symptom is exactly the "matte blue stripe with no
            # see-through" look. Authoring only ``UsdPreviewSurface``
            # (no displayColor fallback) keeps RTX on the material
            # path and preserves translucency.
            try:
                mesh.CreateDoubleSidedAttr(True)
            except Exception:
                pass
            try:
                mesh.GetVisibilityAttr().Set(UsdGeom.Tokens.inherited)
            except Exception:
                pass

            # ── Translucent emissive material ────────────────────────
            UsdGeom.Scope.Define(stage, f"{OVERLAY_ROOT}/Looks")
            material = UsdShade.Material.Define(stage, OVERLAY_MATERIAL_PATH)
            shader = UsdShade.Shader.Define(stage, OVERLAY_SHADER_PATH)
            shader.CreateIdAttr("UsdPreviewSurface")
            shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(
                Gf.Vec3f(*OVERLAY_COLOR)
            )
            # Tiny emissive boost — just lifts the glass out of deep
            # shadow. ``emissiveColor`` in ``UsdPreviewSurface`` is
            # **not** modulated by ``opacity``, so any meaningful value
            # gets added on top of the alpha-blended diffuse and reads
            # as a self-lit matte stripe regardless of how low the
            # opacity is. Keep this < 0.1 of diffuse.
            shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(
                Gf.Vec3f(
                    OVERLAY_COLOR[0] * OVERLAY_EMISSIVE_GAIN,
                    OVERLAY_COLOR[1] * OVERLAY_EMISSIVE_GAIN,
                    OVERLAY_COLOR[2] * OVERLAY_EMISSIVE_GAIN,
                )
            )
            shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(
                float(OVERLAY_OPACITY)
            )
            # Critical for RTX: without an explicitly-authored
            # ``opacityThreshold`` of 0, RTX treats ``opacity`` as a
            # binary alpha-cutout instead of alpha-blending. The
            # symptom is exactly what we saw — opaque matte-blue
            # surface with light reflections, no translucency at all.
            shader.CreateInput(
                "opacityThreshold", Sdf.ValueTypeNames.Float
            ).Set(0.0)
            # Sharp specular for glass-like sheen. Glass has a tight
            # highlight; muted roughness (>0.5) reads as chalk/matte.
            shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(
                float(OVERLAY_ROUGHNESS)
            )
            shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
            material.CreateSurfaceOutput().ConnectToSource(
                shader.ConnectableAPI(), "surface"
            )
            UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)

            # Collider for PhysX raycast picks. Triangle-mesh approxima-
            # tion preserves the exact route footprint — convex hulls
            # would balloon every short edge into a wedge that caught
            # rays well outside the visible quad.
            try:
                UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
                mesh_api = UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim())
                mesh_api.CreateApproximationAttr().Set("none")
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Click handler — sole decision point for everything that arrives
    # via ``younite.osm_route_overlay.click`` while the overlay is on
    # (the click router routes every pick through this channel when
    # the web sets ``intent: "osmRouteOverlayMarker"``). Resolves the
    # click into one of: route attach / lane change / same-chain
    # no-op / NavMesh fall-through / off-NavMesh OSM snap.
    # ------------------------------------------------------------------
    def _on_osm_route_overlay_click(self, evt: Any) -> None:
        """Handle a dedicated OSM-overlay click.

        Click semantics (the user's mental model):

        * **Click is for attach / detach / lane-change** — not for
          progressing along a route. Walking a route is what the Play
          FAB is for.
        * **NavMesh always wins when the click hits NavMesh-covered
          terrain** — even when an OSM route is drawn directly above
          that terrain. To deliberately walk a route over NavMesh
          ground, the user presses Play.
        * **The route is only walkable where NavMesh isn't** —
          bridges, elevated walkways, plazas outside the bake, and
          anywhere PhysX reports a "world" hit (no resolved prim,
          which by definition means off-NavMesh territory).

        Resolution order:

        1. **Dev force-snap** (``self._road_snap``) — bypass
           everything, snap to the nearest walkable OSM edge. Dev-only
           escape hatch for testing OSM routing on terrain that has
           NavMesh.
        2. **PhysX hit on the route mesh** — *always* an OSM action,
           never a NavMesh fall-through. Two sub-cases:
            * Player already attached AND clicked-edge is on the same
              degree-2 chain as the player's projection → **no-op**
              ("use Play to advance along this route").
            * Otherwise (unattached, or attached to a different chain)
              → snap to the projected route point and walk there
              (initial attach or lane change).
        3. **PhysX hit terrain on the NavMesh** — re-emit
           ``younite.navigation.requestPoint`` so the orchestrator
           handles it as a normal point-click. NavMesh always wins.
           The FAB hides via ``_on_nav_request → _set_attached(False)``.
        4. **PhysX hit terrain off the NavMesh, OR a "world" hit
           (no resolved prim)** — by definition off-NavMesh
           territory. Snap to the nearest visible route within
           ``SNAP_PROXIMITY_CM``; otherwise try the broader
           ``_snap_off_navmesh`` fallback (any walkable OSM edge,
           not just visible ones); otherwise re-emit a NavMesh
           request which will likely fail-quiet (out of bounds).

        Direct route traversal (cases 1, 2-walk, 4-snap) builds a
        polyline through visible OSM edges from the player to the
        snapped target and dispatches it directly to the auto-mover
        — no NavMesh query, no route composer, no periodic recalc.
        """
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(evt, "payload", None) or {})
            world_in = payload.get("world")
            if not isinstance(world_in, dict):
                return
            try:
                wx = float(world_in.get("x"))
                wy = float(world_in.get("y"))
                wz = float(world_in.get("z"))
            except (TypeError, ValueError):
                return

            pick_path = str(payload.get("pickPrimPath") or "")
            on_route_hit = pick_path.startswith(OVERLAY_ROOT)
            target = (wx, wy, wz)
            snap_reason = "none"
            snap_to_route = False
            same_chain_noop = False

            if self._road_snap:
                snapped = self._snap_off_navmesh(wx, wy, wz)
                if snapped is not None:
                    target = snapped
                    snap_reason = "road_snap_dev"
                    snap_to_route = True
            elif on_route_hit:
                # PhysX hit the route mesh — this is unambiguously an
                # OSM action. Project to the nearest visible edge to
                # recover the OSM-graph XZ from the slightly-offset
                # quad surface. NavMesh never wins here: the user
                # explicitly asked for click-on-route to be the
                # attach / lane-change gesture, with the Play FAB
                # being the only way to advance along a route.
                visible_hit = self._closest_point_on_edge(wx, wz, visible_only=True)
                if visible_hit is None:
                    snap_reason = "physx_route_no_edge"
                else:
                    target = (visible_hit[0], visible_hit[1], visible_hit[2])
                    player_xyz = self._get_player_xyz()
                    if (
                        self._player_attached
                        and player_xyz is not None
                        and self._is_same_chain_as_player(player_xyz, target)
                    ):
                        # Click landed on the same continuous chain
                        # the player is already on. Per the user
                        # model, this is "I want to keep going along
                        # this route" — which Play handles — so the
                        # click is a quiet no-op. Don't dispatch
                        # anything, don't detach, don't even nudge
                        # the camera.
                        snap_reason = (
                            f"same_chain dist={visible_hit[3]:.0f}cm"
                            " (use Play to advance)"
                        )
                        same_chain_noop = True
                    else:
                        snap_reason = (
                            f"route_attach dist={visible_hit[3]:.0f}cm"
                        )
                        snap_to_route = True
            elif self._visible:
                # PhysX hit terrain (or returned a "world" hit with no
                # resolved prim). NavMesh always wins for terrain on
                # the NavMesh; off-NavMesh hits (including all "world"
                # hits — they're off-NavMesh by definition) snap to
                # the OSM route as the natural fallback.
                from .route_composer.types import NAVMESH_TOLERANCE_CM

                visible_hit = self._closest_point_on_edge(wx, wz, visible_only=True)
                nm_dist = self._distance_to_navmesh((wx, wy, wz))
                # Treat "couldn't query NavMesh" the same as "far from
                # NavMesh" — better to attempt the OSM snap fallback
                # than to silently re-dispatch a NavMesh request that
                # will time out.
                off_navmesh = (
                    nm_dist is None or nm_dist > float(NAVMESH_TOLERANCE_CM)
                )

                if not off_navmesh:
                    # Terrain click on or very near the NavMesh —
                    # always falls through to the orchestrator,
                    # regardless of how close the route is. The user
                    # can deliberately walk the route via the Play
                    # FAB instead.
                    nearest = visible_hit[3] if visible_hit is not None else -1
                    snap_reason = (
                        f"jump_off nearest={nearest:.0f}cm"
                        f" nm_dist={nm_dist:.0f}cm"
                    )
                else:
                    # Click landed off the NavMesh (bridge / elevated
                    # path / area outside the bake / "world" hit on
                    # background geometry). Snap to the nearest
                    # visible route segment if the click is within
                    # ``SNAP_PROXIMITY_CM``; otherwise try the
                    # broader off-NavMesh OSM snap (which considers
                    # all walkable edges, not just visible ones).
                    nm_label = (
                        f" nm_dist={nm_dist:.0f}cm"
                        if nm_dist is not None
                        else " nm_unknown"
                    )
                    if (
                        visible_hit is not None
                        and visible_hit[3] <= SNAP_PROXIMITY_CM
                    ):
                        target = (visible_hit[0], visible_hit[1], visible_hit[2])
                        snap_reason = (
                            f"near_route dist={visible_hit[3]:.0f}cm{nm_label}"
                        )
                        snap_to_route = True
                    else:
                        snapped = self._snap_off_navmesh(wx, wy, wz)
                        if snapped is not None:
                            target = snapped
                            snap_reason = (
                                f"off_navmesh{nm_label}"
                                f" tol={float(NAVMESH_TOLERANCE_CM):.0f}cm"
                            )
                            snap_to_route = True
                        else:
                            snap_reason = f"off_navmesh_no_osm{nm_label}"

            print(
                f"[osm_route_overlay] click world=({wx:.0f},{wy:.0f},{wz:.0f}) "
                f"prim={pick_path or '(none)'} "
                f"-> target=({target[0]:.0f},{target[1]:.0f},{target[2]:.0f})"
                f" snap={snap_reason}"
            )

            # Same-chain no-op: don't dispatch anything, don't detach.
            # The player is still attached to the route, the Play FAB
            # stays visible, and the camera keeps its current yaw.
            if same_chain_noop:
                return

            if snap_to_route:
                player_xyz = self._get_player_xyz()
                if player_xyz is not None:
                    polyline = self._plan_visible_polyline(player_xyz, target)
                    if polyline and len(polyline) >= 2:
                        if self._dispatch_polyline_directly(polyline):
                            return
                        print(
                            "[osm_route_overlay] direct dispatch failed,"
                            " falling back to NavMesh request"
                        )
                    else:
                        print(
                            "[osm_route_overlay] visible polyline planning"
                            " returned nothing, falling back to NavMesh request"
                        )
                else:
                    print(
                        "[osm_route_overlay] player position unavailable,"
                        " falling back to NavMesh request"
                    )

            # Jump-off case (clean ground click on NavMesh) — and the
            # rare fallback when route planning failed. Clear the
            # direct-walk flag so the next route tap face-snaps the
            # camera fresh instead of inheriting yaw from the
            # interrupted route walk.
            self._direct_walk_active = False
            self._dispatch_nav_request(target, pick_path)
        except Exception as e:
            print(f"[osm_route_overlay] click handler failed: {e}")

    def _snap_off_navmesh(
        self, wx: float, wy: float, wz: float
    ) -> Optional[Tuple[float, float, float]]:
        """Off-NavMesh fallback snap — picks the closest walkable OSM
        segment regardless of visual filter. Used for the "click past
        NavMesh edge" case where the user might be aiming for a route
        that extends into residential / arterial territory.
        """
        any_hit = self._closest_point_on_edge(wx, wz, visible_only=False)
        if any_hit is None:
            return None
        return (any_hit[0], any_hit[1], any_hit[2])

    @staticmethod
    def _dispatch_nav_request(
        world: Tuple[float, float, float], pick_path: str
    ) -> None:
        try:
            import carb.eventdispatcher

            evt_payload = {
                "world": {
                    "x": float(world[0]),
                    "y": float(world[1]),
                    "z": float(world[2]),
                },
            }
            if pick_path:
                evt_payload["pickPrimPath"] = pick_path
            carb.eventdispatcher.get_eventdispatcher().dispatch_event(
                "younite.navigation.requestPoint",
                evt_payload,
            )
        except Exception as e:
            print(f"[osm_route_overlay] re-dispatch nav request failed: {e}")

    # ------------------------------------------------------------------
    def _dispatch_status(self, ok: bool, error: str) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(
                "osmRouteOverlayStatus",
                {"success": ok, "error": error or None},
            )
        except Exception:
            pass

    def _active_osm_mode(self) -> str:
        cache = self._mode_cache
        if cache is None:
            return "walking"
        try:
            mode = cache.get_active_mode()
        except Exception:
            return "walking"
        return mode if mode in ("walking", "wheelchair") else "walking"

    def _ensure_osm_graph(self):
        if self._osm_graph is not None and getattr(self._osm_graph, "is_loaded", False):
            return self._osm_graph
        try:
            from younite.osm_navigation_extension.osm_graph_service import OsmGraphService

            if self._osm_graph is None:
                self._osm_graph = OsmGraphService()
            self._osm_graph.load()
            return self._osm_graph if self._osm_graph.is_loaded else None
        except Exception as e:
            print(f"[osm_route_overlay] OSM graph load failed: {e}")
            return None

    def _get_osm_roads_offset(self) -> Tuple[float, float, float]:
        if self._osm_roads_offset is not None:
            return self._osm_roads_offset
        try:
            import omni.usd
            from pxr import UsdGeom

            stage = omni.usd.get_context().get_stage()
            if stage:
                prim = stage.GetPrimAtPath(OSM_ROADS_PRIM)
                if prim and prim.IsValid():
                    xform = UsdGeom.Xformable(prim)
                    for op in xform.GetOrderedXformOps():
                        if op.GetOpName() == "xformOp:translate":
                            t = op.Get()
                            self._osm_roads_offset = (float(t[0]), float(t[1]), float(t[2]))
                            return self._osm_roads_offset
        except Exception:
            pass
        self._osm_roads_offset = (0.0, 0.0, 0.0)
        return self._osm_roads_offset

    def _closest_point_on_edge(
        self,
        world_x: float,
        world_z: float,
        *,
        visible_only: bool = True,
    ) -> Optional[Tuple[float, float, float, float]]:
        """Return ``(x, y, z, dist_xz)`` of the nearest point on any
        walkable OSM segment to the world XZ click.

        ``visible_only=True`` (default) restricts the search to edges
        whose class is in :data:`VISUAL_EDGE_CLASSES` — used for the
        "tap on the visible route" snap. ``visible_only=False`` falls
        back to *any* mode-walkable edge — used for the "click past
        the NavMesh edge" fallback so users can still escape into
        residential/arterial-only territory.

        ``y`` is linearly interpolated from the two segment endpoints
        — that's the OSM-graph terrain height (the composer re-snaps
        to the NavMesh / ground anyway).

        Snapping to the projection point — not the nearest endpoint —
        is what lets users "keep clicking along it": each tap moves
        them precisely to where they tapped, so progressive forward
        taps walk progressively forward along the OSM route.
        """
        graph = self._ensure_osm_graph()
        if graph is None:
            return None
        ox, _, oz = self._get_osm_roads_offset()
        cx = world_x - ox
        cz = world_z - oz

        nodes = getattr(graph, "_nodes", {}) or {}
        adj = getattr(graph, "_adj", {}) or {}
        mode = self._active_osm_mode()

        best_d2 = float("inf")
        best: Optional[Tuple[float, float, float]] = None
        seen: Set[Tuple[str, str]] = set()

        for nid, neighbors in adj.items():
            ac = nodes.get(nid)
            if not ac or len(ac) < 3:
                continue
            ax, ay, az = float(ac[0]), float(ac[1]), float(ac[2])
            for e in neighbors:
                pe = self._parse_osm_edge(e, mode)
                if pe is None:
                    continue
                nb, _dist, ecls, _acc = pe
                if visible_only and ecls not in VISUAL_EDGE_CLASSES:
                    continue
                key = (nid, nb) if nid < nb else (nb, nid)
                if key in seen:
                    continue
                seen.add(key)
                bc = nodes.get(nb)
                if not bc or len(bc) < 3:
                    continue
                bx, by, bz = float(bc[0]), float(bc[1]), float(bc[2])
                dx = bx - ax
                dz = bz - az
                seg_len2 = dx * dx + dz * dz
                if seg_len2 < 1.0:
                    continue
                t = ((cx - ax) * dx + (cz - az) * dz) / seg_len2
                if t < 0.0:
                    t = 0.0
                elif t > 1.0:
                    t = 1.0
                px = ax + t * dx
                pz = az + t * dz
                ex = px - cx
                ez = pz - cz
                d2 = ex * ex + ez * ez
                if d2 < best_d2:
                    best_d2 = d2
                    py = ay + t * (by - ay)
                    best = (px, py, pz)

        if best is None:
            return None
        return (best[0] + ox, best[1], best[2] + oz, math.sqrt(best_d2))

    def _closest_visible_edge_endpoints(
        self, world_x: float, world_z: float
    ) -> Optional[Tuple[Tuple[float, float, float], float, str, str, float]]:
        """Closest visible edge to a world XZ point.

        Returns ``(proj_xyz_world, dist_xz_cm, node_a_id, node_b_id, t)``
        where ``t`` is the parameter along ``A → B`` of the projection
        (``0`` at A, ``1`` at B). The projection ``y`` is the linearly
        interpolated edge-endpoint elevation, brought back into world
        space with the OSM offset.

        Returns ``None`` if no visible edge is loaded yet.
        """
        if not self._visible_adj or not self._visible_node_pos:
            return None
        ox, _, oz = self._get_osm_roads_offset()
        cx = world_x - ox
        cz = world_z - oz

        best_d2 = float("inf")
        best: Optional[Tuple[Tuple[float, float, float], str, str, float]] = None
        seen: Set[Tuple[str, str]] = set()

        for nid, neighbors in self._visible_adj.items():
            ac = self._visible_node_pos.get(nid)
            if ac is None:
                continue
            ax, ay, az = ac
            for nb, _d in neighbors:
                key = (nid, nb) if nid < nb else (nb, nid)
                if key in seen:
                    continue
                seen.add(key)
                bc = self._visible_node_pos.get(nb)
                if bc is None:
                    continue
                bx, by, bz = bc
                dx = bx - ax
                dz = bz - az
                seg_len2 = dx * dx + dz * dz
                if seg_len2 < 1.0:
                    continue
                t = ((cx - ax) * dx + (cz - az) * dz) / seg_len2
                if t < 0.0:
                    t = 0.0
                elif t > 1.0:
                    t = 1.0
                px = ax + t * dx
                pz = az + t * dz
                ex = px - cx
                ez = pz - cz
                d2 = ex * ex + ez * ez
                if d2 < best_d2:
                    best_d2 = d2
                    py = ay + t * (by - ay)
                    best = ((px + ox, py, pz + oz), nid, nb, t)

        if best is None:
            return None
        proj, na, nb, t = best
        return (proj, math.sqrt(best_d2), na, nb, t)

    @staticmethod
    def _xz_dist(
        a: Tuple[float, float, float], b: Tuple[float, float, float]
    ) -> float:
        dx = a[0] - b[0]
        dz = a[2] - b[2]
        return math.sqrt(dx * dx + dz * dz)

    def _node_world_pos(
        self, nid: str
    ) -> Optional[Tuple[float, float, float]]:
        """Resolve a visible-subgraph node id to its world-space XYZ.

        The cached ``_visible_node_pos`` is in OSM-graph local space
        (offset by ``_get_osm_roads_offset()``); every consumer needs
        the world coordinate, so consolidate the offset add here.
        """
        pos = self._visible_node_pos.get(nid)
        if pos is None:
            return None
        ox, _, oz = self._get_osm_roads_offset()
        return (pos[0] + ox, pos[1], pos[2] + oz)

    def _node_degree(self, nid: str) -> int:
        """Visible-subgraph degree of ``nid``. Used by the auto-advance
        planner to detect junctions (degree ≥ 3) and dead-ends
        (degree == 1)."""
        return len(self._visible_adj.get(nid, ()))

    def _player_chain_edges(
        self, player_xyz: Tuple[float, float, float]
    ) -> Set[frozenset]:
        """Set of edges (each as ``frozenset({node_a, node_b})``) on
        the same continuous degree-2 chain as the player's current
        nearest visible edge.

        A "chain" is the run of degree-2 edges between two
        junctions / dead-ends. Click-while-attached on any edge in
        this set should be a no-op (the user expressed a strong
        preference: walking *along* a route is what Play is for, click
        is reserved for attach / detach / lane-change).

        Returns an empty set if the player isn't near any visible
        edge — in that case the caller treats every click as a
        lane-change attempt.
        """
        if not self._visible_adj:
            return set()
        proj = self._closest_visible_edge_endpoints(player_xyz[0], player_xyz[2])
        if proj is None:
            return set()
        _, _, na, nb, _ = proj
        edges: Set[frozenset] = {frozenset((na, nb))}

        # Walk both directions from the player's edge, following
        # degree-2 nodes, collecting every edge until a junction
        # (degree ≥ 3) or dead-end (degree == 1).
        for came_from, start in ((nb, na), (na, nb)):
            prev = came_from
            cur = start
            for _ in range(MAX_AUTO_ADVANCE_HOPS):
                deg = self._node_degree(cur)
                if deg >= 3 or deg == 1:
                    break
                nxt: Optional[str] = None
                for nb_id, _w in self._visible_adj.get(cur, ()):
                    if nb_id != prev:
                        nxt = nb_id
                        break
                if nxt is None:
                    break
                edges.add(frozenset((cur, nxt)))
                prev = cur
                cur = nxt
        return edges

    def _is_same_chain_as_player(
        self,
        player_xyz: Tuple[float, float, float],
        click_xyz: Tuple[float, float, float],
    ) -> bool:
        """True when the click target's nearest visible edge is on the
        same degree-2 chain as the player's projection — i.e. Play
        could walk the player to the click point without ever
        choosing a junction direction.
        """
        chain_edges = self._player_chain_edges(player_xyz)
        if not chain_edges:
            return False
        proj = self._closest_visible_edge_endpoints(click_xyz[0], click_xyz[2])
        if proj is None:
            return False
        _, _, ca, cb, _ = proj
        return frozenset((ca, cb)) in chain_edges

    def _dijkstra_visible(
        self, src: str, dsts: Set[str]
    ) -> Dict[str, Tuple[float, Optional[str]]]:
        """Multi-target Dijkstra over the visible subgraph.

        Stops once every node in ``dsts`` has been settled, so the
        common-case "nearby targets" runs very fast even on the full
        graph (~thousand nodes).

        Returns ``{node_id: (cost_cm, predecessor_id)}`` for every
        settled node.
        """
        dist: Dict[str, float] = {src: 0.0}
        prev: Dict[str, Optional[str]] = {src: None}
        pq: List[Tuple[float, str]] = [(0.0, src)]
        remaining = set(dsts)
        remaining.discard(src)
        while pq and remaining:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, float("inf")):
                continue
            if u in remaining:
                remaining.discard(u)
            for v, w in self._visible_adj.get(u, ()):
                nd = d + w
                if nd < dist.get(v, float("inf")):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq, (nd, v))
        return {n: (dist[n], prev.get(n)) for n in dist}

    def _plan_visible_polyline(
        self,
        player_xyz: Tuple[float, float, float],
        target_xyz: Tuple[float, float, float],
    ) -> Optional[List[Tuple[float, float, float]]]:
        """Build a polyline from the player to the click target through
        visible OSM edges.

        Returns the full sequence the auto-mover should walk:
        ``[player, entry_proj, ...graph_node_path..., exit_proj, target]``
        with adjacent duplicates collapsed. Returns ``None`` if no
        visible edge is reachable from either end.
        """
        if not self._visible_adj:
            return None

        entry = self._closest_visible_edge_endpoints(player_xyz[0], player_xyz[2])
        exit_ = self._closest_visible_edge_endpoints(target_xyz[0], target_xyz[2])
        if entry is None or exit_ is None:
            return None

        entry_proj, _, ea, eb, _ = entry
        exit_proj, _, xa, xb, _ = exit_

        # Same edge — no graph traversal needed.
        same_edge = {ea, eb} == {xa, xb}
        if same_edge:
            return self._dedupe_polyline([
                player_xyz, entry_proj, exit_proj, target_xyz,
            ])

        # Pick the (entry_node, exit_node) pair that minimises the
        # **total walking distance** from the player's actual position
        # to the click target — not just the graph cost between
        # endpoints. Pure-Dijkstra picks the cheapest A↔C edge cost,
        # but if the player is mid-edge near B and B↔D is only slightly
        # more expensive in graph terms, the player ends up backtracking
        # to A first (visible "circle around" feel). Adding the
        # player→entry and exit→target legs to the comparison makes the
        # planner naturally prefer "keep walking forward, then turn"
        # over "turn around, walk back, then turn".
        targets = {xa, xb}

        best_total = float("inf")
        best_nodes: Optional[List[str]] = None
        best_entry_node: Optional[str] = None
        best_exit_node: Optional[str] = None

        for src in (ea, eb):
            if src not in self._visible_adj:
                continue
            src_world = self._node_world_pos(src)
            if src_world is None:
                continue
            player_to_entry = self._xz_dist(player_xyz, src_world)
            settled = self._dijkstra_visible(src, targets)
            for tgt in targets:
                rec = settled.get(tgt)
                if rec is None:
                    continue
                tgt_world = self._node_world_pos(tgt)
                if tgt_world is None:
                    continue
                exit_to_target = self._xz_dist(tgt_world, target_xyz)
                total = player_to_entry + rec[0] + exit_to_target
                if total < best_total:
                    path: List[str] = []
                    cur: Optional[str] = tgt
                    while cur is not None:
                        path.append(cur)
                        cur = settled.get(cur, (0.0, None))[1]
                    path.reverse()
                    if path and path[0] == src:
                        best_total = total
                        best_nodes = path
                        best_entry_node = src
                        best_exit_node = tgt

        if best_nodes is None:
            # Disconnected components in the visible subgraph (rare).
            # Fall back to the straight-line entry → exit polyline; the
            # auto-mover will walk it anyway, even if it cuts a corner.
            print(
                "[osm_route_overlay] visible subgraph: no path between"
                f" entry={ea}/{eb} and exit={xa}/{xb}"
            )
            return self._dedupe_polyline([
                player_xyz, entry_proj, exit_proj, target_xyz,
            ])

        node_pts: List[Tuple[float, float, float]] = []
        for nid in best_nodes:
            np_ = self._node_world_pos(nid)
            if np_ is not None:
                node_pts.append(np_)

        # Drop ``entry_proj`` if it would force a backtrack: when the
        # projection sits on the *opposite* side of the player from the
        # chosen entry node (i.e. player has already walked past the
        # perpendicular foot toward ``best_entry_node``), inserting
        # entry_proj makes the auto-mover walk player → backward to
        # entry_proj → forward to entry_node — the "circle around"
        # the user described. Same logic for ``exit_proj`` against the
        # exit node.
        entry_node_world = (
            self._node_world_pos(best_entry_node) if best_entry_node else None
        )
        exit_node_world = (
            self._node_world_pos(best_exit_node) if best_exit_node else None
        )

        polyline: List[Tuple[float, float, float]] = [player_xyz]
        if entry_node_world is not None and self._projection_is_forward(
            player_xyz, entry_proj, entry_node_world
        ):
            polyline.append(entry_proj)
        polyline.extend(node_pts)
        if exit_node_world is not None and self._projection_is_forward(
            exit_node_world, exit_proj, target_xyz
        ):
            polyline.append(exit_proj)
        polyline.append(target_xyz)
        return self._dedupe_polyline(polyline)

    @staticmethod
    def _projection_is_forward(
        a: Tuple[float, float, float],
        proj: Tuple[float, float, float],
        b: Tuple[float, float, float],
    ) -> bool:
        """True when ``proj`` lies between ``a`` and ``b`` along the
        XZ direction ``a → b`` (i.e. inserting ``proj`` between them in
        a polyline does *not* cause a backtrack).

        Implemented as a sign check on ``dot(a→proj, a→b)``: positive
        means proj is on the forward side of a; we additionally require
        the projected length to be ≤ ``|a→b|`` so a stray projection
        past b doesn't get inserted as a forward overshoot.
        """
        ax, _, az = a
        px, _, pz = proj
        bx, _, bz = b
        vx = bx - ax
        vz = bz - az
        v_len2 = vx * vx + vz * vz
        if v_len2 < 1.0:
            return False
        t = ((px - ax) * vx + (pz - az) * vz) / v_len2
        return 0.0 <= t <= 1.0

    @staticmethod
    def _dedupe_polyline(
        pts: List[Tuple[float, float, float]],
    ) -> List[Tuple[float, float, float]]:
        """Drop adjacent waypoints that are within ~1 cm XZ of each
        other so the auto-mover doesn't waste a tick advancing through
        zero-length segments.
        """
        if not pts:
            return pts
        out: List[Tuple[float, float, float]] = [pts[0]]
        for p in pts[1:]:
            last = out[-1]
            dx = p[0] - last[0]
            dz = p[2] - last[2]
            if dx * dx + dz * dz > 1.0:
                out.append(p)
        return out

    # ------------------------------------------------------------------
    # Direct auto-mover dispatch
    # ------------------------------------------------------------------

    def _get_player_xyz(self) -> Optional[Tuple[float, float, float]]:
        try:
            import omni.usd
            from pxr import Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return None
            prim = stage.GetPrimAtPath("/World/PlayerCharacter")
            if not (prim and prim.IsValid()):
                return None
            xf = UsdGeom.Xformable(prim)
            m = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            t = m.ExtractTranslation()
            return (float(t[0]), float(t[1]), float(t[2]))
        except Exception:
            return None

    def _get_player_forward_xz(self) -> Optional[Tuple[float, float]]:
        """Return the player's normalised XZ look direction.

        Read from the live world transform of
        ``/World/PlayerCharacter/first_person_camera`` (USD camera
        convention: ``-Z`` in local space is the look vector). Going
        through the prim transform — rather than the carb settings the
        bird-eye marker uses — guarantees we get the *current* yaw
        even if the input loop hasn't ticked recently (e.g. the user
        just stopped panning the camera and pressed Play).
        """
        try:
            import omni.usd
            from pxr import Gf, Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return None
            cam = stage.GetPrimAtPath("/World/PlayerCharacter/first_person_camera")
            if not (cam and cam.IsValid()):
                return None
            xf = UsdGeom.Xformable(cam)
            m = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            fwd = m.TransformDir(Gf.Vec3d(0.0, 0.0, -1.0))
            fx = float(fwd[0])
            fz = float(fwd[2])
            h = math.hypot(fx, fz)
            if h < 1e-6:
                return None
            return (fx / h, fz / h)
        except Exception:
            return None

    def _plan_auto_advance_polyline(
        self,
        player_xyz: Tuple[float, float, float],
        forward_xz: Tuple[float, float],
    ) -> Optional[List[Tuple[float, float, float]]]:
        """Plan a polyline that walks the player from their current
        position along the route they are on, in the direction they
        are facing, to the *next* visible junction (degree ≥ 3) or
        dead-end (degree == 1).

        Two regimes:

        * **Standing at a junction.** If the nearest visible node is
          within ``AT_JUNCTION_RADIUS_CM`` and is itself a junction,
          we skip edge projection and pick the outgoing edge whose
          direction is most aligned with the camera forward — the
          "tap a route to turn, press Play to keep going straight"
          gesture the user designed for.
        * **Mid-edge.** Project to the nearest visible edge. The two
          edge endpoints split the world into "behind" / "ahead";
          whichever has the higher dot product with the forward
          vector becomes the first node we walk to. The chain walker
          then follows degree-2 hops until it reaches a junction or
          dead-end.

        Returns ``None`` when the player isn't on/near a visible
        route (``proj_dist > NEAR_ROUTE_RADIUS_CM``) — the FAB
        treats this as "nothing to advance along, do nothing".
        """
        if not self._visible_adj or not self._visible_node_pos:
            return None
        fx, fz = forward_xz

        nearest_node: Optional[str] = None
        nearest_d2 = float("inf")
        for nid in self._visible_node_pos:
            nw = self._node_world_pos(nid)
            if nw is None:
                continue
            dx = nw[0] - player_xyz[0]
            dz = nw[2] - player_xyz[2]
            d2 = dx * dx + dz * dz
            if d2 < nearest_d2:
                nearest_d2 = d2
                nearest_node = nid

        radius2 = AT_JUNCTION_RADIUS_CM * AT_JUNCTION_RADIUS_CM
        at_junction = (
            nearest_node is not None
            and nearest_d2 <= radius2
            and self._node_degree(nearest_node) >= 3
        )

        if at_junction:
            assert nearest_node is not None
            jw = self._node_world_pos(nearest_node)
            if jw is None:
                return None
            best_nb: Optional[str] = None
            best_dot = -2.0
            for nb, _w in self._visible_adj.get(nearest_node, ()):
                nbw = self._node_world_pos(nb)
                if nbw is None:
                    continue
                dx = nbw[0] - jw[0]
                dz = nbw[2] - jw[2]
                ln = math.hypot(dx, dz)
                if ln < 1.0:
                    continue
                dot = (dx / ln) * fx + (dz / ln) * fz
                if dot > best_dot:
                    best_dot = dot
                    best_nb = nb
            if best_nb is None:
                return None
            chain = self._traverse_chain_to_junction(nearest_node, best_nb)
            if not chain:
                return None
            return self._dedupe_polyline([player_xyz, *chain])

        proj = self._closest_visible_edge_endpoints(player_xyz[0], player_xyz[2])
        if proj is None:
            return None
        proj_xyz, proj_dist, na, nb, _t = proj
        if proj_dist > NEAR_ROUTE_RADIUS_CM:
            return None
        naw = self._node_world_pos(na)
        nbw = self._node_world_pos(nb)
        if naw is None or nbw is None:
            return None

        # Forward endpoint is whichever of (na, nb) has the higher
        # dot product with the forward vector measured from the
        # projection foot. ``prev_node`` is the *behind* endpoint; the
        # chain walker uses it to pick the next neighbor that isn't a
        # back-step.
        dot_a = (naw[0] - proj_xyz[0]) * fx + (naw[2] - proj_xyz[2]) * fz
        dot_b = (nbw[0] - proj_xyz[0]) * fx + (nbw[2] - proj_xyz[2]) * fz
        if dot_a >= dot_b:
            prev_node, next_node = nb, na
        else:
            prev_node, next_node = na, nb

        polyline: List[Tuple[float, float, float]] = [player_xyz]
        next_world = self._node_world_pos(next_node)
        if next_world is not None and self._projection_is_forward(
            player_xyz, proj_xyz, next_world
        ):
            polyline.append(proj_xyz)
        chain = self._traverse_chain_to_junction(prev_node, next_node)
        polyline.extend(chain)
        return self._dedupe_polyline(polyline)

    def _traverse_chain_to_junction(
        self,
        prev_node: str,
        cur_node: str,
    ) -> List[Tuple[float, float, float]]:
        """Walk forward along the visible subgraph through degree-2
        nodes, starting at ``cur_node`` (with ``prev_node`` as the
        "came-from" guard so the first hop doesn't immediately
        back-step).

        Stops as soon as ``cur_node`` is a junction (degree ≥ 3) or a
        dead-end (degree == 1). Returns the list of node world
        positions visited, in order — empty if the visible subgraph
        is unexpectedly missing either node.
        """
        out: List[Tuple[float, float, float]] = []
        visited: Set[str] = {prev_node}
        prev = prev_node
        cur = cur_node
        for _ in range(MAX_AUTO_ADVANCE_HOPS):
            cw = self._node_world_pos(cur)
            if cw is None:
                break
            out.append(cw)
            deg = self._node_degree(cur)
            if deg >= 3 or deg == 1:
                break
            if cur in visited:
                break
            visited.add(cur)
            nxt: Optional[str] = None
            for nb, _w in self._visible_adj.get(cur, ()):
                if nb != prev:
                    nxt = nb
                    break
            if nxt is None:
                break
            prev = cur
            cur = nxt
        return out

    def _stop_player_route_engine(self) -> None:
        """Silence the route engine's player route so its periodic recalc
        doesn't overwrite the polyline we are about to dispatch.

        No-op when no route exists (most route-only sessions). Done
        synchronously through the injected service handle so we never
        race with our own ``navmeshRouteWaypoints`` dispatch.
        """
        svc = self._navmesh_route_service
        if svc is None:
            return
        try:
            svc.stop_route("player")
        except Exception as e:
            print(f"[osm_route_overlay] stop_route(player) failed: {e}")

    def _dispatch_polyline_directly(
        self, polyline: List[Tuple[float, float, float]]
    ) -> bool:
        """Feed the auto-mover a hand-built polyline as if it were a
        normal NavMesh route. Returns True on success.

        We mimic the exact payload shape the route engine produces:

        - ``routeId="player"`` so ``PointClickAutoMover`` accepts it.
        - ``success=True`` so the mover engages instead of stopping.
        - ``segmentSpeeds`` filled with ``OSM_SEGMENT_SPEED`` so the
          city-flyover pacing matches the composer's OSM bridges.
        - ``segmentClasses`` filled with ``"pedestrian"`` so the
          path-class transition log stays informative.
        - ``faceDirection=True`` so the camera turns toward the first
          segment on dispatch (same kick the route engine emits).
        """
        if not polyline or len(polyline) < 2:
            return False

        self._stop_player_route_engine()

        try:
            from younite.messaging_core_extension.message_utils import (
                dispatch_to_events2,
            )
        except Exception as e:
            print(f"[osm_route_overlay] dispatch import failed: {e}")
            return False

        # Force the orchestrator + auto-mover into ``pointClick`` /
        # ``autoMove=True`` for the player route before we feed the
        # polyline. Without this, ``PointClickAutoMover.on_route_waypoints``
        # accepts the waypoints but never flips ``_active=True`` because
        # the prior walk's completion handler dispatched
        # ``navigationStateSet { autoMove: false }`` from the web — so
        # the player just stands on the cached polyline forever.
        #
        # ``endPos`` / ``endpointPath`` are explicitly nulled so the
        # orchestrator's ``_apply_state`` returns early (no ``end_ref``
        # → no ``navmeshRouteCalculate``) and the route engine stays
        # silent. The downstream ``navmeshRouteWaypoints`` dispatch is
        # what actually drives movement.
        try:
            dispatch_to_events2(
                "navigationStateSet",
                {
                    "movementMode": "pointClick",
                    "autoMove": True,
                    "routeId": "player",
                    "endPos": None,
                    "endpointPath": None,
                    "drawPath": False,
                    "useComposer": False,
                },
            )
        except Exception as e:
            print(f"[osm_route_overlay] navigationStateSet prime failed: {e}")

        # Only snap-face the camera on the very first route dispatch
        # of a session (or after a long pause). On follow-up taps while
        # the player is still walking, ``faceDirection: True`` causes
        # the camera to hard-snap to the new first segment, which reads
        # as a disorienting "blink / restart" — the user already has
        # the camera roughly pointed where they want to go (otherwise
        # they wouldn't have just clicked there). Letting the
        # auto-mover's exponential yaw smoother turn naturally toward
        # the next segment is much less jarring.
        face_direction = not self._direct_walk_active

        seg_count = len(polyline) - 1
        payload = {
            "routeId": "player",
            "success": True,
            "points": [[p[0], p[1], p[2]] for p in polyline],
            "segmentSpeeds": [float(OSM_ROUTE_WALK_SPEED)] * seg_count,
            "segmentClasses": ["pedestrian"] * seg_count,
            "faceDirection": face_direction,
        }
        try:
            dispatch_to_events2("navmeshRouteWaypoints", payload)
            self._direct_walk_active = True
            self._set_attached(True)
            print(
                f"[osm_route_overlay] direct polyline dispatched"
                f" pts={len(polyline)} speed={float(OSM_ROUTE_WALK_SPEED):.1f}"
                f" face={face_direction}"
            )
            return True
        except Exception as e:
            print(f"[osm_route_overlay] dispatch_to_events2 failed: {e}")
            return False

    def _distance_to_navmesh(self, world: Tuple[float, float, float]) -> Optional[float]:
        cache = self._mode_cache
        if cache is None:
            return None
        try:
            nm = cache.get_active_navmesh()
        except Exception:
            return None
        if nm is None:
            return None
        try:
            import carb

            r = nm.query_closest_point(target=carb.Float3(world[0], world[1], world[2]))
            if r is None:
                return float("inf")
            cp, _ = r
            dx = float(cp.x) - world[0]
            dz = float(cp.z) - world[2]
            return math.sqrt(dx * dx + dz * dz)
        except Exception:
            return None
