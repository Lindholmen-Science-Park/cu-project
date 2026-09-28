import { distanceMeters } from '../../map/walkGeo';
import { lonLatToUsdXz, usdXzToLonLat } from '../../../services/worldToWgs84';
import type { WalkingRoute } from '../../navigation/routeTypes';

const CM_TO_M = 0.01;
const DENSIFY_M = 0.7;
const SNAP_RADIUS_M = 2.4;
const MAX_STEP_Y_CM = 65;
const MAGIC = 'ACFH';

type FloorGrid = {
  originX: number;
  originZ: number;
  cell: number;
  cols: number;
  rows: number;
  cells: Map<number, number[]>;
};

let loadPromise: Promise<FloorGrid | null> | null = null;

function floorHeightsUrl(): string {
  const base = import.meta.env.BASE_URL.endsWith('/') ? import.meta.env.BASE_URL : `${import.meta.env.BASE_URL}/`;
  return `${base}venue/floor_heights.bin`;
}

function parseFloorHeights(buffer: ArrayBuffer): FloorGrid {
  const view = new DataView(buffer);
  const magic = String.fromCharCode(view.getUint8(0), view.getUint8(1), view.getUint8(2), view.getUint8(3));
  if (magic !== MAGIC) throw new Error('floor_heights.bin: bad magic');
  const originX = view.getFloat32(6, true);
  const originZ = view.getFloat32(10, true);
  const cell = view.getFloat32(14, true);
  const cols = view.getUint16(18, true);
  const rows = view.getUint16(20, true);
  const occupied = view.getUint32(22, true);
  let offset = 26;
  const cells = new Map<number, number[]>();
  for (let i = 0; i < occupied; i += 1) {
    const index = view.getUint32(offset, true);
    const count = view.getUint8(offset + 4);
    offset += 5;
    const ys: number[] = [];
    for (let k = 0; k < count; k += 1) {
      ys.push(view.getUint16(offset, true));
      offset += 2;
    }
    cells.set(index, ys);
  }
  return { originX, originZ, cell, cols, rows, cells };
}

export function loadFloorHeights(): Promise<FloorGrid | null> {
  if (!loadPromise) {
    loadPromise = fetch(floorHeightsUrl())
      .then((res) => {
        if (!res.ok) return null;
        return res.arrayBuffer().then(parseFloorHeights);
      })
      .catch(() => null);
  }
  return loadPromise;
}

function cellIndex(grid: FloorGrid, ix: number, iz: number): number | null {
  if (ix < 0 || iz < 0 || ix >= grid.cols || iz >= grid.rows) return null;
  return iz * grid.cols + ix;
}

function cellOf(grid: FloorGrid, xM: number, zM: number): { ix: number; iz: number } {
  return {
    ix: Math.floor((xM - grid.originX) / grid.cell),
    iz: Math.floor((zM - grid.originZ) / grid.cell),
  };
}

function cellCenter(grid: FloorGrid, ix: number, iz: number): { x: number; z: number } {
  return {
    x: grid.originX + (ix + 0.5) * grid.cell,
    z: grid.originZ + (iz + 0.5) * grid.cell,
  };
}

function closestY(ys: number[], preferY: number): number {
  let best = ys[0];
  let bestD = Math.abs(best - preferY);
  for (let i = 1; i < ys.length; i += 1) {
    const d = Math.abs(ys[i] - preferY);
    if (d < bestD) {
      best = ys[i];
      bestD = d;
    }
  }
  return best;
}

function bandY(ys: number[], prevY: number, lerpY: number, maxStepYCm: number): number | null {
  const near = ys.filter((y) => Math.abs(y - prevY) <= maxStepYCm || Math.abs(y - lerpY) <= maxStepYCm);
  if (!near.length) return null;
  return closestY(near, prevY);
}

type Snap = { xM: number; zM: number; yCm: number };

function snapToFloor(
  grid: FloorGrid,
  xM: number,
  zM: number,
  prevY: number,
  lerpY: number,
  moveXz: boolean,
  snapRadiusM: number,
  maxStepYCm: number,
  pullXz: boolean,
): Snap {
  const maxCells = Math.ceil(snapRadiusM / grid.cell);
  const maxR2 = snapRadiusM * snapRadiusM;
  let sticky: Snap | null = null;
  let stickyD2 = Infinity;
  const origin = cellOf(grid, xM, zM);
  const originIndex = cellIndex(grid, origin.ix, origin.iz);
  const hereY = originIndex !== null ? bandY(grid.cells.get(originIndex) ?? [], prevY, lerpY, maxStepYCm) : null;
  for (let diz = -maxCells; diz <= maxCells; diz += 1) {
    for (let dix = -maxCells; dix <= maxCells; dix += 1) {
      const ix = origin.ix + dix;
      const iz = origin.iz + diz;
      const index = cellIndex(grid, ix, iz);
      if (index === null) continue;
      const ys = grid.cells.get(index);
      if (!ys?.length) continue;
      const yCm = bandY(ys, prevY, lerpY, maxStepYCm);
      if (yCm === null) continue;
      const center = cellCenter(grid, ix, iz);
      const d2 = (center.x - xM) ** 2 + (center.z - zM) ** 2;
      if (d2 > maxR2) continue;
      if (d2 < stickyD2) {
        sticky = { xM: center.x, zM: center.z, yCm };
        stickyD2 = d2;
      }
    }
  }
  if (!moveXz) return { xM, zM, yCm: hereY ?? sticky?.yCm ?? prevY };
  if (pullXz && sticky) return sticky;
  if (hereY !== null) return { xM, zM, yCm: hereY };
  if (sticky) return sticky;
  return { xM, zM, yCm: prevY };
}

