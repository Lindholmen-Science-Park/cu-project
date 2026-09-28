import { distanceMeters } from '../features/map/walkGeo';

/** Same ETA speed as CU route measurement (`DEFAULT_WALK_SPEED_M_PER_S`). */
export const WALK_SPEED_M_PER_S = 1.3;

/** Straight-line substitute when Mapbox has no walking graph (indoor / plaza). */
const STRAIGHT_FALLBACK_MAX_M = 2500;

export type LngLat = { lon: number; lat: number };

export type WalkingPath = {
  coordinates: [number, number][];
  distanceMeters: number;
  durationSeconds: number;
  source: 'mapbox' | 'straight' | 'gate' | 'stitched';
  /** USD centimetres, aligned with `coordinates` (GATE waypoint z when present). */
  worldYCm?: number[];
  gateDebug?: import('./gateWayfinding').GateDebugProbe;
};

function encodeLngLat(point: LngLat): string {
  return `${point.lon.toFixed(6)},${point.lat.toFixed(6)}`;
}

function straightPath(from: LngLat, to: LngLat): WalkingPath {
  const meters = distanceMeters({ lng: from.lon, lat: from.lat }, { lng: to.lon, lat: to.lat });
  return {
    coordinates: [
      [from.lon, from.lat],
      [to.lon, to.lat],
    ],
    distanceMeters: meters,
    durationSeconds: meters / WALK_SPEED_M_PER_S,
    source: 'straight',
  };
}

/** Indoor / plaza substitute when Gate or Mapbox has no graph. */
export function straightWalkingPath(from: LngLat, to: LngLat): WalkingPath {
  return straightPath(from, to);
}

function readMapboxPath(payload: unknown): WalkingPath | null {
  if (!payload || typeof payload !== 'object') return null;
  const routes = (payload as { routes?: unknown }).routes;
  if (!Array.isArray(routes) || routes.length === 0) return null;
  const route = routes[0];
  if (!route || typeof route !== 'object') return null;
  const rec = route as Record<string, unknown>;
  const geometry = rec.geometry;
  if (!geometry || typeof geometry !== 'object') return null;
  const coords = (geometry as { coordinates?: unknown }).coordinates;
  if (!Array.isArray(coords) || coords.length < 2) return null;
  const coordinates: [number, number][] = [];
  for (const raw of coords) {
    if (!Array.isArray(raw) || raw.length < 2) return null;
    const lon = Number(raw[0]);
    const lat = Number(raw[1]);
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) return null;
    coordinates.push([lon, lat]);
  }
  const distance = Number(rec.distance);
  const duration = Number(rec.duration);
  return {
    coordinates,
    distanceMeters: Number.isFinite(distance) ? distance : 0,
    durationSeconds: Number.isFinite(duration) ? duration : 0,
    source: 'mapbox',
  };
}

/**
 * Mapbox Directions walking profile. Same public token as the map — not a Web Twin-only API.
 * Falls back to a straight segment for short campus hops when Mapbox returns no walking route.
 */
export async function fetchWalkingPath(options: {
  token: string;
  from: LngLat;
  to: LngLat;
  signal?: AbortSignal;
}): Promise<WalkingPath | null> {
  const { token, from, to, signal } = options;
  const hopMeters = distanceMeters({ lng: from.lon, lat: from.lat }, { lng: to.lon, lat: to.lat });
  if (!Number.isFinite(from.lon) || !Number.isFinite(from.lat) || !Number.isFinite(to.lon) || !Number.isFinite(to.lat)) {
    return null;
  }
  if (hopMeters < 2) return straightPath(from, to);

  if (token) {
    const url =
      `https://api.mapbox.com/directions/v5/mapbox/walking/${encodeLngLat(from)};${encodeLngLat(to)}` +
      `?geometries=geojson&overview=full&access_token=${encodeURIComponent(token)}`;
    try {
      const response = await fetch(url, { signal });
      if (response.ok) {
        const path = readMapboxPath(await response.json());
        if (path) return path;
      }
    } catch (error) {
      if (signal?.aborted || (error instanceof DOMException && error.name === 'AbortError')) {
        return null;
      }
    }
  }

  if (hopMeters <= STRAIGHT_FALLBACK_MAX_M) return straightPath(from, to);
  return null;
}

/** Keep the last vertex on the CMS pin, not a Mapbox-snapped roadside. */
export function snapPathToDestination(path: WalkingPath, dest: LngLat): WalkingPath {
  const last = path.coordinates[path.coordinates.length - 1];
  const destCoord: [number, number] = [dest.lon, dest.lat];
  const ys = path.worldYCm;
  const aligned = Boolean(ys && ys.length === path.coordinates.length);
  if (!last) {
    return { ...path, coordinates: [destCoord], worldYCm: aligned ? ys : undefined };
  }
  const gap = distanceMeters({ lng: last[0], lat: last[1] }, { lng: dest.lon, lat: dest.lat });
  if (gap < 2) {
    const coordinates = path.coordinates.slice(0, -1);
    coordinates.push(destCoord);
    return { ...path, coordinates, worldYCm: aligned ? ys : undefined };
  }
  const worldYCm = aligned && ys ? [...ys, ys[ys.length - 1]] : undefined;
  return { ...path, coordinates: [...path.coordinates, destCoord], worldYCm };
}
