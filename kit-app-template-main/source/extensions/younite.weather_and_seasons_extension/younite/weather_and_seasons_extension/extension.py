import os

import omni.ext


_VALID_SEASONS = ("summer", "spring", "fall", "autumn", "winter")

_SEASON_TO_TEXTURE = {
    "summer": "summer",
    "spring": "spring",
    "fall": "fall",
    "autumn": "fall",
    "winter": "winter",
}

_SEASONAL_TEXTURES_DIR = os.path.join("Assets", "SeasonalTextures")

_TEXTURE_FILES = {
    "spring": "Maple_Red_Field_Color_dark_spring.png",
    "fall": "Maple_Red_Field_Color_dark_fall.png",
    "winter": "Maple_Red_Field_Color_dark_winter.png",
}

_TREE_SHADER_SUFFIX = (
    "VEG_10500_Traed_genericTree/_materials/Tree_material/Image_Texture"
)

_SETTLE_FRAMES = 15


class SeasonsExtension(omni.ext.IExt):
    """Swaps tree leaf texture for seasonal variants via session-layer overrides."""

    def on_startup(self, ext_id: str):
        self._subs = []
        self._shader_paths: list[str] | None = None
        self._seasonal_dir: str | None = None
        self._current_season = "summer"

        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()

            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("seasonChangeRequest"),
                    "seasonChangeRequest",
                )
            except Exception:
                pass

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.weather_and_seasons_extension/seasonChangeRequest",
                    event_name="seasonChangeRequest",
                    on_event=self._on_season_change,
                    order=0,
                )
            )

            from younite.messaging_core_extension.message_utils import (
                register_outbound_events,
            )
            register_outbound_events([
                "seasonStatus",
                "seasonChangeStarted",
                "seasonChangeCompleted",
            ])

            print("[seasons] extension started")
        except Exception as exc:
            print(f"[seasons] startup error: {exc}")

    def on_shutdown(self):
        self._subs.clear()
        self._shader_paths = None
        self._seasonal_dir = None

        from . import fallen_leaves_service, ground_litter_service
        from .snow_service import stop_snow
        from .rain_service import stop_rain
        fallen_leaves_service.stop_fallen_leaves()
        ground_litter_service.stop()
        fallen_leaves_service.invalidate_cache()
        stop_snow()
        stop_rain()

        print("[seasons] extension shut down")

    # ------------------------------------------------------------------

    def _on_season_change(self, event):
        try:
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
                dispatch_to_events2,
            )

            raw = getattr(event, "payload", None)
            if raw is None and isinstance(event, dict):
                raw = event
            payload = normalize_event_payload(raw or {})
            season = str(payload.get("season", "")).lower()
            if season not in _VALID_SEASONS:
                print(f"[seasons] unknown season '{season}', ignoring")
                return

            import asyncio
            asyncio.ensure_future(self._apply_season_async(season))
        except Exception as exc:
            print(f"[seasons] error handling season change: {exc}")
            try:
                dispatch_to_events2("seasonChangeCompleted", {})
            except Exception:
                pass

    # ------------------------------------------------------------------

    async def _apply_season_async(self, season: str):
        """Batched, async season swap with frame gap for Hydra to settle."""
        from younite.messaging_core_extension.message_utils import dispatch_to_events2
        import omni.usd
        import omni.kit.app as kit_app
        from pxr import Usd, Sdf

        try:
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if not stage:
                print("[seasons] no stage available")
                return

            if self._shader_paths is None:
                self._discover_tree_shaders(stage)

            if not self._shader_paths:
                print("[seasons] no tree shaders found in stage")
                return

            texture_season = _SEASON_TO_TEXTURE[season]
            tex_path = None

            if texture_season != "summer":
                tex_path = self._resolve_texture_path(stage, texture_season)
                if not tex_path:
                    print(f"[seasons] texture missing for '{texture_season}' — keeping current appearance")
                    return

            dispatch_to_events2("seasonChangeStarted", {"season": season})
            app = kit_app.get_app()

            session_layer = stage.GetSessionLayer()

            with Sdf.ChangeBlock():
                with Usd.EditContext(stage, session_layer):
                    for prim_path in self._shader_paths:
                        prim = stage.GetPrimAtPath(prim_path)
                        if not prim:
                            continue
                        attr = prim.GetAttribute("inputs:file")
                        if not attr:
                            continue
                        if texture_season == "summer":
                            attr.Clear()
                        else:
                            attr.Set(Sdf.AssetPath(tex_path))

            if texture_season == "summer":
                print(f"[seasons] applied summer (cleared overrides on {len(self._shader_paths)} shaders)")
            else:
                print(f"[seasons] applied {texture_season} texture on {len(self._shader_paths)} shaders")

            for _ in range(_SETTLE_FRAMES):
                await app.next_update_async()

            self._update_fallen_leaves(texture_season)

            self._current_season = season
            dispatch_to_events2("seasonStatus", {"season": season})
        except Exception as exc:
            print(f"[seasons] error during season swap: {exc}")
        finally:
            dispatch_to_events2("seasonChangeCompleted", {"season": season})

    # ------------------------------------------------------------------

    def _update_fallen_leaves(self, texture_season: str):
        """Start or stop fallen leaves and ground litter based on season."""
        from . import fallen_leaves_service, ground_litter_service

        if texture_season == "fall":
            ground_litter_service.start(self._shader_paths)
            fallen_leaves_service.start_fallen_leaves(self._shader_paths)
        else:
            fallen_leaves_service.stop_fallen_leaves()
            ground_litter_service.stop()

    def _discover_tree_shaders(self, stage):
        """Scan the composed stage for all tree Image_Texture shader prims."""
        from pxr import Usd

        self._shader_paths = []
        for prim in stage.Traverse():
            path = str(prim.GetPath())
            if path.endswith(_TREE_SHADER_SUFFIX):
                self._shader_paths.append(path)

        print(f"[seasons] discovered {len(self._shader_paths)} tree shader prims")

    def _resolve_texture_path(self, stage, season: str) -> str | None:
        """Compute the absolute path to the seasonal texture file."""
        if self._seasonal_dir is None:
            root_layer = stage.GetRootLayer()
            root_dir = os.path.dirname(root_layer.realPath)
            # root_dir = .../source/data/scenes/
            # seasonal textures = .../source/data/Assets/SeasonalTextures/
            data_dir = os.path.normpath(os.path.join(root_dir, ".."))
            self._seasonal_dir = os.path.normpath(
                os.path.join(data_dir, _SEASONAL_TEXTURES_DIR)
            )
            print(f"[seasons] seasonal texture directory: {self._seasonal_dir}")

        filename = _TEXTURE_FILES.get(season)
        if not filename:
            return None

        full = os.path.join(self._seasonal_dir, filename)
        if not os.path.isfile(full):
            print(f"[seasons] texture not found: {full}")
            print("[seasons] run generate_seasonal_textures.py to create them")
            return None

        return full
