/**
 * Localized POI titles from CMS camelCase metadata (restroom flags, quiet-area name).
 * Restroom and emergency-exit labels come from i18n keys — never from optional CMS ``name``.
 */

import i18n from 'i18next';

export type PoiTitleTranslate = (key: string, options?: Record<string, unknown>) => string;

export type RestroomDisplayKind = 'women' | 'men' | 'accessible' | 'unisex' | 'unknown';

/** Resolve CMS ``name`` string or locale map for the active UI language. */
export function pickCmsLocalizedName(name: unknown): string {
    if (typeof name === 'string') {
        const trimmed = name.trim();
        return trimmed;
    }
    if (!name || typeof name !== 'object') {
        return '';
    }
    const map = name as Record<string, unknown>;
    const lang = (i18n.language || 'en').split('-')[0].toLowerCase();
    const preferred = map[lang] ?? map.en;
    if (typeof preferred === 'string' && preferred.trim()) {
        return preferred.trim();
    }
    for (const value of Object.values(map)) {
        if (typeof value === 'string' && value.trim()) {
            return value.trim();
        }
    }
    return '';
}

/** Shared restroom classification for localized titles and list-card glyphs. */
export function resolveRestroomDisplayKind(md: Record<string, unknown>): RestroomDisplayKind {
    const forMen = md.forMen === true;
    const forWomen = md.forWomen === true;
    const isUnisex = md.isUnisex === true;
    const isAccessible = md.isAccessible === true;

    if (!forMen && forWomen && !isUnisex) {
        return 'women';
    }
    if (forMen && !forWomen && !isUnisex) {
        return 'men';
    }
    if (isAccessible && forMen && forWomen) {
        return 'accessible';
    }
    if (isUnisex && forMen && forWomen && !isAccessible) {
        return 'unisex';
    }
    if (isAccessible) {
        return 'accessible';
    }
    if (isUnisex) {
        return 'unisex';
    }
    return 'unknown';
}

function resolveRestroomTitle(md: Record<string, unknown>, t: PoiTitleTranslate): string {
    const forMen = md.forMen === true;
    const forWomen = md.forWomen === true;
    const isUnisex = md.isUnisex === true;
    const isAccessible = md.isAccessible === true;
    const seats = typeof md.toiletSeats === 'number' ? md.toiletSeats : 0;
    const kind = resolveRestroomDisplayKind(md);

    switch (kind) {
        case 'women':
            return t('search.poiNameRestroomWomen');
        case 'men':
            return t('search.poiNameRestroomMen');
        case 'accessible':
            if (isAccessible && forMen && forWomen && !isUnisex) {
                return t('search.poiNameRestroomAccessibleSingular');
            }
            return seats > 1
                ? t('search.poiNameRestroomAccessiblePlural')
                : t('search.poiNameRestroomAccessibleSingular');
        case 'unisex':
            return t('search.poiNameRestroomUnisex');
        default:
            return '';
    }
}

/**
 * Returns a non-empty localized title when the POI type has structured labels;
 * otherwise returns CMS ``name`` (quiet areas) or ''.
 * Restrooms never fall back to ``name``. Emergency exits always use i18n ``search.poiNameEmergencyExit``.
 */
export function resolvePoiLocalizedTitle(
    poiType: string,
    metadata: Record<string, unknown> | null | undefined,
    t: PoiTitleTranslate,
): string {
    const md = metadata || {};

    switch (poiType) {
        case 'restroom':
            return resolveRestroomTitle(md, t);
        case 'exit':
            return t('search.poiNameEmergencyExit');
        case 'kiosk':
            return t('search.poiNameKiosk');
        case 'elevator':
            return pickCmsLocalizedName(md.name) || t('search.poiNameElevator');
        case 'ticket_office':
            return t('search.poiNameTicketOffice');
        case 'quiet_zone':
            return pickCmsLocalizedName(md.name);
        default:
            return pickCmsLocalizedName(md.name);
    }
}
