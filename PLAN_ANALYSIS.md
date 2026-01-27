# Plan Analysis: Split Services Into Extensions (v2)

## Executive Summary

After analyzing the current codebase (`(legacy monolith)`) and comparing it to the plan, I've identified several critical areas that need attention:

1. **✅ Plan correctly identifies core lifecycle** - The plan accurately identifies that the extension owns critical app lifecycle
2. **⚠️ Missing state management details** - The plan doesn't explicitly cover all state reset scenarios
3. **⚠️ Movement update loop location unclear** - The plan mentions movement loop but doesn't specify where `_on_update` lives
4. **⚠️ Scene switching state reset** - Plan doesn't detail how scene switching resets state across extensions
5. **⚠️ Extension loading order dependencies** - Plan mentions dependencies but doesn't specify TOML dependency chains
6. **⚠️ Viewport safety timing** - Plan says "optional" but doesn't specify when it should be enabled relative to other extensions

## Detailed Analysis

### 1. Core Lifecycle Management ✅

**Current Implementation:**
- `extension.py` contains the full lifecycle:
  - Stage watcher setup (`_setup_stage_watcher`)
  - Stage event handling (`_on_stage_event`) - OPENED, ASSETS_LOADED, CLOSED
  - Initialization sequence (`_initialize_after_loading`)
  - Timeline start with retry logic
  - PhysX/CCT setup (`_setup_physx_character_controller`)
  - Movement update loop (`_on_update`, `_on_movement_update`)

**Plan Coverage:**
- ✅ Correctly identifies stage readiness gating (OPENED + ASSETS_LOADED + timeline started + initialized)
- ✅ Correctly identifies timeline/physics start timing
- ✅ Correctly identifies PlayerCharacter discovery/creation and PhysX CCT activation
- ✅ Mentions deferred UI requests (sky control queue)

**Gap:** Plan doesn't explicitly mention:
- The 60-frame wait for Hydra/instancers (line 747-748 in extension.py)
- The 120-frame wait for instanced geometry (line 914 in extension.py)
- Timeline verification retry logic (`_verify_timeline_retry`)
- The delayed stage check (`_check_stage_after_delay`) for race conditions

### 2. Player/CCT Setup ✅

**Current Implementation:**
- `_setup_physx_character_controller()` (line 1692)
- `_try_setup_nvidia_controls()` (line 1797)
- PlayerCharacter discovery across multiple paths
- Spawn point search (`_find_player_spawn_point`)
- PlayerCharacter creation from reference (`_create_player_character_from_reference`)
- CCT activation via `omni.physxcct.scripts.utils`
- Camera binding with retry logic (`_retry_bind_viewport_camera`)
- Spawn rotation reapply after CCT init (`_apply_rotation_after_cct_init`)
- Deferred CCT position sync (`_sync_cct_position_async`)

**Plan Coverage:**
- ✅ Correctly identifies PlayerCharacter discovery
- ✅ Correctly identifies spawnpoint search + PlayerCharacter reference creation
- ✅ Correctly identifies CCT activation steps
- ✅ Mentions camera binding
- ✅ Mentions spawn rotation reapply

**Gap:** Plan doesn't mention:
- The retry logic for camera binding (180 frames max)
- The deferred position sync (3 frames wait)
- The CharacterController instance storage for jump functionality
- The `setup_controls()` call requirement for jump to work

### 3. Movement Update Loop ⚠️

**Current Implementation:**
- `_on_update()` (line 2084) - per-frame update handler
  - Timeline retry logic
  - Movement controller update (`self._movement_controller.update(dt)`)
  - Viewport camera binding verification
  - Jump input reset
- `_on_movement_update()` (line 2217) - movement callback
  - Drives CCT via `_drive_cct_move_with_local_input()`
- `_drive_cct_move_with_local_input()` (line 2410) - actual CCT movement

**Plan Coverage:**
- ✅ Mentions "per-frame update loop" and `ModernMovementController` wiring
- ✅ Mentions movement update loop should be in PlayerCore

**Gap:** Plan doesn't specify:
- That `_on_update` is the frame update subscription handler
- The timeline verification logic that runs in `_on_update`
- The viewport camera binding verification loop
- Jump input reset logic

**Recommendation:** Plan should explicitly state:
- `_on_update` subscription handler lives in PlayerCore
- Movement controller update is called from `_on_update`
- Timeline verification/retry logic should be in StageCore (not PlayerCore)

### 4. Stage Readiness & State Management ⚠️

