"""navigation_graph.json v1 schema helpers."""

from __future__ import annotations

from typing import FrozenSet

NODE_KINDS: FrozenSet[str] = frozenset(
    {
        "outside",
        "main_entrance",
        "section_entrance",
        "corridor",
        "stair",
        "bowl",
        "transfer",
    }
)

CONN_TYPES: FrozenSet[str] = frozenset({"walk", "stair", "transfer", "wheelchair"})

CORRIDOR_KINDS: FrozenSet[str] = frozenset(
    {"main_entrance", "section_entrance", "corridor"}
)

OUTSIDE_KINDS: FrozenSet[str] = frozenset({"outside"})

# Ring + foyer approach (excludes bowl / outside walkway).
INDOOR_CORRIDOR_KINDS: FrozenSet[str] = CORRIDOR_KINDS

BOWL_KINDS: FrozenSet[str] = frozenset({"stair", "bowl"})
