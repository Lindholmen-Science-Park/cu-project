export const USER_PREFS_STORAGE_KEY = 'goteverse.cu.userPrefs.v1';
export const USER_PREFS_CHANGED_EVENT = 'goteverse.cu.userPrefs.changed' as const;
export const USER_PREFS_SCHEMA_VERSION = 1 as const;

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
};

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

/** Read theme for index.html anti-FOUC (before React). */
export function readThemeForEarlyPaint(): CuThemeMode {
    if (typeof window === 'undefined') return 'light';
    const prefs = readUserPrefs();
    return prefs.theme;
}

export function resetUserPrefsToDefaults(): CuUserPrefsV1 {
    const defaults = { ...DEFAULT_CU_USER_PREFS };
    writeUserPrefs(defaults);
    return defaults;
}
