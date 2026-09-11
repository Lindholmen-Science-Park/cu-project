import { lonLatToUsdXz, usdXzToLonLat } from '../../../services/worldToWgs84';
import type { WalkingRoute } from '../../navigation/routeTypes';
import type { SeatRecord, SeatWorldM } from './seatsLookup';

const CM_TO_M = 0.01;
const DEFAULT_Y_CM = 2200;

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

/** Lon/lat polyline → stadium metres, Y lerped in USD cm then converted. */
export function walkingRouteWorldMeters(route: WalkingRoute, destSeat?: SeatWorldM | null): SeatWorldM[] {
  const coords = route.coordinates;
  if (coords.length === 0) return [];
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
    const yCm = Number.isFinite(y0) && Number.isFinite(y1) ? y0 + (y1 - y0) * t : fallbackY;
    return usdCmToMeters(xz.x, yCm, xz.z);
  });
  if (destSeat && points.length) {
    points[points.length - 1] = { x: destSeat.x, y: destSeat.y, z: destSeat.z };
  }
  return points;
}
