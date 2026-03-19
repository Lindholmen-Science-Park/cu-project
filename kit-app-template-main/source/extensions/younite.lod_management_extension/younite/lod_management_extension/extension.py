"""
LOD Management Extension — switches the Skandinavium LOD variant
via manual web UI toggle. Automatic camera-based switching is wired
but disabled by default (set _AUTO_LOD_ENABLED = True to activate).
"""

import omni.ext


_PRIM_PATH = "/World/Skandinavium"
_VARIANT_SET = "lod"
_LOD_FULL = "full"
_LOD_LIGHT = "light"

_AUTO_LOD_ENABLED = False

_VIEW_TO_LOD = {
    "birdEye": _LOD_LIGHT,
    "firstPerson": _LOD_FULL,
}


class LodManagementExtension(omni.ext.IExt):

    def on_startup(self, ext_id):
        self._ext_id = ext_id
        self._subs = []
        self._current_lod = None
        self._start_observers()

    def on_shutdown(self):
        self._subs.clear()

    # ------------------------------------------------------------------
    # Event wiring
    # ------------------------------------------------------------------

    def _start_observers(self):
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(name), name
                    )
                except Exception:
                    pass
                try:
                    self._subs.append(
                        ed.observe_event(
                            observer_name=f"younite.lod_management_extension/{name}",
                            event_name=name,
                            on_event=handler,
                            order=0,
                        )
                    )
                except Exception:
                    pass

            _observe("younite.camera.viewTypeChanged", self._on_view_type_changed)
            _observe("stadiumLodToggle", self._on_manual_toggle)
        except Exception as e:
            print(f"[lod_mgmt] failed to start observers: {e}")

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    def _on_view_type_changed(self, event):
        """Auto-switch LOD when the camera view mode changes.
        Disabled by default; set _AUTO_LOD_ENABLED = True to activate."""
        if not _AUTO_LOD_ENABLED:
            return
        try:
            payload = getattr(event, "payload", None) or {}
            view_type = str(payload.get("viewType", "")).strip()
            target = _VIEW_TO_LOD.get(view_type)
            if target is None:
                return
            self._apply_lod(target)
        except Exception as e:
            print(f"[lod_mgmt] view-type handler error: {e}")

    def _on_manual_toggle(self, event):
        """Manual override from the web UI button."""
        try:
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
            )

            payload = normalize_event_payload(
                getattr(event, "payload", None) or {}
            )
            lod = str(payload.get("lod", "")).strip().lower()
            if not lod:
                lod = _LOD_LIGHT if self._current_lod == _LOD_FULL else _LOD_FULL
            self._apply_lod(lod)
        except Exception as e:
            print(f"[lod_mgmt] manual toggle error: {e}")
            self._dispatch_response(error=str(e))

    # ------------------------------------------------------------------
    # Core LOD switch
    # ------------------------------------------------------------------

    def _apply_lod(self, target: str):
        try:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return

            prim = stage.GetPrimAtPath(_PRIM_PATH)
            if not prim or not prim.IsValid():
                print(f"[lod_mgmt] prim not found: {_PRIM_PATH}")
                return

            vset = prim.GetVariantSet(_VARIANT_SET)
            if not vset:
                print(f"[lod_mgmt] variant set '{_VARIANT_SET}' not found")
                return

            current = vset.GetVariantSelection()
            if current == target:
                if self._current_lod != target:
                    self._current_lod = target
                    self._dispatch_response(lod=target)
                return

            vset.SetVariantSelection(target)
            self._current_lod = target
            self._dispatch_response(lod=target)
            print(f"[lod_mgmt] variant switched: {current} -> {target}")
        except Exception as e:
            print(f"[lod_mgmt] apply error: {e}")
            self._dispatch_response(error=str(e))

    # ------------------------------------------------------------------
    # Response dispatch
    # ------------------------------------------------------------------

    def _dispatch_response(self, lod: str | None = None, error: str | None = None):
        try:
            import carb.eventdispatcher as _ed

            payload = {}
            if error:
                payload = {"result": "error", "error": error}
            else:
                payload = {"result": "success", "lod": lod or ""}

            _ed.get_eventdispatcher().dispatch_event(
                "stadiumLodResponse", payload
            )
        except Exception:
            pass
