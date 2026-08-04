"""
Cesium tile-streaming orchestrator — controls tile updates by camera view mode.

Tiles stream **only in bird's-eye view**. First-person keeps
``cesium:suspendUpdate = true`` so Cesium does not load after the long
NavMesh bake at ``scene.loaded`` (that burst was causing vGPU device-lost
crashes ~2 min into streaming startup).
"""

import omni.kit.app as kit_app


class CesiumTileOrchestrator:

    def __init__(self):
        self._subs = []
        self._scene_loaded = False

    def start(self):
        try:
            import carb.eventdispatcher
            import carb.events
            import carb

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
        except Exception as e:
            print(f"[cesium_orchestrator] start failed: {e}")

    def stop(self):
        self._subs.clear()
        self._scene_loaded = False

    def _on_scene_loaded(self, event):
        if self._scene_loaded:
            return
        self._scene_loaded = True
        payload = getattr(event, "payload", None) or {}
        view_type = payload.get("viewType") or self._current_view_type()
        self._set_suspend(view_type != "birdEye")

    def _on_view_type_changed(self, event):
        if not self._scene_loaded:
            return
        payload = getattr(event, "payload", None) or {}
        view_type = payload.get("viewType", "firstPerson")
        self._set_suspend(view_type != "birdEye")

    def _set_suspend(self, suspended: bool):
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

    def _current_view_type(self) -> str:
        try:
            import carb.settings
            vt = carb.settings.get_settings().get("/younite/camera/viewType")
            return str(vt) if vt else "firstPerson"
        except Exception:
            return "firstPerson"
