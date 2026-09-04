"""
Hybrid tile manager: distance-based culling in first person, show-all in bird's eye.

Discovers city tile prims at runtime, computes their bounding-box centres,
then runs a 1 Hz async loop that moves each tile between three zones:

  Active  — loaded + visible
  Warmup  — loaded + invisible (preloaded for fast activation)
  Outer   — invisible + payload unloaded after cooldown

Culling strategy follows ``/younite/camera/viewType`` (player_core):

  firstPerson → distance from player XZ; payload load/unload
  birdEye     → all tiles shown, no culling

All mutations go through the Payload Orchestrator.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional

# ── Distance-mode constants ───────────────────────────────────────────
VISIBLE_RADIUS = 500.0   # metres — active zone in first-person
WARMUP_RADIUS = 1000.0   # metres — loaded but hidden warmup ring
HYSTERESIS_FACTOR = 1.15
UPDATE_INTERVAL = 1.0
MAX_OPS_PER_TICK = 5
UNLOAD_COOLDOWN = 10.0

# On by default — extension is currently not loaded in the streaming kit.
# Re-add ``younite.distance_culling_extension`` to the .kit to activate.
CULLING_ENABLED = True

TILE_PARENTS = [
    # Composed stage: tile prims are direct children of the project scene root
    # (payload defaultPrim remaps CU_8km2_with_hole_v3 onto this prim).
    "/World/CU_DT_8km2_Project_Scene",
]
NEVER_MANAGE = {
    "/World/Skandinavium",
    "/World/Skandinavium_lights",
}


class TileZone(Enum):
    ACTIVE = "active"
    WARMUP = "warmup"
    OUTER = "outer"


@dataclass
class TrackedTile:
    path: str
    cx: float
    cy: float
    cz: float
    has_payload: bool
    zone: TileZone = TileZone.ACTIVE
    active_enter_sq: float = 0.0
    active_leave_sq: float = 0.0
    warmup_enter_sq: float = 0.0
    warmup_leave_sq: float = 0.0
    outer_since: float = 0.0


class TileManager:

    def __init__(self, player_location_service):
        self._pls = player_location_service
        self._tiles: List[TrackedTile] = []
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._last_mode_tag: Optional[str] = None
        self._birdeye = False

    # ── Discovery ─────────────────────────────────────────────────────

    def discover(self) -> int:
        import omni.usd
        from pxr import Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return 0

        bbox_cache = UsdGeom.BBoxCache(
            Usd.TimeCode.Default(), [UsdGeom.Tokens.default_]
        )
        self._tiles.clear()

        for parent_path in TILE_PARENTS:
            parent = stage.GetPrimAtPath(parent_path)
            if not parent or not parent.IsValid():
                continue
            for child in parent.GetChildren():
                self._try_register(child, bbox_cache)

        return len(self._tiles)

    def _try_register(self, prim, bbox_cache) -> None:
        path_str = str(prim.GetPath())
        if path_str in NEVER_MANAGE:
            return

        name = prim.GetName()
        if "cutout" in name.lower():
            return
        if not name.startswith("_") or "CU_8km2" not in name:
            return

        try:
            bbox = bbox_cache.ComputeWorldBound(prim)
            rng = bbox.ComputeAlignedRange()
            if rng.IsEmpty():
                return
            centre = (rng.GetMin() + rng.GetMax()) / 2.0
            cx, cy, cz = float(centre[0]), float(centre[1]), float(centre[2])
        except Exception:
            return

        vis_sq = VISIBLE_RADIUS ** 2
        warm_sq = WARMUP_RADIUS ** 2

        self._tiles.append(TrackedTile(
            path=path_str, cx=cx, cy=cy, cz=cz,
            has_payload=prim.HasPayload(),
            active_enter_sq=vis_sq,
            active_leave_sq=(VISIBLE_RADIUS * HYSTERESIS_FACTOR) ** 2,
            warmup_enter_sq=warm_sq,
            warmup_leave_sq=(WARMUP_RADIUS * HYSTERESIS_FACTOR) ** 2,
        ))

    # ── Async loop ────────────────────────────────────────────────────

    def start(self) -> None:
        if self._running or not CULLING_ENABLED:
            return
        self._running = True
        self._task = asyncio.ensure_future(self._run())

    def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = None
        if self._tiles:
            self._restore_all()

    def is_running(self) -> bool:
        return self._running and bool(self._tiles)

    async def _run(self) -> None:
        try:
            while self._running:
                self._update_zones()
                self._process_deferred_unloads()
                await asyncio.sleep(UPDATE_INTERVAL)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    # ── View-mode detection ───────────────────────────────────────────

    @staticmethod
    def _is_birdeye() -> bool:
        try:
            import carb.settings
            return str(carb.settings.get_settings().get(
                "/younite/camera/viewType")) == "birdEye"
        except Exception:
            return False

    # ── Core update ───────────────────────────────────────────────────

    def _update_zones(self) -> None:
        if not self._tiles:
            return

        pos = self._pls.get_player_world_position() if self._pls else None
        if pos is None:
            return

        is_birdeye = self._is_birdeye()
        self._birdeye = is_birdeye

        mode_tag = "B" if is_birdeye else "D"
        if self._last_mode_tag != mode_tag:
            self._last_mode_tag = mode_tag
            if is_birdeye:
                self._show_all()

        if is_birdeye:
            return

        px, pz = float(pos[0]), float(pos[2])
        ops = 0
        for tile in self._tiles:
            if ops >= MAX_OPS_PER_TICK:
                break

            dx, dz = tile.cx - px, tile.cz - pz
            desired = self._desired_zone_distance(
                tile, dx * dx + dz * dz)

            if desired != tile.zone:
                self._transition(tile, desired)
                ops += 1

    @staticmethod
    def _desired_zone_distance(tile: TrackedTile, dist_sq: float) -> TileZone:
        if tile.zone == TileZone.ACTIVE:
            if dist_sq > tile.warmup_leave_sq:
                return TileZone.OUTER
            if dist_sq > tile.active_leave_sq:
                return TileZone.WARMUP
            return TileZone.ACTIVE

        if tile.zone == TileZone.WARMUP:
            if dist_sq <= tile.active_enter_sq:
                return TileZone.ACTIVE
            if dist_sq > tile.warmup_leave_sq:
                return TileZone.OUTER
            return TileZone.WARMUP

        if dist_sq <= tile.active_enter_sq:
            return TileZone.ACTIVE
        if dist_sq <= tile.warmup_enter_sq:
            return TileZone.WARMUP
        return TileZone.OUTER

    def _transition(self, tile: TrackedTile, target: TileZone) -> None:
        from younite.payload_orchestrator_core_extension import (
            show, hide, load_prim, Priority,
        )

        prev = tile.zone
        tile.zone = target

        if target == TileZone.ACTIVE:
            tile.outer_since = 0.0
            if tile.has_payload and prev == TileZone.OUTER:
                load_prim(tile.path, Priority.HIGH, source="tile_mgr")
            show(tile.path, Priority.HIGH, source="tile_mgr")

        elif target == TileZone.WARMUP:
            tile.outer_since = 0.0
            if tile.has_payload and prev == TileZone.OUTER:
                load_prim(tile.path, Priority.BACKGROUND, source="tile_mgr")
            hide(tile.path, Priority.MEDIUM, source="tile_mgr")

        elif target == TileZone.OUTER:
            hide(tile.path, Priority.LOW, source="tile_mgr")
            tile.outer_since = time.monotonic()

    def _show_all(self) -> None:
        """Restore every non-active tile to ACTIVE (load if needed, show)."""
        from younite.payload_orchestrator_core_extension import (
            show, load_prim, Priority,
        )

        for tile in self._tiles:
            if tile.zone == TileZone.ACTIVE:
                continue
            if tile.has_payload and tile.zone == TileZone.OUTER and tile.outer_since == 0.0:
                load_prim(tile.path, Priority.HIGH, source="tile_mgr")
            show(tile.path, Priority.HIGH, source="tile_mgr")
            tile.zone = TileZone.ACTIVE
            tile.outer_since = 0.0

    def _process_deferred_unloads(self) -> None:
        if self._birdeye:
            return

        from younite.payload_orchestrator_core_extension import (
            unload_prim, Priority,
        )

        now = time.monotonic()
        for tile in self._tiles:
            if (tile.zone == TileZone.OUTER
                    and tile.has_payload
                    and tile.outer_since > 0
                    and now - tile.outer_since >= UNLOAD_COOLDOWN):
                unload_prim(tile.path, Priority.LOW, source="tile_mgr")
                tile.outer_since = 0.0

    def _restore_all(self) -> None:
        from younite.payload_orchestrator_core_extension import (
            show, load_prim, Priority,
        )

        for tile in self._tiles:
            if tile.zone != TileZone.ACTIVE:
                if tile.has_payload and tile.zone == TileZone.OUTER and tile.outer_since == 0.0:
                    load_prim(tile.path, Priority.CRITICAL, source="tile_mgr")
                show(tile.path, Priority.CRITICAL, source="tile_mgr")
                tile.zone = TileZone.ACTIVE
                tile.outer_since = 0.0
