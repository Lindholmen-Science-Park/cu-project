"""Web Twin overlay — not wired into CU streaming .kit files."""

from __future__ import annotations

import asyncio

import omni.ext


_LOG = "[splat_view_capture]"
_READY = "/younite/player/readyForPlayer"
_AUTO = "/exts/younite.splat_view_capture_extension/auto_capture"


class SplatViewCaptureExtension(omni.ext.IExt):
    MENU_NAME = "Window"

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._menu_items = []
        self._auto_task = None
        self._register_menu()
        if _auto_capture_enabled():
            self._auto_task = asyncio.ensure_future(_wait_ready_then_capture())
            print(f"{_LOG} auto_capture on — waiting for readyForPlayer")
        else:
            print(f"{_LOG} ready — Window → Younite → Capture foyer splat views")
            print(f"{_LOG} or: from younite.splat_view_capture_extension import start_foyer_capture; start_foyer_capture()")

    def on_shutdown(self):
        if self._auto_task and not self._auto_task.done():
            self._auto_task.cancel()
        self._auto_task = None
        if self._menu_items:
            try:
                import omni.kit.menu.utils as menu_utils

                menu_utils.remove_menu_items(self._menu_items, self.MENU_NAME)
            except Exception:
                pass
            self._menu_items = []

    def _register_menu(self):
        try:
            from omni.kit.menu.utils import MenuItemDescription
            import omni.kit.menu.utils as menu_utils

            from .capture import start_foyer_capture

            self._menu_items = [
                MenuItemDescription(
                    name="Younite",
                    sub_menu=[
                        MenuItemDescription(
                            name="Capture foyer splat views",
                            onclick_fn=lambda: start_foyer_capture(),
                        )
                    ],
                )
            ]
            menu_utils.add_menu_items(self._menu_items, self.MENU_NAME)
        except Exception as exc:
            print(f"{_LOG} menu skipped ({exc}) — use start_foyer_capture()")


def _auto_capture_enabled() -> bool:
    try:
        import carb

        return bool(carb.settings.get_settings().get(_AUTO))
    except Exception:
        return False


async def _wait_ready_then_capture() -> None:
    import carb
    import omni.kit.app as kit_app

    from .capture import start_foyer_capture

    app = kit_app.get_app()
    settings = carb.settings.get_settings()
    for _ in range(7200):
        await app.next_update_async()
        if bool(settings.get(_READY)):
            for _ in range(45):
                await app.next_update_async()
            start_foyer_capture()
            return
    print(f"{_LOG} auto_capture timed out waiting for readyForPlayer")
