import i18n from '../../i18n';
import { aiLanguageFor } from '../aiLanguage';
import { sendMessage } from '../../features/streaming/messaging';
import {
    CU_SETTINGS_ENVIRONMENT_SOUND_ENABLED_KEY,
    CU_SETTINGS_ENV_VOLUME_KEY,
    CU_SETTINGS_FULLSCREEN_NARRATION_KEY,
    CU_SETTINGS_LANGUAGE_KEY,
    CU_SETTINGS_NARRATE_DEFAULT_KEY,
    CU_SETTINGS_SOUND_EFFECTS_ENABLED_KEY,
    CU_SETTINGS_TEXT_SIZE_KEY,
    DEFAULT_TIME_OF_DAY_MINUTES,
    THEME_STORAGE_KEY,
} from '../../features/cu/constants';
import { BOOKMARKS_CHANGED_EVENT, type BookmarkStorageFile } from '../../features/cu/bookmarks/bookmarkTypes';
import { mergeImportedBookmarks } from './bookmarksImport';
import type { SettingsBundleV1, SettingsBundleWorldV1 } from './types';
import { writeStorageString } from './storage';

function isBookmarkStorageFile(value: unknown): value is BookmarkStorageFile {
    return (
        value != null &&
        typeof value === 'object' &&
        Array.isArray((value as BookmarkStorageFile).bookmarks)
    );
}

/** Kit / CU factory defaults for a fresh session (matches `world_state_sync_service._DEFAULTS` + SettingsPanel). */
export const APP_DEFAULT_WORLD_V1: SettingsBundleWorldV1 = {
    timeOfDayMinutes: DEFAULT_TIME_OF_DAY_MINUTES,
    cameraHeight: 155,
    navmeshMode: 'walking',
    peopleVisible: false,
    poiMarkersVisible: false,
};

/** Restore browser UI prefs to a clean first-launch baseline (ignores shared link payload). */
export function resetCuUiPrefsToAppDefaults(): void {
    writeStorageString(THEME_STORAGE_KEY, 'light');
    writeStorageString(CU_SETTINGS_TEXT_SIZE_KEY, '100');
    writeStorageString(CU_SETTINGS_FULLSCREEN_NARRATION_KEY, 'false');
    writeStorageString(CU_SETTINGS_NARRATE_DEFAULT_KEY, 'true');
    writeStorageString(CU_SETTINGS_ENVIRONMENT_SOUND_ENABLED_KEY, 'true');
    writeStorageString(CU_SETTINGS_SOUND_EFFECTS_ENABLED_KEY, 'true');
    writeStorageString(CU_SETTINGS_ENV_VOLUME_KEY, '70');
    try {
        window.localStorage.removeItem(CU_SETTINGS_LANGUAGE_KEY);
    } catch {
        /* ignore */
    }
    if (typeof document !== 'undefined') {
        document.documentElement.setAttribute('data-theme', 'light');
        document.documentElement.style.setProperty('--cu-app-font-scale', '1');
    }
    void i18n.changeLanguage('en');
    try {
        sendMessage('ai.agent.setLanguage', { language: aiLanguageFor('en') });
    } catch {
        /* stream not ready */
    }
}

export function applyUiPrefsFromBundle(bundle: SettingsBundleV1): void {
    if (bundle.theme != null) {
        writeStorageString(THEME_STORAGE_KEY, bundle.theme);
        if (typeof document !== 'undefined') {
            document.documentElement.setAttribute('data-theme', bundle.theme);
        }
    }
    if (bundle.language) {
        writeStorageString(CU_SETTINGS_LANGUAGE_KEY, bundle.language);
        void i18n.changeLanguage(bundle.language);
        try {
            sendMessage('ai.agent.setLanguage', { language: aiLanguageFor(bundle.language) });
        } catch {
            /* stream not ready */
        }
    }
    if (bundle.textSizePct != null) {
        const pct = Math.min(115, Math.max(85, bundle.textSizePct));
        writeStorageString(CU_SETTINGS_TEXT_SIZE_KEY, String(pct));
        if (typeof document !== 'undefined') {
            document.documentElement.style.setProperty('--cu-app-font-scale', String(pct / 100));
        }
    }
    if (bundle.fullScreenNarration != null) {
        writeStorageString(CU_SETTINGS_FULLSCREEN_NARRATION_KEY, String(bundle.fullScreenNarration));
    }
    if (bundle.narrateTextByDefault != null) {
        writeStorageString(CU_SETTINGS_NARRATE_DEFAULT_KEY, String(bundle.narrateTextByDefault));
    }
    if (bundle.environmentSoundEnabled != null) {
        writeStorageString(CU_SETTINGS_ENVIRONMENT_SOUND_ENABLED_KEY, String(bundle.environmentSoundEnabled));
    }
    if (bundle.soundEffectsEnabled != null) {
        writeStorageString(CU_SETTINGS_SOUND_EFFECTS_ENABLED_KEY, String(bundle.soundEffectsEnabled));
    }
    if (bundle.envVolume != null) {
        writeStorageString(CU_SETTINGS_ENV_VOLUME_KEY, String(Math.min(100, Math.max(0, bundle.envVolume))));
    }
    if (bundle.bookmarks != null && isBookmarkStorageFile(bundle.bookmarks)) {
        mergeImportedBookmarks(bundle.bookmarks);
        window.dispatchEvent(new CustomEvent(BOOKMARKS_CHANGED_EVENT));
    }
}

export type ApplyWorldHandlers = {
    applyTimeOfDay: (mins: number) => void;
    handleCameraHeightChange: (heightCm: number) => void;
    handleNavmeshModeChange: (mode: 'walking' | 'wheelchair') => void;
    handlePeopleToggle: () => void;
    handlePoiMarkersToggle: () => void;
    peopleVisible: boolean;
    poiMarkersVisible: boolean;
};

export function applyWorldFromBundle(world: SettingsBundleWorldV1, handlers: ApplyWorldHandlers): void {
    if (world.timeOfDayMinutes != null) {
        handlers.applyTimeOfDay(world.timeOfDayMinutes);
    }
    if (world.cameraHeight != null) {
        handlers.handleCameraHeightChange(world.cameraHeight);
    }
    if (world.navmeshMode != null) {
        handlers.handleNavmeshModeChange(world.navmeshMode);
    }
    if (world.peopleVisible != null && world.peopleVisible !== handlers.peopleVisible) {
        handlers.handlePeopleToggle();
    }
    if (world.poiMarkersVisible != null && world.poiMarkersVisible !== handlers.poiMarkersVisible) {
        handlers.handlePoiMarkersToggle();
    }
}

export function applySettingsBundle(bundle: SettingsBundleV1, worldHandlers?: ApplyWorldHandlers): void {
    applyUiPrefsFromBundle(bundle);
    if (bundle.world && worldHandlers) {
        applyWorldFromBundle(bundle.world, worldHandlers);
    }
}
