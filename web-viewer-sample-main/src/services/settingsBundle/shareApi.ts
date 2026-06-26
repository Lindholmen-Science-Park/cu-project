import { SETTINGS_SHARE_QUERY_PARAM } from '../../features/cu/constants';
import type { SettingsShareExpiryId } from './expiry';
import { getShareApiEndpoint, getSharePublicBaseUrl } from './shareConfig';
import type { SettingsBundleV1 } from './types';
import { SETTINGS_BUNDLE_SCHEMA_VERSION } from './types';

export type CreateAnonymousShareResult = {
    shareId: string;
    /** Unix seconds — assigned by the API. */
    expiresAt: number;
    url: string;
};

export function buildAnonymousShareUrl(shareId: string): string {
    const base = getSharePublicBaseUrl();
    const u = new URL(base.includes('://') ? base : `https://${base}`);
    u.searchParams.set(SETTINGS_SHARE_QUERY_PARAM, shareId);
    return u.toString();
}

export function getShareIdFromUrl(href: string): string | null {
    try {
        const id = new URL(href).searchParams.get(SETTINGS_SHARE_QUERY_PARAM);
        const trimmed = id?.trim();
        return trimmed ? trimmed : null;
    } catch {
        return null;
    }
}

export function hasShareIdInUrl(href: string): boolean {
    return getShareIdFromUrl(href) != null;
}

export async function createAnonymousShare(
    bundle: SettingsBundleV1,
    expiry: SettingsShareExpiryId,
): Promise<CreateAnonymousShareResult> {
    const endpoint = getShareApiEndpoint();
    const res = await fetch(`${endpoint}/shares`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            bundle,
            expiry,
        }),
    });

    if (!res.ok) {
        let message = `Share create failed (${res.status})`;
        try {
            const body = (await res.json()) as { message?: string };
            if (typeof body.message === 'string' && body.message.trim()) {
                message = body.message.trim();
            }
        } catch {
            /* ignore parse errors */
        }
        throw new Error(message);
    }

    const data = (await res.json()) as {
        shareId?: string;
        expiresAt?: number;
        url?: string;
    };
    const shareId = String(data.shareId || '').trim();
    if (!shareId) {
        throw new Error('Share create failed');
    }

    return {
        shareId,
        expiresAt: Number(data.expiresAt),
        url: buildAnonymousShareUrl(shareId),
    };
}

export async function fetchAnonymousShare(shareId: string): Promise<SettingsBundleV1 | null> {
    const endpoint = getShareApiEndpoint();
    const res = await fetch(`${endpoint}/shares/${encodeURIComponent(shareId)}`);

    if (res.status === 404 || res.status === 410) {
        return null;
    }
    if (!res.ok) {
        return null;
    }

    let data: { bundle?: SettingsBundleV1; expiresAt?: number };
    try {
        data = (await res.json()) as { bundle?: SettingsBundleV1; expiresAt?: number };
    } catch {
        return null;
    }

    const bundle = data.bundle;
    if (!bundle || bundle.v !== SETTINGS_BUNDLE_SCHEMA_VERSION) {
        return null;
    }

    const expiresAtSec = data.expiresAt;
    if (typeof expiresAtSec === 'number' && Number.isFinite(expiresAtSec)) {
        if (Date.now() > expiresAtSec * 1000) {
            return null;
        }
    }

    return bundle;
}
