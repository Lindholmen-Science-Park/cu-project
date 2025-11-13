import carb
from pxr import Usd, UsdGeom, Gf


class CameraService:
    """Camera view switching and reset.

    Wraps StageManager for camera-attribute snapshot while isolating message handling.
    """

    def __init__(self, stage_manager, movement_controller_reset_callback=None):
        self._stage_manager = stage_manager
        self._cct_interface = None
        self._player_character_path = "/PlayerCharacter"
        self._movement_controller_reset_callback = movement_controller_reset_callback
        # Track current view type so movement logic can adapt (e.g., bird-eye planar)
        self._current_view_type = "firstPerson"
    
    def _get_cct_interface(self):
        """Get the PhysX Character Controller interface."""
        if self._cct_interface is None:
            try:
                from omni.physxcct.scripts import utils as nv_utils
                self._cct_interface = nv_utils.get_physx_cct_interface()
            except Exception as e:
                carb.log_warn(f"Could not get CCT interface: {e}")
        return self._cct_interface
    
    def _set_player_gravity(self, enabled: bool) -> bool:
        """
        Enable or disable gravity for the player character.
        
        Uses the standard PhysX CCT API methods: enable_gravity() and disable_gravity().
        
        Args:
            enabled: True to enable gravity, False to disable it.
        
        Returns:
            True if successful, False otherwise.
        """
        try:
            cct = self._get_cct_interface()
            if not cct:
                carb.log_warn("CCT interface not available for gravity control")
                return False
            
            cct_path = str(self._player_character_path)
            
            try:
                if enabled:
                    cct.enable_gravity(cct_path)
                    carb.log_info("✓ Gravity enabled for player character")
                else:
                    cct.disable_gravity(cct_path)
                    carb.log_info("✓ Gravity disabled for player character")
                return True
            except AttributeError:
                carb.log_error(f"CCT interface missing enable_gravity/disable_gravity methods")
                return False
            except Exception as e:
                carb.log_error(f"Error setting player gravity: {e}")
                return False
        except Exception as e:
            carb.log_error(f"Error accessing CCT interface: {e}")
            return False
    
    def move_player_to_spawnpoint(self, spawn_point_name: str, apply_gravity: "bool | None" = None) -> bool:
        """
        Public API: Move player character to a spawn point and optionally set gravity.
        
        Args:
            spawn_point_name: Name of the spawn point to move to.
            apply_gravity: If True/False, explicitly enable/disable gravity after move.
                           If None, gravity state is left unchanged.
        
        Returns:
            True if teleport succeeded, False otherwise.
        """
        ok = self._teleport_player_to_spawn_point(spawn_point_name)
        if not ok:
            return False
        if apply_gravity is not None:
            try:
                self._set_player_gravity(bool(apply_gravity))
            except Exception:
                pass
        return True
    
    def _teleport_player_to_spawn_point(self, spawn_point_name: str) -> bool:
        """
        Teleport the player character to a spawn point by applying its transform.
        
        Args:
            spawn_point_name: Name of the spawn point (e.g., "PlayerSpawnPoint_02")
        
        Returns:
            True if successful, False otherwise
        """
        try:
            import omni.usd as _omni_usd
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                carb.log_warn("No USD stage available for teleport")
                return False
            
            # Resolve current PlayerCharacter path robustly (root may be /World now)
            player_path_candidates = [
                str(self._player_character_path or "/PlayerCharacter"),
                "/World/PlayerCharacter",
                "/PlayerCharacter",
                "/main_scene/PlayerCharacter",
                "/World/main_scene/PlayerCharacter",
                "/World/main_scene/World/PlayerCharacter",
            ]
            player_path = None
            player_prim = None
            for cand in player_path_candidates:
                prim = stage.GetPrimAtPath(cand)
                if prim and prim.IsValid():
                    player_path = cand
                    player_prim = prim
                    break
            if not player_prim:
                carb.log_warn("PlayerCharacter not found at any known path")
                return False
            # Cache the resolved path for subsequent calls and CCT integration
            self._player_character_path = player_path
            
            # Find the spawn point by name or displayName
            spawn_paths = [
                f"/{spawn_point_name}",
                f"/main_scene/{spawn_point_name}",
                f"/World/{spawn_point_name}",
                f"/World/main_scene/{spawn_point_name}",
                f"/World/main_scene/World/{spawn_point_name}"
            ]
            
            # Special case: PlayerSpawnPoint_02 is named "Xform" with displayName
            if spawn_point_name == "PlayerSpawnPoint_02":
                spawn_paths.insert(0, "/Xform")
            
            spawn_point_prim = None
            for path in spawn_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    # Verify it's the right spawn point by checking displayName
                    if spawn_point_name == "PlayerSpawnPoint_02":
                        # For PlayerSpawnPoint_02, verify it has the correct displayName
                        try:
                            display_name = prim.GetDisplayName() or prim.GetMetadata("displayName")
                            if display_name == spawn_point_name or path == "/Xform":
                                spawn_point_prim = prim
                                carb.log_info(f"Found spawn point at {path}")
                                break
                        except:
                            # If we can't get displayName, use it if path matches
                            if path == "/Xform":
                                spawn_point_prim = prim
                                carb.log_info(f"Found spawn point at {path}")
                                break
                    else:
                        spawn_point_prim = prim
                        carb.log_info(f"Found spawn point at {path}")
                        break
            
            # If still not found, search by displayName
            if not spawn_point_prim:
                try:
                    for prim in stage.Traverse():
                        if prim.IsValid() and prim.IsA(UsdGeom.Xform):
                            try:
                                display_name = prim.GetDisplayName() or prim.GetMetadata("displayName")
                                if display_name == spawn_point_name:
                                    spawn_point_prim = prim
                                    carb.log_info(f"Found spawn point by displayName at {prim.GetPath()}")
                                    break
                            except:
                                pass
                except Exception as e:
                    carb.log_warn(f"Error searching by displayName: {e}")
            
            if not spawn_point_prim:
                carb.log_warn(f"Spawn point {spawn_point_name} not found")
                return False
            
            # Read transform from spawn point
            spawn_transform = UsdGeom.Xformable(spawn_point_prim)
            spawn_translate = Gf.Vec3d(0, 0, 0)
            spawn_rotate = Gf.Vec3d(0, 0, 0)
            
            # Read translate
            translate_op = spawn_transform.GetTranslateOp()
            if translate_op:
                spawn_translate = translate_op.Get()
            
            # Read rotate (try both rotateXYZ and rotateYXZ)
            # Track which rotation type the spawn point uses so we can match it on the player
            spawn_rotate = Gf.Vec3d(0, 0, 0)
            spawn_rotate_type = "rotateXYZ"  # Default
            rotate_op = spawn_transform.GetRotateXYZOp()
            if rotate_op:
                try:
                    spawn_rotate = rotate_op.Get()
                    spawn_rotate_type = "rotateXYZ"
                    carb.log_info(f"Read rotation (XYZ) from spawn point: ({spawn_rotate[0]:.2f}, {spawn_rotate[1]:.2f}, {spawn_rotate[2]:.2f})")
                except:
                    # Try YXZ if XYZ doesn't have a value
                    rotate_op = spawn_transform.GetRotateYXZOp()
                    if rotate_op:
                        try:
                            spawn_rotate = rotate_op.Get()
                            spawn_rotate_type = "rotateYXZ"
                            carb.log_info(f"Read rotation (YXZ) from spawn point: ({spawn_rotate[0]:.2f}, {spawn_rotate[1]:.2f}, {spawn_rotate[2]:.2f})")
                        except:
                            carb.log_info(f"No rotation found on spawn point, using default (0, 0, 0)")
            else:
                # Try YXZ directly if XYZ op doesn't exist
                rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    try:
                        spawn_rotate = rotate_op.Get()
                        spawn_rotate_type = "rotateYXZ"
                        carb.log_info(f"Read rotation (YXZ) from spawn point: ({spawn_rotate[0]:.2f}, {spawn_rotate[1]:.2f}, {spawn_rotate[2]:.2f})")
                    except:
                        carb.log_info(f"No rotation found on spawn point, using default (0, 0, 0)")
                else:
                    carb.log_info(f"No rotation op found on spawn point, using default (0, 0, 0)")
            
            # Apply transform to PlayerCharacter
            # Don't use edit context - set values directly to avoid interfering with CCT
            player_xform = UsdGeom.Xformable(player_prim)
            
            # Get or create translate op
            existing_translate_op = player_xform.GetTranslateOp()
            if existing_translate_op:
                translate_op = existing_translate_op
            else:
                translate_op = player_xform.AddTranslateOp()
            translate_op.Set(spawn_translate)
            
            # Try to use CCT teleport if available (better for CCT integration)
            cct = self._get_cct_interface()
            if cct:
                try:
                    # Prefer teleport; fallback to set_position or warp across API variants
                    px = float(spawn_translate[0]); py = float(spawn_translate[1]); pz = float(spawn_translate[2])
                    path_str = str(player_path)
                    if hasattr(cct, 'teleport'):
                        cct.teleport(path_str, px, py, pz)
                        carb.log_info(f"✓ CCT teleported to position: ({px:.2f}, {py:.2f}, {pz:.2f})")
                    elif hasattr(cct, 'set_position'):
                        cct.set_position(path_str, px, py, pz)
                        carb.log_info(f"✓ CCT positioned at: ({px:.2f}, {py:.2f}, {pz:.2f})")
                    elif hasattr(cct, 'warp'):
                        cct.warp(path_str, px, py, pz)
                        carb.log_info(f"✓ CCT warped to position: ({px:.2f}, {py:.2f}, {pz:.2f})")
                except Exception as e:
                    carb.log_info(f"CCT teleport not available, using USD transform: {e}")
            
            # Get or create rotate op - MUST match the spawn point's rotation type
            # Use the same rotation type as the spawn point to ensure correct application
            if spawn_rotate_type == "rotateYXZ":
                # Use YXZ rotation to match spawn point
                rotate_op = player_xform.GetRotateYXZOp()
                if not rotate_op:
                    # Player doesn't have YXZ, so add it
                    # If player has XYZ, adding YXZ will replace it automatically
                    rotate_op = player_xform.AddRotateYXZOp()
            else:  # spawn_rotate_type == "rotateXYZ"
                # Use XYZ rotation to match spawn point
                rotate_op = player_xform.GetRotateXYZOp()
                if not rotate_op:
                    # Player doesn't have XYZ, so add it
                    # If player has YXZ, adding XYZ will replace it automatically
                    rotate_op = player_xform.AddRotateXYZOp()
            
            # Forcefully set the rotation value - this resets any previous rotation
            rotate_op.Set(spawn_rotate)
            
            # Verify rotation was set correctly
            actual_rotation = rotate_op.Get()
            carb.log_info(f"Applied rotation to player: ({actual_rotation[0]:.2f}, {actual_rotation[1]:.2f}, {actual_rotation[2]:.2f})")
            
            # Get or create scale op
            existing_scale_op = player_xform.GetScaleOp()
            if existing_scale_op:
                scale_op = existing_scale_op
            else:
                scale_op = player_xform.AddScaleOp()
            scale_op.Set(Gf.Vec3d(1.0, 1.0, 1.0))
            
            # Set xform op order: translate, rotate, scale
            ops_order = [translate_op, rotate_op, scale_op]
            player_xform.SetXformOpOrder(ops_order)
            
            # Also reset the camera rotation to zero (relative to capsule)
            # The camera is a child of the capsule, so it will inherit the capsule's rotation
            camera_path = f"{player_path}/first_person_camera"
            camera_prim = stage.GetPrimAtPath(camera_path)
            if camera_prim and camera_prim.IsValid():
                camera_xform = UsdGeom.Xformable(camera_prim)
                camera_rotate_op = camera_xform.GetRotateXYZOp()
                if not camera_rotate_op:
                    camera_rotate_op = camera_xform.AddRotateXYZOp()
                # Reset camera rotation to zero (it will inherit capsule rotation)
                camera_rotate_op.Set(Gf.Vec3d(0.0, 0.0, 0.0))
                carb.log_info("✓ Reset camera rotation to zero (relative to capsule)")
            
            # Reset the movement controller's rotation state if callback is available
            if self._movement_controller_reset_callback:
                try:
                    self._movement_controller_reset_callback()
                    carb.log_info("✓ Reset movement controller rotation state")
                except Exception as e:
                    carb.log_warn(f"Error resetting movement controller: {e}")
            
            carb.log_info(f"✓ Teleported player to {spawn_point_name}")
            carb.log_info(f"  Position: ({spawn_translate[0]:.2f}, {spawn_translate[1]:.2f}, {spawn_translate[2]:.2f})")
            carb.log_info(f"  Rotation: ({spawn_rotate[0]:.2f}, {spawn_rotate[1]:.2f}, {spawn_rotate[2]:.2f})")
            
            return True
            
        except Exception as e:
            carb.log_error(f"Error teleporting player to spawn point: {e}")
            import traceback
            traceback.print_exc()
            return False

    def reset_camera(self):
        try:
            import omni.usd
            from omni.kit.viewport.utility import get_active_viewport_camera_string
            ctx = omni.usd.get_context()
            stage = ctx.get_stage()
            if not stage:
                raise RuntimeError("No stage available for camera reset")

            camera_prim = stage.GetPrimAtPath(get_active_viewport_camera_string())
            if not camera_prim:
                raise RuntimeError("Active camera prim not found")

            edit_context = Usd.EditContext(stage, Usd.EditTarget(stage.GetSessionLayer()))
            with edit_context:
                for name, value in self._stage_manager._camera_attrs.items():
                    attr = camera_prim.GetAttribute(name)
                    attr.Set(value)

            # Optional response event
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                ed.dispatch_event("resetStageResponse", {"result": "success", "error": ""})
            except Exception:
                pass
        except Exception as e:
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                ed.dispatch_event("resetStageResponse", {"result": "error", "error": str(e)})
            except Exception:
                pass

    def switch_camera_view(self, view_type: str) -> bool:
        try:
            from omni.kit.viewport.utility import get_active_viewport
            import omni.usd

            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage()
            if not stage:
                carb.log_warn("No USD stage found")
                return False

            # Resolve PlayerCharacter path robustly (root may be /World)
            player_path_candidates = [
                str(self._player_character_path or "/PlayerCharacter"),
                "/World/PlayerCharacter",
                "/PlayerCharacter",
                "/main_scene/PlayerCharacter",
                "/World/main_scene/PlayerCharacter",
                "/World/main_scene/World/PlayerCharacter",
            ]
            resolved_player_path = None
            for cand in player_path_candidates:
                prim = stage.GetPrimAtPath(cand)
                if prim and prim.IsValid():
                    resolved_player_path = cand
                    break
            if not resolved_player_path:
                resolved_player_path = "/PlayerCharacter"  # best-effort fallback
            # Cache resolved player path
            self._player_character_path = resolved_player_path

            if view_type == "firstPerson":
                # Teleport to a default spawn and enable gravity via reusable API
                self.move_player_to_spawnpoint("PlayerSpawnPoint_01", apply_gravity=True)
                camera_path = f"{resolved_player_path}/first_person_camera"
            elif view_type == "birdEye":
                # Teleport to a high spawn and disable gravity via reusable API
                self.move_player_to_spawnpoint("PlayerSpawnPoint_02", apply_gravity=False)
                camera_path = f"{resolved_player_path}/first_person_camera"
            else:
                carb.log_warn(f"Unknown view type: {view_type}")
                return False

            # Expose view type for movement logic
            self._current_view_type = view_type

            camera_prim = stage.GetPrimAtPath(camera_path)
            if not camera_prim:
                # Try alternative paths for first-person camera
                alternative_paths = [
                    f"{resolved_player_path}/first_person_camera",
                    "/World/PlayerCharacter/first_person_camera",
                    "/main_scene/Player/first_person_camera",
                    "/Player/first_person_camera",
                ]
                for alt_path in alternative_paths:
                    alt_prim = stage.GetPrimAtPath(alt_path)
                    if alt_prim:
                        camera_path = alt_path
                        camera_prim = alt_prim
                        break
                
                if not camera_prim:
                    carb.log_warn(f"Camera not found at {camera_path}")
                    return False

            viewport = get_active_viewport()
            if not viewport:
                carb.log_warn("No active viewport found")
                return False

            viewport.set_active_camera(camera_path)

            # Optional response event
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                payload = {"result": "success", "error": ""}
                ed.dispatch_event("cameraViewSwitchResponse", payload)
            except Exception:
                pass

            return True
        except Exception as e:
            try:
                ed = carb.eventdispatcher.get_eventdispatcher()
                ed.dispatch_event("cameraViewSwitchResponse", {"result": "error", "error": str(e)})
            except Exception:
                pass
            return False

