from __future__ import annotations

import asyncio
import os
from typing import Any, Optional, Tuple

import omni.kit.app as kit_app


class PhysxBootstrap:
    """
    Big PhysX/CCT bootstrapping logic extracted from `extension.py`.

    This class mutates the passed `host` (the PlayerCoreExtension instance) to keep behavior
    identical while reducing the size/complexity of the extension entrypoint file.
    """

    def __init__(self, host: Any):
        self._h = host

    async def sync_cct_position_async(self, cct, cct_path: str, frames_wait: int = 3):
        """Defer syncing CCT position to PlayerCharacter after physics and references settle."""
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf

            app = kit_app.get_app()
            for _ in range(int(frames_wait)):
                await app.next_update_async()

            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return
            player_prim = stage.GetPrimAtPath(cct_path)
            if not player_prim or not player_prim.IsValid():
                return
            xform = UsdGeom.Xformable(player_prim)
            tr_op = xform.GetTranslateOp() or xform.AddTranslateOp()
            pos = tr_op.Get() if tr_op.Get() else Gf.Vec3d(0, 0, 0)

            for method in ("teleport", "set_position", "warp"):
                if hasattr(cct, method):
                    try:
                        getattr(cct, method)(str(cct_path), float(pos[0]), float(pos[1]), float(pos[2]))
                        print(f"✓ CCT synced to PlayerCharacter after init: ({pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f})")
                        break
                    except Exception:
                        pass
        except Exception as e:
            print(f"⚠️ Deferred CCT position sync failed: {e}")

    def setup_physx_character_controller(self):
        """Set up PhysX character controller using NVIDIA's built-in utils.setup_controls()"""
        h = self._h
        try:
            # Step 1: Find spawn point or use existing PlayerCharacter
            spawn_point_prim = None
            spawn_point_path = None
            player_path = getattr(h, "_player_character_path", None)

            # Check if PlayerCharacter already exists (backward compatibility)
            if player_path:
                import omni.usd as _omni_usd

                stage = _omni_usd.get_context().get_stage()
                if stage:
                    existing_prim = stage.GetPrimAtPath(player_path)
                    if existing_prim and existing_prim.IsValid():
                        print(f"✓ Using existing PlayerCharacter at {player_path}")
                        cct_path = player_path
                    else:
                        player_path = None

            # If no existing PlayerCharacter, create from spawn point
            if not player_path:
                spawn_point_prim, spawn_point_path = self.find_player_spawn_point(preferred_spawn_point="PlayerSpawnPoint_01")

                if spawn_point_prim and spawn_point_path:
                    player_path = self.create_player_character_from_reference(spawn_point_prim, spawn_point_path)
                    if not player_path:
                        print("❌ Failed to create PlayerCharacter from reference")
                        return
                    cct_path = player_path
                else:
                    print("⚠️ No spawn point found - using default PlayerCharacter path")
                    cct_path = "/PlayerCharacter"
            else:
                cct_path = player_path

            if spawn_point_prim and spawn_point_path:
                h._pending_spawn_rotation = (spawn_point_prim, cct_path)
            else:
                h._pending_spawn_rotation = None

            if self.try_setup_nvidia_controls(cct_path):
                h._physx_initialized = True
                h._nvidia_controls_active = True
                try:
                    from omni.physxcct.scripts import utils as nv_utils

                    CC = getattr(nv_utils, "CharacterController", None)
                    bound = False
                    if CC:
                        try:
                            ctrl = CC(cct_path)
                            h._nv_character_controller = ctrl
                            if hasattr(ctrl, "setup_controls"):
                                try:
                                    ctrl.setup_controls(500.0)
                                    print("✓ CharacterController setup_controls() called - control_state initialized")
                                except Exception as e:
                                    print(f"⚠️ setup_controls() failed: {e}")
                            for attr in ("register_inputs", "registerInputs", "bind_inputs"):
                                if hasattr(ctrl, attr):
                                    getattr(ctrl, attr)()
                                    print("✓ Reaffirmed NVIDIA CCT default input bindings")
                                    bound = True
                                    break
                        except Exception as e:
                            print(f"CharacterController input bind failed: {e}")
                    if not bound:
                        im = getattr(nv_utils, "get_input_manager", None)
                        if callable(im):
                            try:
                                mgr = im()
                                if mgr and hasattr(mgr, "register_default_bindings"):
                                    mgr.register_default_bindings()
                                    print("✓ NVIDIA input manager default bindings registered (fallback)")
                                    bound = True
                            except Exception as e:
                                print(f"Input manager fallback failed: {e}")
                    h._nvidia_input_bound = bool(bound)
                except Exception as e:
                    print(f"Post-init input bind attempt failed: {e}")
                return

            print("⚠️ NVIDIA CCT controls not available - movement disabled (no fallback)")
            h._physx_initialized = False

        except Exception as e:
            print(f"Error setting up PhysX character controller: {e}")
            import traceback

            traceback.print_exc()
            h._physx_initialized = False

    def try_setup_nvidia_controls(self, cct_path: str, speed_m_per_s: float = 5.0) -> bool:
        """
        Use NVIDIA's shipped omni.physxcct.scripts.utils to set up CCT + default input,
        adapting to the API actually present in the user's build.
        """
        h = self._h
        try:
            app = kit_app.get_app()
            ext_mgr = app.get_extension_manager()
            try:
                ext_mgr.set_extension_enabled_immediate("omni.physx.cct", True)
            except Exception as e:
                print(f"Could not enable omni.physx.cct: {e}")

            try:
                from omni.physxcct.scripts import utils as nv_utils
            except Exception as e:
                print(f"ImportError: could not import omni.physxcct.scripts.utils: {e}")
                return False

            try:
                cct = nv_utils.get_physx_cct_interface()
                if not cct:
                    print("CCT interface is None")
                    return False
            except Exception as e:
                print(f"Could not obtain CCT interface: {e}")
                return False

            cam_path = f"{cct_path}/first_person_camera"

            def _call(method_name, *args):
                alts = [
                    method_name,
                    method_name.replace("_", ""),
                    "".join([p.capitalize() for p in method_name.split("_")]),
                ]
                for m in alts:
                    if hasattr(cct, m):
                        return getattr(cct, m)(*args)
                raise AttributeError(f"CCT has no method like '{method_name}' (checked {alts})")

            try:
                _call("activate_cct", cct_path)
            except Exception as e:
                print(f"Failed to activate CCT: {e}")
                return False

            try:
                _call("enable_first_person", cct_path, cam_path)
            except Exception as e:
                print(f"First-person enable failed (continuing): {e}")

            if hasattr(h, "_pending_spawn_rotation") and h._pending_spawn_rotation:
                spawn_point_prim, player_path = h._pending_spawn_rotation
                h._track_task(asyncio.ensure_future(self.apply_rotation_after_cct_init(player_path, spawn_point_prim)))
                h._pending_spawn_rotation = None

            try:
                import omni.kit.viewport.utility as vp_utils
                from pxr import UsdGeom, Gf
                import omni.usd as _omni_usd

                stage = _omni_usd.get_context().get_stage()
                camera_prim = None
                if stage:
                    camera_prim = stage.GetPrimAtPath(cam_path)
                    if not camera_prim or not camera_prim.IsValid():
                        print(f"⚠️ Camera not found at {cam_path} - reference may not be resolved yet")
                        h._track_task(asyncio.ensure_future(self.retry_bind_viewport_camera(cam_path, max_frames=180)))
                    else:
                        if not camera_prim.IsA(UsdGeom.Camera):
                            print(f"⚠️ Prim at {cam_path} is not a Camera - it's a {camera_prim.GetTypeName()}")
                        else:
                            print(f"✓ Camera verified at {cam_path}")

                vp = vp_utils.get_active_viewport()
                if vp:
                    try:
                        vp.set_active_camera(cam_path)
                        print(f"✓ Viewport switched to first-person camera: {cam_path}")
                    except Exception as e:
                        try:
                            vp.camera_path = cam_path
                            print(f"✓ Viewport camera_path set to: {cam_path}")
                        except Exception as e2:
                            print(f"⚠️ Failed to set viewport camera: {e}, {e2}")

                    try:
                        vp.update()
                    except Exception:
                        pass

                    try:
                        if stage:
                            player_prim = stage.GetPrimAtPath(cct_path)
                            if player_prim and player_prim.IsValid():
                                player_transform = UsdGeom.Xformable(player_prim)
                                player_pos = player_transform.GetTranslateOp().Get() if player_transform.GetTranslateOp() else Gf.Vec3d(0, 0, 0)
                                print(f"✓ Jumped into PlayerCharacter at position: ({player_pos[0]:.2f}, {player_pos[1]:.2f}, {player_pos[2]:.2f})")
                    except Exception as e:
                        print(f"Could not verify camera positioning: {e}")

                    try:
                        h._camera_path = cam_path
                        if hasattr(h, "_movement_controller") and h._movement_controller:
                            pc = type("PlayerControllerShim", (), {})()
                            setattr(pc, "camera_path", cam_path)
                            setattr(pc, "jump", lambda: h.jump())
                            h._movement_controller.set_player_controller(pc)
                    except Exception as _e0:
                        print(f"Could not link movement controller camera: {_e0}")

                    try:
                        stage2 = _omni_usd.get_context().get_stage()
                        cam_prim = stage2.GetPrimAtPath(cam_path) if stage2 else None
                        if cam_prim and cam_prim.IsValid():
                            xform = UsdGeom.Xformable(cam_prim)
                            rot_op = xform.GetRotateXYZOp()
                            if not rot_op:
                                rot_op = xform.AddRotateXYZOp()
                            rot_op.Set(Gf.Vec3d(0.0, 0.0, 0.0))
                            tr_op = xform.GetTranslateOp()
                            if not tr_op:
                                tr_op = xform.AddTranslateOp()
                            cur = tr_op.Get()
                            y = 50.0
                            new_t = Gf.Vec3d(cur[0] if cur else 0.0, y, cur[2] if cur else 0.0)
                            tr_op.Set(new_t)
                    except Exception as _e:
                        print(f"Camera xform normalize skipped: {_e}")

                    try:
                        if hasattr(vp, "set_keyboard_input_enabled"):
                            vp.set_keyboard_input_enabled(True)
                        if hasattr(vp, "set_mouse_input_enabled"):
                            vp.set_mouse_input_enabled(True)
                        if hasattr(vp, "set_mouse_capture"):
                            vp.set_mouse_capture(True)
                    except Exception as _e2:
                        print(f"Viewport capture setup skipped: {_e2}")
            except Exception as e:
                print(f"Could not set viewport camera: {e}")

            try:
                _call("enable_worldspace_move", cct_path, False)
            except Exception as e:
                print(f"World/local space setup failed (continuing): {e}")

            gravity_enabled = False
            try:
                _call("enable_gravity", cct_path)
                gravity_enabled = True
                print(f"✓ Gravity enabled for CCT at {cct_path}")
            except Exception as e:
                print(f"⚠️ Gravity enable failed (trying alternate methods): {e}")

            if not gravity_enabled:
                try:
                    if hasattr(cct, "set_gravity_enabled"):
                        cct.set_gravity_enabled(cct_path, True)
                        gravity_enabled = True
                        print("✓ Gravity enabled via set_gravity_enabled for CCT")
                except Exception as e:
                    print(f"⚠️ Alternative gravity enable failed: {e}")

            if not gravity_enabled:
                print("❌ WARNING: Could not enable gravity for CCT - character may float!")

            try:
                h._track_task(asyncio.ensure_future(self.sync_cct_position_async(cct, cct_path, frames_wait=3)))
            except Exception as e:
                print(f"Could not schedule CCT position sync: {e}")

            try:
                h._nv_cct_interface = cct
                h._player_character_path = cct_path
            except Exception:
                pass

            try:
                im = getattr(nv_utils, "get_input_manager", None)
                reg = getattr(nv_utils, "register_stage_update_node", None)

                if callable(im):
                    input_mgr = im()
                    if input_mgr:
                        CC = getattr(nv_utils, "CharacterController", None)
                        controller = CC(cct_path) if CC else None
                        if controller:
                            h._nv_character_controller = controller
                            if hasattr(controller, "setup_controls"):
                                try:
                                    controller.setup_controls(500.0)
                                    print("✓ CharacterController setup_controls() called - control_state initialized")
                                except Exception as e:
                                    print(f"⚠️ setup_controls() failed: {e}")

                        bound = False
                        if controller:
                            for attr in ("register_inputs", "registerInputs", "bind_inputs"):
                                if hasattr(controller, attr):
                                    try:
                                        getattr(controller, attr)()
                                        bound = True
                                        print("✓ NVIDIA CharacterController input registered")
                                        break
                                    except Exception as e:
                                        print(f"CharacterController.{attr} failed: {e}")
                        if not bound and hasattr(input_mgr, "register_default_bindings"):
                            try:
                                input_mgr.register_default_bindings()
                                bound = True
                                print("✓ NVIDIA input manager default bindings registered")
                            except Exception as e:
                                print(f"Input manager default bindings failed: {e}")

                        h._nvidia_input_bound = bool(bound)

                        if callable(reg):
                            try:
                                reg("CCT Controls")
                            except TypeError:
                                try:
                                    reg()
                                    print("✓ NVIDIA stage-update node registered (no name)")
                                except Exception as e:
                                    print(f"Stage-update registration failed: {e}")
                else:
                    print("No NVIDIA input manager API exposed in this build (controls will still work via CCT).")
            except Exception as e:
                print(f"NVIDIA input manager wiring failed (continuing): {e}")

            print("✅ NVIDIA default CCT initialized (inputs will be driven by our controller).")
            h._nvidia_controls_active = False
            return True

        except Exception as e:
            print(f"Error in NVIDIA controls setup: {e}")
            return False

    async def apply_rotation_after_cct_init(self, player_path: str, spawn_point_prim):
        try:
            for _ in range(3):
                await kit_app.get_app().next_update_async()
            self.apply_spawn_point_rotation_to_capsule(player_path, spawn_point_prim)
            print("✓ Re-applied spawn point rotation after CCT initialization")
        except Exception as e:
            print(f"⚠️ Error in async rotation application: {e}")

    async def retry_bind_viewport_camera(self, cam_path: str, max_frames: int = 120):
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom
            import omni.kit.viewport.utility as vp_utils

            app = kit_app.get_app()
            for _ in range(int(max_frames)):
                stage = _omni_usd.get_context().get_stage()
                cam_ok = False
                try:
                    cam_prim = stage.GetPrimAtPath(cam_path) if stage else None
                    cam_ok = bool(cam_prim and cam_prim.IsValid() and cam_prim.IsA(UsdGeom.Camera))
                except Exception:
                    cam_ok = False
                if cam_ok:
                    vp = vp_utils.get_active_viewport()
                    if vp:
                        try:
                            vp.set_active_camera(cam_path)
                        except Exception:
                            try:
                                vp.camera_path = cam_path
                            except Exception:
                                pass
                    print(f"✓ Deferred viewport camera bind succeeded: {cam_path}")
                    return True
                await app.next_update_async()
        except Exception:
            pass
        return False

    def find_player_spawn_point(self, preferred_spawn_point: str = "PlayerSpawnPoint_01"):
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom

            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return None, None

            search_paths = []
            if preferred_spawn_point:
                search_paths.extend(
                    [
                        f"/{preferred_spawn_point}",
                        f"/main_scene/{preferred_spawn_point}",
                        f"/World/{preferred_spawn_point}",
                        f"/World/main_scene/{preferred_spawn_point}",
                        f"/World/main_scene/World/{preferred_spawn_point}",
                    ]
                )

            default_spawn_names = ["PlayerSpawnPoint_01", "PlayerSpawnPoint", "PlayerSpawn"]
            for spawn_name in default_spawn_names:
                if spawn_name not in [preferred_spawn_point]:
                    search_paths.extend(
                        [
                            f"/{spawn_name}",
                            f"/main_scene/{spawn_name}",
                            f"/World/{spawn_name}",
                            f"/World/main_scene/{spawn_name}",
                            f"/World/main_scene/World/{spawn_name}",
                        ]
                    )

            for path in search_paths:
                prim = stage.GetPrimAtPath(path)
                if prim and prim.IsValid():
                    if prim.IsA(UsdGeom.Xform):
                        print(f"✓ Found spawn point at {path}")
                        return prim, path

            try:
                target_names = [preferred_spawn_point] if preferred_spawn_point else []
                for name in ["PlayerSpawnPoint_01", "PlayerSpawnPoint", "PlayerSpawn"]:
                    if name not in target_names:
                        target_names.append(name)

                for prim in stage.Traverse():
                    try:
                        if prim and prim.IsValid() and prim.IsA(UsdGeom.Xform):
                            dn = prim.GetDisplayName()
                            if dn and dn in target_names:
                                print(f"✓ Found spawn point by displayName at {prim.GetPath()} ({dn})")
                                return prim, str(prim.GetPath())
                    except Exception:
                        continue
            except Exception:
                pass

            print("⚠️ No PlayerSpawnPoint found")
            return None, None
        except Exception as e:
            print(f"Error finding spawn point: {e}")
            return None, None

    def create_player_character_from_reference(self, spawn_point_prim, spawn_point_path: str):
        h = self._h
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf

            stage = _omni_usd.get_context().get_stage()
            if not stage:
                print("❌ No stage available for creating player character")
                return None

            preferred_path = "/PlayerCharacter"
            world_prim = stage.GetPrimAtPath("/World")
            if world_prim and world_prim.IsValid():
                preferred_path = "/World/PlayerCharacter"

            for candidate in (preferred_path, "/World/PlayerCharacter", "/PlayerCharacter"):
                existing_prim = stage.GetPrimAtPath(candidate)
                if existing_prim and existing_prim.IsValid():
                    print(f"✓ PlayerCharacter already exists at {candidate}")
                    h._player_character_path = candidate
                    return candidate

            player_path = preferred_path

            player_character_usda_path = "Player/player_character.usda"

            root_layer = stage.GetRootLayer()
            root_layer_path = root_layer.identifier
            if root_layer_path:
                root_dir = os.path.dirname(root_layer_path)

                cand_same = os.path.join(root_dir, player_character_usda_path)
                cand_up_one = os.path.join(root_dir, "..", "Player", "player_character.usda")

                cand_from_data = None
                try:
                    probe = root_dir
                    for _ in range(6):
                        base = os.path.basename(probe)
                        if base == "data":
                            cand_from_data = os.path.join(probe, "Player", "player_character.usda")
                            break
                        new_probe = os.path.dirname(probe)
                        if new_probe == probe:
                            break
                        probe = new_probe
                except Exception:
                    cand_from_data = None

                def _norm(p):
                    return os.path.normpath(p).replace("\\", "/") if p else None

                candidates = [_norm(cand_same), _norm(cand_up_one), _norm(cand_from_data)]
                chosen_abs = None
                for c in candidates:
                    if c and os.path.exists(c):
                        chosen_abs = c
                        break

                if chosen_abs:
                    try:
                        rel = os.path.relpath(chosen_abs, start=root_dir).replace("\\", "/")
                        ref_path = rel
                    except Exception:
                        ref_path = chosen_abs
                else:
                    ref_path = player_character_usda_path
            else:
                ref_path = player_character_usda_path

            player_prim = stage.DefinePrim(player_path)
            if not player_prim:
                print(f"❌ Failed to create prim at {player_path}")
                return None

            references = player_prim.GetReferences()
            references.AddReference(assetPath=ref_path)
            print(f"✓ Added reference to {ref_path} for PlayerCharacter")

            player_prim = stage.GetPrimAtPath(player_path)
            if not player_prim or not player_prim.IsValid():
                print(f"⚠️ PlayerCharacter prim not immediately valid after reference add at {player_path}")
                h._player_character_path = player_path
                return player_path

            spawn_translate = Gf.Vec3d(0, 0, 0)
            spawn_rotate = Gf.Vec3d(0, 0, 0)
            if spawn_point_prim:
                spawn_transform = UsdGeom.Xformable(spawn_point_prim)
                translate_op = spawn_transform.GetTranslateOp()
                if translate_op:
                    spawn_translate = translate_op.Get()
                rotate_op = spawn_transform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    spawn_rotate = rotate_op.Get()

            player_xform = UsdGeom.Xformable(player_prim)
            existing_translate_op = player_xform.GetTranslateOp()
            existing_rotate_op = player_xform.GetRotateXYZOp()
            if not existing_rotate_op:
                existing_rotate_op = player_xform.GetRotateYXZOp()
            existing_scale_op = player_xform.GetScaleOp()

            translate_op = existing_translate_op if existing_translate_op else player_xform.AddTranslateOp()
            translate_op.Set(spawn_translate)

            rotate_op = existing_rotate_op if existing_rotate_op else player_xform.AddRotateXYZOp()
            rotate_op.Set(spawn_rotate)

            scale_op = existing_scale_op if existing_scale_op else player_xform.AddScaleOp()
            scale_op.Set(Gf.Vec3d(1.0, 1.0, 1.0))

            player_xform.SetXformOpOrder([translate_op, rotate_op, scale_op])
            final_rotate = rotate_op.Get()

            print(f"✓ Created PlayerCharacter at {player_path} from reference")
            print(f"  Position: ({spawn_translate[0]:.2f}, {spawn_translate[1]:.2f}, {spawn_translate[2]:.2f})")
            print(f"  Rotation applied to capsule: ({final_rotate[0]:.2f}, {final_rotate[1]:.2f}, {final_rotate[2]:.2f})")
            print("  Note: Camera (child of capsule) will inherit this rotation")

            h._player_character_path = player_path
            return player_path
        except Exception as e:
            print(f"❌ Error creating player character from reference: {e}")
            import traceback

            traceback.print_exc()
            return None

    def apply_spawn_point_rotation_to_capsule(self, player_path: str, spawn_point_prim):
        try:
            import omni.usd as _omni_usd
            from pxr import UsdGeom, Gf

            stage = _omni_usd.get_context().get_stage()
            if not stage:
                return

            player_prim = stage.GetPrimAtPath(player_path)
            if not player_prim or not player_prim.IsValid():
                return

            spawn_rotate = Gf.Vec3d(0, 0, 0)
            if spawn_point_prim:
                spawn_transform = UsdGeom.Xformable(spawn_point_prim)
                rotate_op = spawn_transform.GetRotateXYZOp()
                if not rotate_op:
                    rotate_op = spawn_transform.GetRotateYXZOp()
                if rotate_op:
                    spawn_rotate = rotate_op.Get()

            player_xform = UsdGeom.Xformable(player_prim)
            rotate_op = player_xform.GetRotateXYZOp()
            if not rotate_op:
                existing_rotate = player_xform.GetRotateYXZOp()
                if existing_rotate:
                    rotate_op = existing_rotate
                else:
                    rotate_op = player_xform.AddRotateXYZOp()
            rotate_op.Set(spawn_rotate)

            translate_op = player_xform.GetTranslateOp()
            scale_op = player_xform.GetScaleOp()
            new_order = []
            if translate_op:
                new_order.append(translate_op)
            if rotate_op:
                new_order.append(rotate_op)
            if scale_op:
                new_order.append(scale_op)
            if new_order:
                player_xform.SetXformOpOrder(new_order)

            final_rotate = rotate_op.Get()
            print(f"✓ Applied spawn point rotation to capsule: ({final_rotate[0]:.2f}, {final_rotate[1]:.2f}, {final_rotate[2]:.2f})")
        except Exception as e:
            print(f"⚠️ Could not apply spawn point rotation: {e}")

