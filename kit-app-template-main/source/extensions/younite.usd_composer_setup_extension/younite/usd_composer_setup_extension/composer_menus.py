"""Composer menu registration (layout, Help, Tools)."""

import asyncio
import inspect
import os
import webbrowser

import carb
import omni.kit.app
import omni.kit.menu.utils
import omni.ui as ui
from omni.kit.menu.utils import MenuItemDescription, MenuLayout
from omni.kit.quicklayout import QuickLayout

from .composer_layout import DATA_PATH, load_layout


class ComposerMenuSetup:
    def __init__(self):
        self.menu_layout = []
        self.layout_menu_items = []
        self.help_menu_items = []
        self.tools_menu_items = []

    def register_all(self, asset_generator) -> None:
        self._register_help_menu()
        self._register_tools_menu(asset_generator)
        self._register_menu_layout()

    def shutdown(self) -> None:
        if self.menu_layout:
            omni.kit.menu.utils.remove_layout(self.menu_layout)
            self.menu_layout = []

        for menu_dict in self.layout_menu_items or []:
            for group in menu_dict:
                omni.kit.menu.utils.remove_menu_items(menu_dict[group], group)
        self.layout_menu_items = []

        if self.help_menu_items:
            omni.kit.menu.utils.remove_menu_items(self.help_menu_items, name="Help")
            self.help_menu_items = []

        if self.tools_menu_items:
            omni.kit.menu.utils.remove_menu_items(self.tools_menu_items, name="Tools")
            self.tools_menu_items = []

    def _register_help_menu(self) -> None:
        def show_documentation(*_args):
            webbrowser.open(
                "https://docs.omniverse.nvidia.com/composer/latest/index.html"
            )

        self.help_menu_items = [
            MenuItemDescription(
                name="Documentation",
                onclick_fn=show_documentation,
                appear_after=[omni.kit.menu.utils.MenuItemOrder.FIRST],
            )
        ]
        omni.kit.menu.utils.add_menu_items(self.help_menu_items, name="Help")

    def _register_tools_menu(self, asset_generator) -> None:
        def generate_assets(*_args):
            try:
                print("Running Asset Generator with USD API...")
                success = asset_generator.generate_assets()
                if success:
                    print("Asset generation completed successfully! Reloading scene...")
                    _reload_mastah_scene(asset_generator)
                else:
                    print("Asset generation failed!")
            except Exception as e:
                print(f"Asset generation error: {e}")

        def capture_current_transforms(*_args):
            try:
                import omni.usd
                from pxr import UsdGeom

                stage = omni.usd.get_context().get_stage()
                if not stage:
                    print("No stage available")
                    return

                selection = omni.usd.get_context().get_selection()
                if not selection.get_selected_prim_paths():
                    print(
                        "No object selected. Please select an object to capture its transforms."
                    )
                    return

                selected_path = selection.get_selected_prim_paths()[0]
                prim = stage.GetPrimAtPath(selected_path)
                if not prim:
                    print(f"Could not find prim at {selected_path}")
                    return

                xformable = UsdGeom.Xformable(prim)
                if not xformable:
                    return

                transform = xformable.ComputeLocalToWorldTransform(0.0)
                translation = transform.ExtractTranslation()
                rotate_x_units_resolve = 0
                rotate_xyz = (0, 0, 0)
                scale = (1, 1, 1)

                for op in xformable.GetOrderedXformOps():
                    op_name = op.GetOpName()
                    if "rotateX:unitsResolve" in op_name:
                        rotate_x_units_resolve = op.Get() or 0
                    elif "rotateXYZ" in op_name:
                        rotate_xyz = op.Get() or (0, 0, 0)
                    elif "scale" in op_name:
                        scale = op.Get() or (1, 1, 1)

                print("=" * 50)
                print("CAPTURED TRANSFORM DATA:")
                print("=" * 50)
                print(f'"{prim.GetName().lower()}": {{')
                print(f'    "translate": {[translation[0], translation[1], translation[2]]},')
                print(f'    "rotateXYZ": {[rotate_xyz[0], rotate_xyz[1], rotate_xyz[2]]},')
                print(f'    "scale": {[scale[0], scale[1], scale[2]]},')
                print(f'    "rotateX_unitsResolve": {rotate_x_units_resolve}')
                print("}")
                print("=" * 50)
                print("Copy this data to asset_transforms.json")
            except Exception as e:
                print(f"Error capturing transforms: {e}")

        self.tools_menu_items = [
            MenuItemDescription(
                name="Generate Assets",
                onclick_fn=generate_assets,
                appear_after=[omni.kit.menu.utils.MenuItemOrder.FIRST],
            ),
            MenuItemDescription(
                name="Capture Selected Transforms",
                onclick_fn=capture_current_transforms,
                appear_after=[omni.kit.menu.utils.MenuItemOrder.FIRST],
            ),
        ]
        omni.kit.menu.utils.add_menu_items(self.tools_menu_items, name="Tools")

    def _register_menu_layout(self) -> None:
        self.menu_layout = [
            MenuLayout.Menu(
                "Window",
                [
                    MenuLayout.SubMenu(
                        "Animation",
                        [
                            MenuLayout.Item("Timeline"),
                            MenuLayout.Item("Sequencer"),
                            MenuLayout.Item("Curve Editor"),
                            MenuLayout.Item("Retargeting"),
                            MenuLayout.Item("Animation Graph"),
                            MenuLayout.Item("Animation Graph Samples"),
                        ],
                    ),
                    MenuLayout.SubMenu(
                        "Layout",
                        [
                            MenuLayout.Item("Quick Save", remove=True),
                            MenuLayout.Item("Quick Load", remove=True),
                        ],
                    ),
                    MenuLayout.SubMenu(
                        "Browsers",
                        [
                            MenuLayout.Item("Content", source="Window/Content"),
                            MenuLayout.Item("Materials"),
                            MenuLayout.Item("Skies"),
                        ],
                    ),
                    MenuLayout.SubMenu(
                        "Rendering",
                        [
                            MenuLayout.Item("Render Settings"),
                            MenuLayout.Item("Movie Capture"),
                            MenuLayout.Item("MDL Material Graph"),
                            MenuLayout.Item("Tablet XR"),
                        ],
                    ),
                    MenuLayout.SubMenu(
                        "Utilities",
                        [
                            MenuLayout.Item("Console"),
                            MenuLayout.Item("Profiler"),
                            MenuLayout.Item("USD Paths"),
                            MenuLayout.Item("Statistics"),
                            MenuLayout.Item("Activity Progress"),
                            MenuLayout.Item("Actions"),
                            MenuLayout.Item("Asset Validator"),
                        ],
                    ),
                    MenuLayout.Sort(
                        exclude_items=["Extensions"], sort_submenus=True
                    ),
                    MenuLayout.Item("New Viewport Window", remove=True),
                ],
            ),
            MenuLayout.Menu(
                "Layout",
                [
                    MenuLayout.Item("Default", source="Reset Layout"),
                    MenuLayout.Seperator(),
                    MenuLayout.Item(
                        "UI Toggle Visibility",
                        source="Window/UI Toggle Visibility",
                    ),
                    MenuLayout.Item(
                        "Fullscreen Mode", source="Window/Fullscreen Mode"
                    ),
                    MenuLayout.Seperator(),
                    MenuLayout.Item(
                        "Save Layout", source="Window/Layout/Save Layout..."
                    ),
                    MenuLayout.Item(
                        "Load Layout", source="Window/Layout/Load Layout..."
                    ),
                    MenuLayout.Seperator(),
                    MenuLayout.Item(
                        "Quick Save", source="Window/Layout/Quick Save"
                    ),
                    MenuLayout.Item(
                        "Quick Load", source="Window/Layout/Quick Load"
                    ),
                ],
            ),
        ]
        omni.kit.menu.utils.add_layout(self.menu_layout)
        self.layout_menu_items = []

        def add_layout_menu_entry(name, parameter, key):
            if inspect.isfunction(parameter):

                menu_dict = omni.kit.menu.utils.build_submenu_dict(
                    [
                        MenuItemDescription(
                            name=f"Layout/{name}",
                            onclick_fn=lambda: asyncio.ensure_future(parameter()),
                            hotkey=(carb.input.KEYBOARD_MODIFIER_FLAG_CONTROL, key),
                        ),
                    ]
                )
            else:

                async def _active_layout(layout):
                    await load_layout(layout)
                    await load_layout(layout)

                menu_dict = omni.kit.menu.utils.build_submenu_dict(
                    [
                        MenuItemDescription(
                            name=f"Layout/{name}",
                            onclick_fn=lambda: asyncio.ensure_future(
                                _active_layout(f"{DATA_PATH}/layouts/{parameter}.json")
                            ),
                            hotkey=(carb.input.KEYBOARD_MODIFIER_FLAG_CONTROL, key),
                        ),
                    ]
                )

            for group in menu_dict:
                omni.kit.menu.utils.add_menu_items(menu_dict[group], group)
            self.layout_menu_items.append(menu_dict)

        add_layout_menu_entry(
            "Reset Layout", "default", carb.input.KeyboardInput.KEY_1
        )

        async def quick_save():
            QuickLayout.quick_save(None, None)

        async def quick_load():
            QuickLayout.quick_load(None, None)

        add_layout_menu_entry(
            "Quick Save", quick_save, carb.input.KeyboardInput.KEY_7
        )
        add_layout_menu_entry(
            "Quick Load", quick_load, carb.input.KeyboardInput.KEY_8
        )

        ui.Workspace.show_window("Asset Stores")


def _reload_mastah_scene(asset_generator) -> None:
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        mastah_path = os.path.join(asset_generator.data_dir, "mastah.usda")
        if os.path.exists(mastah_path):
            omni.usd.get_context().open_stage(mastah_path)
            print(f"Reloaded mastah.usda from: {mastah_path}")
        else:
            print(f"Could not find mastah.usda at: {mastah_path}")
    except Exception as e:
        print(f"Error reloading scene: {e}")
