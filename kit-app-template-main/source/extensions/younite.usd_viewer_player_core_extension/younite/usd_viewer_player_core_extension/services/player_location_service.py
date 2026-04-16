from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple


@dataclass(frozen=True)
class PlayerWorldLocation:
    prim_path: str
    pos: Tuple[float, float, float]
    timestamp_s: float


class PlayerLocationService:
    """
    Tracks the player's world-space position (translation) and emits diagnostics when it changes.

    Designed to be driven by `PlayerUpdateLoop` (call `update(dt)` once per frame).
    """

    def __init__(
        self,
        *,
        get_player_path: Callable[[], Optional[str]],
        min_distance: float = 1.0,
        min_print_interval_s: float = 0.10,
        print_on_change: bool = True,
    ):
        self._get_player_path = get_player_path
        self._min_distance = float(min_distance)
        self._min_print_interval_s = float(min_print_interval_s)
        self._print_on_change = bool(print_on_change)

        self._last_location: Optional[PlayerWorldLocation] = None
        self._last_print_s: float = 0.0
        self._last_stage_id: str = ""

    def stop(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._last_location = None
        self._last_print_s = 0.0
        self._last_stage_id = ""

    def get_player_world_position(self) -> Optional[Tuple[float, float, float]]:
        loc = self._last_location
        return loc.pos if loc else None

    def get_player_geo_position(self) -> Optional[Tuple[float, float, float]]:
        """Return the player's current position as (latitude, longitude, height) in WGS84.

        Requires GeoCoordinateService to be ready (CesiumGeoreference loaded).
        Returns None if the player position or geo service is unavailable.
        """
        pos = self.get_player_world_position()
        if not pos:
            return None
        try:
            from younite.usd_viewer_stage_core_extension.services.core_services.geo_coordinate_service import get_geo_coordinate_service
            geo = get_geo_coordinate_service()
            if geo:
                return geo.usd_to_latlon(*pos)
        except Exception:
            pass
        return None

    def update(self, _dt: float = 0.0) -> None:
        try:
            import omni.usd
            from pxr import Usd, UsdGeom
        except Exception:
            return

        stage = None
        try:
            stage = omni.usd.get_context().get_stage()
        except Exception:
            stage = None
        if not stage:
            return

        # Reset across stage switches (scene changes).
        try:
            stage_id = str(stage.GetRootLayer().identifier or "")
        except Exception:
            stage_id = ""
        if stage_id != self._last_stage_id:
            self._last_stage_id = stage_id
            self._last_location = None
            self._last_print_s = 0.0

        player_path = None
        try:
            player_path = self._get_player_path()
        except Exception:
            player_path = None

        if not player_path:
            return

        prim = None
        try:
            prim = stage.GetPrimAtPath(str(player_path))
            if not (prim and prim.IsValid()):
                prim = None
        except Exception:
            prim = None

        if prim is None:
            return

        # World-space translation from USD Xform.
        try:
            cache = UsdGeom.XformCache(Usd.TimeCode.Default())
            m = cache.GetLocalToWorldTransform(prim)
            if hasattr(m, "ExtractTranslation"):
                t = m.ExtractTranslation()
                pos = (float(t[0]), float(t[1]), float(t[2]))
            else:
                # Fallback: matrix last row/column patterns vary; best-effort.
                pos = (float(m[3][0]), float(m[3][1]), float(m[3][2]))
        except Exception:
            return

        now_s = time.time()
        last = self._last_location
        self._last_location = PlayerWorldLocation(prim_path=str(player_path), pos=pos, timestamp_s=now_s)

        if not self._print_on_change:
            return

        if last is None:
            # First observation after reset: print once.
            try:
                # print(f"[player_location] {player_path} @ ({pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f})")
                pass
            except Exception:
                pass
            self._last_print_s = now_s
            return

        dx = pos[0] - last.pos[0]
        dy = pos[1] - last.pos[1]
        dz = pos[2] - last.pos[2]
        dist2 = (dx * dx) + (dy * dy) + (dz * dz)
        min_d = float(self._min_distance)
        if dist2 < (min_d * min_d):
            return

        if (now_s - float(self._last_print_s)) < float(self._min_print_interval_s):
            return

        try:
            # print(f"[player_location] {player_path} @ ({pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f})")
            pass
        except Exception:
            pass
        self._last_print_s = now_s

