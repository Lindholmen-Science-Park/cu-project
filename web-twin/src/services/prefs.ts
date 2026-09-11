export const USER_PREFS_STORAGE_KEY = 'goteverse.cu.userPrefs.v1';
export const USER_PREFS_SCHEMA_VERSION = 1 as const;

export type CuThemeMode = 'light' | 'dark';

/** CU chrome fields Web Twin reads in the UI. Extra CU keys stay in the same blob. */
export type WebTwinPrefs = {
  v: typeof USER_PREFS_SCHEMA_VERSION;
  theme: CuThemeMode;
  language: string;
  languageEverConfirmed: boolean;
  textSizePct: number;
  selectedCmsEventId: string | null;
};

/** Full CU prefs blob — used so share export/import round-trips CU fields. */
export type CuUserPrefsV1 = {
  v: typeof USER_PREFS_SCHEMA_VERSION;
  theme: CuThemeMode;
  language: string;
  languageEverConfirmed: boolean;
  onboardingCompleted: boolean;
  textSizePct: number;
  environmentSoundEnabled: boolean;
  soundEffectsEnabled: boolean;
  envVolume: number;
  fullScreenNarration: boolean;
  narrateTextByDefault: boolean;
  captionSizeIndex: 0 | 1 | 2;
  playbackSpeedIndex: 0 | 1 | 2;
  mediaMuted: boolean;
  mediaCaptionsOn: boolean;
  videobookAutoplayEnabled: boolean;
  cameraHeight: number;
  selectedCmsEventId?: string | null;
};

export const DEFAULT_WEB_TWIN_PREFS: WebTwinPrefs = {
  v: USER_PREFS_SCHEMA_VERSION,
  theme: 'light',
  language: 'en',
  languageEverConfirmed: false,
  textSizePct: 100,
  selectedCmsEventId: null,
};

export const DEFAULT_CU_USER_PREFS: CuUserPrefsV1 = {
  v: USER_PREFS_SCHEMA_VERSION,
  theme: 'light',
  language: 'en',
  languageEverConfirmed: false,
  onboardingCompleted: false,
  textSizePct: 100,
  environmentSoundEnabled: true,
  soundEffectsEnabled: true,
  envVolume: 70,
  fullScreenNarration: false,
  narrateTextByDefault: true,
  captionSizeIndex: 1,
  playbackSpeedIndex: 1,
  mediaMuted: false,
  mediaCaptionsOn: false,
  videobookAutoplayEnabled: true,
  cameraHeight: 125,
};

function readStorageString(key: string): string | null {
  if (typeof window === 'undefined') return null;
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorageString(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Private mode / quota — prefs stay in-memory only.
  }
}

function readRawBlob(): Record<string, unknown> {
  const raw = readStorageString(USER_PREFS_STORAGE_KEY);
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw) as unknown;
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : {};
  } catch {
    return {};
  }
}

export function applyPrefsToDom(prefs: Pick<WebTwinPrefs, 'theme' | 'textSizePct'>): void {
  if (typeof document === 'undefined') return;
  document.documentElement.setAttribute('data-theme', prefs.theme);
  document.documentElement.style.setProperty('--cu-app-font-scale', String(prefs.textSizePct / 100));
}

function isTheme(value: unknown): value is CuThemeMode {
  return value === 'light' || value === 'dark';
}

function parseSelectedEventId(value: unknown): string | null {
  if (value == null) return null;
  const id = String(value).trim();
  return id ? id : null;
}

function clampTextSizePct(n: number): number {
  return Math.min(115, Math.max(85, Math.round(n)));
}

function clampEnvVolume(n: number): number {
  return Math.min(100, Math.max(0, Math.round(n)));
}

function clampTriStateIndex(n: number, fallback: 0 | 1 | 2): 0 | 1 | 2 {
  const r = Math.round(n);
  if (r === 0 || r === 1 || r === 2) return r;
  return fallback;
}

function chromeFromCu(prefs: CuUserPrefsV1): WebTwinPrefs {
  return {
    v: USER_PREFS_SCHEMA_VERSION,
    theme: prefs.theme,
    language: prefs.language,
    languageEverConfirmed: prefs.languageEverConfirmed,
    textSizePct: prefs.textSizePct,
    selectedCmsEventId: Object.prototype.hasOwnProperty.call(prefs, 'selectedCmsEventId')
      ? parseSelectedEventId(prefs.selectedCmsEventId)
      : DEFAULT_WEB_TWIN_PREFS.selectedCmsEventId,
  };
}

