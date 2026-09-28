import { distanceMeters } from '../features/map/walkGeo';
import { CU_ENTRANCE_SPAWN } from './cmsEntrance';
import { applyGateTwinYCm, gateLocalToTwinMeters, gateTwinFit, twinYCmToGateZ } from './gateLocalToTwin';
import { loadGateNodeTable, lookupGateNode, lookupGateSeatNode, type GateNodeTable } from './gateNodes';
import { WALK_SPEED_M_PER_S, type LngLat, type WalkingPath } from './mapboxDirections';
import { lonLatToUsdXz, usdXzToLonLat } from './worldToWgs84';

export const DEFAULT_GATE_ROUTE_URL = 'https://citylab.gate-ai.eu/wayfinding/api/route';

/** Gate start/end must snap within ~50 m of a node. */
export const GATE_SNAP_METERS = 50;

const GATE_FOYER_RH2000 = 6.4235;
/** GATE Cesium-style upper bowl; not the parkett band (~20 m) used for seats. */
const GATE_BOWL_RH2000 = 35;
/**
 * Upper walkway / mezz cluster (spawn-nearest node 13678 is z≈8.55).
 * Aula / FOAJÉ sits at ~6.42 — do not treat the two as one “foyer” band.
 */
const GATE_MEZZANINE_RH2000 = 8;
/** Above foyer/mezzanine: CU dest P-35-5 is 20.66 RH2000. */
const GATE_PARKETT_RH2000 = 12;

function roundRh2000(value: number): number {
  return Math.round(value * 100) / 100;
}

export type GatePoint = {
  lon: number;
  lat: number;
  rh2000: number;
};

/**
 * USD cm → Gate graph `z`. Inverse of the seat-fitted Twin Y (not the CU city-tile bridge).
 * Values below 5 m are clamped to the FOAJÉ node so a linoleum pose does not snap basement.
 */
export function worldYToRh2000(worldY: number | undefined): number {
  const z = twinYCmToGateZ(worldY);
  if (!Number.isFinite(z) || z < 5) return GATE_FOYER_RH2000;
  return roundRh2000(z);
}

