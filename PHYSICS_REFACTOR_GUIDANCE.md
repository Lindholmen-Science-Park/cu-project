# Physics Refactor Guidance (Safe Simplification Plan)

Authoritative guidance for simplifying and cleaning the physics codebase without breaking core behavior. Use this document during any refactor. If a proposed change conflicts with any invariant here, STOP and adjust the plan.

## Scope & Goals
- Reduce complexity, dead code, and duplication.
- Keep the working system stable: ground collision, start/stop physics from web, predictable movement.
- Preserve public API and integration points so the web UI and app configs keep working.

## Hard Invariants (Do-Not-Break)
- USD/PhysX setup on Player prim remains intact:
  - `UsdPhysics.RigidBodyAPI`, `UsdPhysics.MassAPI`, `UsdPhysics.CollisionAPI`, `UsdPhysics.MaterialAPI` are present and enabled on Player.
  - Player collision shape (capsule or box) remains referenced and aligned.
- Physics Scene remains valid:
  - Gravity configured; `rel physics:rigidBodies` includes Player and ground/terrain/buildings.
- Simulation driver remains functional:
  - Composer/Isaac: `timeline.play()` drives physics.
  - Streaming/headless: per-frame PhysX stepping enabled when timeline won’t play.
- Message wiring remains unchanged:
  - Web sends `physicsControlRequest` with `{ action: 'start'|'stop' }`.
  - Kit handler routes to `PhysicsAPI` → `PhysicsController`.
- Dependencies remain present:
  - Viewer and Streamer `.kit` files list the same deps: `omni.usd`, `omni.timeline`, `omni.physx`, `omni.kit.livestream.core`, `omni.kit.livestream.messaging`, `omni.fabric`.
  - Extension `extension.toml` depends on the same.
- Do-not-delete inventory is honored (see `PHYSICS_SYSTEM_SUMMARY.md`).

## Public API Contracts (must remain stable)
- `younite/physics_controller_extension/physics_api.py`
  - `initialize() -> bool`
  - `is_initialized() -> bool`
  - `start_physics_simulation() -> bool`
  - `stop_physics_simulation() -> bool`
  - `apply_movement(direction: tuple[float,float,float], speed_multiplier: float) -> None`
  - `apply_jump() -> None`
- `younite/physics_controller_extension/physics_controller.py`
  - `initialize()` sets stage, timeline, physx interface; applies USD Physics to Player; returns bool.
  - `start_physics_simulation()` starts timeline; if timeline won’t play, enables per-frame PhysX stepping; returns bool.
  - `stop_physics_simulation()` disables per-frame stepping; pauses timeline; returns bool.
  - `apply_movement(...)` routes to current driver (direct vs physx).
  - `apply_jump()` uses direct or physx jump depending on mode, never force-enables physics implicitly.
- Movement driver interface
  - `movement_direct.apply_move(stage, player_prim, direction, speed, speed_multiplier)`
  - `movement_direct.apply_jump(stage, player_prim, jump_velocity)`
  - `movement_physx.apply_move(stage, player_prim, direction, speed, speed_multiplier)`
  - `movement_physx.apply_jump(stage, player_prim, jump_velocity)`

## Message Contracts (web ↔ Kit)
- Request event (from web):
```json
{
  "event_type": "physicsControlRequest",
  "payload": { "action": "start" | "stop" }
}
```
- Response event (from Kit):
```json
{
  "event_type": "physicsControlResponse",
  "payload": { "success": true | false, "message": "string" }
}
```
- TS send example:
```typescript
const msg = { event_type: 'physicsControlRequest', payload: { action: physicsState === 'enabled' ? 'start' : 'stop' } };
window.AppStreamer?.sendMessage(JSON.stringify(msg));
```

## Re-Implementation Recipe (from scratch, if needed)
1) Extension wiring (`extension.py`)
```python
import omni
import carb
from younite.physics_controller_extension.physics_controller import PhysicsController
from younite.physics_controller_extension.physics_api import get_physics_api

class Extension:
    def on_startup(self, ext_id):
        self.usd_context = omni.usd.get_context()
        self.physics_controller = PhysicsController()
        self.physics_api = get_physics_api()
        self.physics_api.set_physics_controller(self.physics_controller)
        stage_events = self.usd_context.get_stage_event_stream()
        stage_events.create_subscription_to_pop(self._on_stage_event, name="physics_controller_stage_events")
        self._try_immediate_init()

    def _try_immediate_init(self):
        try:
            for _ in range(5):
                stage = self.usd_context.get_stage()
                if stage and self.physics_controller and self.physics_controller.initialize():
                    self.physics_controller.setup_physics_for_viewer() if hasattr(self.physics_controller, 'setup_physics_for_viewer') else None
                    break
                carb.sleep(0.1)
        except Exception as e:
            carb.log_error(f"Physics immediate init failed: {e}")

    def _on_stage_event(self, event):
        if event.type == int(omni.usd.StageEventType.OPENED):
            if self.physics_controller.initialize():
                self.physics_controller.setup_physics_for_viewer() if hasattr(self.physics_controller, 'setup_physics_for_viewer') else None
```

