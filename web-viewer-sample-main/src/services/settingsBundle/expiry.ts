import type { SettingsBundleV1 } from './types';

export type SettingsShareExpiryId = '24h' | '7d' | '30d';

const EXPIRY_MS: Record<SettingsShareExpiryId, number> = {
    '24h': 24 * 60 * 60 * 1000,
    '7d': 7 * 24 * 60 * 60 * 1000,
    '30d': 30 * 24 * 60 * 60 * 1000,
};

export function expiresAtForShareOption(id: SettingsShareExpiryId, nowMs: number = Date.now()): number {
    return nowMs + EXPIRY_MS[id];
}

export function isSettingsBundleExpired(
    bundle: SettingsBundleV1,
    nowMs: number = Date.now(),
): boolean {
    const exp = bundle.expiresAt;
    return typeof exp === 'number' && Number.isFinite(exp) && nowMs > exp;
}
