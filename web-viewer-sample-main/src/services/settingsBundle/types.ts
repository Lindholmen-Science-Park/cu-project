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
    /** Raw `goteverse.cu.bookmarks.v1` document when included */
    bookmarks?: unknown;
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
    language: string;
    world: SettingsBundleWorldV1;
};
