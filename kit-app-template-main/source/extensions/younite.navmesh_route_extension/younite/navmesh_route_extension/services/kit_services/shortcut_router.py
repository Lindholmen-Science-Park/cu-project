"""
Shortcut router — Dijkstra over a tiny augmented graph that adds
"teleport edges" (elevators, future bus stops, tunnels...) to the
walkable NavMesh.

Phase 1 of the shortcut feature ships elevators only, but the schema
and graph are intentionally type-agnostic: a ``group`` is "any set of
nodes the player can hop between for a fixed cost", and the only thing
the router cares about is the per-edge cost and the entrance / exit
world positions. New shortcut types (bus stops, tunnels, stairs, …)
land later by adding new groups to ``shortcuts.json`` with a different
``type`` field — no router changes required.

The router is dependency-light by design:

* ``walk_length_cm(start, end)``: caller-supplied callback, typically
  :func:`navmesh_path_length_cm`. Lets us keep the router free of
  navmesh imports and Kit-specific globals — same module is callable
  from unit tests with a stub callback.
* USD scan: lazy import of ``omni.usd`` inside ``_scan_node_positions``;
  module import never touches Kit so loading the extension is safe.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from heapq import heappop, heappush
from typing import Callable, Dict, List, Optional, Sequence, Tuple


Vec3 = Tuple[float, float, float]


# Travel-time budget mapped onto Dijkstra "distance" units (cm) so a
# shortcut hop competes with raw walking length on the same scale. We
# convert seconds → cm using the auto-mover base walk speed (~1.3 m/s
# = 130 cm/s); 6 s of elevator travel ≈ 780 cm of walking, which is
# what the Dijkstra graph compares against.
_DEFAULT_WALK_CM_PER_SEC = 130.0

# Reject elevator exits that are clearly the wrong vertical move (e.g.
# ride section-A lift down to basement then walk back up past the start
# to a same-tier seat).  Stage units = cm.
_ELEVATOR_GOAL_DY_CM = 80.0
# Wrong-way vs **start** (rode opposite to net goal vs player).
_ELEVATOR_BACKTRACK_DY_CM = 450.0
# For small |start→end| vertical span: reject exits far below/above *both*
# endpoints (e.g. basement when start and seat are both concourse).
_ELEVATOR_SAME_BAND_SPAN_CM = 900.0
_ELEVATOR_BASEMENT_DIP_BELOW_LOW_CM = 280.0
# For non-section destinations (POIs, generic positions): "destination
# must be on this floor" threshold used in prefer mode. A lift only
# "delivers" you to a non-section destination if the destination sits
# on one of its landings — otherwise you ride to a different floor and
# then climb stairs anyway. ~100 cm is a few stair-steps of slack for
# tier-aligned restrooms / lobbies that may sit a couple of steps above
# the concourse landing.  ``quiet_zone_03`` ("Quiet area 01" at y=1942)
# is 20 cm above ``elevator_1.floor_0`` (y=1922) → inside the window.
# This rule does **not** apply to seat routes — section-aware gating
# (see ``_eligible_for_lift_by_section``) handles those because seat Y
# is the seat itself, not the concourse the seat is entered from.
_ELEVATOR_EXIT_TO_DEST_MAX_CM = 100.0

# Section → allowed-elevator-groups policy lives in
# ``shortcuts.json``: every group declares which seat sections it may
# serve via its optional ``servesSections`` field (parsed into
# ``ShortcutGroup.serves_sections``). ``find_best_plan`` builds the
# inverted view at call-time so the JSON stays the single source of
# truth — adding ``elevator_3`` on the GH/DEF side just needs a new
# group entry with ``"servesSections": ["E","F","H"]`` and matching
# Xforms in ``nav_shortcuts_layer.usda``; no Python edit required.
#
# Layout summary (see ``nav_shortcuts_layer.usda`` + ring waypoints):
#   * ``elevator_1`` (-152, …, -5121) — section A side, basement / POIs
#     only (``"servesSections": []``).
#   * ``elevator_2`` (-4318, …, -672) — OP/RS side, serves upper P + S
#     (``"servesSections": ["P","S"]``).
#
# When adding a new upper seat section in
# ``waypoint_router.UPPER_SECTION_BRANCH``, also add it to one of the
# elevator groups' ``servesSections`` in ``shortcuts.json`` — without
# that, the section gate in ``find_best_plan`` will reject the route
# and the player will walk the staircase. Sections with no nearby lift
# (E / F / H today) are intentionally absent from any
# ``servesSections`` and stay walking-only until a new elevator entry
# adds them.

# Optional margin allowing the lift to beat direct walking by this
# fraction. Default 0.0 → strict shortest (a hop must produce a lower
# total than the direct walk to win). Bias toward lifts is expressed
# via the explicit ``prefer_shortcut`` flag (see the "Prefer elevators"
# dev toggle), not via slack — keep this at 0 unless we want to bring
# back the soft preference globally.
_SHORTCUT_SLACK_FRACTION = 0.0


def _skip_hop_exit_vertical_backtrack(
    start: Vec3,
    end: Vec3,
    exit_pos: Vec3,
    *,
    prefer_mode: bool = False,
    apply_landing_y_check: bool = True,
) -> bool:
    """True if this hop exit should be discarded (wrong-way vertical).

    * Seat meaningfully **above** player but exit **well below** start →
      rode down then must climb back up (basement detour).
    * Symmetric case: seat below player but exit **well above** start.
    * **Same-band** trips (|ΔY| start→end small): exit far below **both**
      or far above **both** endpoints — never useful for a nearby seat.
    * **Prefer mode + non-section route — exit must land at the
      destination's floor.** The lift exit Y must be within
      ``_ELEVATOR_EXIT_TO_DEST_MAX_CM`` (~100 cm) of the destination Y.
      Otherwise the lift drops you on a different floor and you have to
      climb stairs to finish the trip. Used for POIs / generic
      positions where the destination Y *is* the floor it sits on.
      Disabled (``apply_landing_y_check=False``) for seat routes — the
      seat Y is the bowl tier itself, not the concourse the seat is
      entered from, so this rule would wrongly reject the lift for an
      upper-section seat that legitimately enters via the upper
      concourse (e.g. P-35-5 at y=3765 entered via upper concourse at
      y=2836). Section-aware gating in ``find_best_plan`` handles seat
      routes instead.
    """
    sy = float(start[1])
    ey = float(end[1])
    xy = float(exit_pos[1])
    goal = ey - sy
    span = abs(goal)

    if goal > _ELEVATOR_GOAL_DY_CM:
        if xy < sy - _ELEVATOR_BACKTRACK_DY_CM:
            return True
    elif goal < -_ELEVATOR_GOAL_DY_CM:
        if xy > sy + _ELEVATOR_BACKTRACK_DY_CM:
            return True

    if span < _ELEVATOR_SAME_BAND_SPAN_CM:
        low = min(sy, ey)
        high = max(sy, ey)
        if xy < low - _ELEVATOR_BASEMENT_DIP_BELOW_LOW_CM:
            return True
        if xy > high + _ELEVATOR_BASEMENT_DIP_BELOW_LOW_CM:
            return True

    if prefer_mode and apply_landing_y_check:
        if abs(xy - ey) > _ELEVATOR_EXIT_TO_DEST_MAX_CM:
            return True
    return False


@dataclass
class ShortcutNode:
    """One Xform on the shortcut graph (e.g. an elevator floor)."""

    group_id: str
    node_id: str
    type_: str
    prim_path: str
    label: str
    i18n_key: Optional[str]
    pos: Vec3


@dataclass
class ShortcutGroup:
    """A set of mutually reachable shortcut nodes (one elevator car)."""

    group_id: str
    type_: str
    label: str
    i18n_key: Optional[str]
    traversal_seconds: float
    wait_seconds: float
    edges: object  # "all" | List[Tuple[str, str]]
    nodes: List[ShortcutNode] = field(default_factory=list)
    # Seat sections this group is allowed to serve (per-route policy
    # data sourced from ``shortcuts.json``'s ``servesSections``). Empty
    # = group is never picked for seat routes (still considered for
    # POIs / generic destinations). Letters are uppercased on load so
    # comparisons stay case-insensitive against ``corridor_section``.
    serves_sections: frozenset = field(default_factory=frozenset)

    def edge_iter(self) -> List[Tuple[str, str]]:
        """Return the ordered list of (a_node_id, b_node_id) edges."""
        if isinstance(self.edges, str) and self.edges == "all":
            ids = [n.node_id for n in self.nodes]
            out: List[Tuple[str, str]] = []
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    out.append((ids[i], ids[j]))
            return out
        if isinstance(self.edges, list):
            return [(str(a), str(b)) for a, b in self.edges]
        return []


@dataclass
class ShortcutHop:
    """One leg of a shortcut plan: start position, hop, then continue."""

    group_id: str
    type_: str
    from_node: ShortcutNode
    to_node: ShortcutNode
    traversal_seconds: float


@dataclass
class ShortcutPlan:
    """A plan that uses one shortcut hop.

    ``walk_to_entrance_cm`` and ``walk_from_exit_cm`` are the navmesh
    distances on either side of the hop; ``total_cost_cm`` is the
    Dijkstra cost (walk cm + hop cost in equivalent walk cm).
    """

    hop: ShortcutHop
    walk_to_entrance_cm: float
    walk_from_exit_cm: float
    total_cost_cm: float


WalkLenFn = Callable[[Vec3, Vec3], Optional[float]]


class ShortcutRouter:
    """Loads shortcuts.json + USD positions and answers shortcut queries."""

    def __init__(
        self,
        *,
        config_path: Optional[str] = None,
        walk_cm_per_sec: float = _DEFAULT_WALK_CM_PER_SEC,
    ) -> None:
        self._config_path = config_path
        self._walk_cm_per_sec = float(walk_cm_per_sec)
        self._groups: Dict[str, ShortcutGroup] = {}
        self._loaded = False
        self._enabled = True

    # ────────────────────────────────────────────────────────────
    # Config + USD scan (lazy)
    # ────────────────────────────────────────────────────────────

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

    def is_enabled(self) -> bool:
        return self._enabled

    def reload(self) -> None:
        """Re-read shortcuts.json + re-scan USD positions on next query."""
        self._loaded = False
        self._groups = {}

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        cfg = self._load_config()
        if cfg is None:
            self._loaded = True
            return
        positions = self._scan_node_positions()
        self._groups = self._build_groups(cfg, positions)
        self._loaded = True
        node_count = sum(len(g.nodes) for g in self._groups.values())
        print(
            f"[shortcut_router] Loaded {len(self._groups)} groups / "
            f"{node_count} nodes from shortcuts.json"
        )

    def _resolve_config_path(self) -> Optional[str]:
        if self._config_path and os.path.isfile(self._config_path):
            return self._config_path
        here = os.path.dirname(os.path.abspath(__file__))
        # services/kit_services/ → services/ → younite.navmesh_route_extension
        # Walk upward until we hit ``source/data/shortcuts.json``.
        probe = here
        for _ in range(12):
            cand = os.path.normpath(
                os.path.join(probe, "source", "data", "shortcuts.json")
            )
            if os.path.isfile(cand):
                return cand
            cand2 = os.path.normpath(os.path.join(probe, "data", "shortcuts.json"))
            if os.path.isfile(cand2):
                return cand2
            parent = os.path.dirname(probe)
            if parent == probe:
                break
            probe = parent
        cwd_cand = os.path.normpath(
            os.path.join(os.getcwd(), "source", "data", "shortcuts.json")
        )
        return cwd_cand if os.path.isfile(cwd_cand) else None

    def _load_config(self) -> Optional[Dict]:
        path = self._resolve_config_path()
        if not path:
            print("[shortcut_router] shortcuts.json not found; shortcuts disabled")
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as exc:
            print(f"[shortcut_router] Failed to read {path}: {exc}")
            return None

    def _scan_node_positions(self) -> Dict[str, Vec3]:
        """Return {prim_path: world_xyz_cm} for every Xform under /World/NavShortcuts."""
        positions: Dict[str, Vec3] = {}
        try:
            import omni.usd
            from pxr import Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                print("[shortcut_router] USD scan: no stage")
                return positions
            root = stage.GetPrimAtPath("/World/NavShortcuts")
            if not root or not root.IsValid():
                print("[shortcut_router] USD scan: /World/NavShortcuts not in stage")
                return positions
            groups_seen: List[str] = []
            for prim in Usd.PrimRange(root):
                if not prim.IsValid() or prim == root:
                    continue
                if prim.GetParent() == root:
                    groups_seen.append(prim.GetName())
                if not prim.IsA(UsdGeom.Xformable):
                    continue
                # Only treat leaf-ish Xforms as nodes (skip group prims that
                # have Xformable children themselves).
                children = [c for c in prim.GetChildren() if c.IsA(UsdGeom.Xformable)]
                if children:
                    continue
                xf = UsdGeom.Xformable(prim)
                try:
                    m = xf.ComputeLocalToWorldTransform(0)
                    t = m.ExtractTranslation()
                    positions[prim.GetPath().pathString] = (
                        float(t[0]), float(t[1]), float(t[2]),
                    )
                except Exception as exc:
                    print(
                        f"[shortcut_router] xform read failed for "
                        f"{prim.GetPath()}: {exc}"
                    )
            print(
                f"[shortcut_router] USD scan: groups={groups_seen} "
                f"node_paths={list(positions.keys())}"
            )
        except Exception as exc:
            print(f"[shortcut_router] USD scan failed: {exc}")
        return positions

    def _build_groups(
        self, cfg: Dict, positions: Dict[str, Vec3],
    ) -> Dict[str, ShortcutGroup]:
        out: Dict[str, ShortcutGroup] = {}
        groups_cfg = cfg.get("groups") or []
        for g in groups_cfg:
            gid = str(g.get("id") or "").strip()
            if not gid:
                continue
            try:
                travel_s = float(g.get("traversalSeconds") or 5.0)
            except Exception:
                travel_s = 5.0
            try:
                wait_s = float(g.get("waitSeconds") or 0.0)
            except Exception:
                wait_s = 0.0
            serves_raw = g.get("servesSections")
            if isinstance(serves_raw, list):
                serves_sections = frozenset(
                    str(s).strip().upper() for s in serves_raw if str(s).strip()
                )
            else:
                # Field absent or wrong type → group is not used for any
                # seat route (still considered for POIs / generic
                # destinations). Same behaviour as ``"servesSections": []``.
                serves_sections = frozenset()
            grp = ShortcutGroup(
                group_id=gid,
                type_=str(g.get("type") or "shortcut"),
                label=str(g.get("labelEn") or gid),
                i18n_key=g.get("i18nKey"),
                traversal_seconds=travel_s,
                wait_seconds=wait_s,
                edges=g.get("edges", "all"),
                serves_sections=serves_sections,
            )
            for n in g.get("nodes") or []:
                nid = str(n.get("id") or "").strip()
                pp = str(n.get("primPath") or "").strip()
                if not nid or not pp:
                    continue
                pos = positions.get(pp)
                if pos is None:
                    print(
                        f"[shortcut_router] Node {gid}/{nid} primPath {pp!r} "
                        "not found in USD; skipping"
                    )
                    continue
                grp.nodes.append(
                    ShortcutNode(
                        group_id=gid,
                        node_id=nid,
                        type_=grp.type_,
                        prim_path=pp,
                        label=str(n.get("labelEn") or nid),
                        i18n_key=n.get("i18nKey"),
                        pos=pos,
                    )
                )
            if len(grp.nodes) >= 2:
                out[gid] = grp
        return out

    # ────────────────────────────────────────────────────────────
    # Query API
    # ────────────────────────────────────────────────────────────

    def get_groups(self) -> List[ShortcutGroup]:
        self._ensure_loaded()
        return list(self._groups.values())

    def get_node_by_prim(self, prim_path: str) -> Optional[ShortcutNode]:
        self._ensure_loaded()
        for grp in self._groups.values():
            for n in grp.nodes:
                if n.prim_path == prim_path:
                    return n
        return None

    def get_group(self, group_id: str) -> Optional[ShortcutGroup]:
        self._ensure_loaded()
        return self._groups.get(group_id)

    def find_best_plan(
        self,
        start: Sequence[float],
        end: Sequence[float],
        walk_len_cm: WalkLenFn,
        *,
        prefer_shortcut: bool = False,
        corridor_section: Optional[str] = None,
    ) -> Optional[ShortcutPlan]:
        """Pick the cheapest valid shortcut hop, or ``None`` if walking wins.

        Returns ``None`` when:

        * shortcuts are disabled / no groups loaded
        * direct walking is reachable AND no hop produces a strictly
          lower total cost (see ``_SHORTCUT_SLACK_FRACTION`` for an
          optional soft-preference margin; default 0)
        * ``prefer_shortcut=True`` and no hop produces both walk legs
        * any required walk leg fails (off-navmesh, disconnected)
        * ``corridor_section`` is set and **no** loaded shortcut
          group lists that section in its ``servesSections``
          (declared in ``shortcuts.json``). Lower-bowl sections enter
          the bowl from the lower concourse and a lift never helps;
          upper sections without a nearby lift (E / F / H today) are
          intentionally walked rather than detoured around the ring.

        Per-hop section filter:

        * For seat routes (``corridor_section`` set), candidate hops
          are also filtered by ``group_id`` — only elevators whose
          ``serves_sections`` contains the section letter are
          considered. This stops cross-side mismatches like "ride
          elevator_1 (A-side) to reach section P (OP-side)":
          elevator_1 lands on the upper concourse far from any
          P-side staircase, so the walk-out leg around the ring
          would dwarf the lift saving.
        * For non-section routes (POIs, ad-hoc positions) all
          elevator groups are considered.

        Modes:

        * ``prefer_shortcut=False`` (default): strict shortest. Hop
          must beat the direct walk to win. When direct walk is
          unreachable any feasible hop wins.
        * ``prefer_shortcut=True``: any feasible hop wins regardless
          of direct walk length, **as long as it passes the vertical
          filters**. For non-section routes (POIs, generic positions)
          the exit must additionally land at the destination's floor
          (within ``_ELEVATOR_EXIT_TO_DEST_MAX_CM`` ≈ 100 cm). For
          seat routes the section gate above already filters out
          lower-concourse seats, and upper-concourse seats accept any
          vertically-valid hop (the lift drops you on the upper
          concourse and bowl-tier stairs handle the rest).

        Hops that fail the vertical filters never win — that is the
        validity check that prevents "ride to basement to reach a
        same-tier seat" routes (loose backtrack / same-band-dip
        rules) and "ride to wrong floor and walk stairs after"
        routes (prefer-mode landing-Y rule for non-section routes).
        Single-hop only.
        """
        if not self._enabled:
            return None
        self._ensure_loaded()
        if not self._groups:
            return None

        # Section-aware gate: built at call-time from the loaded
        # ``shortcuts.json`` so the JSON stays the single source of
        # truth (each group's ``servesSections`` declares which seat
        # sections may use it). Lower-bowl sections (A, B, C, D, …) and
        # upper sections without a nearby lift (E, F, H today) end up
        # with an empty ``allowed_groups`` and the function returns
        # ``None`` — both strict and prefer modes skip the entire
        # pre-pass so neither a poorly-priced hop nor an "any valid
        # hop" prefer ride can sneak in. Routes without a section
        # (POIs, ad-hoc positions) skip the gate entirely and consider
        # every elevator group.
        is_seat_route = bool(corridor_section is not None and str(corridor_section).strip())
        section_norm: Optional[str] = None
        allowed_groups: Optional[frozenset] = None
        if is_seat_route:
            section_norm = str(corridor_section).strip().upper()
            allowed_groups = frozenset(
                grp.group_id
                for grp in self._groups.values()
                if section_norm in grp.serves_sections
            )
            if not allowed_groups:
                return None

        s = (float(start[0]), float(start[1]), float(start[2]))
        e = (float(end[0]), float(end[1]), float(end[2]))

        if prefer_shortcut:
            # "Prefer elevators" mode: any feasible hop (passing vertical
            # filters) wins regardless of direct walk length. The dev
            # toggle wires this so guided routes use the lift even when
            # walking is shorter, but only when the hop is actually
            # valid — vertical filters still reject basement-dip /
            # wrong-way / same-band-dip rides.
            direct_cm = None
        else:
            direct_cm = walk_len_cm(s, e)
        # If we cannot walk directly we still attempt shortcut routing —
        # shortcuts may bridge disconnected NavMesh regions (different
        # floors), so a None direct walk is not a failure here. We only
        # use direct_cm to decide whether the shortcut plan is *better*.

        best: Optional[ShortcutPlan] = None
        # Strict-shortest baseline: a hop must improve on the direct
        # walk to win. With direct walk unreachable (``direct_cm=None``)
        # any feasible hop beats infinity. ``_SHORTCUT_SLACK_FRACTION``
        # adds an optional margin for soft preference (default 0.0 =
        # strict; bias is expressed via ``prefer_shortcut`` instead).
        if direct_cm is not None:
            best_cost = float(direct_cm) * (1.0 + _SHORTCUT_SLACK_FRACTION)
        else:
            best_cost = float("inf")
        min_completed_total: Optional[float] = None
        navmesh_pairs_ok = 0

        # ── Spatial pre-filter (admissible lower bound + top-K) ──
        # Each candidate hop is (group, entrance, exit, hop_cost_cm,
        # lower_bound_cm). The lower bound uses XZ Euclidean distance
        # for start→entrance and exit→end, which is always ≤ the true
        # NavMesh walk length — so sorting by it and then early-pruning
        # against the running best is exact (no candidate can win
        # whose lower bound already exceeds best_cost).
        candidates: List[Tuple[float, ShortcutGroup, ShortcutNode, ShortcutNode, float]] = []
        for grp in self._groups.values():
            if allowed_groups is not None and grp.group_id not in allowed_groups:
                # Section maps to a specific elevator (or set of
                # elevators) — skip every other group entirely so
                # the wrong-side lift can't be picked even if its
                # spatial lower bound is small.
                continue
            hop_cost_cm = (
                grp.traversal_seconds + grp.wait_seconds
            ) * self._walk_cm_per_sec
            for a_id, b_id in grp.edge_iter():
                a = self._find_node(grp, a_id)
                b = self._find_node(grp, b_id)
                if a is None or b is None:
                    continue
                for entrance, exit_ in ((a, b), (b, a)):
                    xz_in = self._xz_dist(s, entrance.pos)
                    xz_out = self._xz_dist(exit_.pos, e)
                    # Favour exits near the destination elevation and entrances
                    # near the start — same units as NavMesh (cm) so the sort
                    # stays comparable to walk-length costs.
                    y_align = (
                        0.35 * abs(float(entrance.pos[1]) - s[1])
                        + 0.35 * abs(float(exit_.pos[1]) - e[1])
                    )
                    lower_bound = xz_in + xz_out + hop_cost_cm + y_align
                    candidates.append(
                        (lower_bound, grp, entrance, exit_, hop_cost_cm),
                    )

        candidates.sort(key=lambda c: c[0])

        # Cap on full NavMesh evaluations. Elevators have several floors;
        # sorting only by XZ can rank a poor vertical match first — keep
        # enough headroom to evaluate multiple exit floors per group.
        max_full_evals = 14
        evaluated = 0

        for lower_bound, grp, entrance, exit_, hop_cost_cm in candidates:
            if lower_bound >= best_cost:
                break  # cannot improve — admissible heuristic guarantee
            if evaluated >= max_full_evals:
                break
            if _skip_hop_exit_vertical_backtrack(
                s,
                e,
                exit_.pos,
                prefer_mode=prefer_shortcut,
                apply_landing_y_check=not is_seat_route,
            ):
                continue
            evaluated += 1
            walk_in = walk_len_cm(s, entrance.pos)
            if walk_in is None:
                continue
            walk_out = walk_len_cm(exit_.pos, e)
            if walk_out is None:
                continue
            navmesh_pairs_ok += 1
            total = walk_in + walk_out + hop_cost_cm
            if min_completed_total is None or total < min_completed_total:
                min_completed_total = total
            if total < best_cost:
                best_cost = total
                best = ShortcutPlan(
                    hop=ShortcutHop(
                        group_id=grp.group_id,
                        type_=grp.type_,
                        from_node=entrance,
                        to_node=exit_,
                        traversal_seconds=grp.traversal_seconds,
                    ),
                    walk_to_entrance_cm=walk_in,
                    walk_from_exit_cm=walk_out,
                    total_cost_cm=total,
                )

        if best is not None:
            h = best.hop
            ride_cm = best.total_cost_cm - best.walk_to_entrance_cm - best.walk_from_exit_cm
            dir_s = (
                f"{direct_cm:.0f}"
                if direct_cm is not None
                else "inf(prefer_shortcut)"
            )
            mode = "prefer" if direct_cm is None else "strict_beat"
            print(
                "[shortcut_router] shortcut wins: "
                f"group={h.group_id} {h.from_node.node_id}->{h.to_node.node_id} "
                f"walk_in={best.walk_to_entrance_cm:.0f} ride_equiv={ride_cm:.0f} "
                f"walk_out={best.walk_from_exit_cm:.0f} "
                f"shortcut_total={best.total_cost_cm:.0f} cm vs direct={dir_s} cm "
                f"({mode})"
            )
        else:
            dir_s = (
                f"{direct_cm:.0f}"
                if direct_cm is not None
                else "None (no direct navmesh / prefer_shortcut)"
            )
            if min_completed_total is not None:
                delta = min_completed_total - float(direct_cm) if direct_cm is not None else None
                delta_s = f" delta={delta:+.0f} cm" if delta is not None else ""
                print(
                    "[shortcut_router] no shortcut beats direct: "
                    f"direct_cm={dir_s} best_hop_total={min_completed_total:.0f} cm"
                    f"{delta_s} (navmesh_hop_pairs={navmesh_pairs_ok}, "
                    f"full_evals={evaluated}/{len(candidates)})"
                )
            else:
                print(
                    "[shortcut_router] no shortcut beats direct: "
                    f"direct_cm={dir_s} — no hop with both legs on navmesh "
                    f"(full_evals={evaluated}/{len(candidates)})"
                )
        return best

    @staticmethod
    def _xz_dist(a: Sequence[float], b: Sequence[float]) -> float:
        dx = float(a[0]) - float(b[0])
        dz = float(a[2]) - float(b[2])
        return (dx * dx + dz * dz) ** 0.5

    @staticmethod
    def _find_node(grp: ShortcutGroup, node_id: str) -> Optional[ShortcutNode]:
        for n in grp.nodes:
            if n.node_id == node_id:
                return n
        return None


# ────────────────────────────────────────────────────────────
# Singleton accessor (cross-extension reuse)
# ────────────────────────────────────────────────────────────

_router: Optional[ShortcutRouter] = None


def set_shortcut_router(router: Optional[ShortcutRouter]) -> None:
    global _router
    _router = router


def get_shortcut_router() -> Optional[ShortcutRouter]:
    return _router


__all__ = [
    "ShortcutRouter",
    "ShortcutNode",
    "ShortcutGroup",
    "ShortcutHop",
    "ShortcutPlan",
    "set_shortcut_router",
    "get_shortcut_router",
]
