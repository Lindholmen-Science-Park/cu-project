"""Nearest-entity proximity tracker.

Watches a registry of entities (NPCs or icons), finds the closest one to the
player each frame, and dispatches an outbound event only when the identity of
the nearest entity changes. The same class drives both NPC and icon
proximity; construction parameters select the event name, payload key
(``npcConfig`` vs ``iconConfig``), and the registry field name that holds the
config dict (``npc_config`` vs ``icon_config``).

For the **icon** tracker only, optional ``coin_poi_max_visible_m`` reuses the
same per-entry distance computed in :meth:`update` to show/hide
``mediaType: "coinPoi"`` prims via the payload orchestrator — no second
distance pass.
"""
from __future__ import annotations

from typing import Callable, Optional, Tuple

from ... import usd_helpers

# Default vertical tolerance for coin POI bottom-pill proximity (meters).
# Multi-floor stacks can be <4 m apart horizontally while several meters
# apart in Y; horizontal range + this cap avoids pills on the wrong floor.
_COIN_POI_DEFAULT_MAX_VERTICAL_M = 1.5


class NearestEntityTracker:
    """Dispatch ``{nearest: {...}}`` on change, ``{nearest: null}`` on clear."""

    def __init__(
        self,
        *,
        event_name: str,
        payload_key: str,
        registry_cfg_field: str,
        get_player_pos: Callable[[], Optional[Tuple[float, float, float]]],
        coin_poi_max_visible_m: Optional[float] = None,
    ):
        self._event_name = event_name
        self._payload_key = payload_key
        self._registry_cfg_field = registry_cfg_field
        self._get_player_pos = get_player_pos
        self._last_nearest_id: str = ""
        self._coin_poi_max_visible_m = coin_poi_max_visible_m
        self._coin_visibility_last: dict = {}
        self._world_pos_cache: dict = {}
        # The distance cull stays disarmed until every coin payload has loaded
        # and settled (see ``_UpdateHandler._maybe_arm_coin_cull``). Coins are
        # authored visible, so while disarmed they all render; the first hide is
        # deferred until Hydra has populated each coin at least once. This
        # removes the cold-start race where a ``MakeInvisible`` issued before
        # population left a coin that a later show could never bring back.
        self._coin_cull_armed: bool = False
        self._overlay_suppress: bool = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def nearest_id(self) -> str:
        """Entity id of the current nearest in-range target, or ``""`` if none."""
        return self._last_nearest_id

    def reset(self) -> None:
        """Clear internal bookkeeping silently — no event is dispatched.

        Use after a fresh config load so the next real :meth:`update`
        re-evaluates against the new registry without a spurious clear.
        """
        self._last_nearest_id = ""
        self._coin_visibility_last.clear()
        self._world_pos_cache.clear()

    def set_overlay_suppress(self, suppress: bool) -> None:
        """While true, skip coin distance-cull show/hide (immersive overlay active)."""
        self._overlay_suppress = bool(suppress)
        if suppress:
            self._coin_visibility_last.clear()

    def set_coin_cull_armed(self, armed: bool) -> None:
        """Enable/disable the coin distance cull.

        While disarmed the per-frame coin visibility block is skipped entirely
        so coins keep their authored-visible state. The owning update handler
        arms this once every coin payload has loaded + settled, and disarms it
        on stage open / config reload so the settle window re-runs. Clearing the
        cache on change forces a full re-evaluation on the next armed pass.
        """
        armed = bool(armed)
        if armed == self._coin_cull_armed:
            return
        self._coin_cull_armed = armed
        self._coin_visibility_last.clear()

    def clear_and_dispatch(self) -> None:
        """If a nearest is currently set, clear it and dispatch ``nearest: null``.

        Also clears coin visibility bookkeeping so the next :meth:`update`
        re-submits orchestrator ops after interaction suspend (e.g. auto-move).
        """
        if self._last_nearest_id:
            self._last_nearest_id = ""
            self._dispatch(None)
        self._coin_visibility_last.clear()

    def refresh_dispatch(self, registry: dict) -> None:
        """Re-run proximity and dispatch current nearest (even if unchanged).

        Used when the web client connects or finishes onboarding while the
        player is already inside a trigger — :meth:`update` alone would skip
        dispatch because ``nearest_id == _last_nearest_id``.

        After reset, if the player is out of range :meth:`update` may leave
        ``_last_nearest_id`` empty without dispatching; push ``nearest: null``
        explicitly so the web clears stale state.
        """
        self._last_nearest_id = ""
        self.update(registry)
        if not self._last_nearest_id:
            self._dispatch(None)

    def update(self, registry: dict) -> None:
        coin_vis_pending: list = []

        if not registry:
            if self._last_nearest_id:
                self._last_nearest_id = ""
                self._dispatch(None)
            if self._coin_poi_max_visible_m is not None:
                self._coin_visibility_last.clear()
            self._world_pos_cache.clear()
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
            world = usd_helpers.cached_prim_position(
                self._world_pos_cache,
                prim_path,
                stage=stage,
                xform_cache=xform_cache,
            )
            if world is None:
                continue
            dx = float(world[0]) - float(player_pos[0])
            dy = float(world[1]) - float(player_pos[1])
            dz = float(world[2]) - float(player_pos[2])
            dist_m = ((dx * dx + dy * dy + dz * dz) ** 0.5) * meters_per_unit
            dist_xz_m = ((dx * dx + dz * dz) ** 0.5) * meters_per_unit
            vert_m = abs(dy) * meters_per_unit

            r_cfg = entry.get(self._registry_cfg_field)
            cfg_dict = r_cfg if isinstance(r_cfg, dict) else {}
            if (
                not self._overlay_suppress
                and self._coin_cull_armed
                and self._coin_poi_max_visible_m is not None
                and self._registry_cfg_field == "icon_config"
                and cfg_dict.get("mediaType") == "coinPoi"
            ):
                visible = dist_m <= float(self._coin_poi_max_visible_m)
                if self._coin_visibility_last.get(prim_path) != visible:
                    coin_vis_pending.append((prim_path, visible))

            radius_m = entry.get("radius_meters")
            prox_dist_m = dist_m
            if radius_m is not None:
                max_vert_m = entry.get("max_vertical_meters")
                if max_vert_m is None and cfg_dict.get("mediaType") == "coinPoi":
                    max_vert_m = _COIN_POI_DEFAULT_MAX_VERTICAL_M
                if max_vert_m is not None and vert_m > float(max_vert_m):
                    continue
                if cfg_dict.get("mediaType") == "coinPoi":
                    prox_dist_m = dist_xz_m
                elif cfg_dict.get("mediaType") in (
                    "spatialSound",
                    "video360",
                    "videobook",
                ):
                    # Vertical offset is for floating icon mesh / projection only.
                    prox_dist_m = dist_xz_m
                if prox_dist_m > float(radius_m):
                    continue

            if prox_dist_m < nearest_dist:
                nearest_dist = prox_dist_m
                nearest_id = entity_id
                nearest_cfg = entry.get(self._registry_cfg_field)

        if coin_vis_pending:
            try:
                from younite.payload_orchestrator_core_extension import batch_show_hide, Priority

                ok = batch_show_hide(
                    coin_vis_pending,
                    Priority.MEDIUM,
                    source="interactions_coin_cull",
                    group="coin_cull",
                )
            except Exception:
                ok = False
            if ok:
                for prim_path, visible in coin_vis_pending:
                    self._coin_visibility_last[prim_path] = visible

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
