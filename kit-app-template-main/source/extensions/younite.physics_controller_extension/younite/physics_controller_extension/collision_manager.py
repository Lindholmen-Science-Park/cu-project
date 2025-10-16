from pxr import Usd, UsdGeom, UsdPhysics


class CollisionManager:
    def __init__(self, controller):
        self._controller = controller

    def verify_physics_scene(self):
        try:
            print("🔧 Verifying and fixing PhysicsScene configuration...")

            stage = self._controller.stage
            if not stage:
                print("❌ No USD stage available for PhysicsScene verification")
                return

            physics_scene = UsdPhysics.Scene.Get(stage, "/World/physicsScene")
            if not physics_scene:
                physics_scene = UsdPhysics.Scene.Get(stage, "/main_scene/physicsScene")
                if not physics_scene:
                    # Check for double nested physics scene
                    physics_scene = UsdPhysics.Scene.Get(stage, "/main_scene/physicsScene/physicsScene")
                    if physics_scene:
                        print("✅ PhysicsScene found at /main_scene/physicsScene/physicsScene (double nested)")
                    else:
                        print("❌ PhysicsScene not found at any expected path")
                        return
                else:
                    print("✅ PhysicsScene found at /main_scene/physicsScene")
            else:
                print("✅ PhysicsScene found at /World/physicsScene")

                gravity_attr = physics_scene.GetGravityDirectionAttr()
                if gravity_attr:
                    gravity = gravity_attr.Get()
                    print(f"🔧 Current gravity direction: {gravity}")
                    if gravity == (0, 0, 0):
                        print("🔧 Fixing gravity direction to (0, -1, 0)")
                        gravity_attr.Set((0, -1, 0))
                        print("✅ Gravity direction set to (0, -1, 0)")
                    else:
                        print(f"✅ Gravity direction is already set: {gravity}")

                # Ensure player is bound to physics scene
                try:
                    player_prim = stage.GetPrimAtPath("/main_scene/Player")
                    if player_prim:
                        # Check if player has simulation owner
                        sim_owner_attr = player_prim.GetAttribute("physics:simulationOwner")
                        if not sim_owner_attr or not sim_owner_attr.Get():
                            print("🔧 Player not bound to physics scene - fixing...")
                            # Get the correct physics scene path
                            physics_scene_path = physics_scene.GetPath()
                            print(f"🔧 Binding player to physics scene: {physics_scene_path}")
                            
                            # Create simulation owner relationship
                            from pxr import Sdf
                            rel_attr = player_prim.CreateRelationship("physics:simulationOwner")
                            rel_attr.SetTargets([physics_scene_path])
                            print("✅ Player bound to physics scene")
                        else:
                            print("✅ Player already bound to physics scene")
                    else:
                        print("❌ Player prim not found")
                except Exception as e:
                    print(f"⚠️ Could not bind player to physics scene: {e}")

                try:
                    import omni.fabric
                    fabric = omni.fabric.get_fabric_interface()
                    if fabric:
                        print("🔧 Using Fabric API for physics scene binding")
                        player_path = "/main_scene/Player"
                        physics_scene_path = "/World/physicsScene"

                        if hasattr(fabric, 'get_physics_scene'):
                            scene = fabric.get_physics_scene(physics_scene_path)
                            if scene:
                                print(f"✅ Fabric physics scene found: {scene}")
                            else:
                                print("⚠️ Fabric physics scene not found")

                        if hasattr(fabric, 'add_rigid_body'):
                            try:
                                fabric.add_rigid_body(player_path, physics_scene_path)
                                print("✅ Added player to physics scene via Fabric")
                            except Exception as e:
                                print(f"⚠️ Could not add player via Fabric: {e}")
                    else:
                        print("⚠️ Fabric interface not available")
                except Exception as e:
                    print(f"⚠️ Fabric API not available: {e}")

                try:
                    print("🔧 Attempting to force player recognition by physics system...")
                    physx = self._controller.physx_interface
                    if hasattr(physx, 'get_rigid_body'):
                        try:
                            rigid_body = physx.get_rigid_body("/main_scene/Player")
                            if rigid_body:
                                print("✅ Player rigid body found in PhysX")
                            else:
                                print("⚠️ Player rigid body not found in PhysX")
                        except Exception as e:
                            print(f"⚠️ Could not get player rigid body: {e}")

                    if hasattr(physx, 'set_rigid_body_active'):
                        try:
                            physx.set_rigid_body_active("/main_scene/Player", True)
                            print("✅ Player set as active in PhysX")
                        except Exception as e:
                            print(f"⚠️ Could not set player active: {e}")

                    if hasattr(physx, 'wake_up_rigid_body'):
                        try:
                            physx.wake_up_rigid_body("/main_scene/Player")
                            print("✅ Player woken up in PhysX")
                        except Exception as e:
                            print(f"⚠️ Could not wake up player: {e}")
                except Exception as e:
                    print(f"⚠️ Error forcing player recognition: {e}")

                try:
                    print("🔧 Attempting direct PhysX object creation...")
                    physx = self._controller.physx_interface
                    if hasattr(physx, 'create_rigid_body'):
                        try:
                            physx.create_rigid_body(
                                "/main_scene/Player",
                                mass=70.0,
                                kinematic=False,
                                starts_asleep=False,
                            )
                            print("✅ Player rigid body created directly in PhysX")
                        except Exception as e:
                            print(f"⚠️ Could not create rigid body directly: {e}")

                    if hasattr(physx, 'add_rigid_body_to_scene'):
                        try:
                            physx.add_rigid_body_to_scene("/main_scene/Player", "/World/physicsScene")
                            print("✅ Player added to physics scene directly")
                        except Exception as e:
                            print(f"⚠️ Could not add player to scene directly: {e}")

                    if hasattr(physx, 'force_physics_scene_update'):
                        try:
                            physx.force_physics_scene_update("/World/physicsScene")
                            print("✅ Physics scene forced to update")
                        except Exception as e:
                            print(f"⚠️ Could not force physics scene update: {e}")
                except Exception as e:
                    print(f"⚠️ Error in direct PhysX object creation: {e}")

                try:
                    physics_scene.CreateTimeStepsPerSecondAttr(60.0)
                    print("✅ Physics time steps per second set to 60")
                except Exception as e:
                    print(f"⚠️ Could not set time steps per second: {e}")

                player_prim = stage.GetPrimAtPath("/main_scene/Player")
                if player_prim:
                    physics_scene_rel = player_prim.GetRelationship("physics:simulationOwner")
                    if physics_scene_rel:
                        targets = physics_scene_rel.GetTargets()
                        print(f"🔧 Player physics scene targets: {targets}")
                        if not targets:
                            print("🔧 Player has empty physics scene targets - fixing this!")
                            try:
                                physics_scene_rel.AddTarget("/World/physicsScene")
                                print("✅ Added /World/physicsScene to player targets")
                            except Exception as e:
                                print(f"⚠️ Could not add physics scene target: {e}")
                    else:
                        print("⚠️ Player has no physics:simulationOwner relationship")
                        try:
                            physics_scene_rel = player_prim.CreateRelationship("physics:simulationOwner")
                            physics_scene_rel.AddTarget("/World/physicsScene")
                            print("✅ Created physics:simulationOwner relationship")
                        except Exception as e:
                            print(f"⚠️ Could not create physics scene relationship: {e}")

                try:
                    UsdPhysics.RigidBodyAPI.Apply(player_prim)
                    collision_prim = stage.GetPrimAtPath("/main_scene/Player/model/collision_capsule")
                    if collision_prim:
                        UsdPhysics.CollisionAPI.Apply(collision_prim)
                except Exception as e:
                    print(f"⚠️ Could not ensure physics APIs: {e}")
        except Exception as e:
            print(f"❌ Error verifying PhysicsScene: {e}")

    def verify_terrain_collision(self):
        try:
            physics_scene_prim = self._find_physics_scene()
            if not physics_scene_prim:
                print("❌ No physics scene found")
                return
            print(f"✅ Physics scene found at: {physics_scene_prim.GetPath()}")

            collision_objects = self._discover_collision_objects()
            configured_count = 0
            for obj_path, obj_prim in collision_objects.items():
                if self._configure_collision_object(obj_prim, physics_scene_prim):
                    configured_count += 1
                else:
                    print(f"⚠️ Failed to configure collision object: {obj_path}")

            print(f"✅ Successfully configured {configured_count}/{len(collision_objects)} collision objects")
        except Exception as e:
            print(f"❌ Error in dynamic collision discovery: {e}")

    def _find_physics_scene(self):
        try:
            stage = self._controller.stage
            if stage is None:
                return None

            def find_physics_scene_recursive(prim, depth=0):
                if depth > 10:
                    return None
                if prim.GetTypeName() == "PhysicsScene":
                    return prim
                for child in prim.GetChildren():
                    result = find_physics_scene_recursive(child, depth + 1)
                    if result:
                        return result
                return None

            root_prim = stage.GetPseudoRoot()
            return find_physics_scene_recursive(root_prim)
        except Exception as e:
            print(f"❌ Error finding physics scene: {e}")
            return None

    def _discover_collision_objects(self):
        collision_objects = {}
        try:
            stage = self._controller.stage
            if stage is None:
                return collision_objects

            def discover_recursive(prim, depth=0):
                if depth > 5:
                    return
                if self._is_potential_collision_object(prim):
                    collision_objects[str(prim.GetPath())] = prim
                for child in prim.GetChildren():
                    discover_recursive(child, depth + 1)

            root_prim = stage.GetPseudoRoot()
            discover_recursive(root_prim)

            if len(collision_objects) == 0:
                configured_count = self._count_configured_collision_objects()
        except Exception as e:
            print(f"❌ Error discovering collision objects: {e}")
        return collision_objects

    def _count_configured_collision_objects(self):
        try:
            stage = self._controller.stage
            if stage is None:
                return 0
            count = 0

            def count_recursive(prim, depth=0):
                nonlocal count
                if depth > 5:
                    return
                if prim.HasAPI(UsdPhysics.RigidBodyAPI):
                    count += 1
                for child in prim.GetChildren():
                    count_recursive(child, depth + 1)

            root_prim = stage.GetPseudoRoot()
            count_recursive(root_prim)
            return count
        except Exception as e:
            print(f"❌ Error counting configured collision objects: {e}")
            return 0

    def _is_potential_collision_object(self, prim):
        try:
            skip_types = ["Camera", "Light", "Material", "Shader", "Scope", "Scope"]
            if prim.GetTypeName() in skip_types:
                return False
            if prim.HasAPI(UsdPhysics.RigidBodyAPI):
                return False
            if not prim.IsA(UsdGeom.Xformable):
                return False

            name = str(prim.GetName()).lower()
            path = str(prim.GetPath()).lower()

            if "city_tile_01" in path and "_0071_cu_dt_8km2_terrain_generation" in path:
                return True

            terrain_keywords = ["terrain_generation", "ground_plane", "landscape"]
            if any(keyword in name or keyword in path for keyword in terrain_keywords):
                return True

            if "city_tile_01" in path and "_0071_cu_dt_8km2_modules_buildings" in path:
                if not any(section in name for section in ["section0", "section1", "section2", "section3"]):
                    return True

            if any(section in name for section in ["section0", "section1", "section2", "section3"]):
                return False

            return False
        except Exception:
            return False

    def _has_geometry(self, prim):
        try:
            if prim.GetTypeName() == "Mesh":
                return True
            geometry_types = ["Mesh", "Capsule", "Sphere", "Box", "Cylinder", "Cone"]
            if prim.GetTypeName() in geometry_types:
                return True
            for child in prim.GetChildren():
                if child.GetTypeName() in geometry_types:
                    return True
                if self._has_geometry(child):
                    return True
            if prim.HasAuthoredReferences() or prim.HasAuthoredPayloads():
                return True
            return False
        except Exception:
            return False

    def _configure_collision_object(self, prim, physics_scene_prim):
        try:
            if prim.HasAPI(UsdPhysics.RigidBodyAPI):
                return False
            if not prim.IsA(UsdGeom.Xformable):
                return False

            if not prim.HasAPI(UsdPhysics.CollisionAPI):
                collision_api = UsdPhysics.CollisionAPI.Apply(prim)
                if collision_api:
                    try:
                        collision_api.GetApproximationAttr().Set(UsdPhysics.Tokens.convexHull)
                    except Exception:
                        pass

            rigid_body_api = UsdPhysics.RigidBodyAPI.Apply(prim)
            if rigid_body_api:
                rigid_body_api.CreateRigidBodyEnabledAttr().Set(True)
                rigid_body_api.CreateKinematicEnabledAttr().Set(True)

            sim_owner_rel = prim.GetRelationship("physics:simulationOwner")
            if not sim_owner_rel:
                sim_owner_rel = prim.CreateRelationship("physics:simulationOwner")
            if sim_owner_rel:
                targets = sim_owner_rel.GetTargets()
                if physics_scene_prim.GetPath() not in targets:
                    sim_owner_rel.AddTarget(physics_scene_prim.GetPath())

            return True
        except Exception as e:
            if "terrain" in str(prim.GetPath()).lower():
                print(f"❌ Error configuring terrain collision: {e}")
            return False


