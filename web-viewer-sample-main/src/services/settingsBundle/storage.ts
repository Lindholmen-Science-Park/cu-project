import {
    CU_BOOKMARKS_STORAGE_KEY,
    CU_SETTINGS_ENVIRONMENT_SOUND_ENABLED_KEY,
    CU_SETTINGS_ENV_VOLUME_KEY,
    CU_SETTINGS_FULLSCREEN_NARRATION_KEY,
    CU_SETTINGS_LANGUAGE_KEY,
    CU_SETTINGS_NARRATE_DEFAULT_KEY,
    CU_SETTINGS_SOUND_EFFECTS_ENABLED_KEY,
    CU_SETTINGS_TEXT_SIZE_KEY,
    THEME_STORAGE_KEY,
} from '../../features/cu/constants';

export function readStorageString(key: string): string | null {
    if (typeof window === 'undefined') return null;
    try {
        return window.localStorage.getItem(key);
    } catch {
        return null;
    }
}

export function writeStorageString(key: string, value: string): void {
    if (typeof window === 'undefined') return;
    try {
        window.localStorage.setItem(key, value);
    } catch {
        /* quota / private mode */
    }
}

export function readStorageBool(key: string, fallback: boolean): boolean {
    const s = readStorageString(key);
    if (s === 'true') return true;
    if (s === 'false') return false;
    return fallback;
}

export function readStorageNum(key: string, fallback: number): number {
    const s = readStorageString(key);
    if (s == null) return fallback;
    const n = Number(s);
    return Number.isFinite(n) ? n : fallback;
}

export function readUiPrefsFromStorage() {
    const themeRaw = readStorageString(THEME_STORAGE_KEY);
    return {
        theme: themeRaw === 'dark' ? ('dark' as const) : themeRaw === 'light' ? ('light' as const) : undefined,
        language: readStorageString(CU_SETTINGS_LANGUAGE_KEY) ?? undefined,
        textSizePct: readStorageNum(CU_SETTINGS_TEXT_SIZE_KEY, 100),
        fullScreenNarration: readStorageBool(CU_SETTINGS_FULLSCREEN_NARRATION_KEY, false),
        narrateTextByDefault: readStorageBool(CU_SETTINGS_NARRATE_DEFAULT_KEY, true),
        environmentSoundEnabled: readStorageBool(CU_SETTINGS_ENVIRONMENT_SOUND_ENABLED_KEY, true),
        soundEffectsEnabled: readStorageBool(CU_SETTINGS_SOUND_EFFECTS_ENABLED_KEY, true),
        envVolume: readStorageNum(CU_SETTINGS_ENV_VOLUME_KEY, 70),
    };
}

export function readBookmarksFromStorage(): unknown | undefined {
    const raw = readStorageString(CU_BOOKMARKS_STORAGE_KEY);
    if (!raw) return undefined;
    try {
        return JSON.parse(raw) as unknown;
    } catch {
        return undefined;
    }
}

export function writeBookmarksToStorage(bookmarks: unknown): void {
    writeStorageString(CU_BOOKMARKS_STORAGE_KEY, JSON.stringify(bookmarks));
}

export {
    CU_BOOKMARKS_STORAGE_KEY,
    CU_SETTINGS_LANGUAGE_KEY,
    CU_SETTINGS_TEXT_SIZE_KEY,
    THEME_STORAGE_KEY,
};