function densifyCoordinates(
  coordinates: [number, number][],
  worldYCm?: number[],
): { coordinates: [number, number][]; worldYCm?: number[] } {
  if (coordinates.length < 2) return { coordinates: coordinates.slice(), worldYCm };
  const hasY = Boolean(worldYCm && worldYCm.length === coordinates.length);
  const out: [number, number][] = [coordinates[0]];
  const outY: number[] | undefined = hasY ? [Number(worldYCm![0])] : undefined;
  for (let i = 1; i < coordinates.length; i += 1) {
    const a = lonLatToUsdXz(coordinates[i - 1][0], coordinates[i - 1][1]);
    const b = lonLatToUsdXz(coordinates[i][0], coordinates[i][1]);
    const distM = Math.hypot((b.x - a.x) * CM_TO_M, (b.z - a.z) * CM_TO_M);
    const steps = Math.max(1, Math.round(distM / DENSIFY_M));
    const y0 = hasY ? Number(worldYCm![i - 1]) : undefined;
    const y1 = hasY ? Number(worldYCm![i]) : undefined;
    for (let k = 1; k < steps; k += 1) {
      const t = k / steps;
      const lonlat = usdXzToLonLat(a.x + (b.x - a.x) * t, a.z + (b.z - a.z) * t);
      out.push([lonlat.lon, lonlat.lat]);
      if (outY && y0 !== undefined && y1 !== undefined) outY.push(y0 + (y1 - y0) * t);
    }
    out.push(coordinates[i]);
    if (outY && y1 !== undefined) outY.push(y1);
  }
  return { coordinates: out, worldYCm: outY };
}

function lerpY(originY: number, destY: number, t: number): number {
  return originY + (destY - originY) * t;
}

export type DrapeOptions = {
  /** Prefer GATE (or route) Y when picking a shell floor. */
  preferRouteY?: boolean;
  snapRadiusM?: number;
  maxStepYCm?: number;
  /** Pull interior vertices onto the nearest walkable cell (GATE graph ≠ Twin corridors). */
  pullXz?: boolean;
  pinEndY?: boolean;
};

/** Indoor polyline → walkable shell floors. GATE supplies topology; the grid supplies Twin XZ/Y. */
export async function drapeWalkingRoute(route: WalkingRoute, options: DrapeOptions = {}): Promise<WalkingRoute> {
  if (!route.indoorVenue || route.coordinates.length < 2) return route;
  const grid = await loadFloorHeights();
  if (!grid) return route;
  const densified = densifyCoordinates(route.coordinates, route.worldYCm);
  const coordinates = densified.coordinates;
  const densifiedY = densified.worldYCm;
  const originY = Number.isFinite(route.originWorldY) ? Number(route.originWorldY) : Number(route.destWorldY);
  const destY = Number.isFinite(route.destWorldY) ? Number(route.destWorldY) : originY;
  const fallbackOrigin = Number.isFinite(originY) ? originY : 2200;
  const snapRadiusM = options.snapRadiusM ?? SNAP_RADIUS_M;
  const maxStepYCm = options.maxStepYCm ?? MAX_STEP_Y_CM;
  const pullXz = options.pullXz === true;
  const pinEndY = options.pinEndY !== false;
  const worldYCm: number[] = [];
  const draped: [number, number][] = [];
  let prevY = fallbackOrigin;
  const last = coordinates.length - 1;
  for (let i = 0; i < coordinates.length; i += 1) {
    const xz = lonLatToUsdXz(coordinates[i][0], coordinates[i][1]);
    const xM = xz.x * CM_TO_M;
    const zM = xz.z * CM_TO_M;
    const t = last > 0 ? i / last : 1;
    const routeY = densifiedY && Number.isFinite(densifiedY[i]) ? Number(densifiedY[i]) : undefined;
    const lerpYcm =
      options.preferRouteY && routeY !== undefined
        ? routeY
        : Number.isFinite(originY) && Number.isFinite(destY)
          ? lerpY(originY, destY, t)
          : prevY;
    const preferY = options.preferRouteY && routeY !== undefined ? routeY : prevY;
    const moveXz = i > 0 && i < last;
    const snap = snapToFloor(grid, xM, zM, preferY, lerpYcm, moveXz, snapRadiusM, maxStepYCm, pullXz);
    prevY = snap.yCm;
    if (moveXz && (Math.abs(snap.xM - xM) > 0.05 || Math.abs(snap.zM - zM) > 0.05)) {
      const ll = usdXzToLonLat(snap.xM / CM_TO_M, snap.zM / CM_TO_M);
      draped.push([ll.lon, ll.lat]);
    } else {
      draped.push(coordinates[i]);
    }
    worldYCm.push(snap.yCm);
  }
  if (Number.isFinite(originY)) worldYCm[0] = originY;
  if (pinEndY && Number.isFinite(destY)) worldYCm[worldYCm.length - 1] = destY;
  let meters = 0;
  for (let i = 1; i < draped.length; i += 1) {
    meters += distanceMeters(
      { lng: draped[i - 1][0], lat: draped[i - 1][1] },
      { lng: draped[i][0], lat: draped[i][1] },
    );
  }
  return {
    ...route,
    coordinates: draped,
    worldYCm,
    distanceMeters: meters > 0.5 ? meters : route.distanceMeters,
  };
}
