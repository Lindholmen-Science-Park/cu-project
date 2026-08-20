"""
Cesium tile-streaming orchestrator — controls tile updates by camera view mode.

Tiles stream **only in bird's-eye view** when Ion is enabled at runtime.
First-person keeps ``cesium:suspendUpdate = true`` so Cesium does not load
after the long NavMesh bake at ``scene.loaded`` (that burst was causing vGPU
device-lost crashes ~2 min into streaming startup).

Web dev UI: send ``cesiumIonToggle`` with ``{"enabled": true/false}`` to
enable or disable Ion tile streaming without restarting Kit. Status is echoed
via ``cesiumIonToggleStatus``.
"""

import omni.kit.app as kit_app


class CesiumTileOrchestrator:

    def __init__(self):
        self._subs = []
        self._scene_loaded = False
        self._ion_runtime_enabled = False

    def start(self):
        try:
            import carb.eventdispatcher
            import carb.events
            import carb

            self._ion_runtime_enabled = self._initial_enabled()
            if self._ion_runtime_enabled:
                print("[cesium_orchestrator] Ion enabled at startup (token in env, DISABLED not set)")
            else:
                from .cesium_ion_token import is_cesium_ion_disabled

                if is_cesium_ion_disabled():
                    print("[cesium_orchestrator] Ion disabled at startup (CESIUM_ION_DISABLED=1)")
                else:
                    print("[cesium_orchestrator] Ion disabled at startup (no CESIUM_ION_TOKEN)")

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                try:
                    self._subs.append(
                        ed.observe_event(
                            observer_name=f"younite.cesium_tile_orchestrator/{name}",
                            event_name=name,
                            on_event=handler,
                            order=0,
                        )
                    )
                except Exception:
                    pass

            _observe("younite.camera.viewTypeChanged", self._on_view_type_changed)
            _observe("scene.loaded", self._on_scene_loaded)
            _observe("cesiumIonToggle", self._on_ion_toggle)
        except Exception as e:
            print(f"[cesium_orchestrator] start failed: {e}")

    def stop(self):
        self._subs.clear()
        self._scene_loaded = False

    def _initial_enabled(self) -> bool:
        try:
            from .cesium_ion_token import get_cesium_ion_token_raw, is_cesium_ion_disabled

            if is_cesium_ion_disabled():
                return False
            return get_cesium_ion_token_raw() is not None
        except Exception:
            return False

    def _on_scene_loaded(self, event):
        if self._scene_loaded:
            return
        self._scene_loaded = True
        self._refresh_suspend_for_current_view()
        self._dispatch_status()

    def _on_view_type_changed(self, event):
        if not self._scene_loaded:
            return
        self._refresh_suspend_for_current_view()

    def _on_ion_toggle(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
        except Exception:
            payload = {}
        if "enabled" in payload:
            enabled = bool(payload.get("enabled"))
        else:
            enabled = not self._ion_runtime_enabled
        self._set_ion_enabled(enabled)

    def _set_ion_enabled(self, enabled: bool) -> None:
        from .cesium_ion_token import apply_cesium_ion_token_from_env, get_cesium_ion_token_raw

        if enabled:
            if not get_cesium_ion_token_raw():
                print("[cesium_orchestrator] cannot enable Ion — CESIUM_ION_TOKEN not set")
                self._dispatch_status()
                return
            if not apply_cesium_ion_token_from_env(reload_tileset=True, force=True):
                print("[cesium_orchestrator] Ion token apply failed")
                self._dispatch_status()
                return

        self._ion_runtime_enabled = enabled
        print(f"[cesium_orchestrator] Ion {'enabled' if enabled else 'disabled'} (runtime)")
        self._refresh_suspend_for_current_view()
        self._dispatch_status()

    def _refresh_suspend_for_current_view(self) -> None:
        if not self._ion_runtime_enabled:
            self._set_suspend(True)
            self._set_tilesets_visible(False)
            return
        self._set_tilesets_visible(True)
        view_type = self._current_view_type()
        self._set_suspend(view_type != "birdEye")

    def _set_tilesets_visible(self, visible: bool) -> None:
        try:
            import omni.usd
            from pxr import Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            session = stage.GetSessionLayer()
            if not session:
                return
            token = UsdGeom.Tokens.inherited if visible else UsdGeom.Tokens.invisible
            with Usd.EditContext(stage, session):
                for prim in stage.Traverse():
                    if prim.GetTypeName() != "CesiumTilesetPrim":
                        continue
                    img = UsdGeom.Imageable(prim)
                    if not img:
                        continue
                    vis = img.GetVisibilityAttr()
                    if vis and vis.IsValid():
                        vis.Set(token)
                    else:
                        img.CreateVisibilityAttr().Set(token)
        except Exception as e:
            print(f"[cesium_orchestrator] set_tilesets_visible({visible}) error: {e}")

    def _set_suspend(self, suspended: bool):
        if not self._ion_runtime_enabled:
            suspended = True
        try:
            import omni.usd
            from pxr import Sdf

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            for prim in stage.Traverse():
                if prim.GetTypeName() == "CesiumTilesetPrim":
                    attr = prim.GetAttribute("cesium:suspendUpdate")
                    if attr and attr.IsValid():
                        attr.Set(suspended)
                    else:
                        prim.CreateAttribute(
                            "cesium:suspendUpdate", Sdf.ValueTypeNames.Bool
                        ).Set(suspended)
        except Exception as e:
            print(f"[cesium_orchestrator] set_suspend({suspended}) error: {e}")

    def _dispatch_status(self) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2
            from .cesium_ion_token import get_cesium_ion_token_raw

            dispatch_to_events2(
                "cesiumIonToggleStatus",
                {
                    "enabled": self._ion_runtime_enabled,
                    "tokenAvailable": get_cesium_ion_token_raw() is not None,
                },
            )
        except Exception:
            pass

    def _current_view_type(self) -> str:
        try:
            import carb.settings
            vt = carb.settings.get_settings().get("/younite/camera/viewType")
            return str(vt) if vt else "firstPerson"
        except Exception:
            return "firstPerson"
