const AI_SUPPORTED_LANGS = new Set(['en', 'sv']);

/** Map a UI locale to the Access City agent `app_language` (`en` / `sv` only). */
export function aiLanguageFor(uiLang: string | undefined | null): string {
  if (!uiLang) return 'en';
  const base = String(uiLang).split('-')[0].toLowerCase();
  return AI_SUPPORTED_LANGS.has(base) ? base : 'en';
}

/** Parsed `action_payload` for `proposed_action: switch_language` with explicit from/to. */
export type LanguageSwitchPayload = {
  from: string;
  to: string;
};

/** Returns from/to when both are non-empty; otherwise null (open picker flow). */
export function parseLanguageSwitchPayload(payload: unknown): LanguageSwitchPayload | null {
  if (!payload || typeof payload !== 'object') return null;
  const record = payload as Record<string, unknown>;
  const from = String(record.from ?? '').trim();
  const to = String(record.to ?? '').trim();
  if (!from || !to) return null;
  return { from, to };
}

/** AI backend language (`en`/`sv`) → Twin i18n code. Other values are undefined (picker fallback). */
export function i18nCodeForAiLang(aiLang: string | undefined | null): 'en' | 'sv' | undefined {
  const base = String(aiLang || '')
    .split('-')[0]
    .toLowerCase();
  if (base === 'sv') return 'sv';
  if (base === 'en') return 'en';
  return undefined;
}
