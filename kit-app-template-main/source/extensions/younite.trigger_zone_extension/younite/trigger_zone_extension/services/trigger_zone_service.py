from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass
class TriggerZone:
    zone_id: str
    position: Tuple[float, float, float]
    radius: float
    zone_type: str = "generic"
    one_shot: bool = True
    payload: Dict[str, Any] = field(default_factory=dict)
    triggered: bool = False


class TriggerZoneService:
    """
    Manages spatial trigger zones and checks player proximity each frame.

    Zones fire when the player's XZ distance to the zone center is within
    the configured radius.  One-shot zones auto-remove after firing.
    """

    def __init__(
        self,
        *,
        get_player_position: Callable[[], Optional[Tuple[float, float, float]]],
    ):
        self._get_player_position = get_player_position
        self._zones: Dict[str, TriggerZone] = {}
        self._on_enter_callbacks: List[Callable[[TriggerZone], None]] = []

    def add_zone(
        self,
        zone_id: str,
        position: Tuple[float, float, float],
        radius: float,
        zone_type: str = "generic",
        one_shot: bool = True,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        self._zones[zone_id] = TriggerZone(
            zone_id=zone_id,
            position=position,
            radius=radius,
            zone_type=zone_type,
            one_shot=one_shot,
            payload=payload or {},
        )

    def remove_zone(self, zone_id: str) -> bool:
        return self._zones.pop(zone_id, None) is not None

    def clear_all(self) -> None:
        self._zones.clear()

    def on_enter(self, callback: Callable[[TriggerZone], None]) -> None:
        self._on_enter_callbacks.append(callback)

    def update(self, _dt: float = 0.0) -> None:
        if not self._zones:
            return

        pos = self._get_player_position()
        if pos is None:
            return

        px, _py, pz = float(pos[0]), float(pos[1]), float(pos[2])
        to_remove: List[str] = []

        for zone in list(self._zones.values()):
            if zone.triggered:
                continue

            dx = px - float(zone.position[0])
            dz = pz - float(zone.position[2])
            dist_xz = (dx * dx + dz * dz) ** 0.5

            if dist_xz <= zone.radius:
                zone.triggered = True
                for cb in self._on_enter_callbacks:
                    try:
                        cb(zone)
                    except Exception:
                        pass
                if zone.one_shot:
                    to_remove.append(zone.zone_id)

        for zid in to_remove:
            self._zones.pop(zid, None)
