import { CU_DEFAULT_CAMERA_HEIGHT_M } from '../../features/cu/constants';
import { isPersistableCmsEventSelection } from '../../features/streaming/utils/cmsEventCatalog';

export const USER_PREFS_STORAGE_KEY = 'goteverse.cu.userPrefs.v1';
export const USER_PREFS_CHANGED_EVENT = 'goteverse.cu.userPrefs.changed' as const;
export const USER_PREFS_SCHEMA_VERSION = 1 as const;

/** 1m70 tick. The label is the camera height. Same value as `CU_DEFAULT_CAMERA_HEIGHT_M`. */
const DEFAULT_CAMERA_HEIGHT_M = CU_DEFAULT_CAMERA_HEIGHT_M;

/** Older ticks that were below the label (45 cm, then 14 cm). Rewritten to the label. */
const LEGACY_EYE_HEIGHT_M: Readonly<Record<number, number>> = {
    0.55: 1,
    0.75: 1.2,
    0.86: 1,
    0.95: 1.4,
    1.06: 1.2,
    1.25: 1.7,
    1.26: 1.4,
    1.5: 1.95,
    1.56: 1.7,
    1.81: 1.95,
};

const MIN_CAMERA_HEIGHT_M = 0.50;
const MAX_CAMERA_HEIGHT_M = 2.00;

export type CuThemeMode = 'light' | 'dark';

export type CuUserPrefsV1 = {
    v: typeof USER_PREFS_SCHEMA_VERSION;
    theme: CuThemeMode;
    language: string;
    /** True after user confirms onboarding or changes language in Settings. */
    languageEverConfirmed: boolean;
    /** True after saga welcome onboarding is dismissed (phase 2 complete). */
    onboardingCompleted: boolean;
    textSizePct: number;
    environmentSoundEnabled: boolean;
    soundEffectsEnabled: boolean;
    envVolume: number;
    fullScreenNarration: boolean;
    narrateTextByDefault: boolean;
    /** Shared videobook / 360° / spatial-sound caption size (0 small, 1 default, 2 large). */
    captionSizeIndex: 0 | 1 | 2;
    /** Videobook + 360° playback speed (0 slow, 1 normal, 2 fast). */
    playbackSpeedIndex: 0 | 1 | 2;
    /** Shared videobook / 360° / spatial-sound player mute. */
    mediaMuted: boolean;
    /** Shared videobook / 360° / spatial-sound captions enabled. */
    mediaCaptionsOn: boolean;
    /** Videobook chapter-to-chapter continuous playback (settings panel; not 360°/spatial). */
    videobookAutoplayEnabled: boolean;
    /** First-person eye height above player feet (metres). See `cu-camera-height.mdc`. */
    cameraHeight: number;
    /**
     * Quick settings CMS event selection. Present only after the user picks once:
     * `null` = explicit "No event"; string = CMS event id.
     */
    selectedCmsEventId?: string | null;
};

/** How the last CMS event choice was stored in `goteverse.cu.userPrefs.v1`. */
export type CmsEventSelectionPreference =
    | { mode: 'default' }
    | { mode: 'none' }
    | { mode: 'event'; eventId: string };

export const DEFAULT_CU_USER_PREFS: CuUserPrefsV1 = {
    v: USER_PREFS_SCHEMA_VERSION,
    theme: 'light',
    language: 'en',
    languageEverConfirmed: false,
    onboardingCompleted: false,
    textSizePct: 100,
    environmentSoundEnabled: true,
    soundEffectsEnabled: true,
    envVolume: 70,
    fullScreenNarration: false,
    narrateTextByDefault: true,
    captionSizeIndex: 1,
    playbackSpeedIndex: 1,
    mediaMuted: false,
    mediaCaptionsOn: false,
    videobookAutoplayEnabled: true,
    cameraHeight: DEFAULT_CAMERA_HEIGHT_M,
};

function readStorageString(key: string): string | null {
    if (typeof window === 'undefined') return null;
    try {
        return window.localStorage.getItem(key);
    } catch {
        return null;
    }
}

