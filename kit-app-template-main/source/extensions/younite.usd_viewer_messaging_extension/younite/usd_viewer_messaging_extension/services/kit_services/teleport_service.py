import carb
from pxr import Usd, UsdGeom, Gf


class TeleportService:
    """Service for teleporting the player character to spawn points or coordinates.
    
    Handles both spawn point-based teleportation (by name) and coordinate-based
    teleportation. Manages CCT interface and player character path resolution.
    """

    def __init__(self, movement_controller_reset_callback=None):
        """Initialize the teleport service.
        
        Args:
            movement_controller_reset_callback: Optional callback to reset movement
                controller rotation state after teleportation.
        """
        self._cct_interface = None
        self._player_character_path = "/PlayerCharacter"
        self._movement_controller_reset_callback = movement_controller_reset_callback
        self._cct_teleport_method = None  # Cached teleport method name

    def _get_cct_interface(self):
        """Get the PhysX Character Controller interface."""
        if self._cct_interface is None:
            try:
                from omni.physxcct.scripts import utils as nv_utils
                self._cct_interface = nv_utils.get_physx_cct_interface()
            except Exception as e:
                carb.log_warn(f"Could not get CCT interface: {e}")
        return self._cct_interface

    def _resolve_player_path(self):
        """Resolve the current PlayerCharacter path robustly.
        
        Returns:
            tuple: (player_path, player_prim) or (None, None) if not found
        """
        try:
            import omni.usd as _omni_usd
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return None, None

            player_path_candidates = [
                str(self._player_character_path or "/PlayerCharacter"),
                "/World/PlayerCharacter",
                "/PlayerCharacter",
                "/main_scene/PlayerCharacter",
                "/World/main_scene/PlayerCharacter",
                "/World/main_scene/World/PlayerCharacter",
            ]

            for cand in player_path_candidates:
                prim = stage.GetPrimAtPath(cand)
                if prim and prim.IsValid():
                    self._player_character_path = cand
                    return cand, prim

            return None, None
        except Exception as e:
            carb.log_warn(f"Error resolving player path: {e}")
            return None, None

    def find_spawn_point(self, spawn_point_name: str):
        """Find a spawn point prim in the stage by name or displayName.
        
        Args:
            spawn_point_name: Name of the spawn point (e.g., "PlayerSpawnPoint_01")
        
        Returns:
            tuple: (spawn_point_prim, spawn_point_path) or (None, None) if not found
        """
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return None, None

            # Search paths in order of preference
            spawn_paths = [
                f"/{spawn_point_name}",
                f"/main_scene/{spawn_point_name}",
                f"/World/{spawn_point_name}",
                f"/World/main_scene/{spawn_point_name}",
                f"/World/main_scene/World/{spawn_point_name}"
            ]

            # Search for spawn point by explicit paths
            spawn_point_prim = None
            for path in spawn_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    spawn_point_prim = prim
                    carb.log_info(f"Found spawn point at {path}")
                    return spawn_point_prim, path

            # If still not found, search by displayName (fallback)
            if not spawn_point_prim:
                try:
                    for prim in stage.Traverse():
                        if prim.IsValid() and prim.IsA(UsdGeom.Xform):
                            try:
                                display_name = prim.GetDisplayName() or prim.GetMetadata("displayName")
                                if display_name == spawn_point_name:
                                    spawn_point_prim = prim
                                    carb.log_info(f"Found spawn point by displayName at {prim.GetPath()}")
                                    return spawn_point_prim, str(prim.GetPath())
                            except:
                                pass
                except Exception as e:
                    carb.log_warn(f"Error searching by displayName: {e}")

            carb.log_warn(f"Spawn point {spawn_point_name} not found")
            return None, None

        except Exception as e:
            carb.log_error(f"Error finding spawn point: {e}")
            return None, None

    def _read_spawn_point_transform(self, spawn_point_prim):
        """Read transform (translation and rotation) from a spawn point prim.
        
        Args:
            spawn_point_prim: The spawn point prim to read from
        
        Returns:
            tuple: (spawn_translate, spawn_rotate, spawn_rotate_type)
                spawn_translate: Gf.Vec3d translation
                spawn_rotate: Gf.Vec3d rotation
                spawn_rotate_type: "rotateXYZ" or "rotateYXZ"
        """
        spawn_transform = UsdGeom.Xformable(spawn_point_prim)
        spawn_translate = Gf.Vec3d(0, 0, 0)
        spawn_rotate = Gf.Vec3d(0, 0, 0)
        spawn_rotate_type = "rotateXYZ"  # Default

        # Read translate
        translate_op = spawn_transform.GetTranslateOp()
        if translate_op:
            spawn_translate = translate_op.Get()

        # Read rotate (try both rotateXYZ and rotateYXZ)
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

        return spawn_translate, spawn_rotate, spawn_rotate_type

    def _apply_transform_to_player(self, player_path, player_prim, spawn_translate, spawn_rotate, spawn_rotate_type):
        """Apply transform (position and rotation) to the player character.
        
        Args:
            player_path: Path to the player character prim
            player_prim: The player character prim
            spawn_translate: Gf.Vec3d translation to apply
            spawn_rotate: Gf.Vec3d rotation to apply
            spawn_rotate_type: "rotateXYZ" or "rotateYXZ"
        """
        import omni.usd as _omni_usd
        stage = _omni_usd.get_context().get_stage()
        if not stage:
            return

        # Apply transform to PlayerCharacter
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
                if hasattr(cct, 'teleport'):
                    cct.teleport(player_path, spawn_translate[0], spawn_translate[1], spawn_translate[2])
                    carb.log_info(f"✓ CCT teleported to position: ({spawn_translate[0]:.2f}, {spawn_translate[1]:.2f}, {spawn_translate[2]:.2f})")
                elif hasattr(cct, 'set_position'):
                    cct.set_position(player_path, spawn_translate[0], spawn_translate[1], spawn_translate[2])
                    carb.log_info(f"✓ CCT positioned at: ({spawn_translate[0]:.2f}, {spawn_translate[1]:.2f}, {spawn_translate[2]:.2f})")
            except Exception as e:
                carb.log_info(f"CCT teleport not available, using USD transform: {e}")

        # Get or create rotate op - MUST match the spawn point's rotation type
        if spawn_rotate_type == "rotateYXZ":
            rotate_op = player_xform.GetRotateYXZOp()
            if not rotate_op:
                rotate_op = player_xform.AddRotateYXZOp()
        else:  # spawn_rotate_type == "rotateXYZ"
            rotate_op = player_xform.GetRotateXYZOp()
            if not rotate_op:
                rotate_op = player_xform.AddRotateXYZOp()

        # Forcefully set the rotation value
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

    def teleport_to_spawn_point(self, spawn_point_name: str) -> bool:
        """Teleport the player character to a spawn point by applying its transform.
        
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

            # Resolve player character path
            player_path, player_prim = self._resolve_player_path()
            if not player_prim:
                carb.log_warn("PlayerCharacter not found at any known path")
                return False

            # Find the spawn point
            spawn_point_prim, spawn_point_path = self.find_spawn_point(spawn_point_name)
            if not spawn_point_prim:
                carb.log_warn(f"Spawn point {spawn_point_name} not found")
                return False

            # Read transform from spawn point
            spawn_translate, spawn_rotate, spawn_rotate_type = self._read_spawn_point_transform(spawn_point_prim)

            # Apply transform to player
            self._apply_transform_to_player(player_path, player_prim, spawn_translate, spawn_rotate, spawn_rotate_type)

            carb.log_info(f"✓ Teleported player to {spawn_point_name}")
            carb.log_info(f"  Position: ({spawn_translate[0]:.2f}, {spawn_translate[1]:.2f}, {spawn_translate[2]:.2f})")
            carb.log_info(f"  Rotation: ({spawn_rotate[0]:.2f}, {spawn_rotate[1]:.2f}, {spawn_rotate[2]:.2f})")

            return True

        except Exception as e:
            carb.log_error(f"Error teleporting player to spawn point: {e}")
            import traceback
            traceback.print_exc()
            return False

    def teleport_to_coordinates(self, x: float, y: float, z: float) -> bool:
        """Teleport the player character to specific coordinates.
        
        Args:
            x: X coordinate
            y: Y coordinate
            z: Z coordinate
        
        Returns:
            True if successful, False otherwise
        """
        try:
            cct = self._get_cct_interface()
            player_path, _ = self._resolve_player_path()
            if not player_path:
                carb.log_warn("[TELEPORT] PlayerCharacter not found; cannot teleport")
                return False

            if not cct:
                carb.log_warn("[TELEPORT] No CCT interface available; cannot teleport")
                return False

            # Cache availability of teleport-like API to avoid spamming
            if self._cct_teleport_method is None:
                for method in ("teleport", "set_position", "warp"):
                    if hasattr(cct, method):
                        self._cct_teleport_method = method
                        break
                if self._cct_teleport_method is None:
                    carb.log_warn("[TELEPORT] Teleport APIs not available on CCT")
                    return False

            if self._cct_teleport_method is None:
                return False

            try:
                getattr(cct, self._cct_teleport_method)(str(player_path), float(x), float(y), float(z))
                carb.log_info(f"[TELEPORT] ✓ Teleported to coordinates: ({x:.2f}, {y:.2f}, {z:.2f})")
                return True
            except Exception:
                # Quietly ignore runtime failures; method probing already done
                return False

        except Exception as e:
            carb.log_error(f"[TELEPORT] Teleport failure: {e}")
            return False

