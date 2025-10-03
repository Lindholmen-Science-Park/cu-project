# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
# property and proprietary rights in and to this material, related
# documentation and any modifications thereto. Any use, reproduction,
# disclosure or distribution of this material and related documentation
# without an express license agreement from NVIDIA CORPORATION or
# its affiliates is strictly prohibited.

from .stage_loading import LoadingManager
from .stage_management import StageManager
from .movement_handler import MovementHandler
import omni.ext
import carb


# Any class derived from `omni.ext.IExt` in top level module (defined in
# `python.modules` of `extension.toml`) will be instantiated when extension
# gets enabled and `on_startup(ext_id)` will be called. Later when extension
# gets disabled on_shutdown() is called.
class Extension(omni.ext.IExt):
    """This extension manages creating the loading and stage
    messaging managers"""
    def on_startup(self):
        """This is called every time the extension is activated."""
        carb.log_info("=== MESSAGING EXTENSION STARTING UP ===")
        
        # Check if physics extension is loaded
        try:
            import omni.kit.app
            app = omni.kit.app.get_app()
            # Try to get the extension using the correct method
            ext_manager = app.get_extension_manager()
            # Try different methods to get the extension
            try:
                physics_ext = ext_manager.get_extension("younite.physics_controller_extension")
            except AttributeError:
                # Try alternative method
                physics_ext = ext_manager.get_extension_by_name("younite.physics_controller_extension")
            
            if physics_ext:
                print(f"Physics extension found: {physics_ext}")
                carb.log_info(f"Physics extension found: {physics_ext}")
            else:
                print("Physics extension not found in app")
                carb.log_warn("Physics extension not found in app")
        except Exception as e:
            print(f"Could not check physics extension status: {e}")
            carb.log_warn(f"Could not check physics extension status: {e}")
        
        self._loading_manager: LoadingManager = LoadingManager()
        self._stage_manager: StageManager = StageManager()
        self._movement_handler: MovementHandler = MovementHandler()
        
        # Initialize movement handler
        if self._movement_handler.initialize():
            carb.log_info("Movement handler initialized successfully")
        else:
            carb.log_warn("Failed to initialize movement handler")
        
        # Try to initialize LOD management if available
        self._lod_manager = None
        try:
            # Check if LOD management extension is available
            app = omni.kit.app.get_app()
            if hasattr(app, 'get_extension'):
                lod_ext = app.get_extension("younite.lod_management_extension")
                if lod_ext:
                    self._lod_manager = lod_ext.get_lod_manager()
                    carb.log_info("LOD manager integrated with messaging extension")
        except Exception as e:
            carb.log_info(f"LOD management extension not available: {e}")

    def on_shutdown(self):
        """This is called every time the extension is deactivated. It is used to
        clean up the extension state."""
        # Resetting the state.
        if self._loading_manager:
            self._loading_manager.on_shutdown()
            self._loading_manager = None
        if self._stage_manager:
            self._stage_manager.on_shutdown()
            self._stage_manager = None
        if self._movement_handler:
            self._movement_handler = None
        if self._lod_manager:
            self._lod_manager = None
    
    def get_movement_handler(self):
        """Get the movement handler instance"""
        return self._movement_handler
    
    def get_lod_manager(self):
        """Get the LOD manager instance if available"""
        return self._lod_manager
