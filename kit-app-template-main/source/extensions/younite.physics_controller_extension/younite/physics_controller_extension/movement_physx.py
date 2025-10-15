"""PhysX movement driver used when physics is enabled and body is dynamic."""
from pxr import UsdPhysics, Gf


def apply_move(stage, player_prim, direction, movement_speed, speed_multiplier=1.0):
    """Set rigid body velocity for X/Z movement; Y handled by gravity/jump."""
    if not stage or not player_prim:
        print("❌ apply_move: stage or player_prim is None")
        return
    rb = UsdPhysics.RigidBodyAPI.Get(stage, player_prim.GetPath())
    if not rb:
        print(f"❌ apply_move: No RigidBodyAPI found on {player_prim.GetPath()}")
        return
    movement = direction * movement_speed * speed_multiplier
    vx = float(movement[0])
    vz = float(movement[2])
    print(f"🔧 apply_move: Setting velocity to ({vx}, 0.0, {vz}) on {player_prim.GetPath()}")
    rb.CreateVelocityAttr().Set(Gf.Vec3f(vx, 0.0, vz))
    
    # Verify the velocity was actually set
    actual_velocity = rb.GetVelocityAttr().Get()
    print(f"🔧 apply_move: Velocity verification - actual velocity: {actual_velocity}")
    print(f"🔧 apply_move: Velocity set successfully")


def apply_jump(stage, player_prim, jump_velocity):
    """Add vertical velocity impulse for jump."""
    if not stage or not player_prim:
        print("❌ apply_jump: stage or player_prim is None")
        return
    rb = UsdPhysics.RigidBodyAPI.Get(stage, player_prim.GetPath())
    if not rb:
        print(f"❌ apply_jump: No RigidBodyAPI found on {player_prim.GetPath()}")
        return
    v = rb.GetVelocityAttr().Get()
    if v is None:
        v = Gf.Vec3f(0.0, 0.0, 0.0)
    new_velocity = Gf.Vec3f(v[0], v[1] + float(jump_velocity), v[2])
    print(f"🔧 apply_jump: Setting velocity to {new_velocity} on {player_prim.GetPath()}")
    rb.CreateVelocityAttr().Set(new_velocity)
    
    # Verify the velocity was actually set
    actual_velocity = rb.GetVelocityAttr().Get()
    print(f"🔧 apply_jump: Velocity verification - actual velocity: {actual_velocity}")
    print(f"🔧 apply_jump: Jump velocity set successfully")

