import { distanceMeters } from '../features/map/walkGeo';
import {
  type EntranceAnchor,
  uniqueEntranceStarts,
} from './cmsEntrance';
import { fetchGateWalkingPath, GATE_SNAP_METERS, toGatePoint, type GatePoint } from './gateWayfinding';
import { fetchWalkingPath, snapPathToDestination, straightWalkingPath, type LngLat, type WalkingPath } from './mapboxDirections';
import { SKANDINAVIUM_WGS84 } from './worldToWgs84';

/** Stadium footprint around the Cesium origin — inside this, skip Mapbox (it clips through walls). */
export const STADIUM_RADIUS_M = 110;

export type PlanWalkingRouteOptions = {
  origin: LngLat;
  dest: {
    id: string;
    lon: number;
    lat: number;
    worldY?: number;
    /** CMS indoor amenity — Gate stitch. Map clicks stay on Mapbox. */
    indoorVenue?: boolean;
  };
  entrance: EntranceAnchor;
  mapboxToken: string;
  gateUrl: string;
  gateApiKey: string;
  accessibleRoute?: boolean;
  /** USD centimetres — Gate start height when the player is already at the door. */
  originWorldY?: number;
  signal?: AbortSignal;
};

function metersBetween(a: LngLat, b: LngLat): number {
  return distanceMeters({ lng: a.lon, lat: a.lat }, { lng: b.lon, lat: b.lat });
}

const STADIUM_CENTER: LngLat = {
  lon: SKANDINAVIUM_WGS84.longitude,
  lat: SKANDINAVIUM_WGS84.latitude,
};

/** CMS pin sits inside Scandinavium — indoor Gate hop + venue schematic. */
export function pinIsIndoorVenue(pin: LngLat, entrance: EntranceAnchor): boolean {
  const destToDoor = metersBetween(pin, { lon: entrance.lon, lat: entrance.lat });
  return destToDoor <= STADIUM_RADIUS_M || metersBetween(pin, STADIUM_CENTER) <= STADIUM_RADIUS_M;
}

/** Player has reached the arena footprint or the CU front door. */
export function poseIsAtScandinavium(pose: LngLat, entrance: EntranceAnchor): boolean {
  return (
    metersBetween(pose, { lon: entrance.lon, lat: entrance.lat }) <= GATE_SNAP_METERS ||
    metersBetween(pose, STADIUM_CENTER) <= STADIUM_RADIUS_M
  );
}

function concatPaths(outdoor: WalkingPath | null, indoor: WalkingPath, dest: LngLat): WalkingPath {
  const snapped = snapPathToDestination(indoor, dest);
  if (!outdoor) {
    return { ...snapped, source: 'gate' };
  }
  const joined = [...outdoor.coordinates];
  const last = joined[joined.length - 1];
  const firstIndoor = snapped.coordinates[0];
  const skipFirst =
    last &&
    firstIndoor &&
    distanceMeters({ lng: last[0], lat: last[1] }, { lng: firstIndoor[0], lat: firstIndoor[1] }) < 4;
  joined.push(...snapped.coordinates.slice(skipFirst ? 1 : 0));
  return {
    coordinates: joined,
    distanceMeters: outdoor.distanceMeters + snapped.distanceMeters,
    durationSeconds: outdoor.durationSeconds + snapped.durationSeconds,
    source: 'stitched',
  };
}

async function gateFromCandidates(
  starts: GatePoint[],
  dest: GatePoint,
  options: Pick<PlanWalkingRouteOptions, 'gateUrl' | 'gateApiKey' | 'accessibleRoute' | 'signal'>,
): Promise<WalkingPath | null> {
  for (const start of starts) {
    const path = await fetchGateWalkingPath({
      url: options.gateUrl,
      apiKey: options.gateApiKey,
      start,
      dest,
      accessibleRoute: options.accessibleRoute,
      preferElevator: Boolean(options.accessibleRoute),
      signal: options.signal,
    });
    if (options.signal?.aborted) return null;
    if (path) return path;
  }
  return null;
}

/**
 * Outdoor Mapbox to the Scandinavium door, then Gate's indoor node map to the CMS pin.
 * Never Mapbox the indoor hop — that graph walks through arena walls.
 */
export async function planWalkingRoute(options: PlanWalkingRouteOptions): Promise<WalkingPath | null> {
  const dest: LngLat = { lon: options.dest.lon, lat: options.dest.lat };
  const door: LngLat = { lon: options.entrance.lon, lat: options.entrance.lat };
  const originToDoor = metersBetween(options.origin, door);
  const destIndoor = options.dest.indoorVenue === true && pinIsIndoorVenue(dest, options.entrance);
  const atVenue = poseIsAtScandinavium(options.origin, options.entrance);

  if (!destIndoor) {
    const outdoor = await fetchWalkingPath({
      token: options.mapboxToken,
      from: options.origin,
      to: dest,
      signal: options.signal,
    });
    if (!outdoor) return null;
    return snapPathToDestination(outdoor, dest);
  }

  const destGate = toGatePoint(dest, options.dest.worldY);
  const startCandidates = uniqueEntranceStarts(options.entrance).map((anchor) =>
    toGatePoint({ lon: anchor.lon, lat: anchor.lat }, anchor.worldY),
  );
  if (originToDoor <= GATE_SNAP_METERS) {
    startCandidates.unshift(toGatePoint(options.origin, options.originWorldY ?? options.entrance.worldY));
  }

  const indoor = (await gateFromCandidates(startCandidates, destGate, options)) ?? straightWalkingPath(atVenue ? options.origin : door, dest);
  if (options.signal?.aborted) return null;

  if (atVenue) {
    return concatPaths(null, indoor, dest);
  }

  const outdoor = await fetchWalkingPath({
    token: options.mapboxToken,
    from: options.origin,
    to: door,
    signal: options.signal,
  });
  if (options.signal?.aborted) return null;
  if (!outdoor) return concatPaths(null, indoor, dest);
  return concatPaths(outdoor, indoor, dest);
}