2) API facade (`physics_api.py`)
```python
_singleton = None

def get_physics_api():
    global _singleton
    if not _singleton:
        _singleton = PhysicsAPI()
    return _singleton

class PhysicsAPI:
    def __init__(self):
        self._controller = None

    def set_physics_controller(self, controller):
        self._controller = controller

    def initialize(self):
        return self._controller.initialize() if self._controller else False

    def is_initialized(self):
        return bool(self._controller and self._controller.is_initialized())

    def start_physics_simulation(self):
        return self._controller.start_physics_simulation() if self._controller else False

    def stop_physics_simulation(self):
        return self._controller.stop_physics_simulation() if self._controller else False

    def apply_movement(self, direction, speed_multiplier):
        if self._controller:
            self._controller.apply_movement(direction, speed_multiplier)

    def apply_jump(self):
        if self._controller:
            self._controller.apply_jump()
```

3) Controller skeleton (`physics_controller.py`)
```python
import omni
from pxr import Usd, UsdGeom, UsdPhysics, Gf

class PhysicsController:
    def __init__(self):
        self.stage = None
        self.timeline = None
        self.physx = None
        self.player_prim = None
        self.physics_enabled = False
        self._per_frame = False

    def is_initialized(self):
        return bool(self.stage and self.player_prim)

    def initialize(self):
        self.stage = omni.usd.get_context().get_stage()
        if not self.stage: return False
        self.timeline = omni.timeline.get_timeline_interface()
        self.physx = omni.physx.get_physx_interface()
        self.player_prim = self._find_player_prim()
        if not self.player_prim: return False
        return self._apply_usd_physics()

    def _find_player_prim(self):
        # Implement search or known path
        return self.stage.GetPrimAtPath('/World/Player') or None

    def _apply_usd_physics(self):
        rb = UsdPhysics.RigidBodyAPI.Apply(self.player_prim)
        mass = UsdPhysics.MassAPI.Apply(self.player_prim)
        coll = UsdPhysics.CollisionAPI.Apply(self.player_prim)
        mat = UsdPhysics.MaterialAPI.Apply(self.player_prim)
        if mass: mass.CreateMassAttr().Set(70.0)
        if mat:
            mat.CreateStaticFrictionAttr().Set(0.5)
            mat.CreateDynamicFrictionAttr().Set(0.5)
            mat.CreateRestitutionAttr().Set(0.1)
        return bool(rb and coll)

    def start_physics_simulation(self):
        if self.timeline:
            self.timeline.play()
            self.timeline.set_current_time(1.0)
        self._per_frame = not (self.timeline and self.timeline.is_playing())
        return True

    def stop_physics_simulation(self):
        self._per_frame = False
        if self.timeline and self.timeline.is_playing():
            self.timeline.stop()
        self.physics_enabled = False
        return True

    def apply_movement(self, direction, speed_multiplier):
        # Route to direct or physx driver
        pass

    def apply_jump(self):
        # Route to direct or physx jump; do not auto-enable physics
        pass
```

4) Movement drivers (`movement_direct.py`, `movement_physx.py`)
```python
# movement_direct.py
from pxr import Gf

def apply_move(stage, player_prim, direction, speed, speed_multiplier):
    xform = UsdGeom.Xformable(player_prim)
    # compute world-space step from local yaw if needed
    step = Gf.Vec3d(direction[0], direction[1], direction[2]) * (speed * speed_multiplier)
    # apply transform translation incrementally (left as project-specific)

def apply_jump(stage, player_prim, jump_velocity):
    # For direct mode, move up by a fixed amount or set a transient vertical offset
    pass
```
```python
# movement_physx.py
from pxr import UsdPhysics

def apply_move(stage, player_prim, direction, speed, speed_multiplier):
    rb = UsdPhysics.RigidBodyAPI(player_prim)
    if rb:
        vx = direction[0] * speed * speed_multiplier
        vz = direction[2] * speed * speed_multiplier
        # Set linear velocity X/Z; keep current Y
        # (Implementation detail depends on available adapters)

def apply_jump(stage, player_prim, jump_velocity):
    rb = UsdPhysics.RigidBodyAPI(player_prim)
    if rb:
        # Increase Y component of linear velocity by jump_velocity
        pass
```

