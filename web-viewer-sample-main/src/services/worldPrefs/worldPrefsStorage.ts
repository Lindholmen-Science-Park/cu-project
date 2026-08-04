import { CU_DEFAULT_CAMERA_HEIGHT_CM } from '../../features/cu/constants';

export const WORLD_PREFS_STORAGE_KEY = 'goteverse.cu.worldPrefs.v1';
export const WORLD_PREFS_SCHEMA_VERSION = 1 as const;

export type CuWorldPrefsV1 = {
    v: typeof WORLD_PREFS_SCHEMA_VERSION;
    cameraHeight: number;
};

const MIN_CAMERA_HEIGHT_CM = 50;
const MAX_CAMERA_HEIGHT_CM = 200;

/** Block Kit `worldStateSync` from overwriting React until stored height is pushed. */
let deferCameraHeightWorldSync = true;

function readStorageString(key: string): string | null {
    if (typeof window === 'undefined') return null;
    try {
        return window.localStorage.getItem(key);
    } catch {
        return null;
    }
}

function normalizeCameraHeightCm(raw: unknown): number | null {
    if (typeof raw !== 'number' || !Number.isFinite(raw)) return null;
    const rounded = Math.round(raw);
    if (rounded < MIN_CAMERA_HEIGHT_CM || rounded > MAX_CAMERA_HEIGHT_CM) return null;
    return rounded;
}

function parseWorldPrefs(raw: string): CuWorldPrefsV1 | null {
    try {
        const parsed = JSON.parse(raw) as Partial<CuWorldPrefsV1>;
        if (!parsed || parsed.v !== WORLD_PREFS_SCHEMA_VERSION) return null;
        const cameraHeight = normalizeCameraHeightCm(parsed.cameraHeight);
        if (cameraHeight == null) return null;
        return { v: WORLD_PREFS_SCHEMA_VERSION, cameraHeight };
    } catch {
        return null;
    }
}

export function readStoredCameraHeightCm(): number {
    if (typeof window === 'undefined') return CU_DEFAULT_CAMERA_HEIGHT_CM;

    const raw = readStorageString(WORLD_PREFS_STORAGE_KEY);
    if (!raw) return CU_DEFAULT_CAMERA_HEIGHT_CM;

    const parsed = parseWorldPrefs(raw);
    return parsed?.cameraHeight ?? CU_DEFAULT_CAMERA_HEIGHT_CM;
}

export function writeStoredCameraHeightCm(cameraHeightCm: number): void {
    if (typeof window === 'undefined') return;

    const cameraHeight = normalizeCameraHeightCm(cameraHeightCm);
    if (cameraHeight == null) return;

    const prefs: CuWorldPrefsV1 = {
        v: WORLD_PREFS_SCHEMA_VERSION,
        cameraHeight,
    };

    try {
        window.localStorage.setItem(WORLD_PREFS_STORAGE_KEY, JSON.stringify(prefs));
    } catch {
        /* quota / private mode */
    }
}

export function resetCameraHeightWorldSyncDeferral(): void {
    deferCameraHeightWorldSync = true;
}

export function shouldDeferCameraHeightWorldSync(): boolean {
    return deferCameraHeightWorldSync;
}

export function markCameraHeightWorldSyncApplied(): void {
    deferCameraHeightWorldSync = false;
}
