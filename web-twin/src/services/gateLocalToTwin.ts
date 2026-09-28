import { getSeatRecord } from '../features/venue/seats/seatsLookup';
import { gateLocalToWgs84, type GateLocalNode, type GateNodeModel, type GateNodeTable } from './gateNodes';
import { lonLatToUsdXz } from './worldToWgs84';

const CM_TO_M = 0.01;
const MIN_PAIRS = 32;

export type GateTwinMeters = { x: number; y: number; z: number };

/**
 * Similarity that maps GATE USDA local metres onto Twin ENU metres.
 * Fitted at runtime from GATE seat nodes ∩ Twin `seats_lookup.json` chairs.
 * Twin Y = yScale * GATE_z + yOffset. XY is yaw + uniform scale around centroids.
 */
export type GateTwinFit = {
  model: GateNodeModel;
  gateCx: number;
  gateCy: number;
  twinEast: number;
  twinNorth: number;
  yawRad: number;
  scale: number;
  yScale: number;
  yOffset: number;
  pairCount: number;
  rmsM: number;
};

/**
 * Enriched-seat Helmert (11 580 chairs). Used until a live table is fitted.
 * Do not use the CU city-tile bridge / foyer lift here — those stretch the bowl.
 */
export const FALLBACK_GATE_TWIN_FIT: GateTwinFit = {
  model: 'enriched',
  gateCx: 4263.125798959682,
  gateCy: -2222.054955780609,
  twinEast: 1.363151036269,
  twinNorth: -8.853648272884,
  yawRad: 0.006982937258,
  scale: 1.003420062243,
  yScale: 1.007101573487,
  yOffset: 17.644630664753,
  pairCount: 11580,
  rmsM: 0.1404,
};

const fits = new Map<GateNodeModel, GateTwinFit | null>();
const logged = new Set<GateNodeModel>();
let lastFit: GateTwinFit | null = null;

export function activeGateTwinFit(): GateTwinFit {
  return lastFit ?? FALLBACK_GATE_TWIN_FIT;
}

export function applyGateTwinYCm(gateZ: number, fit: Pick<GateTwinFit, 'yScale' | 'yOffset'> = activeGateTwinFit()): number {
  return (fit.yScale * gateZ + fit.yOffset) / CM_TO_M;
}

export function twinYCmToGateZ(
  worldYCm: number | undefined,
  fit: Pick<GateTwinFit, 'yScale' | 'yOffset'> = activeGateTwinFit(),
): number {
  const y = Number(worldYCm);
  if (!Number.isFinite(y) || !Number.isFinite(fit.yScale) || fit.yScale === 0) return 6.4235;
  return (y * CM_TO_M - fit.yOffset) / fit.yScale;
}

export function applyGateLocalToTwin(local: GateLocalNode, fit: GateTwinFit): GateTwinMeters {
  const cos = Math.cos(fit.yawRad);
  const sin = Math.sin(fit.yawRad);
  const ge = local.x - fit.gateCx;
  const gn = local.y - fit.gateCy;
  const east = fit.scale * (cos * ge - sin * gn) + fit.twinEast;
  const north = fit.scale * (sin * ge + cos * gn) + fit.twinNorth;
  return {
    x: east,
    y: fit.yScale * local.z + fit.yOffset,
    z: -north,
  };
}

function wgs84Fallback(local: GateLocalNode, fit: Pick<GateTwinFit, 'yScale' | 'yOffset'>): GateTwinMeters {
  const wgs = gateLocalToWgs84(local.x, local.y);
  const xz = lonLatToUsdXz(wgs.lon, wgs.lat);
  return {
    x: xz.x * CM_TO_M,
    y: fit.yScale * local.z + fit.yOffset,
    z: xz.z * CM_TO_M,
  };
}

