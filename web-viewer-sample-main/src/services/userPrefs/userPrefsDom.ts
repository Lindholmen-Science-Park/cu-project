import type { CuUserPrefsV1 } from './userPrefsStorage';

export function applyUserPrefsToDom(prefs: Pick<CuUserPrefsV1, 'theme' | 'textSizePct'>): void {
    if (typeof document === 'undefined') return;
    document.documentElement.setAttribute('data-theme', prefs.theme);
    document.documentElement.style.setProperty('--cu-app-font-scale', String(prefs.textSizePct / 100));
}
