import carb
from pxr import UsdGeom, Gf


class TeleportService:
    """Service for teleporting the player character to spawn points or coordinates."""

    def __init__(self, movement_controller_reset_callback=None):
        self._cct_interface = None
        self._player_character_path = "/PlayerCharacter"
        self._movement_controller_reset_callback = movement_controller_reset_callback
        self._cct_teleport_method = None

    def _get_cct_interface(self):
        if self._cct_interface is None:
            try:
                from omni.physxcct.scripts import utils as nv_utils
                self._cct_interface = nv_utils.get_physx_cct_interface()
            except Exception as e:
                print(f"Could not get CCT interface: {e}")
        return self._cct_interface

    def _resolve_player_path(self):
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
            print(f"Error resolving player path: {e}")
            return None, None

    def find_spawn_point(self, spawn_point_name: str):
        try:
            import omni.usd as _omni_usd
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return None, None

            spawn_paths = [
                f"/{spawn_point_name}",
                f"/main_scene/{spawn_point_name}",
                f"/World/{spawn_point_name}",
                f"/World/main_scene/{spawn_point_name}",
                f"/World/main_scene/World/{spawn_point_name}",
            ]

            for path in spawn_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    print(f"Found spawn point at {path}")
                    return prim, path

            try:
                for prim in stage.Traverse():
                    if prim.IsValid() and prim.IsA(UsdGeom.Xform):
                        try:
                            display_name = prim.GetDisplayName() or prim.GetMetadata("displayName")
                            if display_name == spawn_point_name:
                                print(f"Found spawn point by displayName at {prim.GetPath()}")
                                return prim, str(prim.GetPath())
                        except Exception:
                            pass
            except Exception as e:
                print(f"Error searching by displayName: {e}")

            print(f"Spawn point {spawn_point_name} not found")
            return None, None
        except Exception as e:
            print(f"Error finding spawn point: {e}")
            return None, None

    def _read_spawn_point_transform(self, spawn_point_prim):
        spawn_transform = UsdGeom.Xformable(spawn_point_prim)
        spawn_translate = Gf.Vec3d(0, 0, 0)
        spawn_rotate = Gf.Vec3d(0, 0, 0)
        spawn_rotate_type = "rotateXYZ"

        translate_op = spawn_transform.GetTranslateOp()
        if translate_op:
            spawn_translate = translate_op.Get()

        rotate_op = spawn_transform.GetRotateXYZOp()
        if rotate_op:
            try:
                spawn_rotate = rotate_op.Get()
                spawn_rotate_type = "rotateXYZ"
            except Exception:
                rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    try:
                        spawn_rotate = rotate_op.Get()
                        spawn_rotate_type = "rotateYXZ"
                    except Exception:
                        pass
        else:
            rotate_op = spawn_transform.GetRotateYXZOp()
            if rotate_op:
                try:
                    spawn_rotate = rotate_op.Get()
                    spawn_rotate_type = "rotateYXZ"
                except Exception:
                    pass

        return spawn_translate, spawn_rotate, spawn_rotate_type

    def _apply_transform_to_player(self, player_path, player_prim, spawn_translate, spawn_rotate, spawn_rotate_type):
        import omni.usd as _omni_usd
        stage = _omni_usd.get_context().get_stage()
        if not stage:
            return

        player_xform = UsdGeom.Xformable(player_prim)

        existing_translate_op = player_xform.GetTranslateOp()
        translate_op = existing_translate_op if existing_translate_op else player_xform.AddTranslateOp()
        translate_op.Set(spawn_translate)

        cct = self._get_cct_interface()
        if cct:
            try:
                if hasattr(cct, "teleport"):
                    cct.teleport(player_path, spawn_translate[0], spawn_translate[1], spawn_translate[2])
                elif hasattr(cct, "set_position"):
                    cct.set_position(player_path, spawn_translate[0], spawn_translate[1], spawn_translate[2])
            except Exception:
                pass

        if spawn_rotate_type == "rotateYXZ":
            rotate_op = player_xform.GetRotateYXZOp()
            if not rotate_op:
                rotate_op = player_xform.AddRotateYXZOp()
        else:
            rotate_op = player_xform.GetRotateXYZOp()
            if not rotate_op:
                rotate_op = player_xform.AddRotateXYZOp()

        rotate_op.Set(spawn_rotate)

        existing_scale_op = player_xform.GetScaleOp()
        scale_op = existing_scale_op if existing_scale_op else player_xform.AddScaleOp()
        scale_op.Set(Gf.Vec3d(1.0, 1.0, 1.0))

        player_xform.SetXformOpOrder([translate_op, rotate_op, scale_op])

        camera_path = f"{player_path}/first_person_camera"
        camera_prim = stage.GetPrimAtPath(camera_path)
        if camera_prim and camera_prim.IsValid():
            camera_xform = UsdGeom.Xformable(camera_prim)
            camera_rotate_op = camera_xform.GetRotateXYZOp()
            if not camera_rotate_op:
                camera_rotate_op = camera_xform.AddRotateXYZOp()
            camera_rotate_op.Set(Gf.Vec3d(0.0, 0.0, 0.0))

        if self._movement_controller_reset_callback:
            try:
                self._movement_controller_reset_callback()
            except Exception:
                pass

    def teleport_to_spawn_point(self, spawn_point_name: str) -> bool:
        try:
            import omni.usd as _omni_usd
            stage = _omni_usd.get_context().get_stage()
            if not stage:
                print("No USD stage available for teleport")
                return False

            player_path, player_prim = self._resolve_player_path()
            if not player_prim:
                print("PlayerCharacter not found at any known path")
                return False

            spawn_point_prim, _spawn_point_path = self.find_spawn_point(spawn_point_name)
            if not spawn_point_prim:
                print(f"Spawn point {spawn_point_name} not found")
                return False

            spawn_translate, spawn_rotate, spawn_rotate_type = self._read_spawn_point_transform(spawn_point_prim)
            self._apply_transform_to_player(player_path, player_prim, spawn_translate, spawn_rotate, spawn_rotate_type)
            return True
        except Exception as e:
            print(f"Error teleporting player to spawn point: {e}")
            return False

    def teleport_to_coordinates(self, x: float, y: float, z: float) -> bool:
        try:
            cct = self._get_cct_interface()
            player_path, _ = self._resolve_player_path()
            if not player_path:
                print("[TELEPORT] PlayerCharacter not found; cannot teleport")
                return False

            if not cct:
                print("[TELEPORT] No CCT interface available; cannot teleport")
                return False

            if self._cct_teleport_method is None:
                for method in ("teleport", "set_position", "warp"):
                    if hasattr(cct, method):
                        self._cct_teleport_method = method
                        break
                if self._cct_teleport_method is None:
                    print("[TELEPORT] Teleport APIs not available on CCT")
                    return False

            try:
                getattr(cct, self._cct_teleport_method)(str(player_path), float(x), float(y), float(z))
                return True
            except Exception:
                return False
        except Exception as e:
            print(f"[TELEPORT] Teleport failure: {e}")
            return False

