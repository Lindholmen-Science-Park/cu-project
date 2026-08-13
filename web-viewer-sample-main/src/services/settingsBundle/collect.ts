import { loadBookmarks } from '../../features/cu/bookmarks/bookmarkStorage';
import {
    BOOKMARK_STORAGE_VERSION,
    type BookmarkStorageFile,
} from '../../features/cu/bookmarks/bookmarkTypes';
import { readUserPrefs } from '../userPrefs/userPrefsStorage';
import type { CollectSettingsBundleOptions, SettingsBundleV1 } from './types';
import { SETTINGS_BUNDLE_SCHEMA_VERSION } from './types';

function buildBookmarksSharePayload(): BookmarkStorageFile | undefined {
    const bookmarks = loadBookmarks();
    if (bookmarks.length === 0) return undefined;
    return {
        version: BOOKMARK_STORAGE_VERSION,
        bookmarks: [...bookmarks],
    };
}

export function collectSettingsBundle(options: CollectSettingsBundleOptions): SettingsBundleV1 {
    const includeSettings = options.includeSettings !== false;
    const bundle: SettingsBundleV1 = {
        v: SETTINGS_BUNDLE_SCHEMA_VERSION,
    };
    if (includeSettings) {
        const ui = options.uiPrefs ?? readUserPrefs();
        bundle.language = options.language || ui.language;
        bundle.theme = ui.theme;
        bundle.textSizePct = ui.textSizePct;
        bundle.fullScreenNarration = ui.fullScreenNarration;
        bundle.narrateTextByDefault = ui.narrateTextByDefault;
        bundle.environmentSoundEnabled = ui.environmentSoundEnabled;
        bundle.soundEffectsEnabled = ui.soundEffectsEnabled;
        bundle.envVolume = ui.envVolume;
        bundle.captionSizeIndex = ui.captionSizeIndex;
        bundle.playbackSpeedIndex = ui.playbackSpeedIndex;
        bundle.mediaMuted = ui.mediaMuted;
        bundle.mediaCaptionsOn = ui.mediaCaptionsOn;
        bundle.videobookAutoplayEnabled = ui.videobookAutoplayEnabled;
        bundle.onboardingCompleted = ui.onboardingCompleted;
        if (options.selectedCmsEventId !== undefined) {
            const raw = options.selectedCmsEventId;
            bundle.selectedCmsEventId = raw == null || raw === '' ? null : String(raw).trim();
        }
        bundle.world = options.world;
    }
    if (options.includeBookmarks) {
        const bookmarks = buildBookmarksSharePayload();
        if (bookmarks != null) bundle.bookmarks = bookmarks;
    }
    return bundle;
}
