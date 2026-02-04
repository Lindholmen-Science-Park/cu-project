import asyncio
import os
from pathlib import Path

import omni.ext


class SceneSwitchExtension(omni.ext.IExt):
    """
    Optional scene switching extension.

    Listens to `switchScene` and opens the requested stage path (or alias).
    It also resets readiness settings so StageCore/PlayerCore can re-initialize.
    """

    PLAYER_READY_SETTING = "/younite/player/ready"
    READY_FOR_PLAYER_SETTING = "/younite/player/readyForPlayer"
    APP_READY_SETTING = "/younite/app/ready"

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._tasks = []

        try:
            import carb.settings as carb_settings

            self._settings = carb_settings.get_settings()
        except Exception:
            self._settings = None

        self._sub = None
        try:
            import omni.kit.app as kit_app
            import carb
            import carb.eventdispatcher

            try:
                kit_app.register_event_alias(carb.events.type_from_string("switchScene"), "switchScene")
            except Exception:
                pass

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._sub = ed.observe_event(
                observer_name="younite.scene_switch_extension/switchScene",
                event_name="switchScene",
                on_event=self._on_switch_scene_event,
                order=0,
            )
            print("[scene_switch] subscribed to switchScene")
        except Exception as e:
            print(f"[scene_switch] could not subscribe to switchScene: {e}")
            self._sub = None

    def on_shutdown(self):
        try:
            if getattr(self, "_sub", None) is not None:
                try:
                    self._sub.unsubscribe()
                except Exception:
                    pass
        except Exception:
            pass
        self._sub = None

        try:
            for t in getattr(self, "_tasks", []) or []:
                try:
                    t.cancel()
                except Exception:
                    pass
        except Exception:
            pass
        self._tasks = []

    def _on_switch_scene_event(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            target = payload.get("path") or payload.get("url") or payload.get("scene") or payload.get("name")
            if isinstance(target, str) and target:
                self._switch_scene(target)
        except Exception:
            pass

    def _resolve_stage_path(self, target: str) -> str:
        try:
            aliases = {
                "main_scene": "./source/data/scenes/main_scene.usda",
                "test_scene_nav_mesh": "./source/data/scenes/test_scene_nav_mesh.usda",
                "test_scene": "./source/data/scenes/test_scene.usda",
                "test_scene_camera_data": "./source/data/scenes/test_scene_camera_data.usda",
                "test_scene_interactions": "./source/data/scenes/test_scene_interactions.usda",
            }
            path_str = aliases.get(target, target)
            try:
                import carb.tokens

                ti = carb.tokens.get_tokens_interface()
                path_str = ti.resolve(path_str) or path_str
            except Exception:
                pass

            p = Path(path_str)
            if not p.is_absolute():
                try:
                    p = p.resolve()
                except Exception:
                    p = Path(os.getcwd()) / path_str
            return str(p)
        except Exception:
            return target

    def _reset_readiness_settings(self):
        try:
            s = self._settings
            if s:
                s.set(self.PLAYER_READY_SETTING, False)
                s.set(self.READY_FOR_PLAYER_SETTING, False)
                s.set(self.APP_READY_SETTING, False)
        except Exception:
            pass

    def _switch_scene(self, target: str) -> None:
        try:
            import omni.timeline
            import carb.eventdispatcher as _ed

            resolved = self._resolve_stage_path(target)
            print(f"[scene_switch] Switching scene to: {resolved}")

            try:
                _ed.get_eventdispatcher().dispatch_event("scene.loading", {"target": resolved})
            except Exception:
                pass

            try:
                tl = omni.timeline.get_timeline_interface()
                if tl and tl.is_playing():
                    tl.stop()
            except Exception:
                pass

            self._reset_readiness_settings()

            task = asyncio.ensure_future(self._open_stage_async(resolved))
            self._tasks.append(task)
        except Exception as e:
            print(f"[scene_switch] ❌ Scene switch failed: {e}")

    async def _open_stage_async(self, resolved_path: str):
        try:
            import omni.usd

            ctx = omni.usd.get_context()
            result = ctx.open_stage_async(resolved_path)
            if hasattr(result, "__await__"):
                await result
        except Exception as e:
            print(f"[scene_switch] ❌ Async stage open failed: {e}")

