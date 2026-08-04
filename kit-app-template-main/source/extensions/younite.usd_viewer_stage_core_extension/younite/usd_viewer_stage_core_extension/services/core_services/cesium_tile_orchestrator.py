"""
Cesium tile-streaming orchestrator — controls tile updates by camera view mode.

- **Initial load**: unsuspend for ``INITIAL_LOAD_SECONDS`` after ``scene.loaded``.
- **Bird's eye**: tiles unsuspended (terrain stays sharp while panning).
- **First person**: tiles suspended (``cesium:suspendUpdate = true``).
"""

import asyncio

import omni.kit.app as kit_app


class CesiumTileOrchestrator:

    INITIAL_LOAD_SECONDS = 12.0

    def __init__(self, *, track_task_cb=None):
        self._track_task = track_task_cb or (lambda t: t)
        self._subs = []
        self._init_task = None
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
        self._cancel_tasks()
        self._subs.clear()
        self._track_task = None
        self._scene_loaded = False

    def _on_scene_loaded(self, event):
        if self._scene_loaded:
            return
        self._scene_loaded = True
        self._cancel_tasks()
        self._init_task = self._track_task(
            asyncio.ensure_future(self._initial_load_then_activate())
        )

    def _on_view_type_changed(self, event):
        if not self._scene_loaded:
            return
        payload = getattr(event, "payload", None) or {}
        view_type = payload.get("viewType", "firstPerson")
        self._set_suspend(view_type != "birdEye")

    async def _initial_load_then_activate(self):
        try:
            self._set_suspend(False)
            await asyncio.sleep(self.INITIAL_LOAD_SECONDS)
            view_type = self._current_view_type()
            self._set_suspend(view_type != "birdEye")
        except asyncio.CancelledError:
            return
        except Exception as e:
            print(f"[cesium_orchestrator] initial load error: {e}")
            self._set_suspend(True)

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

    def _cancel_tasks(self):
        if self._init_task and not self._init_task.done():
            self._init_task.cancel()
        self._init_task = None
