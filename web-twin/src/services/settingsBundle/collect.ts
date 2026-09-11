import { readCuUserPrefs } from '../prefs';
import { SETTINGS_BUNDLE_SCHEMA_VERSION, type SettingsBundleV1 } from './types';

/** Snapshot CU UI prefs for export. No Kit `world`. No bookmarks until Web Twin has CU bookmarks. */
export function collectSettingsBundle(options: {
  language: string;
  selectedCmsEventId?: string | null;
}): SettingsBundleV1 {
  const ui = readCuUserPrefs();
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
    captionSizeIndex: ui.captionSizeIndex,
    playbackSpeedIndex: ui.playbackSpeedIndex,
    mediaMuted: ui.mediaMuted,
    mediaCaptionsOn: ui.mediaCaptionsOn,
    videobookAutoplayEnabled: ui.videobookAutoplayEnabled,
    onboardingCompleted: ui.onboardingCompleted,
  };
  if (options.selectedCmsEventId !== undefined) {
    const raw = options.selectedCmsEventId;
    bundle.selectedCmsEventId = raw == null || raw === '' ? null : String(raw).trim();
  } else if (Object.prototype.hasOwnProperty.call(ui, 'selectedCmsEventId')) {
    bundle.selectedCmsEventId = ui.selectedCmsEventId ?? null;
  }
  return bundle;
}
