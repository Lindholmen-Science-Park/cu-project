"""Shortcut hop cost helpers (from shortcuts.json, not corridor_map)."""

from __future__ import annotations

import json
import os
from typing import Optional

_shortcuts_min_hop_cm_cache: Optional[float] = None


def _find_data_dir() -> Optional[str]:
    from ....events.poi_state import find_data_dir

    return find_data_dir()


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
