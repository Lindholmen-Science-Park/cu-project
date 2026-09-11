import { resolveCmsLocalizedString } from './cmsLocalized';
import { parseUsdPosition, usdXzToLonLat, usdYawDegToMapBearing } from './worldToWgs84';

export type EntranceAnchor = {
  lon: number;
  lat: number;
  worldX: number;
  worldY: number;
  worldZ: number;
  source: 'cms' | 'cu-avatar';
};

/** CU Saga (`avatars_layer.usda`) — Kit welcome avatar until CMS avatars merge. */
export const CU_SAGA_WORLD = {
  x: -5513.029447903849,
  y: 2227.534545377493,
  z: -5504.411544911045,
};

/** CU `PlayerSpawnPoint_Entrance` — Scandinavium front door. */
export const CU_ENTRANCE_SPAWN = {
  x: -3191.699462890625,
  y: 2289.593505859375,
  z: -6583.5830078125,
  yawDeg: 225,
};

/** CU `PlayerSpawnPoint_01` — first-person start, plaza in front of Scandinavium (near Saga). */
export const CU_FIRST_PERSON_SPAWN = {
  x: -5575.041302571314,
  y: 2236.785888627629,
  z: -5744.339475028431,
  yawDeg: -164.76280212402344,
};

export type SpawnPose = {
  lon: number;
  lat: number;
  bearing: number;
};

/** Front-of-house ground pose — CU entrance spawn, not the Cesium stadium origin. */
export function cuFrontSpawnPose(): SpawnPose & { worldY: number } {
  const { lon, lat } = usdXzToLonLat(CU_ENTRANCE_SPAWN.x, CU_ENTRANCE_SPAWN.z);
  return { lon, lat, bearing: usdYawDegToMapBearing(CU_ENTRANCE_SPAWN.yawDeg), worldY: CU_ENTRANCE_SPAWN.y };
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

function fromWorld(x: number, y: number, z: number, source: EntranceAnchor['source']): EntranceAnchor {
  return { worldX: x, worldY: y, worldZ: z, ...usdXzToLonLat(x, z), source };
}

/** Current stadium CMS/USD placements are centimetres (foyer Y ~2200). Meter-CRS drafts have Y ~5. */
function looksLikeStadiumCm(y: number): boolean {
  return y >= 100 && y < 20000;
}

function rowLooksLikeGuide(row: Record<string, unknown>, language: string): boolean {
  const id = String(row.id || '').trim().toLowerCase();
  const name = resolveCmsLocalizedString(row.name, language).trim().toLowerCase();
  const npc = asRecord(row.npcConfig);
  const avatarId = String(npc?.avatarId || row.avatarId || '').trim().toLowerCase();
  return id === 'avatar_saga' || id === 'saga' || name === 'saga' || avatarId === 'saga';
}

export function cuSagaEntranceAnchor(): EntranceAnchor {
  return fromWorld(CU_SAGA_WORLD.x, CU_SAGA_WORLD.y, CU_SAGA_WORLD.z, 'cu-avatar');
}

export function cuDoorEntranceAnchor(): EntranceAnchor {
  return fromWorld(CU_ENTRANCE_SPAWN.x, CU_ENTRANCE_SPAWN.y, CU_ENTRANCE_SPAWN.z, 'cu-avatar');
}

/**
 * Front-door / welcome-avatar point shared with CU.
 * CMS `kind: avatar|npc` in stadium centimetres when present; otherwise Kit Saga.
 */
export function parseCmsEntranceAnchor(event: unknown, language = 'en'): EntranceAnchor {
  const fallback = cuSagaEntranceAnchor();
  const rec = asRecord(event);
  const rows = Array.isArray(rec?.data) ? rec.data : [];
  const avatars: Record<string, unknown>[] = [];
  for (const raw of rows) {
    const row = asRecord(raw);
    if (!row || row.enabled === false) continue;
    const kind = String(row.kind || '').trim().toLowerCase();
    if (kind !== 'avatar' && kind !== 'npc') continue;
    const xyz = parseUsdPosition(asRecord(row.placement)?.position);
    if (!xyz || !looksLikeStadiumCm(xyz.y)) continue;
    avatars.push(row);
  }
  const chosen = avatars.find((row) => rowLooksLikeGuide(row, language)) ?? avatars[0];
  if (!chosen) return fallback;
  const xyz = parseUsdPosition(asRecord(chosen.placement)?.position);
  if (!xyz) return fallback;
  return fromWorld(xyz.x, xyz.y, xyz.z, 'cms');
}

export function uniqueEntranceStarts(primary: EntranceAnchor): EntranceAnchor[] {
  const door = cuDoorEntranceAnchor();
  const starts = [primary];
  const gapM = Math.hypot(primary.worldX - door.worldX, primary.worldZ - door.worldZ) * 0.01;
  if (gapM > 8) starts.push(door);
  return starts;
}
