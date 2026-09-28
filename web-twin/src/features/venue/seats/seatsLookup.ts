import seatsLookupJson from '../data/seats_lookup.json';
import seatOrientJson from './data/seat_orient.json';

import { parseSeatId, seatIdFromQuery, type SeatQuery } from './seatHierarchy';

const CM_TO_M = 0.01;

/** `/World/Skandinavium` `xformOp:rotateXYZ` Y in `main_scene.usda`. */
export const SKANDINAVIUM_YAW_DEG = -82.43871;
/** `generate_instancer.py` `ROTATION_OFFSET` — chair local +Z faces the aisle after this. */
const CHAIR_YAW_OFFSET_DEG = 180;

export type SeatWorldM = { x: number; y: number; z: number };

export type SeatFamily = 'orange' | 'white';

export type SeatRecord = SeatWorldM & {
  id: string;
  section: string;
  yawDeg: number;
  family: SeatFamily;
};

const LOOKUP = seatsLookupJson as unknown as Record<string, [number, number, number]>;
const ORIENT = seatOrientJson as unknown as Record<string, [number, SeatFamily]>;

function toMeters(xyz: [number, number, number]): SeatWorldM {
  return { x: xyz[0] * CM_TO_M, y: xyz[1] * CM_TO_M, z: xyz[2] * CM_TO_M };
}

/** World Y-up yaw for InstancedMesh (baked Rx -90 chair + Skandinavium yaw). */
export function chairWorldYawRad(cadYawDeg: number): number {
  return ((SKANDINAVIUM_YAW_DEG + cadYawDeg + CHAIR_YAW_OFFSET_DEG) * Math.PI) / 180;
}

export const SEAT_RECORDS: readonly SeatRecord[] = Object.freeze(
  Object.entries(LOOKUP).map(([id, xyz]) => {
    const query = parseSeatId(id);
    const m = toMeters(xyz);
    const orient = ORIENT[id];
    const family: SeatFamily = orient?.[1] === 'white' ? 'white' : 'orange';
    return {
      id,
      section: query?.section ?? id,
      yawDeg: orient?.[0] ?? 0,
      family,
      ...m,
    };
  }),
);

const BY_ID = new Map(SEAT_RECORDS.map((seat) => [seat.id, seat]));

export const SEAT_BOUNDS = SEAT_RECORDS.reduce(
  (acc, seat) => {
    acc.minX = Math.min(acc.minX, seat.x);
    acc.maxX = Math.max(acc.maxX, seat.x);
    acc.minY = Math.min(acc.minY, seat.y);
    acc.maxY = Math.max(acc.maxY, seat.y);
    acc.minZ = Math.min(acc.minZ, seat.z);
    acc.maxZ = Math.max(acc.maxZ, seat.z);
    return acc;
  },
  {
    minX: Infinity,
    maxX: -Infinity,
    minY: Infinity,
    maxY: -Infinity,
    minZ: Infinity,
    maxZ: -Infinity,
  },
);

export const SEAT_CENTER: SeatWorldM = {
  x: (SEAT_BOUNDS.minX + SEAT_BOUNDS.maxX) / 2,
  y: (SEAT_BOUNDS.minY + SEAT_BOUNDS.maxY) / 2,
  z: (SEAT_BOUNDS.minZ + SEAT_BOUNDS.maxZ) / 2,
};

export const SEAT_SPAN = {
  x: SEAT_BOUNDS.maxX - SEAT_BOUNDS.minX,
  y: SEAT_BOUNDS.maxY - SEAT_BOUNDS.minY,
  z: SEAT_BOUNDS.maxZ - SEAT_BOUNDS.minZ,
};

export function getSeatRecord(id: string | null | undefined): SeatRecord | null {
  if (!id) return null;
  return BY_ID.get(id) ?? BY_ID.get(id.trim().toUpperCase()) ?? null;
}

export function getSeatRecordForQuery(query: SeatQuery): SeatRecord | null {
  return getSeatRecord(seatIdFromQuery(query));
}
