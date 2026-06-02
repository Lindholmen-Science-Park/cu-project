import type { CollectSettingsBundleOptions, SettingsBundleV1 } from './types';
import { SETTINGS_BUNDLE_SCHEMA_VERSION } from './types';
import { readBookmarksFromStorage, readUiPrefsFromStorage } from './storage';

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
    };
    if (options.includeBookmarks) {
        const bookmarks = readBookmarksFromStorage();
        if (bookmarks != null) bundle.bookmarks = bookmarks;
    }
    return bundle;
}