function computeFit(table: GateNodeTable): GateTwinFit | null {
  const pairs: { gx: number; gy: number; gz: number; te: number; tn: number; ty: number }[] = [];
  for (const [seatId, nodeId] of table.seats) {
    const local = table.nodes.get(nodeId);
    const seat = getSeatRecord(seatId);
    if (!local || !seat) continue;
    pairs.push({ gx: local.x, gy: local.y, gz: local.z, te: seat.x, tn: -seat.z, ty: seat.y });
  }
  const n = pairs.length;
  if (n < MIN_PAIRS) return null;
  let cgx = 0;
  let cgy = 0;
  let cgz = 0;
  let ctx = 0;
  let cty = 0;
  let ctN = 0;
  for (const pair of pairs) {
    cgx += pair.gx;
    cgy += pair.gy;
    cgz += pair.gz;
    ctx += pair.te;
    cty += pair.ty;
    ctN += pair.tn;
  }
  cgx /= n;
  cgy /= n;
  cgz /= n;
  ctx /= n;
  cty /= n;
  ctN /= n;
  let sxx = 0;
  let sxy = 0;
  let syx = 0;
  let syy = 0;
  let gz2 = 0;
  let gzty = 0;
  for (const pair of pairs) {
    const ge = pair.gx - cgx;
    const gn = pair.gy - cgy;
    const te = pair.te - ctx;
    const tn = pair.tn - ctN;
    sxx += ge * te;
    sxy += ge * tn;
    syx += gn * te;
    syy += gn * tn;
    const dz = pair.gz - cgz;
    gz2 += dz * dz;
    gzty += dz * (pair.ty - cty);
  }
  const yawRad = Math.atan2(sxy - syx, sxx + syy);
  const cos = Math.cos(yawRad);
  const sin = Math.sin(yawRad);
  let num = 0;
  let den = 0;
  for (const pair of pairs) {
    const ge = pair.gx - cgx;
    const gn = pair.gy - cgy;
    const rotatedE = cos * ge - sin * gn;
    const rotatedN = sin * ge + cos * gn;
    num += rotatedE * (pair.te - ctx) + rotatedN * (pair.tn - ctN);
    den += rotatedE * rotatedE + rotatedN * rotatedN;
  }
  const scale = den > 0 ? num / den : 1;
  const yScale = gz2 > 0 ? gzty / gz2 : 1;
  const yOffset = cty - yScale * cgz;
  let sumSq = 0;
  for (const pair of pairs) {
    const ge = pair.gx - cgx;
    const gn = pair.gy - cgy;
    const east = scale * (cos * ge - sin * gn) + ctx;
    const north = scale * (sin * ge + cos * gn) + ctN;
    const y = yScale * pair.gz + yOffset;
    const dx = east - pair.te;
    const dy = y - pair.ty;
    const dNorth = north - pair.tn;
    sumSq += dx * dx + dy * dy + dNorth * dNorth;
  }
  return {
    model: table.model,
    gateCx: cgx,
    gateCy: cgy,
    twinEast: ctx,
    twinNorth: ctN,
    yawRad,
    scale,
    yScale,
    yOffset,
    pairCount: n,
    rmsM: Math.sqrt(sumSq / n),
  };
}

export function gateTwinFit(table: GateNodeTable): GateTwinFit | null {
  if (fits.has(table.model)) {
    const cached = fits.get(table.model) ?? null;
    if (cached) lastFit = cached;
    return cached;
  }
  const fit = computeFit(table);
  fits.set(table.model, fit);
  if (fit) {
    lastFit = fit;
    if (!logged.has(table.model)) {
      logged.add(table.model);
      console.info('[web-twin] GATE seat fit', {
        model: fit.model,
        pairs: fit.pairCount,
        yawDeg: (fit.yawRad * 180) / Math.PI,
        scale: fit.scale,
        yScale: fit.yScale,
        yOffset: fit.yOffset,
        rmsM: fit.rmsM,
      });
    }
  }
  return fit;
}

export function gateLocalToTwinMeters(local: GateLocalNode, table: GateNodeTable): GateTwinMeters {
  const fit = gateTwinFit(table);
  if (fit) return applyGateLocalToTwin(local, fit);
  return wgs84Fallback(local, FALLBACK_GATE_TWIN_FIT);
}
