import type { BookmarkStorageFile } from '../../features/cu/bookmarks/bookmarkTypes';
import type { CuUserPrefsV1 } from '../userPrefs/userPrefsStorage';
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
    /** Videobook / 360° / spatial-sound caption size (0–2). */
    captionSizeIndex?: 0 | 1 | 2;
    /** Videobook / 360° playback speed (0–2). */
    playbackSpeedIndex?: 0 | 1 | 2;
    mediaMuted?: boolean;
    mediaCaptionsOn?: boolean;
    /** Videobook chapter-to-chapter continuous playback. */
    videobookAutoplayEnabled?: boolean;
    /** True after saga welcome onboarding (phase 2) is dismissed. */
    onboardingCompleted?: boolean;
    /** Quick settings CMS event id; `null` = explicit no event. Omitted in older share links. */
    selectedCmsEventId?: string | null;
    world?: SettingsBundleWorldV1;
    /** `goteverse.cu.bookmarks.v1` document (`version` + `bookmarks[]`) when included */
    bookmarks?: BookmarkStorageFile;
};

export type SettingsBundleWorldV1 = {
    timeOfDayMinutes?: number;
    cameraHeight?: number;
    navmeshMode?: 'walking' | 'wheelchair';
    peopleVisible?: boolean;
};

export type CollectSettingsBundleOptions = {
    includeBookmarks?: boolean;
    /** When false, only bookmarks (if requested) and expiry are exported. Defaults to true. */
    includeSettings?: boolean;
    language: string;
    /** Runtime UI prefs; falls back to `goteverse.cu.userPrefs.v1` when omitted. */
    uiPrefs?: CuUserPrefsV1;
    /** Current Quick settings event from Kit world state (`null` = no event). */
    selectedCmsEventId?: string | null;
    world: SettingsBundleWorldV1;
    shareExpiry: SettingsShareExpiryId;
};