function clampTextSizePct(n: number): number {
    return Math.min(115, Math.max(85, Math.round(n)));
}

function clampEnvVolume(n: number): number {
    return Math.min(100, Math.max(0, Math.round(n)));
}

function clampTriStateIndex(n: number, fallback: 0 | 1 | 2): 0 | 1 | 2 {
    const r = Math.round(n);
    if (r === 0 || r === 1 || r === 2) return r;
    return fallback;
}

function normalizeTheme(raw: string | null | undefined): CuThemeMode {
    return raw === 'dark' ? 'dark' : 'light';
}

function normalizeLanguage(raw: string | null | undefined): string {
    const code = String(raw || 'en').split('-')[0];
    if (code === 'en' || code === 'sv' || code === 'fr' || code === 'es') return code;
    return 'en';
}

function normalizeCameraHeightM(raw: unknown): number {
    if (typeof raw !== 'number' || !Number.isFinite(raw)) return DEFAULT_CAMERA_HEIGHT_M;
    let metres = raw > 10 ? raw * 0.01 : raw;
    metres = Math.round(metres * 100) / 100;
    const migrated = LEGACY_EYE_HEIGHT_M[metres];
    if (migrated != null) metres = migrated;
    if (metres < MIN_CAMERA_HEIGHT_M || metres > MAX_CAMERA_HEIGHT_M) {
        return DEFAULT_CAMERA_HEIGHT_M;
    }
    return metres;
}

function parseUserPrefs(raw: string): CuUserPrefsV1 | null {
    try {
        const parsed = JSON.parse(raw) as Partial<CuUserPrefsV1>;
        if (!parsed || parsed.v !== USER_PREFS_SCHEMA_VERSION) return null;
        return {
            v: USER_PREFS_SCHEMA_VERSION,
            theme: normalizeTheme(parsed.theme),
            language: normalizeLanguage(parsed.language),
            languageEverConfirmed: !!parsed.languageEverConfirmed,
            onboardingCompleted: !!parsed.onboardingCompleted,
            textSizePct: clampTextSizePct(
                typeof parsed.textSizePct === 'number' ? parsed.textSizePct : DEFAULT_CU_USER_PREFS.textSizePct,
            ),
            environmentSoundEnabled:
                typeof parsed.environmentSoundEnabled === 'boolean'
                    ? parsed.environmentSoundEnabled
                    : DEFAULT_CU_USER_PREFS.environmentSoundEnabled,
            soundEffectsEnabled:
                typeof parsed.soundEffectsEnabled === 'boolean'
                    ? parsed.soundEffectsEnabled
                    : DEFAULT_CU_USER_PREFS.soundEffectsEnabled,
            envVolume: clampEnvVolume(
                typeof parsed.envVolume === 'number' ? parsed.envVolume : DEFAULT_CU_USER_PREFS.envVolume,
            ),
            fullScreenNarration:
                typeof parsed.fullScreenNarration === 'boolean'
                    ? parsed.fullScreenNarration
                    : DEFAULT_CU_USER_PREFS.fullScreenNarration,
            narrateTextByDefault:
                typeof parsed.narrateTextByDefault === 'boolean'
                    ? parsed.narrateTextByDefault
                    : DEFAULT_CU_USER_PREFS.narrateTextByDefault,
            captionSizeIndex: clampTriStateIndex(
                typeof parsed.captionSizeIndex === 'number'
                    ? parsed.captionSizeIndex
                    : DEFAULT_CU_USER_PREFS.captionSizeIndex,
                DEFAULT_CU_USER_PREFS.captionSizeIndex,
            ),
            playbackSpeedIndex: clampTriStateIndex(
                typeof parsed.playbackSpeedIndex === 'number'
                    ? parsed.playbackSpeedIndex
                    : DEFAULT_CU_USER_PREFS.playbackSpeedIndex,
                DEFAULT_CU_USER_PREFS.playbackSpeedIndex,
            ),
            mediaMuted:
                typeof parsed.mediaMuted === 'boolean'
                    ? parsed.mediaMuted
                    : DEFAULT_CU_USER_PREFS.mediaMuted,
            mediaCaptionsOn:
                typeof parsed.mediaCaptionsOn === 'boolean'
                    ? parsed.mediaCaptionsOn
                    : DEFAULT_CU_USER_PREFS.mediaCaptionsOn,
            videobookAutoplayEnabled:
                typeof parsed.videobookAutoplayEnabled === 'boolean'
                    ? parsed.videobookAutoplayEnabled
                    : DEFAULT_CU_USER_PREFS.videobookAutoplayEnabled,
            cameraHeight: normalizeCameraHeightM(parsed.cameraHeight),
            ...(Object.prototype.hasOwnProperty.call(parsed, 'selectedCmsEventId')
                ? {
                      selectedCmsEventId:
                          parsed.selectedCmsEventId == null || parsed.selectedCmsEventId === ''
                              ? null
                              : String(parsed.selectedCmsEventId).trim() || null,
                  }
                : {}),
        };
    } catch {
        return null;
    }
}

