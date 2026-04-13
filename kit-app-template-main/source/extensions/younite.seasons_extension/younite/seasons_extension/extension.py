import os

import omni.ext


_VALID_SEASONS = ("summer", "spring", "fall", "autumn", "winter")

_SEASON_TO_TEXTURE = {
    "summer": "summer",
    "spring": "summer",
    "fall": "fall",
    "autumn": "fall",
    "winter": "winter",
}

_SEASONAL_TEXTURES_DIR = os.path.join(
    "nucleus", "city_tiles", "References", "Assets", "seasonal_textures"
)

_TEXTURE_FILES = {
    "fall": "Maple_Red_Field_Color_dark_fall.png",
    "winter": "Maple_Red_Field_Color_dark_winter.png",
}

_TREE_SHADER_SUFFIX = (
    "VEG_10500_Traed_genericTree/_materials/Tree_material/Image_Texture"
)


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
                    observer_name="younite.seasons_extension/seasonChangeRequest",
                    event_name="seasonChangeRequest",
                    on_event=self._on_season_change,
                    order=0,
                )
            )

            from younite.messaging_core_extension.message_utils import (
                register_outbound_events,
            )
            register_outbound_events(["seasonStatus"])

            print("[seasons] extension started")
        except Exception as exc:
            print(f"[seasons] startup error: {exc}")

    def on_shutdown(self):
        self._subs.clear()
        self._shader_paths = None
        self._seasonal_dir = None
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

            texture_season = _SEASON_TO_TEXTURE[season]
            self._apply_season(texture_season)
            self._current_season = season
            dispatch_to_events2("seasonStatus", {"season": season})
        except Exception as exc:
            print(f"[seasons] error handling season change: {exc}")

    # ------------------------------------------------------------------

    def _apply_season(self, season: str):
        import omni.usd
        from pxr import Usd, Sdf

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

        session_layer = stage.GetSessionLayer()

        if season == "summer":
            with Usd.EditContext(stage, session_layer):
                for prim_path in self._shader_paths:
                    prim = stage.GetPrimAtPath(prim_path)
                    if prim:
                        attr = prim.GetAttribute("inputs:file")
                        if attr:
                            attr.Clear()
            print(f"[seasons] applied summer (cleared overrides on {len(self._shader_paths)} shaders)")
        else:
            tex_path = self._resolve_texture_path(stage, season)
            if not tex_path:
                print(f"[seasons] could not resolve texture path for '{season}'")
                return

            with Usd.EditContext(stage, session_layer):
                for prim_path in self._shader_paths:
                    prim = stage.GetPrimAtPath(prim_path)
                    if prim:
                        attr = prim.GetAttribute("inputs:file")
                        if attr:
                            attr.Set(Sdf.AssetPath(tex_path))
            print(f"[seasons] applied {season} texture on {len(self._shader_paths)} shaders")

    # ------------------------------------------------------------------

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
            # seasonal textures = .../source/data/nucleus/city_tiles/.../seasonal_textures/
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
