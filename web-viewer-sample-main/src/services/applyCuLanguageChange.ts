import type { i18n as I18nInstance } from 'i18next';
import { CU_SETTINGS_LANGUAGE_KEY, SETTINGS_LANGUAGES } from '../features/cu/constants';
import type { SettingsLanguageId } from '../features/cu/types';
import { sendMessage } from '../features/streaming/messaging';
import { aiLanguageFor } from './aiLanguage';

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

/** Switch CU UI language, persist, and sync Kit AI request language. */
export function applyCuLanguageChange(id: SettingsLanguageId, i18n: I18nInstance): void {
    const lang = SETTINGS_LANGUAGES.find((o) => o.id === id);
    if (!lang?.i18nCode) return;
    sendMessage('ai.agent.setLanguage', { language: aiLanguageFor(lang.i18nCode) });
    void i18n.changeLanguage(lang.i18nCode);
    try {
        window.localStorage.setItem(CU_SETTINGS_LANGUAGE_KEY, lang.i18nCode);
    } catch {
        /* ignore */
    }
}