**Current Implementation:**
- `stage_readiness.py` - central readiness state
  - `mark_opened()`, `mark_assets_loaded()`, `mark_timeline_started()`, `mark_initialized()`
  - `mark_closed()` - resets all flags
  - Settings writes to `/younite/stage/*`
  - Event dispatch: `stageReady`, `stageClosed`
- `extension.py` state flags:
  - `_stage_opened`, `_assets_loaded`, `_timeline_started`
  - `_initialization_in_progress`, `_initialization_complete`
  - `_physx_initialized`, `_nvidia_controls_active`

**Plan Coverage:**
- ✅ Correctly identifies readiness model
- ✅ Mentions dispatch of `stageReady`/`stageClosed`
- ✅ Mentions `/younite/stage/*` settings writes

**Gap:** Plan doesn't mention:
- The dual state tracking (both in `stage_readiness` singleton AND extension flags)
- How state should be coordinated between StageCore and PlayerCore
- The `_initialization_complete` flag used by router for `ui.ready` handling

**Recommendation:** Plan should clarify:
- StageCore owns `stage_readiness` singleton
- PlayerCore reads readiness state but doesn't modify it
- `appReady` event should be dispatched by StageCore only after `playerReady` is received

### 5. Scene Switching State Reset ⚠️

**Current Implementation:**
- `_reset_runtime_state()` (line 227) - resets all extension flags
- `SceneSwitchService.switch_scene()` - stops timeline, resets state, opens new stage
- `LoadingManager._reset_state()` - resets loading manager state
- `stage_readiness.mark_closed()` - resets readiness state

**Plan Coverage:**
- ❌ **MISSING** - Plan doesn't mention scene switching at all
- ❌ **MISSING** - Plan doesn't specify how state reset should work across extensions

**Critical Gap:** When a scene switch happens:
1. Timeline must be stopped
2. All extension state must be reset
3. Stage readiness must be reset
4. PlayerCore must reset CCT state
5. Movement controller must reset rotation state
6. All services must handle stage closure

**Recommendation:** Plan should add:
- Scene switching coordination between StageCore and PlayerCore
- State reset sequence: StageCore resets readiness → PlayerCore resets CCT → Services reset
- How `stageClosed` event triggers cleanup in dependent extensions

### 6. Extension Loading Order & Dependencies ⚠️

**Current Dependencies (extension.toml):**
```toml
[dependencies]
"omni.usd" = {}
"omni.kit.viewport.utility" = {}
"omni.physx" = {}
"omni.physx.bundle" = {}
"omni.physx.cct" = {}
"omni.timeline" = {}
"omni.kit.livestream.app" = {}
"omni.kit.livestream.webrtc" = {}
"omni.hydra.rtx" = {}
"omni.rtx.settings.core" = {}
"omni.anim.navigation.core" = {}
```

**Plan Coverage:**
- ✅ Mentions dependencies for PlayerCore
- ✅ Mentions enabling non-core extensions after `appReady`

**Gap:** Plan doesn't specify:
- TOML dependency chains between new extensions
- Which extensions depend on which core extensions
- How `younite.usd_viewer_setup_extension` should depend on new core extensions

**Recommendation:** Plan should specify:
```
younite.usd_viewer_setup_extension depends on:
  - younite.usd_viewer_stage_core_extension
  - younite.messaging_core_extension

younite.usd_viewer_player_core_extension depends on:
  - younite.usd_viewer_stage_core_extension
  - omni.physx, omni.physx.cct, omni.physx.bundle, omni.timeline

younite.usd_viewer_stage_core_extension depends on:
  - omni.usd, omni.timeline

Feature extensions depend on:
  - younite.usd_viewer_stage_core_extension (for readiness)
  - younite.usd_viewer_player_core_extension (for player API)
  - younite.messaging_core_extension (for events)
```

### 7. Viewport Safety (Manipulator Disabling) ⚠️

**Current Implementation:**
- `_disable_manipulators()` (line 474)
- `_setup_tool_blocker()` (line 535)
- `_setup_selection_clearer()` (line 573)
- Settings writes to disable gizmos, picking, selection

**Plan Coverage:**
- ✅ Mentions `younite.viewport_safety_extension` as optional
- ✅ Says it can be enabled after `appReady`

**Gap:** Plan doesn't specify:
- When viewport safety should be enabled (before or after player ready?)
- Whether it's truly optional or required for streaming apps
- How it interacts with stage readiness

**Recommendation:** Plan should clarify:
- Viewport safety should be enabled early (in StageCore startup) for streaming apps
- It can be optional for non-streaming use cases
- It should run before stage opens to prevent any selection/gizmo activation

