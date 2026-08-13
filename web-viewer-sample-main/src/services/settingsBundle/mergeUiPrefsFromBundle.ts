import type { CuUserPrefsV1 } from '../userPrefs/userPrefsStorage';
import type { SettingsBundleV1 } from './types';

function mergePrefs(current: CuUserPrefsV1, patch: Partial<CuUserPrefsV1>): CuUserPrefsV1 {
    return { ...current, ...patch, v: current.v };
}

function clampTriStateIndex(n: number, fallback: 0 | 1 | 2): 0 | 1 | 2 {
    const r = Math.round(n);
    if (r === 0 || r === 1 || r === 2) return r;
    return fallback;
}

/** Merge optional UI fields from a settings share bundle into current prefs. */
export function mergeUiPrefsFromBundle(current: CuUserPrefsV1, bundle: SettingsBundleV1): CuUserPrefsV1 {
    let next = current;

    if (bundle.theme != null) {
        next = mergePrefs(next, { theme: bundle.theme === 'dark' ? 'dark' : 'light' });
    }
    if (bundle.language) {
        next = mergePrefs(next, { language: bundle.language, languageEverConfirmed: true });
    }
    if (bundle.textSizePct != null) {
        next = mergePrefs(next, {
            textSizePct: Math.min(115, Math.max(85, bundle.textSizePct)),
        });
    }
    if (bundle.fullScreenNarration != null) {
        next = mergePrefs(next, { fullScreenNarration: bundle.fullScreenNarration });
    }
    if (bundle.narrateTextByDefault != null) {
        next = mergePrefs(next, { narrateTextByDefault: bundle.narrateTextByDefault });
    }
    if (bundle.environmentSoundEnabled != null) {
        next = mergePrefs(next, { environmentSoundEnabled: bundle.environmentSoundEnabled });
    }
    if (bundle.soundEffectsEnabled != null) {
        next = mergePrefs(next, { soundEffectsEnabled: bundle.soundEffectsEnabled });
    }
    if (bundle.envVolume != null) {
        next = mergePrefs(next, {
            envVolume: Math.min(100, Math.max(0, bundle.envVolume)),
        });
    }
    if (bundle.captionSizeIndex != null) {
        next = mergePrefs(next, {
            captionSizeIndex: clampTriStateIndex(bundle.captionSizeIndex, next.captionSizeIndex),
        });
    }
    if (bundle.playbackSpeedIndex != null) {
        next = mergePrefs(next, {
            playbackSpeedIndex: clampTriStateIndex(bundle.playbackSpeedIndex, next.playbackSpeedIndex),
        });
    }
    if (bundle.mediaMuted != null) {
        next = mergePrefs(next, { mediaMuted: bundle.mediaMuted });
    }
    if (bundle.mediaCaptionsOn != null) {
        next = mergePrefs(next, { mediaCaptionsOn: bundle.mediaCaptionsOn });
    }
    if (bundle.videobookAutoplayEnabled != null) {
        next = mergePrefs(next, { videobookAutoplayEnabled: bundle.videobookAutoplayEnabled });
    }
    if (bundle.onboardingCompleted != null) {
        next = mergePrefs(next, { onboardingCompleted: !!bundle.onboardingCompleted });
    }
    if (Object.prototype.hasOwnProperty.call(bundle, 'selectedCmsEventId')) {
        const raw = bundle.selectedCmsEventId;
        next = mergePrefs(next, {
            selectedCmsEventId: raw == null || raw === '' ? null : String(raw).trim(),
        });
    }

    return next;
}
