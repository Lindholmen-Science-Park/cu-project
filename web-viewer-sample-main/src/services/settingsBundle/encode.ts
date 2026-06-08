import {
    SETTINGS_BUNDLE_QUERY_PAYLOAD,
    SETTINGS_BUNDLE_QUERY_VERSION,
} from '../../features/cu/constants';
import { isSettingsBundleExpired } from './expiry';
import type { SettingsBundleV1 } from './types';
import { SETTINGS_BUNDLE_SCHEMA_VERSION } from './types';

function bytesToBase64Url(bytes: Uint8Array): string {
    let binary = '';
    for (let i = 0; i < bytes.length; i += 1) {
        binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '');
}

function base64UrlToBytes(b64: string): Uint8Array {
    const padded = b64.replace(/-/g, '+').replace(/_/g, '/');
    const pad = padded.length % 4 === 0 ? '' : '='.repeat(4 - (padded.length % 4));
    const binary = atob(padded + pad);
    const out = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) {
        out[i] = binary.charCodeAt(i);
    }
    return out;
}

export function encodeSettingsBundleToPayload(bundle: SettingsBundleV1): string {
    const json = JSON.stringify(bundle);
    return bytesToBase64Url(new TextEncoder().encode(json));
}

export function decodeSettingsBundleFromPayload(payload: string): SettingsBundleV1 | null {
    try {
        const json = new TextDecoder().decode(base64UrlToBytes(payload.trim()));
        const parsed = JSON.parse(json) as SettingsBundleV1;
        if (parsed?.v !== SETTINGS_BUNDLE_SCHEMA_VERSION) return null;
        return parsed;
    } catch {
        return null;
    }
}

export function buildSettingsShareUrl(bundle: SettingsBundleV1, baseHref?: string): string {
    const u = new URL(baseHref ?? (typeof window !== 'undefined' ? window.location.href : 'http://localhost/'));
    u.searchParams.set(SETTINGS_BUNDLE_QUERY_VERSION, String(SETTINGS_BUNDLE_SCHEMA_VERSION));
    u.searchParams.set(SETTINGS_BUNDLE_QUERY_PAYLOAD, encodeSettingsBundleToPayload(bundle));
    return u.toString();
}

export function peekSettingsBundleFromUrl(href: string): SettingsBundleV1 | null {
    let u: URL;
    try {
        u = new URL(href);
    } catch {
        return null;
    }
    const ver = u.searchParams.get(SETTINGS_BUNDLE_QUERY_VERSION);
    if (ver !== String(SETTINGS_BUNDLE_SCHEMA_VERSION)) return null;
    const cfg = u.searchParams.get(SETTINGS_BUNDLE_QUERY_PAYLOAD);
    if (!cfg) return null;
    const bundle = decodeSettingsBundleFromPayload(cfg);
    if (!bundle) return null;
    if (isSettingsBundleExpired(bundle)) {
        if (typeof window !== 'undefined' && window.location.href === href) {
            stripSettingsBundleParamsFromWindowUrl();
        }
        return null;
    }
    return bundle;
}

export function stripSettingsBundleParamsFromWindowUrl(): void {
    if (typeof window === 'undefined') return;
    const u = new URL(window.location.href);
    let changed = false;
    for (const k of [SETTINGS_BUNDLE_QUERY_VERSION, SETTINGS_BUNDLE_QUERY_PAYLOAD]) {
        if (u.searchParams.has(k)) {
            u.searchParams.delete(k);
            changed = true;
        }
    }
    if (!changed) return;
    const next = `${u.pathname}${u.search}${u.hash}`;
    window.history.replaceState(window.history.state, '', next);
}
