class UiStageService:
    """
    Always-on UI/stage commands that must work even before appReady:
    - ui.ready: re-emit scene.loaded if already initialized
    - getChildrenRequest: stage tree browsing in the web UI
    """

    def __init__(self, *, stage_manager, stage_readiness):
        self._stage_manager = stage_manager
        self._stage_readiness = stage_readiness
        self._subs = []

    def start(self):
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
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
                            observer_name=f"younite.usd_viewer_stage_core_extension/{name}",
                            event_name=name,
                            on_event=handler,
                            order=0,
                        )
                    )
                except Exception:
                    pass

            _observe("ui.ready", self._on_ui_ready)
            _observe("getChildrenRequest", self._on_get_children)
        except Exception:
            pass

    def stop(self):
        try:
            for sub in getattr(self, "_subs", []) or []:
                try:
                    sub.unsubscribe()
                except Exception:
                    pass
        except Exception:
            pass
        self._subs = []

    def _on_ui_ready(self, _event):
        try:
            if not self._stage_readiness.is_initialized():
                return
            import omni.usd as _omni_usd
            import carb.eventdispatcher as _ed

            ed = _ed.get_eventdispatcher()
            stage = _omni_usd.get_context().get_stage()
            scene_path = ""
            if stage:
                root = stage.GetRootLayer()
                scene_path = getattr(root, "identifier", "") or ""
            ed.dispatch_event("scene.loaded", {"scene": scene_path, "success": True})
        except Exception:
            pass

    def _on_get_children(self, event):
        try:
            if not self._stage_manager:
                return
            payload = getattr(event, "payload", None) or {}
            prim_path = payload.get("prim_path", "/")
            filters = payload.get("filters")
            children = self._stage_manager.get_children(prim_path=prim_path, filters=filters)
            import carb.eventdispatcher as _ed

            _ed.get_eventdispatcher().dispatch_event("getChildrenResponse", {"prim_path": prim_path, "children": children})
        except Exception:
            pass

