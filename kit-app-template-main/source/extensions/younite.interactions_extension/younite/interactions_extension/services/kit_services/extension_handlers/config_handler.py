"""Apply parsed interaction config (LoadedConfig) to live services + web sync."""
from __future__ import annotations

# Match cms_rich_media_bake.STREAM_SETTLE_FRAMES — enough for icon payload bounds
# after mount; not a second “placements ready” gate (prims exist immediately).
_PICK_BOUNDS_SETTLE_FRAMES = 4


class _ConfigHandler:
    """Base supplying config reload / apply / sync methods on InteractionsExtension."""

    def _try_reload_config(self, *, force: bool = False) -> bool:
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
        except Exception:
            stage = None
        result = None
        try:
            result = self._config_loader.maybe_reload(
                now_ms=self._now_ms(),
                stage=stage,
                media_content_theme=self._read_media_content_theme(),
                force=force,
            )
        except Exception as exc:
            print(f"[interactions] config reload failed: {exc}")
            result = None
        if result is not None:
            if len(result.all_points) == 0 and not force:
                return False
            self._apply_loaded_config(result)
            return True
        return False

    def _force_reload_config(self) -> None:
        self._try_reload_config(force=True)

    def _apply_loaded_config(self, cfg) -> None:
        self._all_points = cfg.all_points
        self._projectable_points = cfg.projectable_points
        self._click_points_by_path = cfg.click_points_by_path
        self._npc_registry = cfg.npc_registry
        self._icon_registry = cfg.icon_registry

        self._nearest_npc.reset()
        self._nearest_icon.reset()
        self._last_proximity_ms = 0
        if getattr(self, "_cms_icon_visibility", None):
            if getattr(cfg, "cms_reload_fresh", False):
                self._cms_icon_visibility.reset_tracked()
                self._auto_move_active = False
                self._auto_move_preserve_overlays = False
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2

                    dispatch_to_events2(
                        "navigationStateSet",
                        {
                            "movementMode": "pointClick",
                            "autoMove": False,
                            "routeId": "player",
                            "endPos": None,
                            "endpointPath": None,
                            "drawPath": False,
                            "useComposer": False,
                        },
                    )
                except Exception:
                    pass
            else:
                self._cms_icon_visibility.restore_all()
        if getattr(self, "_proximity_near_cull", None):
            self._proximity_near_cull.reset(marker_service=self._marker_service)
        if getattr(cfg, "cms_reload_fresh", False):
            try:
                from younite.navmesh_route_extension.services.kit_services.route_measure.corridor_map_loader import (
                    invalidate_corridor_map_cache,
                )
                from younite.navmesh_route_extension.services.kit_services.shortcut_router.singleton import (
                    get_shortcut_router,
                )

                invalidate_corridor_map_cache()
                router = get_shortcut_router()
                if router is not None:
                    router.reload()
            except Exception as exc:
                print(f"[interactions] cms routing refresh failed: {exc}")
            try:
                self._schedule_near_cull_resync(frames=4)
            except Exception:
                pass
        # Coins are (re)attached by this load — re-defer the distance cull so it
        # waits for the fresh payloads to populate before hiding far coins.
        try:
            self._disarm_coin_cull()
        except Exception:
            pass

        if self._spatial_service:
            self._spatial_service.clear_all()
            self._spatial_service.meters_per_unit = cfg.meters_per_unit

        for spec in cfg.spatial_triggers:
            self._spatial_service.add_trigger(
                trigger_id=spec.trigger_id,
                position=spec.position,
                trigger_type=spec.trigger_type,
                radius=spec.radius,
                radius_meters=spec.radius_meters,
                xz_only=spec.xz_only,
                one_shot=spec.one_shot,
                activation=spec.activation,
                behaviors=spec.behaviors,
                bounds=spec.bounds,
                active=spec.active,
            )

        # Rebuild pyramid markers so paths/positions match the current stage.
        try:
            self._marker_service.destroy()
        except Exception as e:
            print(f"[interactions] marker destroy before reload: {e}")

        if cfg.npc_marker_paths:
            try:
                self._marker_service.create_markers(cfg.npc_marker_paths, mode="npc")
            except Exception as e:
                print(f"[interactions] NPC marker error: {e}")
        if cfg.icon_marker_paths:
            try:
                self._marker_service.create_markers(cfg.icon_marker_paths, mode="icon")
            except Exception as e:
                print(f"[interactions] Icon marker error: {e}")
        self._last_icon_marker_paths = list(cfg.icon_marker_paths or [])
        try:
            self._marker_service.register_coin_spinners(cfg.coin_marker_paths)
        except Exception as e:
            print(f"[interactions] Coin spinner registration error: {e}")

        try:
            if getattr(self, "_avatar_animation", None):
                self._avatar_animation.schedule_idle_loops(self._npc_registry)
        except Exception as e:
            print(f"[interactions] avatar idle loop schedule failed: {e}")

        try:
            import omni.usd

            from ..navmesh_exclude_volume import purge_avatar_nav_exclusions

            stage = omni.usd.get_context().get_stage()
            if stage:
                removed = purge_avatar_nav_exclusions(stage)
                if removed:
                    try:
                        from younite.navmesh_route_extension.navmesh_route_bridge import (
                            schedule_navmesh_rebake_if_idle,
                        )

                        schedule_navmesh_rebake_if_idle()
                    except Exception:
                        pass
        except Exception:
            pass

        self._sync_to_web()
        self._sync_cms_pick_collider_debug_overlay()
        try:
            self._sync_proximity_after_world_ready()
        except Exception:
            pass

    def _sync_cms_pick_collider_debug_overlay(self) -> None:
        debug = getattr(self, "_cms_pick_collider_debug", None)
        if debug is None or not debug.visible:
            return
        try:
            _hidden = frozenset(
                getattr(self._proximity_near_cull, "near_hidden_paths", None) or set()
            )
            self._pick_debug_last_hidden = _hidden
            debug.sync(near_hidden=set(_hidden))
        except Exception:
            pass

    def _defer_cms_manifest_notify(self) -> None:
        """Wait for icon payload bounds, then unblock navmesh / view transition."""
        paths = [str(p).strip() for p in (getattr(self, "_last_icon_marker_paths", None) or []) if str(p).strip()]
        if paths:
            try:
                # Mount authors colliders immediately; final fit runs before overlay lifts.
                self._schedule_pick_collider_bounds_refresh(
                    paths,
                    frames=_PICK_BOUNDS_SETTLE_FRAMES,
                    on_complete=self._after_cms_manifest_applied,
                )
                return
            except Exception as ex:
                print(f"[interactions] cms pick collider bounds refresh failed: {ex}")
        self._after_cms_manifest_applied()

    def _after_cms_manifest_applied(self) -> None:
        """Purge legacy nav holes; CMS event heal rebake when prev or new had opt-in rows."""
        try:
            from ..cms_bake_policy import apply_cms_manifest_navmesh_sync

            apply_cms_manifest_navmesh_sync()
            self._sync_cms_pick_collider_debug_overlay()
        except Exception as exc:
            print(f"[interactions] cms post-apply failed: {exc}")

    def _sync_to_web(self) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(self.POINTS_SYNC_EVENT, {"points": self._all_points})
            print(f"[interactions] synced {len(self._all_points)} points to web")
        except Exception as e:
            print(f"[interactions] sync failed: {e}")