/** GATE waypoint z → USD cm via the seat Helmert (`TwinY ≈ 1.007 z + 17.65` on enriched). */
export function rh2000ToWorldYCm(rh2000: number): number {
  return applyGateTwinYCm(rh2000);
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

function readResolvedNode(payload: unknown): { node: string; distanceM: number; level: number } | null {
  const rec = asRecord(payload);
  if (!rec || rec.ok !== true) return null;
  const node = String(rec.node || '').trim();
  if (!node) return null;
  const distanceM = Number(rec.distance_m);
  const level = Number(rec.level);
  return {
    node,
    distanceM: Number.isFinite(distanceM) ? distanceM : NaN,
    level: Number.isFinite(level) ? level : NaN,
  };
}

export type GateGraphModel = 'enriched' | 'original';

export const DEFAULT_GATE_MODEL: GateGraphModel = 'enriched';

export function isGateGraphModel(value: string): value is GateGraphModel {
  return value === 'enriched' || value === 'original';
}

/**
 * Temporary research spawn: GATE POI `node_id` 10560148 (Node_11977 / `_node_number` 455, FOAJÉ).
 * Lon/lat/Y are the seat-fitted Twin pose of USDA 455 (enriched z 6.42; original USDA z is 7.9).
 * Opt-in: `?gateNode=455`. Default spawn is CMS, else CU `PlayerSpawnPoint_01`.
 */
export const GATE_FOYER_START = {
  nodeId: 10560148,
  sourceIndex: 11977,
  nodeNumber: '455',
  lon: 11.987819985556891,
  lat: 57.69872533259338,
  rh2000: GATE_FOYER_RH2000,
} as const;

export type GateFloorBand = 'basement' | 'exterior' | 'foyer' | 'mezzanine' | 'parkett' | 'bowl';

export type GateSnapDebug = {
  node: string;
  distanceM: number;
  level: number;
};

export type GateDrawSource = 'shortest-path' | 'route';

export type GateDebugProbe = {
  requestStart: GatePoint;
  requestDest: GatePoint;
  resolveStart: GateSnapDebug | null;
  resolveDest: GateSnapDebug | null;
  shortestByNode: boolean;
  waypointCount: number;
  firstRh2000?: number;
  lastRh2000?: number;
  rh2000Min?: number;
  rh2000Max?: number;
  firstWorldYCm?: number;
  lastWorldYCm?: number;
  model: GateGraphModel;
  drawSource: GateDrawSource;
  startNodeUsed?: string;
  endNodeUsed?: string;
  pathNodeIds?: string[];
};

export function gateFloorBand(rh2000: number | undefined): GateFloorBand | null {
  const z = Number(rh2000);
  if (!Number.isFinite(z)) return null;
  if (z < 5) return 'basement';
  if (z < 6.2) return 'exterior';
  if (z < GATE_MEZZANINE_RH2000) return 'foyer';
  if (z < GATE_PARKETT_RH2000) return 'mezzanine';
  if (z < GATE_BOWL_RH2000) return 'parkett';
  return 'bowl';
}

/** Plaza / linoleum / FOAJÉ start on the aula graph — not the walkway above. */
export function indoorStartBand(rh2000: number | undefined): GateFloorBand | null {
  const band = gateFloorBand(rh2000);
  if (band === 'basement' || band === 'exterior' || band === 'foyer') return 'foyer';
  return band;
}

/** Keep in sync with `extract_gate_nodes.py` EDGE_TYPES. */
const GATE_EDGE_ENTRANCE = 15;
const GATE_EDGE_EVAC = 16;
/** Already in the aula — closer than the plaza-to-side-evac snap (~33 m). */
const INSIDE_FOYER_XZ_M = 12;

const linkedIdsByTable = new WeakMap<GateNodeTable, Set<string>>();
const incidentTypesByTable = new WeakMap<GateNodeTable, Map<string, Set<number>>>();

function linkedNodeIds(table: GateNodeTable): Set<string> {
  const cached = linkedIdsByTable.get(table);
  if (cached) return cached;
  const linked = new Set<string>();
  for (const edge of table.edges) {
    linked.add(edge.from);
    linked.add(edge.to);
  }
  linkedIdsByTable.set(table, linked);
  return linked;
}

function incidentEdgeTypes(table: GateNodeTable): Map<string, Set<number>> {
  const cached = incidentTypesByTable.get(table);
  if (cached) return cached;
  const types = new Map<string, Set<number>>();
  const add = (id: string, type: number) => {
    const set = types.get(id);
    if (set) set.add(type);
    else types.set(id, new Set([type]));
  };
  for (const edge of table.edges) {
    add(edge.from, edge.type);
    add(edge.to, edge.type);
  }
  incidentTypesByTable.set(table, types);
  return types;
}

function frontDoorTwinXZ(): { x: number; z: number } {
  return { x: CU_ENTRANCE_SPAWN.x * 0.01, z: CU_ENTRANCE_SPAWN.z * 0.01 };
}

function nodeDistanceTo(
  table: GateNodeTable,
  id: string,
  atTwin: { x: number; z: number },
): number {
  const local = lookupGateNode(table, id);
  if (!local) return Infinity;
  const twin = gateLocalToTwinMeters(local, table);
  return Math.hypot(twin.x - atTwin.x, twin.z - atTwin.z);
}

/**
 * Public door on GATE's graph (`entrance_connector`), plaza/aula height.
 * Evac links are normally closed doors — CU NavMesh colliders skip them; GATE does not.
 */
function nearestEntranceConnector(
  table: GateNodeTable,
  atTwin: { x: number; z: number },
  maxXzM = GATE_SNAP_METERS,
): { id: string; distanceM: number } | null {
  const linked = linkedNodeIds(table);
  const types = incidentEdgeTypes(table);
  let bestId = '';
  let best = Infinity;
  for (const [id, local] of table.nodes) {
    const band = gateFloorBand(local.z);
    if (band !== 'exterior' && band !== 'foyer') continue;
    if (linked.size > 0 && !linked.has(id)) continue;
    if (!types.get(id)?.has(GATE_EDGE_ENTRANCE)) continue;
    const twin = gateLocalToTwinMeters(local, table);
    const d = Math.hypot(twin.x - atTwin.x, twin.z - atTwin.z);
    if (d < best) {
      best = d;
      bestId = id;
    }
  }
  return bestId && best <= maxXzM ? { id: bestId, distanceM: best } : null;
}

/**
 * Nearest walkable GATE node on `band`, XZ only.
 * 3D nearest from the plaza sits on the mezzanine walkway (~4 m above the aula).
 */
export function nearestNodeInBand(
  table: GateNodeTable,
  atTwin: { x: number; z: number },
  band: GateFloorBand,
  maxXzM = GATE_SNAP_METERS,
): { id: string; distanceM: number } | null {
  const linked = linkedNodeIds(table);
  let bestId = '';
  let best = Infinity;
  for (const [id, local] of table.nodes) {
    if (gateFloorBand(local.z) !== band) continue;
    if (linked.size > 0 && !linked.has(id)) continue;
    const twin = gateLocalToTwinMeters(local, table);
    const d = Math.hypot(twin.x - atTwin.x, twin.z - atTwin.z);
    if (d < best) {
      best = d;
      bestId = id;
    }
  }
  return bestId && best <= maxXzM ? { id: bestId, distanceM: best } : null;
}

/**
 * Plaza / linoleum: CU front door (`PlayerSpawnPoint_Entrance`), not the nearest aula
 * fill behind a closed emergency exit. Once inside the aula, stay on that deck.
 */
export function pickIndoorStartNode(
  table: GateNodeTable,
  atTwin: { x: number; z: number },
  band: GateFloorBand,
  maxXzM = GATE_SNAP_METERS,
): { id: string; distanceM: number } | null {
  if (band === 'foyer') {
    const types = incidentEdgeTypes(table);
    const inside = nearestNodeInBand(table, atTwin, 'foyer', INSIDE_FOYER_XZ_M);
    if (inside && !types.get(inside.id)?.has(GATE_EDGE_EVAC)) return inside;
    const doorHit = nearestEntranceConnector(table, frontDoorTwinXZ(), maxXzM);
    if (doorHit) {
      return { id: doorHit.id, distanceM: nodeDistanceTo(table, doorHit.id, atTwin) };
    }
  }
  return nearestNodeInBand(table, atTwin, band, maxXzM);
}

function readWaypoints(payload: unknown): {
  coordinates: [number, number][];
  worldYCm: number[];
  rh2000: number[];
} | null {
  const rec = asRecord(payload);
  const raw = rec?.waypoints;
  if (!Array.isArray(raw) || raw.length < 2) return null;
  const coordinates: [number, number][] = [];
  const worldYCm: number[] = [];
  const rh2000: number[] = [];
  let missingZ = 0;
  for (const item of raw) {
    const wp = asRecord(item);
    if (!wp) return null;
    const lon = Number(wp.x);
    const lat = Number(wp.y);
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) return null;
    coordinates.push([lon, lat]);
    const z = Number(wp.z);
    if (Number.isFinite(z)) {
      rh2000.push(z);
      worldYCm.push(rh2000ToWorldYCm(z));
    } else missingZ += 1;
  }
  if (coordinates.length < 2) return null;
  if (missingZ > 0 || worldYCm.length !== coordinates.length) {
    console.info('[web-twin] GATE waypoints missing z', { n: coordinates.length, missingZ });
    return { coordinates, worldYCm: [], rh2000: [] };
  }
  const zMin = Math.min(...rh2000);
  const zMax = Math.max(...rh2000);
  console.info('[web-twin] GATE z research', {
    n: coordinates.length,
    rh2000: { min: zMin, max: zMax },
    worldYCm: { min: Math.min(...worldYCm), max: Math.max(...worldYCm) },
    conversion: 'TwinY = yScale * z + yOffset (seat Helmert)',
  });
  return { coordinates, worldYCm, rh2000 };
}

