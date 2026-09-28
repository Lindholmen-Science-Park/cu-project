import { VENUE_CENTER } from '../features/venue/seats/arenaShell';
import type { WalkingRoute } from '../features/navigation/routeTypes';
import { lonLatToUsdXz, usdXzToLonLat } from './worldToWgs84';

const CM_TO_M = 0.01;

export type GateCalibPivot = 'venue' | 'origin' | 'start';

/** Client-only GATE polyline tweak. Not a CU prefs / share field. */
export type GateCalib = {
  yawCwDeg: number;
  eastM: number;
  northM: number;
  yCm: number;
  pivot: GateCalibPivot;
};

export const IDENTITY_GATE_CALIB: GateCalib = {
  yawCwDeg: 0,
  eastM: 0,
  northM: 0,
  yCm: 0,
  pivot: 'start',
};

export function isIdentityGateCalib(calib: GateCalib): boolean {
  return (
    calib.yawCwDeg === 0 &&
    calib.eastM === 0 &&
    calib.northM === 0 &&
    calib.yCm === 0
  );
}

function rotateEastNorthCw(
  eastM: number,
  northM: number,
  pivotEastM: number,
  pivotNorthM: number,
  yawCwDeg: number,
): { eastM: number; northM: number } {
  const rad = (yawCwDeg * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const de = eastM - pivotEastM;
  const dn = northM - pivotNorthM;
  return {
    eastM: pivotEastM + de * cos + dn * sin,
    northM: pivotNorthM - de * sin + dn * cos,
  };
}

function usdToEastNorth(xCm: number, zCm: number): { eastM: number; northM: number } {
  return { eastM: xCm * CM_TO_M, northM: -zCm * CM_TO_M };
}

function eastNorthToUsd(eastM: number, northM: number): { x: number; z: number } {
  return { x: eastM / CM_TO_M, z: -northM / CM_TO_M };
}

function pivotEastNorth(calib: GateCalib, route: WalkingRoute | null): { eastM: number; northM: number } {
  if (calib.pivot === 'origin') return { eastM: 0, northM: 0 };
  // VENUE_CENTER is already metres (Three.js bowl frame), not USD centimetres.
  if (calib.pivot === 'venue' || !route) return { eastM: VENUE_CENTER.x, northM: -VENUE_CENTER.z };
  const first = route.coordinates[0];
  if (!first) return { eastM: 0, northM: 0 };
  const xz = lonLatToUsdXz(first[0], first[1]);
  return usdToEastNorth(xz.x, xz.z);
}

/** Rotate/offset GATE lon/lat + Y in Twin ENU. `gateDebug` stays the raw API snapshot. */
export function applyGateCalib(route: WalkingRoute | null, calib: GateCalib): WalkingRoute | null {
  if (!route) return null;
  if (isIdentityGateCalib(calib)) return route;
  const pivot = pivotEastNorth(calib, route);
  const coordinates = route.coordinates.map(([lon, lat]) => {
    const xz = lonLatToUsdXz(lon, lat);
    const en = usdToEastNorth(xz.x, xz.z);
    const rotated = rotateEastNorthCw(en.eastM, en.northM, pivot.eastM, pivot.northM, calib.yawCwDeg);
    const shifted = eastNorthToUsd(rotated.eastM + calib.eastM, rotated.northM + calib.northM);
    const ll = usdXzToLonLat(shifted.x, shifted.z);
    return [ll.lon, ll.lat] as [number, number];
  });
  const worldYCm =
    route.worldYCm && route.worldYCm.length === route.coordinates.length
      ? route.worldYCm.map((y) => y + calib.yCm)
      : route.worldYCm;
  const originWorldY = Number.isFinite(route.originWorldY) ? Number(route.originWorldY) + calib.yCm : route.originWorldY;
  const destWorldY = Number.isFinite(route.destWorldY) ? Number(route.destWorldY) + calib.yCm : route.destWorldY;
  return { ...route, coordinates, worldYCm, originWorldY, destWorldY };
}

/** Apply the same yaw/offset as the lemon path to Twin-metre XYZ (GATE node map). */
export function applyGateCalibToMeters(
  src: Float32Array,
  dest: Float32Array,
  calib: GateCalib,
  route: WalkingRoute | null,
): void {
  const n = Math.min(src.length, dest.length);
  if (isIdentityGateCalib(calib)) {
    dest.set(src.subarray(0, n));
    return;
  }
  const pivot = pivotEastNorth(calib, route);
  const liftM = calib.yCm * CM_TO_M;
  for (let i = 0; i + 2 < n; i += 3) {
    const en = { eastM: src[i], northM: -src[i + 2] };
    const rotated = rotateEastNorthCw(en.eastM, en.northM, pivot.eastM, pivot.northM, calib.yawCwDeg);
    dest[i] = rotated.eastM + calib.eastM;
    dest[i + 1] = src[i + 1] + liftM;
    dest[i + 2] = -(rotated.northM + calib.northM);
  }
}

export type GateCalibLiveStats = {
  destGapM?: number;
  headingDeltaDeg?: number;
  startJumpCm?: number;
  model?: string;
  drawSource?: string;
  startNodeUsed?: string;
  endNodeUsed?: string;
};

function reportNum(value: number | undefined, digits: number): string {
  return Number.isFinite(value) ? Number(value).toFixed(digits) : '—';
}

export function formatGateCalibReport(calib: GateCalib, live?: GateCalibLiveStats): string {
  return [
    'GATE calib (Web Twin, clockwise yaw from above)',
    `pivot: ${calib.pivot}`,
    `yawCwDeg: ${calib.yawCwDeg}`,
    `eastM: ${calib.eastM}`,
    `northM: ${calib.northM}`,
    `yCm: ${calib.yCm}`,
    `destGapM: ${reportNum(live?.destGapM, 2)}`,
    `headingDeltaDeg: ${reportNum(live?.headingDeltaDeg, 1)}`,
    `startJumpCm: ${reportNum(live?.startJumpCm, 0)}`,
    `model: ${live?.model ?? '—'}`,
    `drawSource: ${live?.drawSource ?? '—'}`,
    `startNode: ${live?.startNodeUsed ?? '—'}`,
    `endNode: ${live?.endNodeUsed ?? '—'}`,
  ].join('\n');
}
