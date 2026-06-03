import { loadBookmarks } from '../../features/cu/bookmarks/bookmarkStorage';
import {
    BOOKMARK_STORAGE_VERSION,
    type BookmarkEntry,
    type BookmarkStorageFile,
} from '../../features/cu/bookmarks/bookmarkTypes';
import { expiresAtForShareOption } from './expiry';
import type { CollectSettingsBundleOptions, SettingsBundleV1 } from './types';
import { SETTINGS_BUNDLE_SCHEMA_VERSION } from './types';
import { readUiPrefsFromStorage } from './storage';

/** Share links omit JPEG thumbnails so `?cfg=` stays within practical URL limits. */
function bookmarkEntryForShareExport(entry: BookmarkEntry): BookmarkEntry {
    const { thumbnailJpeg: _thumb, ...rest } = entry;
    return rest;
}

function buildBookmarksSharePayload(): BookmarkStorageFile | undefined {
    const bookmarks = loadBookmarks();
    if (bookmarks.length === 0) return undefined;
    return {
        version: BOOKMARK_STORAGE_VERSION,
        bookmarks: bookmarks.map(bookmarkEntryForShareExport),
    };
}

export function collectSettingsBundle(options: CollectSettingsBundleOptions): SettingsBundleV1 {
    const ui = readUiPrefsFromStorage();
    const bundle: SettingsBundleV1 = {
        v: SETTINGS_BUNDLE_SCHEMA_VERSION,
        language: options.language || ui.language,
        theme: ui.theme,
        textSizePct: ui.textSizePct,
        fullScreenNarration: ui.fullScreenNarration,
        narrateTextByDefault: ui.narrateTextByDefault,
        environmentSoundEnabled: ui.environmentSoundEnabled,
        soundEffectsEnabled: ui.soundEffectsEnabled,
        envVolume: ui.envVolume,
        world: options.world,
        expiresAt: expiresAtForShareOption(options.shareExpiry),
    };
    if (options.includeBookmarks) {
        const bookmarks = buildBookmarksSharePayload();
        if (bookmarks != null) bundle.bookmarks = bookmarks;
    }
    return bundle;
}
