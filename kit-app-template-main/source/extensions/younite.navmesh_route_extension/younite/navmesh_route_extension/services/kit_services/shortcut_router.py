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
            grp = ShortcutGroup(
                group_id=gid,
                type_=str(g.get("type") or "shortcut"),
                label=str(g.get("labelEn") or gid),
                i18n_key=g.get("i18nKey"),
                traversal_seconds=travel_s,
                wait_seconds=wait_s,
                edges=g.get("edges", "all"),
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
    ) -> Optional[ShortcutPlan]:
        """Run Dijkstra over {start, end} ∪ shortcut nodes and return the
        cheapest route that uses exactly one shortcut hop.

        Returns ``None`` when:

        * shortcuts are disabled / no groups loaded
        * no shortcut hop produces a lower cost than direct walking
        * any required walk leg fails (off-navmesh, disconnected)

        The composer compares this against direct walking and picks
        whichever is shorter; the router intentionally only returns
        single-hop plans (multi-hop routing is YAGNI for elevator floors
        and bus-stop networks where two hops in a single trip is rare).
        """
        if not self._enabled:
            return None
        self._ensure_loaded()
        if not self._groups:
            return None

        s = (float(start[0]), float(start[1]), float(start[2]))
        e = (float(end[0]), float(end[1]), float(end[2]))

        if prefer_shortcut:
            # Hard preference: any working hop wins, regardless of
            # direct walk length. Used for cross-floor routes when the
            # caller has already decided shortcuts are mandatory (e.g.
            # accessibility / dev test policy).
            direct_cm = None
        else:
            direct_cm = walk_len_cm(s, e)
        # If we cannot walk directly we still attempt shortcut routing —
        # shortcuts may bridge disconnected NavMesh regions (different
        # floors), so a None direct walk is not a failure here. We only
        # use direct_cm to decide whether the shortcut plan is *better*.

        best: Optional[ShortcutPlan] = None
        best_cost = direct_cm if direct_cm is not None else float("inf")

        # ── Spatial pre-filter (admissible lower bound + top-K) ──
        # Each candidate hop is (group, entrance, exit, hop_cost_cm,
        # lower_bound_cm). The lower bound uses XZ Euclidean distance
        # for start→entrance and exit→end, which is always ≤ the true
        # NavMesh walk length — so sorting by it and then early-pruning
        # against the running best is exact (no candidate can win
        # whose lower bound already exceeds best_cost).
        candidates: List[Tuple[float, ShortcutGroup, ShortcutNode, ShortcutNode, float]] = []
        for grp in self._groups.values():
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
            evaluated += 1
            walk_in = walk_len_cm(s, entrance.pos)
            if walk_in is None:
                continue
            walk_out = walk_len_cm(exit_.pos, e)
            if walk_out is None:
                continue
            total = walk_in + walk_out + hop_cost_cm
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
