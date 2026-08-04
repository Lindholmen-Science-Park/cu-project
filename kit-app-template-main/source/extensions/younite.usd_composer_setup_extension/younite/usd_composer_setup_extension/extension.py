# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# NVIDIA CORPORATION, its licensors retain all intellectual property
# and proprietary rights in and to this software, related documentation
# and any modifications thereto.  Any use, reproduction, disclosure or
# distribution of this software and related documentation without an express
# license agreement from NVIDIA CORPORATION is strictly prohibited.

import asyncio
import logging

import carb
import omni.ext
import omni.kit.app
import omni.kit.stage_templates as stage_templates
import omni.kit.window.property as property_window_ext
import omni.usd
from omni.kit.property.usd import PrimPathWidget
from omni.kit.window.title import get_main_window_title

from .asset_generator import AssetGenerator
from .composer_cesium_setup import ComposerCesiumTokenSetup
from .composer_layout import DATA_PATH, load_layout
from .composer_menus import ComposerMenuSetup


class CreateSetupExtension(omni.ext.IExt):
    """Composer startup: layout, menus, defaults, Cesium token, asset tools."""

    def on_startup(self, _ext_id):
        self._settings = carb.settings.get_settings()
        if self._settings and self._settings.get("/app/warmupMode"):
            return

        self._asset_generator = AssetGenerator()
        self._cesium_setup = ComposerCesiumTokenSetup()
        self._cesium_setup.start()
        self._menus = ComposerMenuSetup()

        telemetry_logger = logging.getLogger("idl.telemetry.opentelemetry")
        telemetry_logger.setLevel(logging.ERROR)

        self._set_defaults()
        self._settings.set("/app/viewport/boundingBoxes/enabled", True)
        self._configure_present_toggle()
        self._configure_fabric_delegate()
        self._configure_window_title()
        self._configure_imgui_style()

        layout_file = f"{DATA_PATH}/layouts/default.json"
        test_mode = self._settings.get("/app/testMode")

        if not test_mode:
            asyncio.ensure_future(load_layout(layout_file, True))

        asyncio.ensure_future(self._configure_property_window())
        self._menus.register_all(self._asset_generator)

        if not test_mode and not self._settings.get("/app/content/emptyStageOnStart"):
            asyncio.ensure_future(self._new_stage())

        startup_time = omni.kit.app.get_app_interface().get_time_since_start_s()
        self._settings.set("/crashreporter/data/startup_time", f"{startup_time}")

    def on_shutdown(self):
        self._sub_fabric_delegate_changed = None
        if self._cesium_setup:
            self._cesium_setup.shutdown()
            self._cesium_setup = None
        if self._menus:
            self._menus.shutdown()
            self._menus = None

    def _set_defaults(self):
        self._settings.set_default("/persistent/app/omniverse/bookmarks", {})
        self._settings.set_default("/persistent/app/stage/timeCodeRange", [0, 100])
        self._settings.set_default(
            "/persistent/audio/context/closeAudioPlayerOnStop", False
        )
        self._settings.set_default(
            "/persistent/app/primCreation/PrimCreationWithDefaultXformOps", True
        )
        self._settings.set_default(
            "/persistent/app/primCreation/DefaultXformOpType",
            "Scale, Rotate, Translate",
        )
        self._settings.set_default(
            "/persistent/app/primCreation/DefaultRotationOrder", "ZYX"
        )
        self._settings.set_default(
            "/persistent/app/primCreation/DefaultXformOpPrecision", "Double"
        )
        self._settings.set_default(
            "/persistent/exts/omni.kit.property.tagging/showAdvancedTagView", False
        )
        self._settings.set_default(
            "/persistent/exts/omni.kit.property.tagging/showHiddenTags", False
        )
        self._settings.set_default(
            "/persistent/exts/omni.kit.property.tagging/modifyHiddenTags", False
        )
        self._settings.set_default("/rtx/sceneDb/ambientLightIntensity", 0.0)

    def _configure_present_toggle(self):
        if not (
            self._settings.get("/exts/omni.kit.renderer.core/present/enabled")
            and self._settings.get("/exts/omni.kit.widget.viewport/autoAttach/mode")
        ):
            return

        async def _toggle_present(settings, n_waits: int = 1):
            async def _toggle_setting(app, enabled: bool, waits: int):
                for _ in range(waits):
                    await app.next_update_async()
                settings.set(
                    "/exts/omni.kit.renderer.core/present/enabled", enabled
                )

            app = omni.kit.app.get_app()
            await _toggle_setting(app, False, n_waits)
            await _toggle_setting(app, True, n_waits)

        asyncio.ensure_future(_toggle_present(self._settings))

    def _configure_fabric_delegate(self):
        fabric_app_setting = self._settings.get("/app/useFabricSceneDelegate")
        fabric_persistent_setting = self._settings.get(
            "/persistent/app/useFabricSceneDelegate"
        )
        fabric_enabled = (
            fabric_app_setting
            if fabric_persistent_setting is None
            else fabric_persistent_setting
        )
        self._settings.set("/app/useFabricSceneDelegate", fabric_enabled)
        self._sub_fabric_delegate_changed = omni.kit.app.SettingChangeSubscription(
            "/app/useFabricSceneDelegate", self._on_fabric_delegate_changed
        )

    def _on_fabric_delegate_changed(self, _v: str, event_type: carb.settings.ChangeEventType):
        if event_type == carb.settings.ChangeEventType.CHANGED:
            enabled = self._settings.get_as_bool("/app/useFabricSceneDelegate")
            self._settings.set("/persistent/app/useFabricSceneDelegate", enabled)

    def _configure_window_title(self):
        window_title = get_main_window_title()
        app_version = self._settings.get("/app/version")
        if not app_version:
            with open(
                carb.tokens.get_tokens_interface().resolve("${app}/../VERSION"),
                encoding="utf-8",
            ) as f:
                app_version = f.read()

        if not app_version:
            return

        if "+" in app_version:
            app_version, _ = app_version.split("+")

        if self._settings.get("/privacy/externalBuild"):
            if "-" in app_version:
                app_version, _ = app_version.split("-")
            window_title.set_app_version(app_version)
        else:
            window_title.set_app_version(app_version)

    def _configure_imgui_style(self):
        try:
            import omni.kit.imgui as _imgui

            imgui = _imgui.acquire_imgui()
            if imgui.is_valid():
                imgui.push_style_color(
                    _imgui.StyleColor.ScrollbarGrab, carb.Float4(0.4, 0.4, 0.4, 1)
                )
                imgui.push_style_color(
                    _imgui.StyleColor.ScrollbarGrabHovered,
                    carb.Float4(0.6, 0.6, 0.6, 1),
                )
                imgui.push_style_color(
                    _imgui.StyleColor.ScrollbarGrabActive,
                    carb.Float4(0.8, 0.8, 0.8, 1),
                )
                imgui.push_style_var_float(_imgui.StyleVar.DockSplitterSize, 2)
                return
        except ImportError:
            pass
        carb.log_error("Style may not be as expected (carb.imgui was not valid)")

    async def _configure_property_window(self):
        await omni.kit.app.get_app().next_update_async()
        property_window = property_window_ext.get_window()
        property_window.set_scheme_delegate_layout(
            "Create Layout",
            [
                "basis_curves_prim",
                "path_prim",
                "material_prim",
                "xformable_prim",
                "shade_prim",
                "camera_prim",
            ],
        )
        PrimPathWidget.set_path_item_padding(3.5)

    async def _new_stage(self):
        for _ in range(5):
            await omni.kit.app.get_app().next_update_async()
        if omni.usd.get_context().can_open_stage():
            stage_templates.new_stage(template=None)
