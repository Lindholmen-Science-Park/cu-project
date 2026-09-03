const SPEECH_STT_LANGUAGES = new Set(['en', 'sv', 'fr', 'es']);

export function speechSttLanguageFor(uiLang: string | undefined | null): string | undefined {
    if (!uiLang) return undefined;
    const base = String(uiLang).split('-')[0].toLowerCase();
    return SPEECH_STT_LANGUAGES.has(base) ? base : undefined;
}
