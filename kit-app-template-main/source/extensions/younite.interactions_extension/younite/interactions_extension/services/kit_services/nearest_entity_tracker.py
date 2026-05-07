"""Nearest-entity proximity tracker.

Watches a registry of entities (NPCs or icons), finds the closest one to the
player each frame, and dispatches an outbound event only when the identity of
the nearest entity changes. The same class drives both NPC and icon
proximity; construction parameters select the event name, payload key
(``npcConfig`` vs ``iconConfig``), and the registry field name that holds the
config dict (``npc_config`` vs ``icon_config``).
"""
from __future__ import annotations

from typing import Callable, Optional, Tuple

from ... import usd_helpers


class NearestEntityTracker:
    """Dispatch ``{nearest: {...}}`` on change, ``{nearest: null}`` on clear."""

    def __init__(
        self,
        *,
        event_name: str,
        payload_key: str,
        registry_cfg_field: str,
        get_player_pos: Callable[[], Optional[Tuple[float, float, float]]],
    ):
        self._event_name = event_name
        self._payload_key = payload_key
        self._registry_cfg_field = registry_cfg_field
        self._get_player_pos = get_player_pos
        self._last_nearest_id: str = ""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Clear internal bookkeeping silently — no event is dispatched.

        Use after a fresh config load so the next real :meth:`update`
        re-evaluates against the new registry without a spurious clear.
        """
        self._last_nearest_id = ""

    def clear_and_dispatch(self) -> None:
        """If a nearest is currently set, clear it and dispatch ``nearest: null``."""
        if self._last_nearest_id:
            self._last_nearest_id = ""
            self._dispatch(None)

    def update(self, registry: dict) -> None:
        if not registry:
            if self._last_nearest_id:
                self._last_nearest_id = ""
                self._dispatch(None)
            return

        player_pos = self._get_player_pos()
        if player_pos is None:
            return

        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
        if not stage:
            return

        try:
            from pxr import Usd, UsdGeom

            xform_cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        except Exception:
            return

        meters_per_unit = usd_helpers.get_stage_meters_per_unit(stage)
        nearest_id = ""
        nearest_dist = float("inf")
        nearest_cfg = None

        for entity_id, entry in registry.items():
            prim_path = entry.get("prim_path")
            if not prim_path:
                continue
            world = usd_helpers.resolve_prim_position(
                prim_path, stage=stage, xform_cache=xform_cache
            )
            if world is None:
                continue
            dx = float(world[0]) - float(player_pos[0])
            dy = float(world[1]) - float(player_pos[1])
            dz = float(world[2]) - float(player_pos[2])
            dist_m = ((dx * dx + dy * dy + dz * dz) ** 0.5) * meters_per_unit

            radius_m = entry.get("radius_meters")
            if radius_m is not None and dist_m > float(radius_m):
                continue

            if dist_m < nearest_dist:
                nearest_dist = dist_m
                nearest_id = entity_id
                nearest_cfg = entry.get(self._registry_cfg_field)

        if nearest_id == self._last_nearest_id:
            return

        self._last_nearest_id = nearest_id

        if nearest_id and nearest_cfg:
            self._dispatch({
                "id": nearest_id,
                self._payload_key: dict(nearest_cfg),
                "distanceMeters": round(nearest_dist, 2),
            })
        else:
            self._dispatch(None)

    # ------------------------------------------------------------------

    def _dispatch(self, nearest_payload) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(self._event_name, {"nearest": nearest_payload})
        except Exception:
            pass
