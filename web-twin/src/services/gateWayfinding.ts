import { distanceMeters } from '../features/map/walkGeo';
import { WALK_SPEED_M_PER_S, type LngLat, type WalkingPath } from './mapboxDirections';

export const DEFAULT_GATE_ROUTE_URL = 'https://citylab.gate-ai.eu/wayfinding/api/route';

/** Gate start/end must snap within ~50 m of a node. */
export const GATE_SNAP_METERS = 50;

const GATE_EXTERIOR_RH2000 = 6.8;
const GATE_FOYER_RH2000 = 7.9;
const STADIUM_INTERIOR_Y_CM = 3000;
const CESIUM_ORIGIN_HEIGHT_M = 35;

export type GatePoint = {
  lon: number;
  lat: number;
  rh2000: number;
};

/**
 * Gate `z` is RH2000 metres, not USD Y.
 * Foyer/exterior deck (current CMS amenities) → documented 6.8–7.9 m band.
 */
export function worldYToRh2000(worldY: number | undefined): number {
  const y = Number(worldY);
  if (!Number.isFinite(y)) return GATE_FOYER_RH2000;
  if (y >= STADIUM_INTERIOR_Y_CM) {
    return y / 100 + CESIUM_ORIGIN_HEIGHT_M;
  }
  if (y >= 2000) return GATE_FOYER_RH2000;
  return GATE_EXTERIOR_RH2000;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

function readWaypoints(payload: unknown): [number, number][] | null {
  const rec = asRecord(payload);
  const raw = rec?.waypoints;
  if (!Array.isArray(raw) || raw.length < 2) return null;
  const coordinates: [number, number][] = [];
  for (const item of raw) {
    const wp = asRecord(item);
    if (!wp) return null;
    const lon = Number(wp.x);
    const lat = Number(wp.y);
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) return null;
    coordinates.push([lon, lat]);
  }
  return coordinates.length >= 2 ? coordinates : null;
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

export async function fetchGateWalkingPath(options: {
  url: string;
  apiKey: string;
  start: GatePoint;
  dest: GatePoint;
  accessibleRoute?: boolean;
  preferElevator?: boolean;
  signal?: AbortSignal;
}): Promise<WalkingPath | null> {
  const { url, apiKey, start, dest, accessibleRoute = false, preferElevator = false, signal } = options;
  if (!url) return null;
  const body = {
    start: { x: start.lon, y: start.lat, z: start.rh2000 },
    destination: { x: dest.lon, y: dest.lat, z: dest.rh2000 },
    options: {
      accessibleRoute: Boolean(accessibleRoute),
      preferElevator: Boolean(preferElevator),
    },
    model: 'enriched',
  };
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  };
  if (apiKey) headers['X-API-Key'] = apiKey;
  try {
    const response = await fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal,
    });
    if (!response.ok) return null;
    const payload: unknown = await response.json();
    const coordinates = readWaypoints(payload);
    if (!coordinates) return null;
    const rec = asRecord(payload);
    const distance = Number(rec?.distanceMeters);
    const duration = Number(rec?.estimatedDurationSeconds);
    const meters = Number.isFinite(distance) && distance > 0 ? distance : pathLengthMeters(coordinates);
    return {
      coordinates,
      distanceMeters: meters,
      durationSeconds: Number.isFinite(duration) && duration > 0 ? duration : meters / WALK_SPEED_M_PER_S,
      source: 'gate',
    };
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
