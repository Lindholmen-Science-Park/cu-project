import os
from pathlib import Path
from typing import Optional


class SceneSwitchService:
    """
    Encapsulates scene switching lifecycle:
      - Resolve stage path/alias
      - Stop timeline, reset runtime state
      - Emit scene.loading
      - Open stage asynchronously within same Kit session
    Scene.loaded is emitted by the extension after timeline/CCT init completes.
    """
    def __init__(self, extension_instance):
        # Keep a weak reference-style handle to the owning extension
        self._ext = extension_instance

    def _resolve_stage_path(self, target: str) -> str:
        try:
            # Allow simple aliases
            aliases = {
                "main_scene": "./source/data/scenes/main_scene.usda",
                "test_scene_nav_mesh": "./source/data/scenes/test_scene_nav_mesh.usda",
                "test_scene": "./source/data/scenes/test_scene.usda",
            }
            path_str = aliases.get(target, target)
            # Resolve tokens and relative paths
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

    def switch_scene(self, target: str) -> None:
        try:
            import omni.timeline
            import asyncio
            # Resolve path (aliases/tokens/relative)
            resolved = self._resolve_stage_path(target)
            print(f"[SCENE] Switching scene to: {resolved}")

            # Notify UI that scene loading begins
            try:
                import carb.eventdispatcher as _ed
                ed = _ed.get_eventdispatcher()
                # Dispatch Events 2.0 - omni.kit.livestream.messaging will forward to web client
                ed.dispatch_event("scene.loading", {"target": resolved})
            except Exception:
                pass

            # Pause timeline during switch
            try:
                tl = omni.timeline.get_timeline_interface()
                if tl and tl.is_playing():
                    tl.stop()
            except Exception:
                pass

            # Reset runtime state on the owning extension
            try:
                if hasattr(self._ext, "_reset_runtime_state"):
                    self._ext._reset_runtime_state()
            except Exception:
                pass

            # Schedule async stage open
            asyncio.ensure_future(self._open_stage_async(resolved))
        except Exception as e:
            print(f"[SCENE] ❌ Scene switch failed: {e}")

    async def _open_stage_async(self, resolved_path: str):
        """Await the open_stage_async coroutine when supported by the Kit build."""
        try:
            import omni.usd
            ctx = omni.usd.get_context()
            result = ctx.open_stage_async(resolved_path)
            if hasattr(result, "__await__"):
                await result
            # Best-effort: once the stage is opened, allow the owning extension to
            # kick off NavMesh baking for navmesh scenes (without messing with imports).
            try:
                if hasattr(self._ext, "_on_stage_opened"):
                    self._ext._on_stage_opened(resolved_path)
            except Exception:
                pass
        except Exception as e:
            print(f"[SCENE] ❌ Async stage open failed: {e}")

