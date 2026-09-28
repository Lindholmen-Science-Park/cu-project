import { isPrivateCmsObjectKey, resolveCmsLocalizedString, resolveCmsMediaUrl } from './cmsLocalized';
import { FALLBACK_GATE_TWIN_FIT, applyGateLocalToTwin } from './gateLocalToTwin';
import { sweref12ToGateLocal } from './gateNodes';
import { lonLatToUsdXz, parseUsdPosition, usdXzToLonLat } from './worldToWgs84';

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

function asNumbers(value: unknown, min = 3): number[] | null {
  if (!Array.isArray(value) || value.length < min) return null;
  const nums = value.map((item) => Number(item));
  if (!nums.every(Number.isFinite)) return null;
  return nums;
}

function isZeroXyz(xyz: { x: number; y: number; z: number }): boolean {
  return xyz.x === 0 && xyz.y === 0 && xyz.z === 0;
}

/** Kit / CMS stadium centimetres (foyer Y ~2200). */
function looksLikeStadiumCm(y: number): boolean {
  return y >= 100 && y < 20000;
}

function isWgsCrs(crs: string): boolean {
  const c = crs.toUpperCase();
  return c.includes('4326') || c === 'WGS84' || c === 'GOOGLE' || c === 'EPSG:4326';
}

function isSweref12Crs(crs: string): boolean {
  const c = crs.toUpperCase();
  return c.includes('5845') || c.includes('3007') || c.includes('SWEREF');
}

function gateLocalToUsdCm(x: number, y: number, z: number): { x: number; y: number; z: number } {
  const twin = applyGateLocalToTwin({ x, y, z }, FALLBACK_GATE_TWIN_FIT);
  return { x: twin.x * 100, y: twin.y * 100, z: twin.z * 100 };
}

function wgs84ToUsdCm(lon: number, lat: number, heightM: number): { x: number; y: number; z: number } {
  const xz = lonLatToUsdXz(lon, lat);
  const yCm = looksLikeStadiumCm(heightM) ? heightM : heightM * 100;
  return { x: xz.x, y: yCm, z: xz.z };
}

/**
 * Same CRS rules as Kit `cms_normalize._resolve_position`: USD cm, metres, WGS84, or EPSG:5845.
 * GATE USDA metres published as USD Y-up (`[gateX, gateZ, -gateY]`, height Y ~8) collapse every
 * map/schematic pin onto the georef origin if read as centimetres.
 */
function toUsdCm(x: number, y: number, z: number): { x: number; y: number; z: number } {
  if (looksLikeStadiumCm(y)) return { x, y, z };
  if (x > 100_000 && y > 6_000_000) {
    const local = sweref12ToGateLocal(x, y);
    return gateLocalToUsdCm(local.x, local.y, z);
  }
  if (x > 11 && x < 13 && y > 57 && y < 59) return wgs84ToUsdCm(x, y, z);
  if (x > 57 && x < 59 && y > 11 && y < 13) return wgs84ToUsdCm(y, x, z);
  const xz = Math.hypot(x, z);
  if (Math.abs(y) < 90 && xz > 2_000 && xz < 20_000) return gateLocalToUsdCm(x, -z, y);
  const xy = Math.hypot(x, y);
  if (z > 0 && z < 90 && xy > 2_000 && xy < 20_000) return gateLocalToUsdCm(x, y, z);
  if (Math.abs(y) < 100 && xz < 500) return { x: x * 100, y: y * 100, z: z * 100 };
  return { x, y, z };
}

function xyzFromLatLon(
  placement: Record<string, unknown>,
  nested: Record<string, unknown> | null,
): { x: number; y: number; z: number } | null {
  const lat = Number(placement.latitude ?? nested?.latitude);
  const lon = Number(placement.longitude ?? nested?.longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  const height = Number(placement.height ?? nested?.height ?? 0);
  return wgs84ToUsdCm(lon, lat, Number.isFinite(height) ? height : 0);
}

function xyzFromCrs(placement: Record<string, unknown>): { x: number; y: number; z: number } | null {
  const nested = asRecord(placement.geo);
  const fromLatLon = xyzFromLatLon(placement, nested);
  if (fromLatLon) return fromLatLon;
  const crs = String(placement.crs || nested?.crs || '').trim();
  const coords = asNumbers(placement.coordinates ?? nested?.coordinates, 2);
  if (!crs || !coords) return null;
  const axis = String(placement.axisOrder || nested?.axisOrder || 'lonLatHeight')
    .toLowerCase()
    .replace(/_/g, '');
  const a = coords[0];
  const b = coords[1];
  const c = coords.length >= 3 ? coords[2] : 0;
  if (isWgsCrs(crs)) {
    if (axis.includes('latlon')) return wgs84ToUsdCm(b, a, c);
    return wgs84ToUsdCm(a, b, c);
  }
  if (isSweref12Crs(crs) || a > 100_000) {
    const local = sweref12ToGateLocal(a, b);
    return gateLocalToUsdCm(local.x, local.y, c);
  }
  return toUsdCm(a, b, c);
}

function applyOffset(
  xyz: { x: number; y: number; z: number },
  offset: unknown,
): { x: number; y: number; z: number } {
  const d = asNumbers(offset, 3);
  if (!d) return xyz;
  return { x: xyz.x + d[0], y: xyz.y + d[1], z: xyz.z + d[2] };
}

function xyzFromPlacement(placement: Record<string, unknown> | null): { x: number; y: number; z: number } | null {
  if (!placement) return null;
  const fromCrs = xyzFromCrs(placement);
  if (fromCrs) return applyOffset(fromCrs, placement.offset);
  const raw = parseUsdPosition(placement.position) ?? parseUsdPosition(placement.coordinates) ?? null;
  if (!raw || isZeroXyz(raw)) return null;
  return applyOffset(toUsdCm(raw.x, raw.y, raw.z), placement.offset);
}

function readPlacementXyz(row: Record<string, unknown>): { x: number; y: number; z: number } | null {
  const fromRow = xyzFromPlacement(asRecord(row.placement));
  if (fromRow) return fromRow;
  const icons = Array.isArray(row.icons) ? row.icons : [];
  for (const icon of icons) {
    const fromIcon = xyzFromPlacement(asRecord(asRecord(icon)?.placement));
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
