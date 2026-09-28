"""In-memory navigation graph editor + Node Planner state (dev)."""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, List, Optional, Tuple

Point = Tuple[float, float, float]

_DEFAULT_CONN = {
    "cost": 1.0,
    "type": "walk",
    "wheelchair_accessible": True,
}


class NavigationGraphService:
    """Mutable graph for Node Planner; persists to navigation_graph.json."""

    def __init__(self) -> None:
        self._raw: Dict[str, Any] = {"version": 1, "nodes": []}
        self._nodes_by_id: Dict[str, Dict[str, Any]] = {}
        self._selected_id: Optional[str] = None
        self._selected_conn_target: Optional[str] = None
        self._tool_mode: str = "select"
        self._connect_from_id: Optional[str] = None
        self._move_node_id: Optional[str] = None
        self._create_draft_pos: Optional[Point] = None
        self._status_message: str = "Select mode — click a node sphere to inspect."
        self._overlay_visible: bool = False
        self._dirty: bool = False
        self._graph_revision: int = 0
        self.reload()

    def reload(self) -> bool:
        try:
            from younite.navmesh_route_extension.services.kit_services.navigation_graph.loader import (
                invalidate_navigation_graph_cache,
                load_navigation_graph,
            )

            invalidate_navigation_graph_cache()
            g = load_navigation_graph(force_reload=True)
            if g is not None:
                self._raw = g.to_raw()
                self._reindex()
                discarded = self._dirty
                self._dirty = False
                self._move_node_id = None
                self._connect_from_id = None
                self._create_draft_pos = None
                note = " Unsaved edits were discarded." if discarded else ""
                self._status_message = (
                    f"Reloaded {len(self._nodes_by_id)} nodes from navigation_graph.json.{note}"
                )
                self._push_state()
                return True
        except Exception as exc:
            print(f"[nav_graph_service] loader reload failed: {exc}")

        path = self._graph_json_path()
        if not os.path.isfile(path):
            print(f"[nav_graph_service] graph not found: {path}")
            self._raw = {"version": 1, "nodes": []}
            self._reindex()
            self._dirty = False
            self._status_message = "Reload failed — navigation_graph.json not found."
            self._push_state()
            return False
        try:
            with open(path, encoding="utf-8") as f:
                self._raw = json.load(f)
            self._reindex()
            discarded = self._dirty
            self._dirty = False
            self._move_node_id = None
            self._connect_from_id = None
            self._create_draft_pos = None
            note = " Unsaved edits were discarded." if discarded else ""
            self._status_message = (
                f"Reloaded {len(self._nodes_by_id)} nodes from navigation_graph.json.{note}"
            )
            print(f"[nav_graph_service] loaded {len(self._nodes_by_id)} nodes from {path}")
            self._push_state()
            return True
        except Exception as exc:
            print(f"[nav_graph_service] reload failed: {exc}")
            self._status_message = f"Reload failed — {exc}"
            self._push_state()
            return False

    @staticmethod
    def _graph_json_path() -> str:
        here = os.path.dirname(os.path.abspath(__file__))
        extensions_dir = os.path.normpath(os.path.join(here, "..", "..", "..", ".."))
        return os.path.join(
            extensions_dir,
            "younite.navmesh_route_extension",
            "config",
            "navigation_graph.json",
        )

    def save(self) -> bool:
        try:
            from younite.navmesh_route_extension.services.kit_services.navigation_graph.loader import (
                save_navigation_graph,
            )

            ok = save_navigation_graph(self._raw)
            if ok:
                self._dirty = False
                self._status_message = (
                    f"Saved {len(self._nodes_by_id)} nodes to navigation_graph.json."
                )
            else:
                self._status_message = "Save failed — see Kit console for details."
            self._push_state()
            return ok
        except Exception as exc:
            print(f"[nav_graph_service] save failed: {exc}")
            self._status_message = f"Save failed — {exc}"
            self._push_state()
            return False

    def _reindex(self) -> None:
        self._nodes_by_id = {}
        for node in self._raw.get("nodes") or []:
            nid = str(node.get("id") or "")
            if nid:
                self._nodes_by_id[nid] = node

    def raw(self) -> Dict[str, Any]:
        return self._raw

    def nodes_by_id(self) -> Dict[str, Dict[str, Any]]:
        return self._nodes_by_id

    def selected_id(self) -> Optional[str]:
        return self._selected_id

    def selected_conn_target(self) -> Optional[str]:
        return self._selected_conn_target

    def tool_mode(self) -> str:
        return self._tool_mode

    def create_draft_pos(self) -> Optional[Point]:
        return self._create_draft_pos

    def status_message(self) -> str:
        return self._status_message

    def overlay_visible(self) -> bool:
        return self._overlay_visible

    def is_dirty(self) -> bool:
        return self._dirty

    def graph_revision(self) -> int:
        return self._graph_revision

    def _mark_dirty(self) -> None:
        self._dirty = True
        self._graph_revision += 1

    def set_overlay_visible(self, visible: bool) -> None:
        self._overlay_visible = bool(visible)

    def set_tool_mode(self, mode: str) -> None:
        m = str(mode or "select").strip().lower()
        if m not in ("select", "add_node", "connect", "move"):
            m = "select"
        self._tool_mode = m
        self._connect_from_id = None
        self._move_node_id = None
        self._create_draft_pos = None
        if m == "add_node":
            self._selected_id = None
            self._selected_conn_target = None
        if m == "select":
            self._status_message = "Select mode — click a node sphere to inspect."
        elif m == "connect":
            self._status_message = "Connect mode — click the first node, then click a second node to link."
        elif m == "move":
            self._status_message = "Move mode — click a node sphere, then click the ground for its new position."
        else:
            self._status_message = "Create mode — click the ground in the stream to place a new node."
        self._push_state()

    def cancel_connect(self) -> None:
        if self._connect_from_id is None:
            return
        self._connect_from_id = None
        self._status_message = "Connect cancelled — click the first node to start again."
        self._push_state()

    def cancel_move(self) -> None:
        if self._move_node_id is None:
            return
        self._move_node_id = None
        self._status_message = "Move cancelled — click a node sphere to start again."
        self._push_state()

    def clear_create_draft(self) -> None:
        self._create_draft_pos = None
        if self._tool_mode == "add_node":
            self._status_message = "Create mode — click the ground in the stream to place a new node."
        self._push_state()

    def select_node(self, node_id: Optional[str], *, conn_target: Optional[str] = None) -> None:
        self._selected_id = str(node_id) if node_id else None
        self._selected_conn_target = str(conn_target) if conn_target else None
        self._push_state()

    def select_from_pick(self, node_id: str) -> None:
        """Handle a direct node hit from the overlay (select or connect modes)."""
        self.handle_node_pick(node_id)

    def handle_node_pick(self, node_id: str) -> None:
        nid = str(node_id or "")
        if not nid or nid not in self._nodes_by_id:
            return
        if self._tool_mode == "connect":
            if self._connect_from_id is None:
                self._connect_from_id = nid
                self.select_node(nid)
                self._status_message = (
                    f"Node {nid} selected — click a second node to create the connection."
                )
                self._push_state()
                return
            if self._connect_from_id == nid:
                self._status_message = "Pick a different node for the connection target."
                self._push_state()
                return
            from_id = self._connect_from_id
            self.add_connection(from_id, nid)
            self._connect_from_id = None
            self.select_node(from_id, conn_target=nid)
            self._status_message = f"Linked {from_id} ↔ {nid}. Click another node to connect again."
            self._notify_overlay()
            self._push_state()
            return
        if self._tool_mode == "move":
            self._move_node_id = nid
            self.select_node(nid)
            self._status_message = (
                f"Moving {nid} — click the ground for the new position."
            )
            self._push_state()
            return
        self.select_node(nid)
        self._status_message = f"Selected node {nid}."
        self._push_state()

    def set_create_draft_pos(self, pos: Point) -> None:
        self._create_draft_pos = (float(pos[0]), float(pos[1]), float(pos[2]))
        self._selected_id = None
        self._selected_conn_target = None
        self._status_message = (
            f"Placement at ({self._create_draft_pos[0]:.3f}, "
            f"{self._create_draft_pos[1]:.3f}, {self._create_draft_pos[2]:.3f}) — "
            "fill fields below and click Create node."
        )
        self._push_state()

    def report_pick_miss(self, message: str) -> None:
        self._status_message = str(message or "No node under cursor.")
        self._push_state()

    def handle_planner_pick(
        self,
        *,
        world_pos: Optional[Point],
        node_id: Optional[str],
    ) -> None:
        mode = self._tool_mode
        if mode == "add_node":
            if world_pos is None:
                self.report_pick_miss("No ground hit — click walkable ground to place a node.")
                return
            self.set_create_draft_pos(world_pos)
            return
        if mode == "move":
            if world_pos is None:
                self.report_pick_miss("No ground hit — click walkable ground to place the node.")
                return
            self.move_armed_node_to(world_pos)
            return
        if not node_id:
            return
        self.handle_node_pick(node_id)

    def add_node_at(
        self,
        pos: Point,
        *,
        kind: str = "corridor",
        node_id: Optional[str] = None,
    ) -> Optional[str]:
        base = str(node_id or f"node_{len(self._nodes_by_id) + 1}")
        nid = base
        suffix = 1
        while nid in self._nodes_by_id:
            suffix += 1
            nid = f"{base}_{suffix}"
        entry: Dict[str, Any] = {
            "id": nid,
            "kind": kind,
            "pos": [float(pos[0]), float(pos[1]), float(pos[2])],
            "enabled": True,
            "connections": [],
        }
        self._nodes_by_id[nid] = entry
        self._raw["nodes"] = sorted(self._nodes_by_id.values(), key=lambda n: n["id"])
        self._create_draft_pos = None
        self._tool_mode = "select"
        self._mark_dirty()
        self._status_message = f"Created node {nid} (unsaved — click Save graph)."
        self.select_node(nid)
        self._notify_overlay()
        self._push_state()
        return nid

    def update_node(self, node_id: str, fields: Dict[str, Any]) -> bool:
        node = self._nodes_by_id.get(str(node_id))
        if not node:
            return False
        if "kind" in fields:
            node["kind"] = str(fields["kind"])
        if "pos" in fields:
            p = fields["pos"]
            if isinstance(p, (list, tuple)) and len(p) >= 3:
                node["pos"] = [float(p[0]), float(p[1]), float(p[2])]
        if "section" in fields:
            sec = str(fields.get("section") or "").strip()
            if sec:
                node["section"] = sec
            elif "section" in node:
                del node["section"]
        if "enabled" in fields:
            node["enabled"] = bool(fields["enabled"])
        pos_only = set(fields.keys()) == {"pos"} and "pos" in node
        self._mark_dirty()
        if pos_only:
            p = node["pos"]
            self._notify_overlay_position(str(node_id), (float(p[0]), float(p[1]), float(p[2])))
        else:
            self._notify_overlay()
        self._push_state()
        return True

    def move_armed_node_to(self, pos: Point) -> bool:
        nid = self._move_node_id
        if not nid or nid not in self._nodes_by_id:
            self._status_message = (
                "Move mode — click a node sphere first, then click the ground."
            )
            self._push_state()
            return False
        new_pos = (float(pos[0]), float(pos[1]), float(pos[2]))
        if not self.update_node(nid, {"pos": list(new_pos)}):
            return False
        self._move_node_id = None
        self._status_message = (
            f"Moved {nid} to ({new_pos[0]:.2f}, {new_pos[1]:.2f}, {new_pos[2]:.2f}). "
            "Unsaved — click Save graph. Click a node to move another."
        )
        self._push_state()
        return True

    def nudge_node_position(self, node_id: str, dx: float, dy: float, dz: float) -> bool:
        node = self._nodes_by_id.get(str(node_id))
        if not node:
            return False
        raw = node.get("pos") or [0, 0, 0]
        new_pos = (
            float(raw[0]) + float(dx),
            float(raw[1]) + float(dy),
            float(raw[2]) + float(dz),
        )
        node["pos"] = list(new_pos)
        self._notify_overlay_position(str(node_id), new_pos)
        self._mark_dirty()
        self._push_state()
        return True

    def _find_conn(self, node: Dict[str, Any], target_id: str) -> Optional[Dict[str, Any]]:
        for conn in node.get("connections") or []:
            if str(conn.get("id") or "") == target_id:
                return conn
        return None

    def _remove_conn(self, node: Dict[str, Any], target_id: str) -> None:
        conns = node.get("connections") or []
        node["connections"] = [c for c in conns if str(c.get("id") or "") != target_id]

    def add_connection(
        self,
        from_id: str,
        to_id: str,
        *,
        cost: float = 1.0,
        conn_type: str = "walk",
        wheelchair: bool = True,
    ) -> bool:
        a = self._nodes_by_id.get(from_id)
        b = self._nodes_by_id.get(to_id)
        if not a or not b:
            return False
        spec = {
            "id": to_id,
            "cost": float(cost),
            "type": str(conn_type),
            "wheelchair_accessible": bool(wheelchair),
        }
        rev = dict(spec)
        rev["id"] = from_id
        if self._find_conn(a, to_id) is None:
            a.setdefault("connections", []).append(dict(spec))
        else:
            self.update_connection(from_id, to_id, spec)
        if self._find_conn(b, from_id) is None:
            b.setdefault("connections", []).append(dict(rev))
        else:
            self.update_connection(to_id, from_id, rev)
        self._mark_dirty()
        self._notify_overlay()
        self._push_state()
        return True

    def update_connection(self, from_id: str, to_id: str, fields: Dict[str, Any]) -> bool:
        a = self._nodes_by_id.get(from_id)
        b = self._nodes_by_id.get(to_id)
        if not a or not b:
            return False
        conn_a = self._find_conn(a, to_id)
        conn_b = self._find_conn(b, from_id)
        if conn_a is None or conn_b is None:
            return False
        for key in ("cost", "type", "wheelchair_accessible"):
            if key not in fields:
                continue
            val = fields[key]
            if key == "cost":
                conn_a["cost"] = float(val)
                conn_b["cost"] = float(val)
            elif key == "type":
                conn_a["type"] = str(val)
                conn_b["type"] = str(val)
            else:
                conn_a["wheelchair_accessible"] = bool(val)
                conn_b["wheelchair_accessible"] = bool(val)
        self._mark_dirty()
        self._notify_overlay()
        self._push_state()
        return True

    def remove_connection(self, from_id: str, to_id: str) -> bool:
        a = self._nodes_by_id.get(from_id)
        b = self._nodes_by_id.get(to_id)
        if not a or not b:
            return False
        self._remove_conn(a, to_id)
        self._remove_conn(b, from_id)
        if self._selected_conn_target == to_id and self._selected_id == from_id:
            self._selected_conn_target = None
        self._mark_dirty()
        self._notify_overlay()
        self._push_state()
        return True

    def remove_node(self, node_id: str) -> bool:
        nid = str(node_id or "")
        if not nid or nid not in self._nodes_by_id:
            return False
        for other_id, other in list(self._nodes_by_id.items()):
            if other_id == nid:
                continue
            self._remove_conn(other, nid)
        del self._nodes_by_id[nid]
        self._raw["nodes"] = sorted(self._nodes_by_id.values(), key=lambda n: n["id"])
        if self._selected_id == nid:
            self._selected_id = None
            self._selected_conn_target = None
        if self._connect_from_id == nid:
            self._connect_from_id = None
        if self._move_node_id == nid:
            self._move_node_id = None
        if self._selected_conn_target == nid:
            self._selected_conn_target = None
        self._mark_dirty()
        self._status_message = (
            f"Deleted node {nid} and its connections (unsaved — click Save graph)."
        )
        self._notify_overlay()
        self._push_state()
        return True

    def node_summary(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for node in sorted(self._nodes_by_id.values(), key=lambda n: str(n.get("id") or "")):
            out.append(
                {
                    "id": node.get("id"),
                    "kind": node.get("kind"),
                    "section": node.get("section"),
                    "enabled": node.get("enabled", True),
                    "pos": node.get("pos"),
                    "connectionCount": len(node.get("connections") or []),
                }
            )
        return out

    def selected_payload(self) -> Optional[Dict[str, Any]]:
        if not self._selected_id:
            return None
        node = self._nodes_by_id.get(self._selected_id)
        if not node:
            return None
        payload = copy.deepcopy(node)
        if self._selected_conn_target:
            conn = self._find_conn(node, self._selected_conn_target)
            if conn:
                payload["selectedConnection"] = copy.deepcopy(conn)
        return payload

    def _notify_overlay_position(self, node_id: str, pos: Point) -> None:
        try:
            from .navigation_graph_overlay_service import get_navigation_graph_overlay

            overlay = get_navigation_graph_overlay()
            if overlay and overlay.is_feature_enabled():
                if not overlay.update_node_position(node_id, pos):
                    overlay.recompute()
                else:
                    overlay.schedule_debounced_recompute()
        except Exception:
            pass

    def _notify_overlay(self) -> None:
        try:
            from .navigation_graph_overlay_service import get_navigation_graph_overlay

            overlay = get_navigation_graph_overlay()
            if overlay and overlay.is_feature_enabled():
                overlay.invalidate()
                overlay.recompute()
        except Exception:
            pass

    def _push_state(self) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(
                "nodePlannerState",
                {
                    "toolMode": self._tool_mode,
                    "connectFromId": self._connect_from_id,
                    "moveFromId": self._move_node_id,
                    "selectedId": self._selected_id,
                    "selectedConnectionTarget": self._selected_conn_target,
                    "selectedNode": self.selected_payload(),
                    "nodeCount": len(self._nodes_by_id),
                    "createDraftPos": list(self._create_draft_pos) if self._create_draft_pos else None,
                    "statusMessage": self._status_message,
                    "dirty": self._dirty,
                },
            )
        except Exception:
            pass


_SERVICE: Optional[NavigationGraphService] = None


def get_navigation_graph_service() -> NavigationGraphService:
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = NavigationGraphService()
    return _SERVICE