export function readUserPrefs(): CuUserPrefsV1 {
    if (typeof window === 'undefined') return { ...DEFAULT_CU_USER_PREFS };

    const raw = readStorageString(USER_PREFS_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_CU_USER_PREFS };

    const parsed = parseUserPrefs(raw);
    return parsed ?? { ...DEFAULT_CU_USER_PREFS };
}

export function writeUserPrefs(prefs: CuUserPrefsV1): void {
    if (typeof window === 'undefined') return;
    try {
        window.localStorage.setItem(USER_PREFS_STORAGE_KEY, JSON.stringify(prefs));
    } catch {
        /* quota / private mode */
    }
}

export function readStoredCameraHeightM(): number {
    return readUserPrefs().cameraHeight;
}

export function writeStoredCameraHeightM(cameraHeightM: number): void {
    const cameraHeight = normalizeCameraHeightM(cameraHeightM);
    writeUserPrefs({ ...readUserPrefs(), cameraHeight });
}

/** Read CMS event preference from raw storage (`default` = first visit, key absent). */
export function readCmsEventSelectionPreference(cmsEvents?: unknown): CmsEventSelectionPreference {
    const raw = readStorageString(USER_PREFS_STORAGE_KEY);
    if (!raw) return { mode: 'default' };
    try {
        const parsed = JSON.parse(raw) as Partial<CuUserPrefsV1>;
        if (!parsed || parsed.v !== USER_PREFS_SCHEMA_VERSION) return { mode: 'default' };
        if (!Object.prototype.hasOwnProperty.call(parsed, 'selectedCmsEventId')) {
            return { mode: 'default' };
        }
        const eventId = parsed.selectedCmsEventId;
        if (eventId == null || eventId === '') return { mode: 'none' };
        const trimmed = String(eventId).trim();
        if (cmsEvents !== undefined && !isPersistableCmsEventSelection(trimmed, cmsEvents)) {
            clearPersistedCmsEventSelection();
            return { mode: 'default' };
        }
        return { mode: 'event', eventId: trimmed };
    } catch {
        return { mode: 'default' };
    }
}

/** Drop stored CMS event choice (revert to venue default on next restore). */
export function clearPersistedCmsEventSelection(): void {
    const prefs = readUserPrefs();
    if (!Object.prototype.hasOwnProperty.call(prefs, 'selectedCmsEventId')) {
        return;
    }
    const next = { ...prefs };
    delete next.selectedCmsEventId;
    writeUserPrefs(next);
}

/** Persist Quick settings event choice (`null` = explicit no event). Skips disabled CMS test events. */
export function writeCmsEventSelectionPreference(
    cmsEventId: string | null,
    cmsEvents?: unknown,
    options?: { persist?: boolean },
): void {
    if (options?.persist === false) {
        return;
    }
    const id = cmsEventId == null || cmsEventId === '' ? null : String(cmsEventId).trim();
    if (id && cmsEvents !== undefined && !isPersistableCmsEventSelection(id, cmsEvents)) {
        return;
    }
    writeUserPrefs({
        ...readUserPrefs(),
        selectedCmsEventId: id,
    });
}
