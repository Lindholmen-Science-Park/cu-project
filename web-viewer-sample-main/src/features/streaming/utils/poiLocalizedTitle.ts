/**
 * Localized POI titles from structured metadata (restroom flags, POI type).
 * Restroom labels come from i18n keys — never from optional CMS ``name`` or JSON ``display_name``.
 */

export type PoiTitleTranslate = (key: string, options?: Record<string, unknown>) => string;

export type RestroomDisplayKind = 'women' | 'men' | 'accessible' | 'unisex' | 'unknown';

/** Shared restroom classification for localized titles and list-card glyphs. */
export function resolveRestroomDisplayKind(md: Record<string, unknown>): RestroomDisplayKind {
    const forMen = md.for_men === true;
    const forWomen = md.for_women === true;
    const isUnisex = md.is_unisex === true;
    const isAccessible = md.is_accessible === true;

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
    const forMen = md.for_men === true;
    const forWomen = md.for_women === true;
    const isUnisex = md.is_unisex === true;
    const isAccessible = md.is_accessible === true;
    const seats = typeof md.toilet_seats === 'number' ? md.toilet_seats : 0;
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
 * otherwise returns `metadata.display_name` (quiet venues, odd cases) or ''.
 * Restrooms never fall back to ``display_name``.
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
            return t('search.poiNameElevator');
        case 'ticket_office':
            return t('search.poiNameTicketOffice');
        case 'quiet_zone':
            return typeof md.display_name === 'string' ? md.display_name : '';
        default:
            return typeof md.display_name === 'string' ? md.display_name : '';
    }
}
