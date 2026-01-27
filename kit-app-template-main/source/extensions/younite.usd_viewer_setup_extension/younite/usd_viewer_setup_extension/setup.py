# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
# property and proprietary rights in and to this material, related
# documentation and any modifications thereto. Any use, reproduction,
# disclosure or distribution of this material and related documentation
# without an express license agreement from NVIDIA CORPORATION or
# its affiliates is strictly prohibited.

import asyncio
from pathlib import Path

import carb.settings
import carb.tokens
import omni.ext
import omni.kit.app
import omni.kit.imgui as _imgui
from omni.kit.mainwindow import get_main_window
from omni.kit.quicklayout import QuickLayout
from omni.kit.viewport.utility import get_viewport_from_window_name


async def _load_layout(layout_file: str):
    """Loads a provided layout file and ensures the viewport is set to FILL."""
    await omni.kit.app.get_app().next_update_async()
    QuickLayout.load_file(layout_file)

    # Set viewport to FILL
    viewport_api = get_viewport_from_window_name("Viewport")
    if viewport_api and hasattr(viewport_api, "fill_frame"):
        viewport_api.fill_frame = True


class SetupExtension(omni.ext.IExt):
    """Extension that sets up the USD Viewer application."""
    def on_startup(self, _ext_id: str):
        """This is called every time the extension is activated. It is used to
        set up the application and load the stage."""
        # Track tasks so we can cancel on shutdown/reload (initialize early; warmup mode returns early)
        self._await_layout = None
        self._load_layout_task = None
        self._imgui_style_pushed = False

        self._settings = carb.settings.get_settings()
        if self._settings and self._settings.get("/app/warmupMode"):
            # if warmup mode is enabled, we don't want to load the stage just return
            return

        try:
            self._await_layout = asyncio.ensure_future(self._delayed_layout())
        except Exception:
            self._await_layout = None
        get_main_window().get_main_menu_bar().visible = False

    async def _delayed_layout(self):
        """This function is used to delay the layout loading until the
        application has finished its initial setup."""
        main_menu_bar = get_main_window().get_main_menu_bar()
        main_menu_bar.visible = False
        # few frame delay to allow automatic Layout of window that want their
        # own positions
        app = omni.kit.app.get_app()
        for _ in range(4):
            await app.next_update_async()  # type: ignore

        settings = carb.settings.get_settings()
        # setup the Layout for your app
        token = "${younite.usd_viewer_setup_extension}/layouts"

        layouts_path = carb.tokens.get_tokens_interface().resolve(token)
        layout_name = settings.get("/app/layout/name")
        layout_file = Path(layouts_path).joinpath(f"{layout_name}.json")

        try:
            self._load_layout_task = asyncio.ensure_future(_load_layout(f"{layout_file}"))
        except Exception:
            self._load_layout_task = None

        # using imgui directly to adjust some color and Variable
        imgui = _imgui.acquire_imgui()

        # DockSplitterSize is the variable that drive the size of the
        # Dock Split connection
        try:
            imgui.push_style_var_float(_imgui.StyleVar.DockSplitterSize, 2)
            self._imgui_style_pushed = True
        except Exception:
            self._imgui_style_pushed = False

    def on_shutdown(self):
        """This is called every time the extension is deactivated."""
        # Cancel background tasks to avoid duplicates on reload
        try:
            if getattr(self, "_await_layout", None) is not None:
                try:
                    self._await_layout.cancel()
                except Exception:
                    pass
        except Exception:
            pass
        self._await_layout = None

        try:
            if getattr(self, "_load_layout_task", None) is not None:
                try:
                    self._load_layout_task.cancel()
                except Exception:
                    pass
        except Exception:
            pass
        self._load_layout_task = None

        # Undo ImGui style push (prevents style stack growth on reload)
        try:
            if getattr(self, "_imgui_style_pushed", False):
                imgui = _imgui.acquire_imgui()
                try:
                    imgui.pop_style_var(1)
                except Exception:
                    pass
        except Exception:
            pass
        self._imgui_style_pushed = False

        return