export function gateApiBase(url: string): string {
  const trimmed = String(url || '').replace(/\/+$/, '');
  if (trimmed.endsWith('/route')) return trimmed.slice(0, -'/route'.length);
  return trimmed;
}

function pathLengthMeters(coordinates: [number, number][]): number {
  let meters = 0;
  for (let i = 1; i < coordinates.length; i += 1) {
    meters += distanceMeters(
      { lng: coordinates[i - 1][0], lat: coordinates[i - 1][1] },
      { lng: coordinates[i][0], lat: coordinates[i][1] },
    );
  }
  return meters;
}

async function gatePost(
  base: string,
  path: string,
  body: unknown,
  apiKey: string,
  signal?: AbortSignal,
): Promise<unknown | null> {
  if (!base) return null;
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  };
  if (apiKey) headers['X-API-Key'] = apiKey;
  try {
    const response = await fetch(`${base}${path}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal,
    });
    if (!response.ok) {
      console.info('[web-twin] GATE HTTP', path, response.status);
      return null;
    }
    return await response.json();
  } catch (error) {
    if (signal?.aborted || (error instanceof DOMException && error.name === 'AbortError')) {
      throw error;
    }
    return null;
  }
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function worldYCmFromSteps(coordinates: [number, number][], payload: unknown): number[] | undefined {
  const rec = asRecord(payload);
  const raw = rec?.steps;
  if (!Array.isArray(raw) || raw.length === 0) return undefined;
  const samples: { along: number; z: number }[] = [];
  let along = 0;
  for (const item of raw) {
    const step = asRecord(item);
    if (!step) continue;
    const z0 = Number(step.from_z);
    const z1 = Number(step.to_z);
    const length = Number(step.length);
    if (samples.length === 0 && Number.isFinite(z0)) samples.push({ along: 0, z: z0 });
    along += Number.isFinite(length) && length > 0 ? length : 0;
    const z = Number.isFinite(z1) ? z1 : z0;
    if (Number.isFinite(z)) samples.push({ along, z });
  }
  if (samples.length < 2) return undefined;
  const total = samples[samples.length - 1].along || 1;
  const coordAlong = [0];
  for (let i = 1; i < coordinates.length; i += 1) {
    coordAlong.push(
      coordAlong[i - 1] +
        distanceMeters(
          { lng: coordinates[i - 1][0], lat: coordinates[i - 1][1] },
          { lng: coordinates[i][0], lat: coordinates[i][1] },
        ),
    );
  }
  const coordTotal = coordAlong[coordAlong.length - 1] || 1;
  return coordinates.map((_, i) => {
    const target = (coordAlong[i] / coordTotal) * total;
    let k = 1;
    while (k < samples.length - 1 && samples[k].along < target) k += 1;
    const end = samples[k];
    const start = samples[k - 1];
    const span = end.along - start.along;
    const t = span > 0 ? (target - start.along) / span : 1;
    return rh2000ToWorldYCm(lerp(start.z, end.z, t));
  });
}

function asNodeId(value: unknown): string {
  if (typeof value === 'string' || typeof value === 'number') return String(value).trim();
  const rec = asRecord(value);
  if (!rec) return '';
  return String(rec.node ?? rec._node_number ?? rec.node_number ?? rec.to_node ?? '').trim();
}

function readPathNodes(payload: unknown): string[] | null {
  const rec = asRecord(payload);
  if (!rec || rec.ok !== true) return null;
  const raw = rec.path_nodes;
  if (Array.isArray(raw) && raw.length >= 2) {
    const nodes = raw.map(asNodeId).filter(Boolean);
    if (nodes.length >= 2) return nodes;
  }
  const steps = rec.steps;
  if (!Array.isArray(steps) || steps.length === 0) return null;
  const nodes: string[] = [];
  for (const item of steps) {
    const step = asRecord(item);
    if (!step) continue;
    const from = asNodeId(step.from_node);
    const to = asNodeId(step.to_node);
    if (from && (nodes.length === 0 || nodes[nodes.length - 1] !== from)) nodes.push(from);
    if (to) nodes.push(to);
  }
  return nodes.length >= 2 ? nodes : null;
}

function polylineFromGateNodes(
  nodeIds: string[],
  table: GateNodeTable,
): {
  coordinates: [number, number][];
  worldYCm: number[];
  rh2000: number[];
} | null {
  const coordinates: [number, number][] = [];
  const worldYCm: number[] = [];
  const rh2000: number[] = [];
  for (const id of nodeIds) {
    const local = lookupGateNode(table, id);
    if (!local) return null;
    const twin = gateLocalToTwinMeters(local, table);
    const wgs = usdXzToLonLat(twin.x * 100, twin.z * 100);
    coordinates.push([wgs.lon, wgs.lat]);
    rh2000.push(local.z);
    worldYCm.push(twin.y * 100);
  }
  return coordinates.length >= 2 ? { coordinates, worldYCm, rh2000 } : null;
}

function localStartNode(table: GateNodeTable | null, start: GatePoint): string | null {
  const band = indoorStartBand(start.rh2000);
  if (!table || !band) return null;
  const xz = lonLatToUsdXz(start.lon, start.lat);
  const hit = pickIndoorStartNode(table, { x: xz.x * 0.01, z: xz.z * 0.01 }, band);
  return hit?.id ?? null;
}

function nodeOnBand(table: GateNodeTable | null, nodeId: string | undefined, band: GateFloorBand | null): boolean {
  if (!table || !nodeId || !band) return false;
  const local = lookupGateNode(table, nodeId);
  return Boolean(local) && gateFloorBand(local?.z) === band;
}

export function destSeatIdFromPin(pinId: string | undefined): string | undefined {
  const raw = String(pinId || '').trim();
  if (raw.toLowerCase().startsWith('seat:')) return raw.slice(5).trim().toUpperCase() || undefined;
  return undefined;
}

function walkingPathFromParsed(options: {
  parsed: { coordinates: [number, number][]; worldYCm: number[]; rh2000: number[] };
  meters: number;
  durationSeconds?: number;
  start: GatePoint;
  dest: GatePoint;
  resolveStart: GateSnapDebug | null;
  resolveDest: GateSnapDebug | null;
  shortestByNode: boolean;
  model: GateGraphModel;
  drawSource: GateDrawSource;
  startNodeUsed?: string;
  endNodeUsed?: string;
  pathNodeIds?: string[];
}): WalkingPath {
  const { parsed, meters, start, dest, resolveStart, resolveDest, shortestByNode, model, drawSource } = options;
  const { coordinates, rh2000, worldYCm } = parsed;
  const firstRh = rh2000[0];
  const lastRh = rh2000[rh2000.length - 1];
  const heights = worldYCm.length === coordinates.length ? worldYCm : undefined;
  const gateDebug: GateDebugProbe = {
    requestStart: start,
    requestDest: dest,
    resolveStart,
    resolveDest,
    shortestByNode,
    waypointCount: coordinates.length,
    firstRh2000: firstRh,
    lastRh2000: lastRh,
    rh2000Min: rh2000.length ? Math.min(...rh2000) : undefined,
    rh2000Max: rh2000.length ? Math.max(...rh2000) : undefined,
    firstWorldYCm: heights?.[0],
    lastWorldYCm: heights && heights.length ? heights[heights.length - 1] : undefined,
    model,
    drawSource,
    startNodeUsed: options.startNodeUsed,
    endNodeUsed: options.endNodeUsed,
    pathNodeIds: options.pathNodeIds,
  };
  return {
    coordinates,
    distanceMeters: meters,
    durationSeconds:
      Number.isFinite(options.durationSeconds) && Number(options.durationSeconds) > 0
        ? Number(options.durationSeconds)
        : meters / WALK_SPEED_M_PER_S,
    source: 'gate',
    worldYCm: heights,
    gateDebug,
  };
}

export async function fetchGateWalkingPath(options: {
  url: string;
  apiKey: string;
  start: GatePoint;
  dest: GatePoint;
  accessibleRoute?: boolean;
  preferElevator?: boolean;
  model?: GateGraphModel;
  destSeatId?: string;
  signal?: AbortSignal;
  /** Indoor click-walk: only GATE nodes, no `/route` or lat/lon fallback. */
  nodesOnly?: boolean;
  /** Reject resolve-node snaps farther than this (metres). */
  maxResolveMeters?: number;
}): Promise<WalkingPath | null> {
  const {
    url,
    apiKey,
    start,
    dest,
    accessibleRoute = false,
    preferElevator = false,
    model = DEFAULT_GATE_MODEL,
    destSeatId,
    signal,
    nodesOnly = false,
    maxResolveMeters,
  } = options;
  const base = gateApiBase(url);
  if (!base) return null;
  const routeBody = {
    start: { x: start.lon, y: start.lat, z: start.rh2000 },
    destination: { x: dest.lon, y: dest.lat, z: dest.rh2000 },
    options: {
      accessibleRoute: Boolean(accessibleRoute),
      preferElevator: Boolean(preferElevator),
    },
    model,
  };
  const shortestLatLon = {
    start_lat: start.lat,
    start_lon: start.lon,
    start_z: start.rh2000,
    end_lat: dest.lat,
    end_lon: dest.lon,
    end_z: dest.rh2000,
    model,
    wheelchair: Boolean(accessibleRoute),
    enhanced: true,
    route_mode: 'composite',
  };
  const resolveBody = (point: GatePoint) => ({
    lat: point.lat,
    lon: point.lon,
    z: point.rh2000,
    model,
  });
  try {
    const [startSnap, destSnap, table] = await Promise.all([
      gatePost(base, '/resolve-node', resolveBody(start), apiKey, signal),
      gatePost(base, '/resolve-node', resolveBody(dest), apiKey, signal),
      loadGateNodeTable(model),
    ]);
    if (signal?.aborted) return null;
    if (table) gateTwinFit(table);
    const startResolved = readResolvedNode(startSnap);
    const destResolved = readResolvedNode(destSnap);
    const startBand = indoorStartBand(start.rh2000);
    const localStart = localStartNode(table, start);
    const resolvedOnStartBand = nodeOnBand(table, startResolved?.node, startBand);
    const startNodeUsed =
      localStart ?? (resolvedOnStartBand ? startResolved?.node : undefined) ?? (!startBand ? startResolved?.node : undefined);
    const endNodeUsed = lookupGateSeatNode(table, destSeatId) ?? destResolved?.node;
    const snapTooFar = (resolved: { distanceM: number } | null): boolean =>
      !resolved ||
      (Number.isFinite(maxResolveMeters) &&
        Number.isFinite(resolved.distanceM) &&
        resolved.distanceM > Number(maxResolveMeters));
    if (nodesOnly) {
      if (!endNodeUsed || snapTooFar(destResolved)) return null;
      if (!startNodeUsed) return null;
      if (!localStart && snapTooFar(startResolved)) return null;
    }
    const shortestNodeBody =
      startNodeUsed && endNodeUsed
        ? {
            start_node: startNodeUsed,
            end_node: endNodeUsed,
            model,
            wheelchair: Boolean(accessibleRoute),
            enhanced: true,
            route_mode: 'composite',
          }
        : null;
    let shortest = shortestNodeBody
      ? await gatePost(base, '/shortest-path', shortestNodeBody, apiKey, signal)
      : null;
    if (signal?.aborted) return null;
    if (!readPathNodes(shortest) && !nodesOnly) {
      shortest = await gatePost(base, '/shortest-path', shortestLatLon, apiKey, signal);
    }
    if (signal?.aborted) return null;
    const pathNodes = readPathNodes(shortest);
    const shortestRec = asRecord(shortest);
    const nodeLine = pathNodes && table ? polylineFromGateNodes(pathNodes, table) : null;
    if (nodeLine) {
      const distance = Number(shortestRec?.path_length);
      const meters = Number.isFinite(distance) && distance > 0 ? distance : pathLengthMeters(nodeLine.coordinates);
      console.info('[web-twin] GATE shortest-path draw', {
        model,
        startNodeUsed,
        startBand,
        localStart,
        resolveStart: startResolved?.node,
        endNodeUsed,
        destSeatId,
        nodes: pathNodes?.length,
        pathLength: distance,
        floor: {
          start: gateFloorBand(start.rh2000),
          dest: gateFloorBand(dest.rh2000),
          first: gateFloorBand(nodeLine.rh2000[0]),
          last: gateFloorBand(nodeLine.rh2000[nodeLine.rh2000.length - 1]),
        },
      });
      return walkingPathFromParsed({
        parsed: nodeLine,
        meters,
        start,
        dest,
        resolveStart: startResolved,
        resolveDest: destResolved,
        shortestByNode: Boolean(shortestNodeBody),
        model,
        drawSource: 'shortest-path',
        startNodeUsed,
        endNodeUsed,
        pathNodeIds: pathNodes ?? undefined,
      });
    }
    if (nodesOnly) return null;
    const routePayload = await gatePost(base, '/route', routeBody, apiKey, signal);
    if (signal?.aborted) return null;
    const parsed = readWaypoints(routePayload);
    if (!parsed) return null;
    const rec = asRecord(routePayload);
    const routeDistance = Number(rec?.distanceMeters);
    const duration = Number(rec?.estimatedDurationSeconds);
    const distance = Number(shortestRec?.path_length);
    const meters =
      Number.isFinite(distance) && distance > 0
        ? distance
        : Number.isFinite(routeDistance) && routeDistance > 0
          ? routeDistance
          : pathLengthMeters(parsed.coordinates);
    const stepHeights = worldYCmFromSteps(parsed.coordinates, shortest);
    const worldYCm =
      parsed.worldYCm.length === parsed.coordinates.length ? parsed.worldYCm : stepHeights ?? [];
    console.info('[web-twin] GATE /route fallback', {
      model,
      startNodeUsed,
      endNodeUsed,
      shortestOk: Boolean(shortestRec?.ok),
      pathNodes: pathNodes?.length ?? 0,
      table: Boolean(table),
      routeWaypoints: parsed.coordinates.length,
    });
    return walkingPathFromParsed({
      parsed: { ...parsed, worldYCm },
      meters,
      durationSeconds: duration,
      start,
      dest,
      resolveStart: startResolved,
      resolveDest: destResolved,
      shortestByNode: Boolean(shortestNodeBody),
      model,
      drawSource: 'route',
      startNodeUsed,
      endNodeUsed,
    });
  } catch (error) {
    if (signal?.aborted || (error instanceof DOMException && error.name === 'AbortError')) {
      return null;
    }
    return null;
  }
}

export function toGatePoint(point: LngLat, worldY?: number): GatePoint {
  return { lon: point.lon, lat: point.lat, rh2000: worldYToRh2000(worldY) };
}

export function gateFoyerStartPose(): { lon: number; lat: number; bearing: number; worldY: number } {
  return {
    lon: GATE_FOYER_START.lon,
    lat: GATE_FOYER_START.lat,
    bearing: 0,
    worldY: rh2000ToWorldYCm(GATE_FOYER_START.rh2000),
  };
}
