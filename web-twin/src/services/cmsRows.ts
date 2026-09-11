import { isPrivateCmsObjectKey, resolveCmsLocalizedString, resolveCmsMediaUrl } from './cmsLocalized';
import { parseUsdPosition, usdXzToLonLat } from './worldToWgs84';

export const PIN_KINDS = [
  'toilet',
  'quietArea',
  'emergencyExit',
  'kiosk',
  'ticketOffice',
  'elevator',
  'video360',
  'videobook',
  'spatialSound',
] as const;
export type PinKind = (typeof PIN_KINDS)[number];

export type CmsMediaKind = 'video360' | 'videobook' | 'spatialSound';

export type CmsChapter = {
  id: string;
  label: string;
  timestampSeconds: number;
};

export type ToiletFlags = {
  forMen: boolean;
  forWomen: boolean;
  isUnisex: boolean;
  isAccessible: boolean;
  hasChangingTable: boolean;
};

export type CmsPin = {
  id: string;
  kind: PinKind;
  worldX: number;
  worldY: number;
  worldZ: number;
  lon: number;
  lat: number;
  title: string;
  mediaUrl: string | null;
  mediaKind: CmsMediaKind | null;
  chapters: CmsChapter[];
  toiletFlags: ToiletFlags | null;
  metadata: Record<string, unknown>;
};

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

function readPlacementXyz(row: Record<string, unknown>): { x: number; y: number; z: number } | null {
  const placement = asRecord(row.placement);
  const fromRow = parseUsdPosition(placement?.position);
  if (fromRow) return fromRow;
  const icons = Array.isArray(row.icons) ? row.icons : [];
  for (const icon of icons) {
    const iconRec = asRecord(icon);
    const iconPlacement = asRecord(iconRec?.placement);
    const fromIcon = parseUsdPosition(iconPlacement?.position);
    if (fromIcon) return fromIcon;
  }
  return null;
}

function readMediaField(media: Record<string, unknown> | null, language: string): string {
  if (!media) return '';
  for (const field of ['videoUrl', 'soundUrl', 'mediaUrl'] as const) {
    const raw = media[field];
    if (typeof raw === 'string' && isPrivateCmsObjectKey(raw)) return raw.trim();
    const https = resolveCmsMediaUrl(typeof raw === 'string' ? raw : resolveCmsLocalizedString(raw, language));
    if (https) return https;
  }
  return '';
}

function mediaKindFor(kind: string): CmsMediaKind | null {
  if (kind === 'video360' || kind === 'videobook' || kind === 'spatialSound') return kind;
  return null;
}

function fallbackTitle(kind: PinKind, id: string): string {
  return id || kind;
}

function readToiletFlags(md: Record<string, unknown>): ToiletFlags {
  return {
    forMen: md.forMen === true,
    forWomen: md.forWomen === true,
    isUnisex: md.isUnisex === true,
    isAccessible: md.isAccessible === true,
    hasChangingTable: md.hasChangingTable === true,
  };
}

const POI_METADATA_KEYS = [
  'forMen',
  'forWomen',
  'isUnisex',
  'isAccessible',
  'hasChangingTable',
  'toiletSeats',
  'cleaningSchedule',
  'fee',
  'name',
] as const;

/** Top-level CMS flags overlay nested ``metadata`` — same merge as Kit ``normalize_toilet_metadata``. */
function readPoiMetadata(row: Record<string, unknown>): Record<string, unknown> {
  const metadata: Record<string, unknown> = {};
  const nested = asRecord(row.metadata);
  if (nested) {
    for (const [key, value] of Object.entries(nested)) {
      metadata[key] = value;
    }
  }
  for (const key of POI_METADATA_KEYS) {
    if (Object.prototype.hasOwnProperty.call(row, key)) {
      metadata[key] = row[key];
    }
  }
  return metadata;
}

function amenityUsesCmsName(kind: PinKind): boolean {
  return kind === 'quietArea' || kind === 'elevator' || kind === 'video360' || kind === 'videobook' || kind === 'spatialSound';
}

function parseChapters(media: Record<string, unknown> | null, language: string): CmsChapter[] {
  const raw = Array.isArray(media?.chapters) ? media.chapters : [];
  const chapters: CmsChapter[] = [];
  for (const item of raw) {
    const rec = asRecord(item);
    if (!rec) continue;
    const timestampSeconds = Number(rec.timestampSeconds);
    if (!Number.isFinite(timestampSeconds)) continue;
    const id = String(rec.id || '').trim() || `chapter-${chapters.length}`;
    const label = resolveCmsLocalizedString(rec.label, language) || id;
    chapters.push({ id, label, timestampSeconds: Math.max(0, timestampSeconds) });
  }
  return chapters.sort((a, b) => a.timestampSeconds - b.timestampSeconds);
}

export function parseCmsEventRows(event: unknown, language: string): CmsPin[] {
  const rec = asRecord(event);
  const rows = Array.isArray(rec?.data) ? rec.data : [];
  const pins: CmsPin[] = [];
  for (const raw of rows) {
    const row = asRecord(raw);
    if (!row) continue;
    if (row.enabled === false) continue;
    const kind = String(row.kind || '').trim() as PinKind;
    if (!(PIN_KINDS as readonly string[]).includes(kind)) continue;
    const xyz = readPlacementXyz(row);
    if (!xyz) continue;
    const { lon, lat } = usdXzToLonLat(xyz.x, xyz.z);
    const media = asRecord(row.media);
    const presentation = asRecord(row.presentation);
    const strings = asRecord(presentation?.strings);
    const mediaKind = mediaKindFor(kind);
    const metadata = readPoiMetadata(row);
    const title = amenityUsesCmsName(kind)
      ? resolveCmsLocalizedString(row.name, language) ||
        resolveCmsLocalizedString(strings?.title, language) ||
        resolveCmsLocalizedString(strings?.videoTitle, language) ||
        resolveCmsLocalizedString(strings?.soundTitle, language) ||
        resolveCmsLocalizedString(media?.title, language) ||
        fallbackTitle(kind, String(row.id || '').trim())
      : '';
    const mediaUrl = mediaKind ? readMediaField(media, language) || null : null;
    pins.push({
      id: String(row.id || '').trim() || `${kind}-${pins.length}`,
      kind,
      worldX: xyz.x,
      worldY: xyz.y,
      worldZ: xyz.z,
      lon,
      lat,
      title,
      mediaUrl,
      mediaKind,
      chapters: mediaKind === 'videobook' ? parseChapters(media, language) : [],
      toiletFlags: kind === 'toilet' ? readToiletFlags(metadata) : null,
      metadata,
    });
  }
  return pins;
}

export function replacePinMediaUrl(pin: CmsPin, url: string): CmsPin {
  return { ...pin, mediaUrl: url };
}
