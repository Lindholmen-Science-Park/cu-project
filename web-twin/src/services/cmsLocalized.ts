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

export function resolveCmsMediaUrl(source: string | undefined | null): string {
  const s = String(source ?? '').trim();
  if (!s) return '';
  if (s.startsWith('http://') || s.startsWith('https://')) return s;
  return '';
}

export function isPrivateCmsObjectKey(value: string): boolean {
  const raw = value.trim();
  if (!raw || raw.startsWith('http://') || raw.startsWith('https://')) return false;
  return raw.startsWith('media/') || raw.startsWith('caption/');
}
