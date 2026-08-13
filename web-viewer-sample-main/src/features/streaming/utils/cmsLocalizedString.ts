/**
 * Resolve CMS inline locale maps from Kit `iconConfig` / overlay payloads.
 * Plain strings and `interactions.*` i18n keys are handled by callers.
 */

export function resolveCmsLocalizedString(value: unknown, language: string): string {
    if (typeof value === 'string') {
        return value.trim();
    }
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
        return '';
    }
    const map = value as Record<string, unknown>;
    const lang = String(language || 'en').split('-')[0] || 'en';
    for (const key of [lang, 'en']) {
        const v = map[key];
        if (typeof v === 'string' && v.trim()) {
            return v.trim();
        }
    }
    for (const v of Object.values(map)) {
        if (typeof v === 'string' && v.trim()) {
            return v.trim();
        }
    }
    return '';
}

export function resolveInteractionConfigString(
    value: unknown,
    language: string,
    t: (key: string) => string,
): string {
    if (typeof value === 'string') {
        const s = value.trim();
        if (!s) return '';
        return s.startsWith('interactions.') ? t(s) : s;
    }
    const inline = resolveCmsLocalizedString(value, language);
    if (inline.startsWith('interactions.')) {
        return t(inline);
    }
    return inline;
}

// Plain URL string or CMS locale map → validated http(s) media URL.
export function resolveMediaUrl(value: unknown, language: string): string {
    const raw =
        typeof value === 'string'
            ? value.trim()
            : resolveCmsLocalizedString(value, language);
    return resolveCmsMediaUrl(raw);
}

/** CMS rich media must be absolute http(s) URLs (signed at runtime). No local nucleus fallback. */
export function resolveCmsMediaUrl(source: string | undefined | null): string {
    const s = String(source ?? '').trim();
    if (!s) return '';
    if (s.startsWith('http://') || s.startsWith('https://')) return s;
    console.warn('[cms-media] expected http(s) URL:', s);
    return '';
}
