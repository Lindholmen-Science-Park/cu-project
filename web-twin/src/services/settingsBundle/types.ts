export const SETTINGS_BUNDLE_SCHEMA_VERSION = 1 as const;

export type SettingsShareExpiryId = '24h' | '7d' | '30d';

export type SettingsBundleWorldV1 = {
  timeOfDayMinutes?: number;
  cameraHeight?: number;
  navmeshMode?: 'walking' | 'wheelchair';
  peopleVisible?: boolean;
};

/** Same v1 payload as CU (`web-viewer-sample-main` settingsBundle). */
export type SettingsBundleV1 = {
  v: typeof SETTINGS_BUNDLE_SCHEMA_VERSION;
  language?: string;
  theme?: 'light' | 'dark';
  textSizePct?: number;
  fullScreenNarration?: boolean;
  narrateTextByDefault?: boolean;
  environmentSoundEnabled?: boolean;
  soundEffectsEnabled?: boolean;
  envVolume?: number;
  captionSizeIndex?: 0 | 1 | 2;
  playbackSpeedIndex?: 0 | 1 | 2;
  mediaMuted?: boolean;
  mediaCaptionsOn?: boolean;
  videobookAutoplayEnabled?: boolean;
  onboardingCompleted?: boolean;
  selectedCmsEventId?: string | null;
  world?: SettingsBundleWorldV1;
  bookmarks?: unknown;
};
