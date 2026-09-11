import { getShareApiEndpoint, getSharePublicBaseUrl } from './shareConfig';
import type { SettingsBundleV1, SettingsShareExpiryId } from './types';
import { SETTINGS_BUNDLE_SCHEMA_VERSION } from './types';

export const SETTINGS_SHARE_QUERY_PARAM = 'share';

export type CreateAnonymousShareResult = {
  shareId: string;
  expiresAt: number;
  url: string;
};

export function getShareIdFromUrl(href: string): string | null {
  try {
    const id = new URL(href).searchParams.get(SETTINGS_SHARE_QUERY_PARAM);
    const trimmed = id?.trim();
    return trimmed ? trimmed : null;
  } catch {
    return null;
  }
}

export function stripShareParamFromWindowUrl(): void {
  if (typeof window === 'undefined') return;
  const u = new URL(window.location.href);
  if (!u.searchParams.has(SETTINGS_SHARE_QUERY_PARAM)) return;
  u.searchParams.delete(SETTINGS_SHARE_QUERY_PARAM);
  window.history.replaceState(window.history.state, '', `${u.pathname}${u.search}${u.hash}`);
}

/**
 * Web Twin surface URL with `?share=`. Production uses `{PUBLIC_BASE}/web-twin/?share=`.
 * Local Vite is served at `/`, so DEV uses the current origin + path.
 */
export function buildAnonymousShareUrl(shareId: string): string {
  if (import.meta.env.DEV && typeof window !== 'undefined') {
    const u = new URL(window.location.href);
    u.search = '';
    u.searchParams.set(SETTINGS_SHARE_QUERY_PARAM, shareId);
    return u.toString();
  }
  const base = getSharePublicBaseUrl();
  const u = new URL(base.includes('://') ? base : `https://${base}`);
  const path = u.pathname.replace(/\/+$/, '');
  u.pathname = path.endsWith('/web-twin') ? `${path}/` : `${path}/web-twin/`;
  u.search = '';
  u.hash = '';
  u.searchParams.set(SETTINGS_SHARE_QUERY_PARAM, shareId);
  return u.toString();
}

export async function createAnonymousShare(
  bundle: SettingsBundleV1,
  expiry: SettingsShareExpiryId,
): Promise<CreateAnonymousShareResult> {
  const endpoint = getShareApiEndpoint();
  const res = await fetch(`${endpoint}/shares`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ bundle, expiry }),
  });
  if (!res.ok) {
    let message = `Share create failed (${res.status})`;
    try {
      const body = (await res.json()) as { message?: string };
      if (typeof body.message === 'string' && body.message.trim()) {
        message = body.message.trim();
      }
    } catch {
      /* ignore */
    }
    throw new Error(message);
  }
  const data = (await res.json()) as { shareId?: string; expiresAt?: number };
  const shareId = String(data.shareId || '').trim();
  if (!shareId) throw new Error('Share create failed');
  return {
    shareId,
    expiresAt: Number(data.expiresAt),
    url: buildAnonymousShareUrl(shareId),
  };
}

export async function fetchAnonymousShare(shareId: string): Promise<SettingsBundleV1 | null> {
  const endpoint = getShareApiEndpoint();
  const res = await fetch(`${endpoint}/shares/${encodeURIComponent(shareId)}`);
  if (res.status === 404 || res.status === 410 || !res.ok) return null;
  let data: { bundle?: SettingsBundleV1; expiresAt?: number };
  try {
    data = (await res.json()) as { bundle?: SettingsBundleV1; expiresAt?: number };
  } catch {
    return null;
  }
  const bundle = data.bundle;
  if (!bundle || bundle.v !== SETTINGS_BUNDLE_SCHEMA_VERSION) return null;
  if (typeof data.expiresAt === 'number' && Date.now() > data.expiresAt * 1000) return null;
  return bundle;
}
