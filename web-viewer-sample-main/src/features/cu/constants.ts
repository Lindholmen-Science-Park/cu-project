import { readThemeForEarlyPaint } from '../../services/userPrefs/userPrefsStorage';
import { CUControlsSearchChipIntent, SettingsLanguageId } from './types';
import searchChipSeatPng from './search-suggestion-icons/search-chip-seat.png';
import searchChipToiletPng from './search-suggestion-icons/search-chip-toilet.png';
import searchChipQuietPng from './search-suggestion-icons/search-chip-quiet.png';

/** POI bookmarks — written by CU bookmarks feature (`{ version, bookmarks }`). */
export const CU_BOOKMARKS_STORAGE_KEY = 'goteverse.cu.bookmarks.v1';

/** URL query key for anonymous AWS share links. */
export const SETTINGS_SHARE_QUERY_PARAM = 'share';
export const MINUTES_PER_DAY = 24 * 60;
export const DEFAULT_TIME_OF_DAY_MINUTES = 12 * 60;
export const CU_SLIDER_MIN_MINUTES = 8 * 60;   // 08:00
export const CU_SLIDER_MAX_MINUTES = 24 * 60;   // 00:00 (midnight)

/** i18n keys for time-of-day tick labels under the slider (Quick vs Settings → 3D world). */
export const CU_TIME_OF_DAY_TICK_KEYS_QUICK = [
    'people.timeTick08',
    'people.timeTick12',
    'people.timeTick16',
    'people.timeTick19',
    'people.timeTick00',
] as const;

export const CU_TIME_OF_DAY_TICK_KEYS_WORLD3D = [
    'settings.timeOfDay0800',
    'settings.timeOfDay1200',
    'settings.timeOfDay1600',
    'settings.timeOfDay1900',
    'settings.timeOfDay0000',
] as const;

/**
 * Five discrete character heights shown in Quick settings and 3D world settings.
 * Values sent to Kit are eye height (metres) above the player origin (feet on nav floor).
 * Offset calibrated to 1.68 m Saga: 1m70 tick → 1.25 m eyes.
 */
export const CU_CAMERA_CHARACTER_TO_EYE_OFFSET_M = 0.45;

const CU_CAMERA_HEIGHT_LABELS_M = [1.00, 1.20, 1.40, 1.70, 1.95] as const;

export const CU_CAMERA_HEIGHT_STEPS = [
    { labelKey: 'settings.cameraHeightTick1m', cameraHeight: CU_CAMERA_HEIGHT_LABELS_M[0] - CU_CAMERA_CHARACTER_TO_EYE_OFFSET_M },
    { labelKey: 'settings.cameraHeightTick1m20', cameraHeight: CU_CAMERA_HEIGHT_LABELS_M[1] - CU_CAMERA_CHARACTER_TO_EYE_OFFSET_M },
    { labelKey: 'settings.cameraHeightTick1m40', cameraHeight: CU_CAMERA_HEIGHT_LABELS_M[2] - CU_CAMERA_CHARACTER_TO_EYE_OFFSET_M },
    { labelKey: 'settings.cameraHeightTick1m70', cameraHeight: CU_CAMERA_HEIGHT_LABELS_M[3] - CU_CAMERA_CHARACTER_TO_EYE_OFFSET_M },
    { labelKey: 'settings.cameraHeightTick1m95', cameraHeight: CU_CAMERA_HEIGHT_LABELS_M[4] - CU_CAMERA_CHARACTER_TO_EYE_OFFSET_M },
] as const;

/** Default first-person eye height — 1m70 step, matches 1.68 m Saga at spawn. */
export const CU_DEFAULT_CAMERA_HEIGHT_M = CU_CAMERA_HEIGHT_STEPS[3].cameraHeight;

/** Leftover centimetre payloads (``> 10``) are converted to metres. */
export function cameraHeightToM(raw: number): number {
    if (!Number.isFinite(raw)) return CU_DEFAULT_CAMERA_HEIGHT_M;
    return raw > 10 ? raw * 0.01 : raw;
}

export function nearestCameraHeightStepIndex(cameraHeightM: number): number {
    const heightM = cameraHeightToM(cameraHeightM);
    return CU_CAMERA_HEIGHT_STEPS.reduce(
        (best, step, i) =>
            Math.abs(step.cameraHeight - heightM) <
            Math.abs(CU_CAMERA_HEIGHT_STEPS[best].cameraHeight - heightM)
                ? i
                : best,
        0,
    );
}

export const SEARCH_CHIP_FIND_SEAT = 'search.findSeat';
export const SEARCH_CHIP_FIND_TOILET = 'search.findToilet';
export const SEARCH_CHIP_FIND_QUIET = 'search.findQuietArea';

export const SEARCH_SUGGESTION_CHIPS: ReadonlyArray<{
    labelKey: string;
    intent: CUControlsSearchChipIntent;
    icon: string;
    comingSoon?: boolean;
}> = [
    { labelKey: SEARCH_CHIP_FIND_SEAT, intent: 'seat', icon: searchChipSeatPng },
    { labelKey: SEARCH_CHIP_FIND_TOILET, intent: 'restroom', icon: searchChipToiletPng },
    { labelKey: SEARCH_CHIP_FIND_QUIET, intent: 'quiet', icon: searchChipQuietPng },
];

export const SETTINGS_LANGUAGES: ReadonlyArray<{
    id: SettingsLanguageId;
    label: string;
    code: string;
    i18nCode?: string;
}> = [
    { id: 'english', label: 'English', code: 'EN', i18nCode: 'en' },
    { id: 'french', label: 'Français', code: 'FR', i18nCode: 'fr' },
    { id: 'castellano', label: 'Español', code: 'ES', i18nCode: 'es' },
    { id: 'svenska', label: 'Svenska', code: 'SV', i18nCode: 'sv' },
];

export function formatClockFromMinutes(totalMinutes: number): string {
    const m = Math.max(0, Math.min(MINUTES_PER_DAY - 1, Math.round(totalMinutes)));
    const h = Math.floor(m / 60);
    const min = m % 60;
    return `${String(h).padStart(2, '0')}:${String(min).padStart(2, '0')}`;
}

/** e.g. 12h00 — used for time-of-day slider ARIA and Figma-style tick labels */
export function formatTimeOfDayLabelHh(totalMinutes: number): string {
    const m = Math.max(0, Math.min(MINUTES_PER_DAY - 1, Math.round(totalMinutes)));
    const h = Math.floor(m / 60);
    return `${String(h).padStart(2, '0')}h00`;
}

export function getInitialLightMode(): boolean {
    if (typeof window === 'undefined') return true;
    return readThemeForEarlyPaint() === 'light';
}

export function settingsLanguageLabel(id: SettingsLanguageId): string {
    return SETTINGS_LANGUAGES.find((o) => o.id === id)?.label ?? SETTINGS_LANGUAGES[0].label;
}

export function settingsLanguageCode(id: SettingsLanguageId): string {
    return SETTINGS_LANGUAGES.find((o) => o.id === id)?.code ?? SETTINGS_LANGUAGES[0].code;
}