### 8. Messaging Bridge & Router ⚠️

**Current Implementation:**
- `IncomingMessageBridge` - observes wrapper events, redispatches semantic events
- `MessagingRouter` - routes semantic events to services
- `message_utils.py` - normalization and outbound event registration

**Plan Coverage:**
- ✅ Correctly identifies bridge as global
- ✅ Mentions moving handlers to per-feature extensions

**Gap:** Plan doesn't specify:
- How the router should be phased out
- Whether there should be a thin router extension during migration
- How feature extensions subscribe to events (direct or via router?)

**Recommendation:** Plan should clarify:
- Phase C: Keep thin `younite.usd_viewer_router_extension` that routes legacy events
- Feature extensions subscribe directly to Events 2.0 semantic events
- Router extension can be removed once all features subscribe directly

### 9. Runtime Configuration ⚠️

**Current Implementation:**
- `runtime_config_service.py`:
  - `enable_optional_extensions()` - enables viewport navigation, streaming input, fog extensions
  - `apply_streaming_input_settings()` - configures WebRTC input forwarding
  - `enable_simulation_loop()` - enables physics simulation
  - `configure_runtime()` - one-call setup

**Plan Coverage:**
- ✅ Mentions `runtime_config_service.py` should move to StageCore
- ✅ Mentions enabling non-core extensions after `appReady`

**Gap:** Plan doesn't specify:
- When runtime config should run (before or after stage opens?)
- Which settings are critical vs optional
- How streaming input settings interact with player input

**Recommendation:** Plan should clarify:
- Runtime config runs in StageCore `on_startup()` (before stage opens)
- Critical settings: simulation enabled, streaming input
- Optional extensions enabled after `appReady`

### 10. Event Contracts & Picking ⚠️

**Current Implementation:**
- `PickRequestService` handles picking requests
- `RaycastService` performs raycasts
- No explicit `requestId` or `intent` in current picking implementation

**Plan Coverage:**
- ✅ Mentions picking contract with `requestId` and `intent`
- ✅ Mentions picking extension only raycasts, consumers filter by `intent`

**Gap:** Current code doesn't implement the contract described in plan
- Current picking doesn't use `requestId` correlation
- Current picking doesn't use `intent` filtering

**Recommendation:** Plan should specify:
- Picking extension must implement the contract before migration
- Or, implement contract as part of picking extension creation

### 11. NavMesh Baking Hook ⚠️

**Current Implementation:**
- `_on_stage_opened()` (line 262) - navmesh bake hook
- `_bake_navmesh_after_stage_settle()` - async navmesh baking
- `_enforce_navmesh_settings()` - safety settings
- Called from `SceneSwitchService` after stage opens

**Plan Coverage:**
- ❌ **MISSING** - Plan doesn't mention navmesh baking at all

**Gap:** Navmesh baking is a critical feature that needs to be preserved

**Recommendation:** Plan should add:
- Navmesh baking hook should be in StageCore (after stage opens)
- Or, create `younite.navmesh_bake_extension` that listens to `stageReady`

### 12. Geo Data Service POI Loading ⚠️

**Current Implementation:**
- POI data loading in `_initialize_after_loading()` (line 962-1000)
- Loads `example_geo_data.json` from `source/data/geo_layer/`
- Creates POI markers after initialization

**Plan Coverage:**
- ✅ Mentions `geo` → `younite.geo_poi_extension`

**Gap:** Plan doesn't specify when POI data should load (before or after player ready?)

**Recommendation:** Plan should clarify:
- POI data loading should happen in geo extension after `stageReady`
- Or, after `appReady` if POIs need player position

## Critical Missing Elements

### 1. Update Loop Subscription ⚠️

**Current:** `extension.py` line 642:
```python
self._update_subscription = app.get_update_event_stream().create_subscription_to_pop(
    self._on_update, name="Movement Controller Update"
)
```

**Plan:** Doesn't specify where this subscription should live

**Recommendation:** 
- StageCore: Timeline verification/retry logic
- PlayerCore: Movement controller update, CCT movement driving

### 2. Stage Event Subscription ⚠️

**Current:** `extension.py` line 634:
```python
self._stage_subscription = usd_context.get_stage_event_stream().create_subscription_to_pop(
    self._on_stage_event, name="Stage Event Watcher"
)
```

**Plan:** Mentions stage watcher but doesn't specify subscription location

**Recommendation:**
- StageCore should own stage event subscription
- StageCore dispatches `stageReadyForPlayer` event
- PlayerCore listens for `stageReadyForPlayer` to start CCT setup

