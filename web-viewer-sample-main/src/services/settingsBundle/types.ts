import type { BookmarkStorageFile } from '../../features/cu/bookmarks/bookmarkTypes';
import type { SettingsShareExpiryId } from './expiry';

/** Exported / imported CU settings payload (v1). */
export const SETTINGS_BUNDLE_SCHEMA_VERSION = 1 as const;

export type SettingsBundleV1 = {
    v: typeof SETTINGS_BUNDLE_SCHEMA_VERSION;
  /** ISO language code: en | sv | fr | es */
    language?: string;
    theme?: 'light' | 'dark';
    textSizePct?: number;
    fullScreenNarration?: boolean;
    narrateTextByDefault?: boolean;
    environmentSoundEnabled?: boolean;
    soundEffectsEnabled?: boolean;
    envVolume?: number;
    world?: SettingsBundleWorldV1;
    /** `goteverse.cu.bookmarks.v1` document (`version` + `bookmarks[]`) when included */
    bookmarks?: BookmarkStorageFile;
    /** Unix ms — link ignored after this instant (set at export; optional for legacy links). */
    expiresAt?: number;
};

export type SettingsBundleWorldV1 = {
    timeOfDayMinutes?: number;
    cameraHeight?: number;
    navmeshMode?: 'walking' | 'wheelchair';
    peopleVisible?: boolean;
    poiMarkersVisible?: boolean;
};

export type CollectSettingsBundleOptions = {
    includeBookmarks?: boolean;
    /** When false, only bookmarks (if requested) and expiry are exported. Defaults to true. */
    includeSettings?: boolean;
    language: string;
    world: SettingsBundleWorldV1;
    shareExpiry: SettingsShareExpiryId;
};
