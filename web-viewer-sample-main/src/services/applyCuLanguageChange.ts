import type { i18n as I18nInstance } from 'i18next';
import { SETTINGS_LANGUAGES } from '../features/cu/constants';
import type { SettingsLanguageId } from '../features/cu/types';
import { sendMessage } from '../features/streaming/messaging';
import { aiLanguageFor } from './aiLanguage';
import { readUserPrefs, USER_PREFS_CHANGED_EVENT, writeUserPrefs } from './userPrefs/userPrefsStorage';

/** Map an i18next locale to the settings language id (en/fr/es/sv). */
export function settingsLanguageIdForI18nCode(
    i18nCode: string | undefined | null,
): SettingsLanguageId {
    const base = String(i18nCode || 'en').split('-')[0];
    return SETTINGS_LANGUAGES.find((o) => o.i18nCode === base)?.id ?? 'english';
}

/** Map an AI backend language code (en/sv) to a settings id, when known. */
export function settingsLanguageIdForAiLang(
    aiLang: string | undefined | null,
): SettingsLanguageId | undefined {
    const base = String(aiLang || '').split('-')[0].toLowerCase();
    if (base === 'sv') return 'svenska';
    if (base === 'en') return 'english';
    return undefined;
}

/** Parsed `action_payload` for `proposed_action: switch_language` with explicit from/to. */
export interface LanguageSwitchPayload {
    from: string;
    to: string;
}

/** Returns from/to when both are non-empty; otherwise null (open picker flow). */
export function parseLanguageSwitchPayload(payload: unknown): LanguageSwitchPayload | null {
    if (!payload || typeof payload !== 'object') return null;
    const p = payload as Record<string, unknown>;
    const from = String(p.from ?? '').trim();
    const to = String(p.to ?? '').trim();
    if (!from || !to) return null;
    return { from, to };
}

/** i18next locale for an AI language code (e.g. action_payload.to), with UI fallback. */
export function i18nCodeForAiLang(
    aiLang: string | undefined | null,
    fallbackI18nCode: string,
): string {
    const id = settingsLanguageIdForAiLang(aiLang);
    if (id) {
        return SETTINGS_LANGUAGES.find((o) => o.id === id)?.i18nCode ?? 'en';
    }
    return String(fallbackI18nCode || 'en').split('-')[0] || 'en';
}

/** Switch CU UI language, persist to userPrefs blob, and sync Kit AI request language. */
export function applyCuLanguageChange(
    id: SettingsLanguageId,
    i18n: I18nInstance,
    options?: { confirm?: boolean },
): void {
    const lang = SETTINGS_LANGUAGES.find((o) => o.id === id);
    if (!lang?.i18nCode) return;
    sendMessage('ai.agent.setLanguage', { language: aiLanguageFor(lang.i18nCode) });
    void i18n.changeLanguage(lang.i18nCode);
    const current = readUserPrefs();
    writeUserPrefs({
        ...current,
        language: lang.i18nCode,
        languageEverConfirmed: options?.confirm ? true : current.languageEverConfirmed,
    });
    try {
        window.dispatchEvent(new CustomEvent(USER_PREFS_CHANGED_EVENT));
    } catch {
        /* ignore */
    }
}
