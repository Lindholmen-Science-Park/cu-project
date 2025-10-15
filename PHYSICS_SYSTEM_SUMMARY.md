# Physics System Summary & Guidance (Authoritative)

## How our current physics system works (for NVIDIA)
- **Runtime/Backend**: USD Physics with PhysX backend running in Omniverse Kit.
- **Player Body**: USD prim configured with `UsdPhysics.RigidBodyAPI` (dynamic), `UsdPhysics.MassAPI`, `UsdPhysics.CollisionAPI`, and `UsdPhysics.MaterialAPI`; capsule collider (~1.8m height, ~0.3m radius, Y axis).
- **Simulation Drivers**:
  - Composer/Isaac: timeline drives simulation via `timeline.play()`.
  - Streaming/Headless: explicit per-frame PhysX stepping (`omni.physx`) when the timeline does not play.
- **Movement/Control Modes**:
  - Direct mode: transform-based movement (WASD + jump) for smooth FPS feel and stable camera.
  - PhysX mode: set rigid body linear velocity (X/Z); jump adds Y; gravity and collisions handled by PhysX.
  - We are not using the PhysX Character Controller; current production path is USD RigidBody with mode switching (direct ↔ physx). Kinematic/hybrid experiments are documented in the implementation log.
- **Scene/Collisions**: A `PhysicsScene` provides gravity; `rel physics:rigidBodies` includes the Player and terrain/building colliders to ensure ground contact.
- **Web Integration**: The web viewer sends `physicsControlRequest` (`start`/`stop`) via AppStreamer; the Kit extension routes to `PhysicsAPI` → `PhysicsController` to start/stop simulation and apply movement.

This document is the single source of truth for how the physics system is built and operated in this project. If other docs disagree with this one, follow this document. Keep `kit-app-template-main/source/extensions/younite.physics_controller_extension/PHYSICS_IMPLEMENTATION_LOG.md` as the working change log after each step.

## Current State (Implementation #68)
- **Ground collision**: Working; character collides with terrain/buildings.
- **Camera**: Shaking/flip persists with dynamic/hybrid approaches; needs controller-style movement.
- **Movement**: FPS-style feel not yet satisfactory with dynamic body; kinematic direct movement preferred for smoothness.
- **Jump**: Logic still activates physics when it should remain direct in some cases.

## Architecture Overview
- **Flow**: Web Viewer → `physics_handler.py` (bridge) → `PhysicsAPI` (facade) → `PhysicsController` (orchestrator) → drivers.
- **Drivers**:
  - `movement_direct.py`: direct transform-based movement (WASD + vertical), FPS-relative to yaw.
  - `movement_physx.py`: PhysX velocity for X/Z; jump adds Y; gravity & collisions via PhysX.
- **Runtime Modes**:
  - Composer/Isaac: timeline drives physics.
  - Streaming/headless: per-frame PhysX stepping if the timeline does not play.
- **Control Modes**:
  - Direct: transform moves while physics is off.
  - PhysX: rigid body velocity moves while physics is on.

## Critical Dependencies
- **Extension deps (`extension.toml`)**:
  - `omni.usd`, `omni.timeline`, `omni.physx`, `omni.kit.livestream.core`, `omni.kit.livestream.messaging`, `omni.fabric`.
- **Kit app deps (`.kit`)**: Viewer and Streamer must both include the same deps listed above; streamer overrides viewer.
- **Build requirements**: Ensure these extensions exist in `extscache` after build.

### Build & Start Commands
```bash
# Build all
cd kit-app-template-main
repo build

# Build only physics extension
repo build younite.physics_controller_extension

# Clean + rebuild
repo clean && repo build

# Start streaming (uses younite.usd_viewer_streaming.kit)
startstream.bat

# Start viewer (uses younite.usd_viewer.kit)
start.bat
```

### Extension Cache Check (must exist)
```bash
cd kit-app-template-main\_build\windows-x86_64\release\extscache
# verify these folders are present
# omni.physx, omni.timeline, omni.kit.livestream.core, omni.kit.livestream.messaging, omni.usd, omni.fabric
```

## USD Scene Prerequisites
- **Physics Scene**: Gravity configured, player and ground included in `physics:rigidBodies`.
- **Player prim**: Has `UsdPhysics.RigidBodyAPI`, `UsdPhysics.MassAPI`, `UsdPhysics.CollisionAPI`, `UsdPhysics.MaterialAPI`.
- **Collision shape**: Capsule (height ~1.8m, radius ~0.3m, axis Y) or stable box if needed.

