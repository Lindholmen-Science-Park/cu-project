"""Load and cache corridor_map.json and shortcut hop equivalents."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

_map_cache: Optional[Dict[str, Any]] = None
_shortcuts_min_hop_cm_cache: Optional[float] = None


def _find_data_dir() -> Optional[str]:
    from ....events.poi_state import find_data_dir

    return find_data_dir()


def load_corridor_map(data_dir: Optional[str] = None) -> Dict[str, Any]:
    global _map_cache
    if _map_cache is None:
        root = data_dir or _find_data_dir()
        if not root:
            _map_cache = {}
        else:
            path = os.path.join(root, "corridor_map.json")
            if not os.path.isfile(path):
                print(f"[corridor_graph] corridor_map.json not found: {path}")
                _map_cache = {}
            else:
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                    _map_cache = raw if isinstance(raw, dict) else {}
                    print(
                        f"[corridor_graph] Loaded corridor_map "
                        f"({len(_map_cache.get('pois') or {})} POIs)"
                    )
                except Exception as exc:
                    print(f"[corridor_graph] Failed to load corridor_map.json: {exc}")
                    _map_cache = {}
    try:
        from younite.cms_extension.elevator_registry import filter_corridor_map_for_cms_elevators

        return filter_corridor_map_for_cms_elevators(_map_cache or {})
    except Exception:
        return _map_cache or {}


def invalidate_corridor_map_cache() -> None:
    global _map_cache
    _map_cache = None


def min_shortcut_hop_walk_cm(data_dir: Optional[str] = None) -> float:
    """Cheapest lift hop expressed as equivalent walk distance (cm)."""
    global _shortcuts_min_hop_cm_cache
    if _shortcuts_min_hop_cm_cache is not None:
        return _shortcuts_min_hop_cm_cache
    root = data_dir or _find_data_dir()
    hop_cm = 650.0
    if root:
        path = os.path.join(root, "shortcuts.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f) or {}
            best = float("inf")
            for group in raw.get("groups") or []:
                if not isinstance(group, dict):
                    continue
                sec = float(group.get("traversalSeconds") or 0.0) + float(
                    group.get("waitSeconds") or 0.0
                )
                if sec > 0:
                    best = min(best, sec * 130.0)
            if best < float("inf"):
                hop_cm = best
        except Exception:
            pass
    _shortcuts_min_hop_cm_cache = hop_cm
    return hop_cm
