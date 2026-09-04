/** USD spawn prim leaf name — runtime child of guide avatar (see `tutorial_spawn_config.py`). */
export const NAV_TOUR_START_SPAWN = 'tutorial_spawnpoint';

/** Walk target — resolved at runtime via Kit ``endpointPath`` (not baked XYZ). */
export const NAV_TOUR_MEET_SPAWN = 'PlayerSpawnPoint_01';
export const NAV_TOUR_MEET_SPAWN_PATH = '/World/PlayerSpawnPoint_01';

export const NAV_TOUR_SAGA_NPC_ID = 'avatar_saga';
export const NAV_TOUR_SAGA_MAP_MARKER_ID = 'map_marker_saga';
export const NAV_TOUR_SAGA_PRIM_PATH = '/World/Saga';
/** Same parenting as overview ``PlayerSpawnPoint_Saga`` — moves with the guide Xform. */
export const NAV_TOUR_START_SPAWN_PATH = `${NAV_TOUR_SAGA_PRIM_PATH}/${NAV_TOUR_START_SPAWN}`;

/** Saga anchor XZ from live `avatars_layer.usda` — fallback when projection not synced yet. */
export const NAV_TOUR_SAGA_ANCHOR_XZ = {
    x: 4206.32616853,
    z: 2158.36268467,
} as const;

export type NavTourStep = 'look' | 'move' | 'interact';

/** Wait after teleport before center picks (camera / player rotation settle). */
export const NAV_TOUR_LOOK_SETTLE_MS = 800;

/** Center-ray pick probe interval while the user sweeps during step 1 (ms). */
export const NAV_TOUR_LOOK_PICK_INTERVAL_MS = 1000;

/** Screen-space radius (fraction of min viewport dim) for Saga pointer near center. */
export const NAV_TOUR_LOOK_CENTER_TOLERANCE = 0.18;

/** After tour exit, ignore proximity/chat dismiss while teleport back to welcome spawn settles. */
export const NAV_TOUR_WELCOME_RETURN_SETTLE_MS = 2500;