5) Web bridge (`simple_physics_handler.py`)
```python
import carb
from younite.physics_controller_extension.physics_api import get_physics_api

def handle_physics_request(action):
    api = get_physics_api()
    if action == 'start':
        if not api.is_initialized():
            if not api.initialize():
                return False
        return api.start_physics_simulation()
    elif action == 'stop':
        return api.stop_physics_simulation()
    return False
```

## USD/PhysX Setup Templates (critical)
- Ensure Player prim is xformable and has physics APIs applied (as above).
- Ensure PhysicsScene exists and `rel physics:rigidBodies` includes Player and ground.
- Toggle kinematic if using character controller style:
```python
rb = UsdPhysics.RigidBodyAPI(self.player_prim)
# Example toggles
# rb.CreateKinematicEnabledAttr().Set(True)
# rb.CreateRigidBodyEnabledAttr().Set(True)
```

## Per-frame PhysX Stepping (streaming/headless)
```python
self.physx = omni.physx.get_physx_interface()

# Called every frame (e.g., app update subscription)
def _on_update(self, dt):
    if self._per_frame and self.physx and self.physx.is_running():
        # Depending on API availability:
        # self.physx.simulate(dt)
        # self.physx.fetch_results()
        # or a single-step convenience:
        self.physx.step_simulation()
```

## Safe Deletion Decision Tree
- Is it listed in the Do-Not-Delete inventory? → Do not delete.
- Is it referenced by `.kit`, `extension.toml`, or imports? → Do not delete.
- Is it referenced by web viewer (`web-viewer-sample-main/src`) or message types? → Do not delete.
- Otherwise: remove in a small batch, then build + smoke test immediately.

## Validation Checklist (run after every refactor step)
- Build
  - `repo build` completes with no errors.
  - Required extensions present in `extscache`.
- Startup
  - `start.bat` (viewer) runs; `startstream.bat` (streaming) runs.
- Simulation
  - Timeline plays in Composer OR per-frame stepping active in streaming.
  - Player collides with ground; no falling-through or explosive behavior.
- Controls
  - Web UI toggles physics start/stop via `physicsControlRequest` successfully.
  - WASD moves; jump behaves per mode; camera stable in kinematic/direct mode.
- Logs
  - Controller logs present; no missing-module or prim-not-found errors.

## Test Matrix (execute before/after refactor)
- Composer/Viewer mode
  - Start physics → timeline plays; gravity affects player; collisions hold.
  - Stop physics → direct movement works; no unwanted residual velocities.
- Streaming mode
  - Start physics → per-frame stepping active; same behavior as above.
  - Stop physics → stepping disabled; direct movement restored.
- Controls & Camera
  - Direct mode: smooth camera; WASD + jump use direct driver; no shake.
  - PhysX mode: WASD sets X/Z velocity; jump adds Y; camera stable.
- Messaging
  - Request/response events logged; errors surfaced in web console without crashes.

## Useful Commands
```bash
cd kit-app-template-main
repo build
repo clean && repo build
cd _build\windows-x86_64\release\extscache && dir
```

## Rollback & Recovery
- If a step breaks validation:
  - Revert the last small batch.
  - Re-run build and smoke tests.
  - Compare against `PHYSICS_SYSTEM_SUMMARY.md` invariants.
- If physics stops working entirely:
  1) Verify `extscache` → rebuild.
  2) Verify `.kit` deps match; verify `extension.toml`.
  3) Verify physics scene and player APIs remain.
  4) Restart app; inspect logs.

## Pre-merge Gates
- All items in Validation Checklist pass.
- `.kit` dependency symmetry preserved.
- Public `PhysicsAPI` methods and message types unchanged.
- `PHYSICS_SYSTEM_SUMMARY.md` and `PHYSICS_IMPLEMENTATION_LOG.md` updated.

## Anti-Patterns to Avoid
- Deleting files from the physics extension, `.kit` apps, or scene data without cross-checking the inventory.
- Changing `.kit` in viewer but not streamer (or vice versa).
- Removing USD Physics API application lines on Player.
- Removing timeline play/per-frame stepping logic.
- Renaming public API methods without updating all callers.

## Quick Reference (critical paths)
- Extension: `kit-app-template-main/source/extensions/younite.physics_controller_extension/`
- Apps (.kit): `kit-app-template-main/source/apps/younite.usd_viewer*.kit`
- Player assets: `kit-app-template-main/source/data/Player/`
- Web viewer: `web-viewer-sample-main/src/`
- Working log: `.../younite.physics_controller_extension/PHYSICS_IMPLEMENTATION_LOG.md`
- Summary: `PHYSICS_SYSTEM_SUMMARY.md`
