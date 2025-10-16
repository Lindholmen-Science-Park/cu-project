from pxr import UsdPhysics


class MovementManager:
    """Routes movement/jump between direct and PhysX modes based on controller state.

    This class intentionally reuses the controller's helper methods to avoid behavior drift.
    """

    def __init__(self, controller):
        self._controller = controller

    def apply_movement(self, direction, speed_multiplier=1.0):
        """Apply movement using the same logic the controller used previously."""
        try:
            # Use character controller if available and physics is active
            if (
                getattr(self._controller, "character_controller", None)
                and self._controller.character_controller
                and hasattr(self._controller.character_controller, 'is_physics_initialized')
                and self._controller.character_controller.is_physics_initialized()
            ):
                print(f"🔧 Using character controller movement: {direction}")
                self._controller.character_controller.apply_movement(direction)
                return

            # If physics is enabled, use physics movement; otherwise use direct movement
            if self._controller.physics_enabled:
                self._controller._apply_usd_physics_movement(direction, speed_multiplier)
            else:
                self._controller._apply_direct_movement(direction, speed_multiplier)
        except Exception as e:
            print(f"❌ Error applying movement: {e}")

    def apply_jump(self):
        """Apply jump using the same logic the controller used previously."""
        try:
            print(
                f"🔧 Jump debug - physics_enabled: {self._controller.physics_enabled}, is_initialized: {self._controller.is_initialized()}"
            )
            print(
                f"🔧 Jump debug - physx_interface: {self._controller.physx_interface is not None}"
            )
            print(
                f"🔧 Jump debug - physx_running: {self._controller.physx_interface.is_running() if self._controller.physx_interface else 'None'}"
            )

            if self._controller.physics_enabled and self._controller.is_initialized():
                target_prim = self._controller.player_prim
                if not target_prim:
                    print("❌ No Player prim for physics jump")
                    return

                rb = UsdPhysics.RigidBodyAPI.Get(
                    self._controller.stage, target_prim.GetPath()
                )
                if not rb:
                    print("❌ RigidBodyAPI not found on Player")
                    return

                is_kinematic = rb.GetKinematicEnabledAttr().Get()

                if is_kinematic:
                    print("🔧 Character controller - using direct movement jump")
                    self._controller._apply_direct_jump()
                else:
                    print("🔧 Dynamic body - using physics jump with rotation constraints")
                    from .movement_physx import apply_jump as physx_jump  # local import

                    physx_jump(
                        self._controller.stage,
                        target_prim,
                        self._controller.jump_velocity,
                    )

                    try:
                        rb = UsdPhysics.RigidBodyAPI.Get(
                            self._controller.stage, target_prim.GetPath()
                        )
                        if rb:
                            rb.CreateAngularVelocityAttr().Set((0, 0, 0))
                            print("✅ Rotation locked after jump")
                    except Exception as _e:
                        print(f"⚠️ Could not lock rotation after jump: {_e}")

                    print("✅ USD Physics jump applied with rotation constraints")
            else:
                print("🔧 Physics not active - using direct movement jump")
                self._controller._apply_direct_jump()
        except Exception as e:
            print(f"❌ Error applying jump: {e}")