### 3. Jump Functionality ⚠️

**Current:** `extension.py` has `jump()` method that uses CharacterController

**Plan:** Mentions jump wiring but doesn't detail implementation

**Recommendation:**
- Jump should be in PlayerCore
- CharacterController instance should be stored in PlayerCore
- Jump input reset logic should be in PlayerCore `_on_update`

### 4. Movement Speed Control ⚠️

**Current:** `set_movement_speed()` method in extension (line 2236)

**Plan:** Doesn't mention movement speed control

**Recommendation:**
- Movement speed control should be in PlayerCore
- Exposed via API for other extensions to call

## Recommended Plan Updates

### 1. Add Scene Switching Section

```markdown
## Scene Switching Coordination

When a scene switch occurs:
1. StageCore receives `switchScene` event (or via SceneSwitchService)
2. StageCore stops timeline and dispatches `stageClosed`
3. StageCore resets `stage_readiness` state
4. PlayerCore listens for `stageClosed` and resets CCT state
5. StageCore opens new stage
6. Normal initialization sequence resumes
```

### 2. Clarify Update Loop Responsibilities

```markdown
## Update Loop Distribution

- **StageCore `_on_update`:**
  - Timeline verification/retry logic
  - Stage readiness checks
  - Non-core extension enablement after `appReady`

- **PlayerCore `_on_update`:**
  - Movement controller update (`movement_controller.update(dt)`)
  - CCT movement driving (`_drive_cct_move_with_local_input`)
  - Jump input reset
  - Viewport camera binding verification
```

### 3. Add Extension Dependency Matrix

```markdown
## Extension Dependencies (extension.toml)

### Core Extensions
- `younite.usd_viewer_stage_core_extension`:
  - depends on: `omni.usd`, `omni.timeline`
  
- `younite.usd_viewer_player_core_extension`:
  - depends on: `younite.usd_viewer_stage_core_extension`, `omni.physx`, `omni.physx.cct`, `omni.physx.bundle`, `omni.timeline`, `omni.kit.viewport.utility`

- `younite.messaging_core_extension`:
  - depends on: `omni.kit.livestream.app` (optional)

- `younite.events_contracts_extension`:
  - no dependencies (pure constants)

### Setup Extension
- `younite.usd_viewer_setup_extension`:
  - depends on: `younite.usd_viewer_stage_core_extension`, `younite.messaging_core_extension`

### Feature Extensions
- All feature extensions depend on:
  - `younite.usd_viewer_stage_core_extension` (for readiness)
  - `younite.messaging_core_extension` (for events)
  - `younite.usd_viewer_player_core_extension` (for player API, if needed)
```

### 4. Add State Reset Sequence

```markdown
## State Reset on Scene Switch

1. **StageCore:**
   - Stop timeline
   - Call `stage_readiness.mark_closed()`
   - Dispatch `stageClosed` event
   - Reset internal flags (`_stage_opened`, `_assets_loaded`, etc.)

2. **PlayerCore:**
   - Listen for `stageClosed` event
   - Reset CCT state (`_nv_cct_interface = None`, etc.)
   - Reset movement controller rotation state
   - Reset player path and camera path

3. **Feature Extensions:**
   - Listen for `stageClosed` event
   - Reset feature-specific state
```

### 5. Clarify Viewport Safety Timing

```markdown
## Viewport Safety Extension

- **For streaming apps:** Enable in StageCore `on_startup()` (before stage opens)
- **For non-streaming apps:** Optional, can be enabled after `appReady`
- **Implementation:** Move `_disable_manipulators()`, `_setup_tool_blocker()`, `_setup_selection_clearer()` to viewport safety extension
```

## Summary

The plan is **mostly correct** but needs these additions:

1. ✅ **Scene switching coordination** - How state resets across extensions
2. ✅ **Update loop distribution** - What runs in StageCore vs PlayerCore `_on_update`
3. ✅ **Extension dependency matrix** - Explicit TOML dependencies
4. ✅ **State reset sequence** - Detailed cleanup order
5. ✅ **Viewport safety timing** - When to enable relative to other extensions
6. ✅ **Navmesh baking hook** - Where it should live
7. ✅ **Jump functionality details** - Implementation location
8. ✅ **Movement speed control** - API location
9. ✅ **Event subscription ownership** - Who subscribes to what events
10. ✅ **Picking contract implementation** - Current code doesn't match plan

The plan correctly identifies the core lifecycle and critical mechanics, but needs more detail on:
- State management across extensions
- Event subscription ownership
- Update loop responsibilities
- Scene switching coordination

