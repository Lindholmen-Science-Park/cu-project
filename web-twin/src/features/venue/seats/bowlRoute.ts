import { lonLatToUsdXz, usdXzToLonLat } from '../../../services/worldToWgs84';
import type { WalkingRoute } from '../../navigation/routeTypes';
import type { SeatRecord, SeatWorldM } from './seatsLookup';

const CM_TO_M = 0.01;
const DEFAULT_Y_CM = 2200;
/** Same-floor chair nudge only — never a vertical last hop through a slab. */
const SAME_FLOOR_Y_M = 1.25;
const SAME_FLOOR_XZ_M = 6;

export function usdCmToMeters(x: number, y: number, z: number): SeatWorldM {
  return { x: x * CM_TO_M, y: y * CM_TO_M, z: z * CM_TO_M };
}

export function seatRecordToDest(record: SeatRecord): {
  lon: number;
  lat: number;
  worldY: number;
} {
  const cmX = record.x / CM_TO_M;
  const cmZ = record.z / CM_TO_M;
  return { ...usdXzToLonLat(cmX, cmZ), worldY: record.y / CM_TO_M };
}

function snapLastVertexToDest(last: SeatWorldM, destSeat: SeatWorldM, usesGateZ: boolean): SeatWorldM {
  if (!usesGateZ) return destSeat;
  const dy = Math.abs(destSeat.y - last.y);
  const dxz = Math.hypot(destSeat.x - last.x, destSeat.z - last.z);
  if (dy > SAME_FLOOR_Y_M || dxz > SAME_FLOOR_XZ_M) return last;
  return { x: destSeat.x, y: last.y, z: destSeat.z };
}

/** Lon/lat polyline → stadium metres. Uses draped `worldYCm` when present. */
export function walkingRouteWorldMeters(route: WalkingRoute, destSeat?: SeatWorldM | null): SeatWorldM[] {
  const coords = route.coordinates;
  if (coords.length === 0) return [];
  const draped = route.worldYCm;
  const useDrape = Boolean(draped && draped.length === coords.length);
  const y0 = Number.isFinite(route.originWorldY) ? Number(route.originWorldY) : Number(route.destWorldY);
  const y1 = Number.isFinite(route.destWorldY) ? Number(route.destWorldY) : y0;
  const xzPoints = coords.map(([lon, lat]) => lonLatToUsdXz(lon, lat));
  const dists = [0];
  for (let i = 1; i < xzPoints.length; i++) {
    const dx = xzPoints[i].x - xzPoints[i - 1].x;
    const dz = xzPoints[i].z - xzPoints[i - 1].z;
    dists.push(dists[i - 1] + Math.hypot(dx, dz));
  }
  const total = dists[dists.length - 1] || 1;
  const fallbackY = Number.isFinite(y1) ? y1 : DEFAULT_Y_CM;
  const points = xzPoints.map((xz, i) => {
    const t = dists[i] / total;
    const yCm = useDrape
      ? Number(draped![i])
      : Number.isFinite(y0) && Number.isFinite(y1)
        ? y0 + (y1 - y0) * t
        : fallbackY;
    return usdCmToMeters(xz.x, yCm, xz.z);
  });
  if (destSeat && points.length) {
    const last = points[points.length - 1];
    points[points.length - 1] = snapLastVertexToDest(last, destSeat, Boolean(route.usesGateZ));
  }
  return points;
}
