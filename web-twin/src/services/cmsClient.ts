import { isPrivateCmsObjectKey } from './cmsLocalized';
import { parseCmsEventListItems, type CmsEventListItem } from './cmsCatalog';

export class CmsClientError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'CmsClientError';
  }
}

function joinUrl(base: string, path: string, query?: Record<string, string>): string {
  const trimmed = base.replace(/\/+$/, '');
  const suffix = `${trimmed}/${path.replace(/^\/+/, '')}`;
  const u =
    suffix.startsWith('http://') || suffix.startsWith('https://')
      ? new URL(suffix)
      : new URL(suffix, typeof window === 'undefined' ? 'http://localhost' : window.location.origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      u.searchParams.set(key, value);
    }
  }
  return u.toString();
}

async function getJson(url: string): Promise<unknown> {
  const res = await fetch(url, { method: 'GET', credentials: 'omit' });
  if (!res.ok) {
    throw new CmsClientError(`CMS request failed (${res.status})`);
  }
  return res.json();
}

export async function fetchCmsEventCatalog(baseUrl: string): Promise<CmsEventListItem[]> {
  const payload = await getJson(joinUrl(baseUrl, 'events', { limit: '50', offset: '0' }));
  if (Array.isArray(payload)) {
    return parseCmsEventListItems(payload);
  }
  if (payload && typeof payload === 'object') {
    const items = (payload as { items?: unknown }).items;
    return parseCmsEventListItems(items);
  }
  return [];
}

export async function fetchCmsEvent(baseUrl: string, eventId: string): Promise<unknown> {
  return getJson(joinUrl(baseUrl, `events/${encodeURIComponent(eventId)}`));
}

export async function fetchCmsSignedUrl(baseUrl: string, objectKey: string): Promise<string> {
  if (!isPrivateCmsObjectKey(objectKey)) return '';
  const payload = await getJson(joinUrl(baseUrl, 'uploads/signed-url', { key: objectKey }));
  if (!payload || typeof payload !== 'object') return '';
  return String((payload as { url?: unknown }).url || '').trim();
}

export function toPlayableMediaUrl(url: string): string {
  const value = String(url || '').trim();
  if (!value) return '';
  if (!import.meta.env.DEV) return value;
  if (!value.startsWith('https://')) return value;
  try {
    const host = new URL(value).hostname;
    if (host.endsWith('.cloudfront.net') || host.endsWith('.amazonaws.com')) {
      return `/media-proxy?u=${encodeURIComponent(value)}`;
    }
  } catch {
    return value;
  }
  return value;
}

export async function resolvePinMediaUrl(baseUrl: string, raw: string | null): Promise<string> {
  const value = String(raw || '').trim();
  if (!value) return '';
  if (value.startsWith('http://') || value.startsWith('https://')) return toPlayableMediaUrl(value);
  if (!isPrivateCmsObjectKey(value)) return '';
  try {
    return toPlayableMediaUrl(await fetchCmsSignedUrl(baseUrl, value));
  } catch {
    return '';
  }
}