export function parseCuUserPrefs(raw: Record<string, unknown>): CuUserPrefsV1 {
  return {
    v: USER_PREFS_SCHEMA_VERSION,
    theme: isTheme(raw.theme) ? raw.theme : DEFAULT_CU_USER_PREFS.theme,
    language: typeof raw.language === 'string' ? raw.language : DEFAULT_CU_USER_PREFS.language,
    languageEverConfirmed: raw.languageEverConfirmed === true,
    onboardingCompleted: raw.onboardingCompleted === true,
    textSizePct:
      typeof raw.textSizePct === 'number' && Number.isFinite(raw.textSizePct)
        ? clampTextSizePct(raw.textSizePct)
        : DEFAULT_CU_USER_PREFS.textSizePct,
    environmentSoundEnabled:
      typeof raw.environmentSoundEnabled === 'boolean'
        ? raw.environmentSoundEnabled
        : DEFAULT_CU_USER_PREFS.environmentSoundEnabled,
    soundEffectsEnabled:
      typeof raw.soundEffectsEnabled === 'boolean'
        ? raw.soundEffectsEnabled
        : DEFAULT_CU_USER_PREFS.soundEffectsEnabled,
    envVolume:
      typeof raw.envVolume === 'number' && Number.isFinite(raw.envVolume)
        ? clampEnvVolume(raw.envVolume)
        : DEFAULT_CU_USER_PREFS.envVolume,
    fullScreenNarration:
      typeof raw.fullScreenNarration === 'boolean'
        ? raw.fullScreenNarration
        : DEFAULT_CU_USER_PREFS.fullScreenNarration,
    narrateTextByDefault:
      typeof raw.narrateTextByDefault === 'boolean'
        ? raw.narrateTextByDefault
        : DEFAULT_CU_USER_PREFS.narrateTextByDefault,
    captionSizeIndex: clampTriStateIndex(
      typeof raw.captionSizeIndex === 'number' ? raw.captionSizeIndex : DEFAULT_CU_USER_PREFS.captionSizeIndex,
      DEFAULT_CU_USER_PREFS.captionSizeIndex,
    ),
    playbackSpeedIndex: clampTriStateIndex(
      typeof raw.playbackSpeedIndex === 'number' ? raw.playbackSpeedIndex : DEFAULT_CU_USER_PREFS.playbackSpeedIndex,
      DEFAULT_CU_USER_PREFS.playbackSpeedIndex,
    ),
    mediaMuted: typeof raw.mediaMuted === 'boolean' ? raw.mediaMuted : DEFAULT_CU_USER_PREFS.mediaMuted,
    mediaCaptionsOn:
      typeof raw.mediaCaptionsOn === 'boolean' ? raw.mediaCaptionsOn : DEFAULT_CU_USER_PREFS.mediaCaptionsOn,
    videobookAutoplayEnabled:
      typeof raw.videobookAutoplayEnabled === 'boolean'
        ? raw.videobookAutoplayEnabled
        : DEFAULT_CU_USER_PREFS.videobookAutoplayEnabled,
    cameraHeight:
      typeof raw.cameraHeight === 'number' && Number.isFinite(raw.cameraHeight)
        ? raw.cameraHeight
        : DEFAULT_CU_USER_PREFS.cameraHeight,
    ...(Object.prototype.hasOwnProperty.call(raw, 'selectedCmsEventId')
      ? { selectedCmsEventId: parseSelectedEventId(raw.selectedCmsEventId) }
      : {}),
  };
}

export function readCuUserPrefs(): CuUserPrefsV1 {
  return parseCuUserPrefs(readRawBlob());
}

export function readPrefs(): WebTwinPrefs {
  return chromeFromCu(readCuUserPrefs());
}

/** Merge Web Twin chrome fields into the shared CU blob without wiping other keys. */
export function writePrefs(next: WebTwinPrefs): void {
  const existing = readRawBlob();
  writeStorageString(
    USER_PREFS_STORAGE_KEY,
    JSON.stringify({
      ...existing,
      v: USER_PREFS_SCHEMA_VERSION,
      theme: next.theme,
      language: next.language,
      languageEverConfirmed: next.languageEverConfirmed,
      textSizePct: next.textSizePct,
      selectedCmsEventId: next.selectedCmsEventId,
    }),
  );
}

export function writeCuUserPrefs(next: CuUserPrefsV1): void {
  const existing = readRawBlob();
  writeStorageString(USER_PREFS_STORAGE_KEY, JSON.stringify({ ...existing, ...next }));
}

export function chromeFromCuPrefs(prefs: CuUserPrefsV1): WebTwinPrefs {
  return chromeFromCu(prefs);
}
