"""Merge engine ``interactionPoints`` with CMS-normalized placements."""
from __future__ import annotations

from typing import Any, Dict, List


def merge_interaction_config(
    engine_raw: dict,
    cms_points: List[dict],
) -> dict:
    """Return a combined config dict. CMS entries with the same ``id`` replace engine rows."""
    version = engine_raw.get("version", 2)
    engine_points = [
        pt for pt in (engine_raw.get("interactionPoints") or []) if isinstance(pt, dict)
    ]
    cms_list = [pt for pt in cms_points if isinstance(pt, dict)]

    by_id: Dict[str, dict] = {}
    order: List[str] = []

    def _add(pt: dict) -> None:
        pid = str(pt.get("id") or "").strip()
        if not pid:
            return
        if pid not in by_id:
            order.append(pid)
        by_id[pid] = pt

    for pt in engine_points:
        _add(pt)
    for pt in cms_list:
        _add(pt)

    merged_points = [by_id[pid] for pid in order]
    merged: dict = {"version": version, "interactionPoints": merged_points}
    nav_tour = engine_raw.get("navTour")
    if isinstance(nav_tour, dict):
        merged["navTour"] = nav_tour
    return merged


def load_json_file(path: str) -> dict:
    if not path:
        return {}
    try:
        import json

        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f) or {}
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}
