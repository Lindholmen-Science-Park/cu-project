"""Shared constants and types for corridor-graph distance estimation."""

from __future__ import annotations

from typing import Tuple

Point = Tuple[float, float, float]

# Fixed add-ons when the POI sits off the main concourse ring (cm, stage units).
ZONE_EXTRA_CM: dict[str, float] = {
    "main_concourse": 0.0,
    "below_concourse": 450.0,
    "upper_bowl_branch": 0.0,  # computed from branch chain when possible
}

POI_LIST_TYPES = frozenset({"restroom", "quiet_zone"})
POI_NAV_ROUTE_IDS = frozenset({"poi_nav", "quiet_zone_nav"})
COMPARE_LOG_PREFIX = "[POI_ESTIMATE_COMPARE]"

VERTICAL_LIFT_THRESHOLD_CM = 350.0
