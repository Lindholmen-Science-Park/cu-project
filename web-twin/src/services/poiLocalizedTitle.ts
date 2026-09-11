/**
 * Localized POI titles from CMS camelCase metadata (restroom flags, quiet-area name).
 * Restroom and emergency-exit labels come from i18n keys — never from optional CMS ``name``.
 */

import i18n from '../i18n';
import type { PinKind } from './cmsRows';

export type PoiTitleTranslate = (key: string, options?: Record<string, unknown>) => string;

export type RestroomDisplayKind = 'women' | 'men' | 'accessible' | 'unisex' | 'unknown';

export function pinKindToPoiType(kind: PinKind): string | null {
  switch (kind) {
    case 'toilet':
      return 'restroom';
    case 'quietArea':
      return 'quiet_zone';
    case 'emergencyExit':
      return 'exit';
    case 'kiosk':
      return 'kiosk';
    case 'ticketOffice':
      return 'ticket_office';
    case 'elevator':
      return 'elevator';
    default:
      return null;
  }
}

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

export function pinDisplayTitle(
  pin: { kind: PinKind; title: string; metadata: Record<string, unknown> },
  t: PoiTitleTranslate,
): string {
  const poiType = pinKindToPoiType(pin.kind);
  if (!poiType) return pin.title;
  return resolvePoiLocalizedTitle(poiType, pin.metadata, t) || t(`poi.kind.${pin.kind}`);
}