Example (conceptual):
```usda
def PhysicsScene "physicsScene" {
    float3 physics:gravityDirection = (0, -1, 0)
    float physics:gravityMagnitude = 981.0
    rel physics:rigidBodies = [</World/Player>, </World/city_block_01/ground_asset>]
}
```

## Controller Responsibilities
- Initialize: find stage and `Player` prim; apply USD Physics APIs to player.
- Start Physics:
  - Bind/prepare timeline and call `timeline.play()`; if not playing (streaming), enable per-frame PhysX stepping.
  - Ensure PhysX interface is running.
- Per-frame (streaming only if needed): step PhysX and optionally advance timeline time.
- Movement routing: use direct driver in direct mode; PhysX driver in physics mode; stop physics to return to direct.

Key patterns (conceptual):
```python
# Start physics via timeline when available
timeline.play()
timeline.set_current_time(1.0)

# If timeline does not drive sim in streaming, step PhysX per-frame
physx_interface.step_simulation()
```

## Web Viewer Integration
- UI toggles physics state; sends `physicsControlRequest` with `action: start|stop` to Kit.
- Kit handler routes to `PhysicsAPI` which initializes/starts/stops physics accordingly.

Conceptual TS snippet:
```typescript
const message = {
  event_type: 'physicsControlRequest',
  payload: { action: physicsState === 'enabled' ? 'start' : 'stop' }
};
window.AppStreamer?.sendMessage(JSON.stringify(message));
```

## Debugging & Recovery
- **Sanity checks**:
  - Timeline: `timeline.is_playing()` should be true (Composer) or PhysX stepping active (streaming).
  - PhysX: interface exists and reports running when stepping.
  - Physics scene and rigid bodies relationships exist.
- **Recovery steps**:
  1. Verify `extscache` contains required extensions.
  2. `repo clean && repo build`.
  3. Ensure both `.kit` files list identical deps.
  4. Confirm `extension.toml` deps.
  5. Restart via `startstream.bat`.
- **Debug file**: `C:/Dev/kit-project/physics_debug.txt` may contain controller logs.

## Do-Not-Delete Inventory (Critical)
- Project config and start scripts:
  - `startstream.bat`, `start.bat`, `kit-app-template-main/repo.bat`, `kit-app-template-main/repo.sh`, `kit-app-template-main/repo.toml`, `kit-app-template-main/premake5.lua`.
- Kit app configs:
  - `kit-app-template-main/source/apps/younite.usd_viewer.kit`
  - `kit-app-template-main/source/apps/younite.usd_viewer_streaming.kit`
- Physics extension (entire folder):
  - `kit-app-template-main/source/extensions/younite.physics_controller_extension/`
    - `extension.toml`, `premake5.lua`
    - `younite/physics_controller_extension/`:
      - `extension.py`, `physics_controller.py`, `physics_api.py`, `movement_direct.py`, `movement_physx.py`, `simple_physics_handler.py`, any bridge/handler files used by web messaging
      - `PHYSICS_IMPLEMENTATION_LOG.md` (working log)
- USD assets required by the scene:
  - Player and collision assets under `kit-app-template-main/source/data/Player/`
  - Scene(s) and terrain/building assets under `kit-app-template-main/source/data/`
- Web viewer sample used for control:
  - `web-viewer-sample-main/src/` files that send/receive physics messages (e.g., `CameraControls.tsx`, `StreamOnlyWindow.tsx`, `http.ts` if used).

If unsure whether something is safe to remove, do not delete it without cross-checking against this inventory and the working log.

## Cleanup Guidance (Safe Practices)
- Prefer removing unused prototypes/tests inside isolated new folders first; never remove from the folders listed above without replacing references.
- Before deleting a file:
  - Search for imports/references across the repo.
  - Confirm it’s not mentioned in `.kit` files, `extension.toml`, or the Do-Not-Delete inventory.
  - Run a build after removal to verify no missing deps.
- Keep viewer and streamer `.kit` dependency lists identical.

## Validation Checklist (before shipping changes)
- [ ] Required extensions exist in `extscache` (see Dependencies).
- [ ] Viewer and streamer `.kit` dependencies match exactly.
- [ ] Player prim has all required USD Physics APIs and collision.
- [ ] Timeline plays (Composer) or PhysX stepping is active (streaming).
- [ ] Start/stop physics via web UI works end-to-end.
- [ ] No regressions in ground collision; character is stable.

---

Maintain this summary whenever architecture or critical file locations change. Use `PHYSICS_IMPLEMENTATION_LOG.md` to record iterative steps, experiments, and results.
