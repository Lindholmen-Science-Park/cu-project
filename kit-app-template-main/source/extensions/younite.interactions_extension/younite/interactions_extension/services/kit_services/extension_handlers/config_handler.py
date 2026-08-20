"""Apply parsed interaction config (LoadedConfig) to live services + web sync."""
from __future__ import annotations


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
        if getattr(self, "_proximity_near_cull", None):
            self._proximity_near_cull.reset(marker_service=self._marker_service)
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
        try:
            self._sync_proximity_after_world_ready()
        except Exception:
            pass

    def _after_cms_manifest_applied(self) -> None:
        """Sync rich-media NavMesh holes; heal rebake only when ``requestBake`` set changes."""
        try:
            from ..cms_media_nav_exclusion import (
                rich_media_prim_paths_from_icon_registry,
                sync_cms_media_nav_exclusions,
            )

            paths = rich_media_prim_paths_from_icon_registry(
                getattr(self, "_icon_registry", None)
            )
            sync_cms_media_nav_exclusions(paths)
        except Exception as exc:
            print(f"[interactions] cms media nav exclusion after apply failed: {exc}")
        try:
            from ..cms_bake_policy import sync_cms_request_bake_pool
            from younite.navmesh_route_extension.navmesh_route_bridge import (
                notify_cms_rich_media_placed,
            )

            rebake_needed = sync_cms_request_bake_pool()
            notify_cms_rich_media_placed(rebake=rebake_needed)
        except Exception as exc:
            print(f"[interactions] cms post-apply notify failed: {exc}")

    def _sync_to_web(self) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(self.POINTS_SYNC_EVENT, {"points": self._all_points})
            print(f"[interactions] synced {len(self._all_points)} points to web")
        except Exception as e:
            print(f"[interactions] sync failed: {e}")
