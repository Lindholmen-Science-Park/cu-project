import asyncio
from typing import Optional, Tuple
import omni.kit.app as kit_app
import omni.usd
from ...scripts.navmesh_shortest_path import calculate_path, get_world_translation, remove_path_curve
from younite.messaging_core_extension.message_utils import dispatch_to_events2


class NavMeshRouteService:
    """Service for calculating and visualizing NavMesh routes between two points."""

    def __init__(self):
        self._is_active = False
        self._startpoint_path = None
        self._endpoint_path = None
        self._path_prim = "/World/ShortestPathCurve"
        self._curve_width = 10.0
        self._recalculation_task = None
        self._initial_task = None
        self._recalculation_interval = 5.0
        self._last_start_pos = None
        self._last_end_pos = None
        self._enable_periodic_recalc = True

    def start_route_calculation(self, startpoint_path: str, endpoint_path: str,
                               path_prim: Optional[str] = None,
                               curve_width: Optional[float] = None,
                               enable_periodic_recalc: bool = True) -> bool:
        try:
            self._startpoint_path = startpoint_path
            self._endpoint_path = endpoint_path
            if path_prim:
                self._path_prim = path_prim
            if curve_width is not None:
                self._curve_width = curve_width
            self._enable_periodic_recalc = enable_periodic_recalc
            self._last_start_pos = None
            self._last_end_pos = None

            self.stop_route_calculation()

            self._initial_task = asyncio.ensure_future(self._wait_and_calculate_initial_path())

            self._is_active = True
            if self._enable_periodic_recalc:
                self._recalculation_task = asyncio.ensure_future(self._periodic_recalculation())

            print(f"[NAVMESH_ROUTE] ⏳ Starting route calculation from {startpoint_path} to {endpoint_path}...")
            
            # Send status update to web UI
            dispatch_to_events2("navmeshRouteStatus", {"active": True})
            
            return True
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ❌ Error starting route calculation: {e}")
            return False

    async def _wait_for_navmesh_ready(self, max_wait_frames: int = 300) -> bool:
        try:
            import omni.anim.navigation.core as nav_module
            inav = nav_module.acquire_interface()
            if not inav or not hasattr(inav, "is_navmesh_baking"):
                return True

            if not inav.is_navmesh_baking():
                return True

            for frame in range(max_wait_frames):
                await kit_app.get_app().next_update_async()
                if not inav.is_navmesh_baking():
                    return True
                if frame % 60 == 0 and frame > 0:
                    print(f"[NAVMESH_ROUTE] ⏳ Waiting for navmesh bake to complete... ({frame/60:.1f}s)")

            return False
        except Exception:
            return True

    def _cache_positions(self) -> None:
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if stage and self._startpoint_path and self._endpoint_path:
                self._last_start_pos = get_world_translation(stage, self._startpoint_path)
                self._last_end_pos = get_world_translation(stage, self._endpoint_path)
        except Exception:
            pass

    async def _wait_and_calculate_initial_path(self) -> None:
        try:
            if not await self._wait_for_navmesh_ready():
                print("[NAVMESH_ROUTE] ⚠️ Timeout waiting for navmesh, attempting calculation anyway...")

            success, count, error = calculate_path(
                self._startpoint_path,
                self._endpoint_path,
                self._path_prim,
                self._curve_width,
                verbose=False
            )

            if not success:
                print(f"[NAVMESH_ROUTE] ❌ Initial path calculation failed: {error}")
                return

            print(f"[NAVMESH_ROUTE] ✅ Path calculated: {count} waypoints")
            self._cache_positions()
        except Exception as e:
            print(f"[NAVMESH_ROUTE] ❌ Error in initial path calculation: {e}")

    def stop_route_calculation(self) -> None:
        try:
            was_active = self._is_active
            self._is_active = False
            if self._initial_task and not self._initial_task.done():
                self._initial_task.cancel()
            self._initial_task = None
            if self._recalculation_task and not self._recalculation_task.done():
                self._recalculation_task.cancel()
            self._recalculation_task = None
            
            # Remove the path curve visualization
            try:
                remove_path_curve(self._path_prim)
                print("[NAVMESH_ROUTE] 🗑️ Path curve removed")
            except Exception as e:
                print(f"[NAVMESH_ROUTE] ⚠️ Failed to remove path curve: {e}")
            
            # Send status update to web UI if it was active
            if was_active:
                dispatch_to_events2("navmeshRouteStatus", {"active": False})
                print("[NAVMESH_ROUTE] ⏹️ Route calculation stopped")
        except Exception:
            pass

    def _should_recalculate(self, threshold: float = 10.0) -> Tuple[bool, Optional[Tuple], Optional[Tuple]]:
        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if not stage or not self._startpoint_path or not self._endpoint_path:
                return (True, None, None)

            current_start = get_world_translation(stage, self._startpoint_path)
            current_end = get_world_translation(stage, self._endpoint_path)

            if self._last_start_pos is None or self._last_end_pos is None:
                return (True, current_start, current_end)

            def _distance(pos1, pos2):
                return ((pos1[0] - pos2[0])**2 + (pos1[1] - pos2[1])**2 + (pos1[2] - pos2[2])**2) ** 0.5

            start_delta = _distance(current_start, self._last_start_pos)
            end_delta = _distance(current_end, self._last_end_pos)

            if start_delta > threshold or end_delta > threshold:
                return (True, current_start, current_end)

            return (False, current_start, current_end)
        except Exception:
            return (True, None, None)

    async def _periodic_recalculation(self) -> None:
        try:
            while self._is_active and self._enable_periodic_recalc:
                await asyncio.sleep(self._recalculation_interval)
                if not self._is_active or not self._enable_periodic_recalc:
                    break

                should_recalc, new_start, new_end = self._should_recalculate()
                if not should_recalc:
                    continue

                if new_start is not None:
                    self._last_start_pos = new_start
                if new_end is not None:
                    self._last_end_pos = new_end

                if self._startpoint_path and self._endpoint_path:
                    calculate_path(self._startpoint_path, self._endpoint_path, self._path_prim, self._curve_width, verbose=False)
        except Exception:
            pass

