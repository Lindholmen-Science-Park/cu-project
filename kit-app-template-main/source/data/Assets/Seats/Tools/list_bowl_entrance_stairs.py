"""Print transition-deck stair ids (rows 6–11) for manual override tuning."""

from __future__ import annotations

import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.normpath(
    os.path.join(SCRIPT_DIR, "..", "..", "..", "..", "extensions", "younite.navmesh_route_extension")
)
if PKG_ROOT not in sys.path:
    sys.path.insert(0, PKG_ROOT)

GRAPH = os.path.join(
    PKG_ROOT,
    "config",
    "bowl_connectivity.json",
)

from bowl_overrides_loader import overrides_module


def main() -> None:
    if not os.path.isfile(GRAPH):
        raise SystemExit(f"Missing {GRAPH} — run build_bowl_connectivity.py first")
    with open(GRAPH, encoding="utf-8") as f:
        graph = json.load(f)
    mod = overrides_module()
    mod.apply_overrides(graph)
    mod.print_transition_stair_catalog(graph)


if __name__ == "__main__":
    main()
