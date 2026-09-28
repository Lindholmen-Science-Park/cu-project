import { distanceMeters } from '../features/map/walkGeo';
import {
  type EntranceAnchor,
  uniqueEntranceStarts,
} from './cmsEntrance';
import { fetchGateWalkingPath, GATE_SNAP_METERS, destSeatIdFromPin, toGatePoint, type GateGraphModel, type GatePoint } from './gateWayfinding';
import { planGateNodeWalk, poseToTwinMeters } from './gateLocalPath';
import { fetchGateAvoidanceAreas, NO_ROUTE_AVOIDANCE, type RouteAvoidancePreferences } from './gateRouteAvoidance';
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
  avoidance?: RouteAvoidancePreferences;
  /** USD centimetres — Gate start height when the player is already at the door. */
  originWorldY?: number;
  gateModel?: GateGraphModel;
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

/** Stay on the player's deck at t=0 — GATE's first node is often another floor. */
function withPlayerStart(path: WalkingPath, origin: LngLat, originWorldY?: number): WalkingPath {
  const first = path.coordinates[0];
  if (!first) return path;
  const gap = distanceMeters({ lng: origin.lon, lat: origin.lat }, { lng: first[0], lat: first[1] });
  const firstY = path.worldYCm?.[0];
  const yGap =
    Number.isFinite(originWorldY) && Number.isFinite(firstY)
      ? Math.abs(Number(originWorldY) - Number(firstY))
      : 0;
  if (gap < 0.4 && yGap < 40) return path;
  const startY = Number.isFinite(originWorldY)
    ? Number(originWorldY)
    : Number.isFinite(firstY)
      ? Number(firstY)
      : undefined;
  const coordinates: [number, number][] = [[origin.lon, origin.lat], ...path.coordinates];
  const aligned = Boolean(path.worldYCm && path.worldYCm.length === path.coordinates.length);
  const worldYCm =
    aligned && path.worldYCm && startY !== undefined ? [startY, ...path.worldYCm] : path.worldYCm;
  return {
    ...path,
    coordinates,
    worldYCm,
    distanceMeters: path.distanceMeters + gap,
  };
}

function concatPaths(
  outdoor: WalkingPath | null,
  indoor: WalkingPath,
  dest: LngLat,
  origin: LngLat,
  originWorldY?: number,
): WalkingPath {
  const snapped = indoor.source === 'gate' ? indoor : snapPathToDestination(indoor, dest);
  const fromPlayer = indoor.source === 'gate' ? withPlayerStart(snapped, origin, originWorldY) : snapped;
  if (!outdoor) {
    return { ...fromPlayer, source: fromPlayer.source === 'gate' ? 'gate' : fromPlayer.source };
  }
  const joined = [...outdoor.coordinates];
  const last = joined[joined.length - 1];
  const firstIndoor = fromPlayer.coordinates[0];
  const skipFirst =
    last &&
    firstIndoor &&
    distanceMeters({ lng: last[0], lat: last[1] }, { lng: firstIndoor[0], lat: firstIndoor[1] }) < 4;
  joined.push(...fromPlayer.coordinates.slice(skipFirst ? 1 : 0));
  const indoorY = fromPlayer.worldYCm;
  const alignedIndoor = Boolean(indoorY && indoorY.length === fromPlayer.coordinates.length);
  const outdoorY = Number.isFinite(originWorldY) ? Number(originWorldY) : indoorY?.[0];
  const worldYCm =
    alignedIndoor && indoorY && Number.isFinite(outdoorY)
      ? [...outdoor.coordinates.map(() => Number(outdoorY)), ...indoorY.slice(skipFirst ? 1 : 0)]
      : undefined;
  return {
    coordinates: joined,
    distanceMeters: outdoor.distanceMeters + fromPlayer.distanceMeters,
    durationSeconds: outdoor.durationSeconds + fromPlayer.durationSeconds,
    source: 'stitched',
    worldYCm,
    gateDebug: fromPlayer.gateDebug ?? indoor.gateDebug,
  };
}

async function gateFromCandidates(
  starts: GatePoint[],
  dest: GatePoint,
  options: Pick<PlanWalkingRouteOptions, 'gateUrl' | 'gateApiKey' | 'accessibleRoute' | 'gateModel' | 'signal'> & {
    destSeatId?: string;
  },
): Promise<WalkingPath | null> {
  for (const start of starts) {
    const path = await fetchGateWalkingPath({
      url: options.gateUrl,
      apiKey: options.gateApiKey,
      start,
      dest,
      accessibleRoute: options.accessibleRoute,
      preferElevator: Boolean(options.accessibleRoute),
      model: options.gateModel,
      destSeatId: options.destSeatId,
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
  const destSeatId = destSeatIdFromPin(options.dest.id);
  const avoidance = options.avoidance ?? NO_ROUTE_AVOIDANCE;
  if (atVenue && (avoidance.crowd || avoidance.sound)) {
    try {
      const areas = await fetchGateAvoidanceAreas(avoidance, options.signal);
      if (options.signal?.aborted) return null;
      const local = areas.length > 0 ? await planGateNodeWalk(
        poseToTwinMeters({ ...options.origin, worldY: options.originWorldY ?? options.entrance.worldY }),
        poseToTwinMeters({ ...dest, worldY: options.dest.worldY }),
        options.gateModel ?? 'enriched',
        {
          wheelchair: options.accessibleRoute,
          destSeatId,
          avoidanceAreas: areas,
        },
      ) : null;
      if (local) {
        return concatPaths(null, {
          coordinates: local.coordinates,
          worldYCm: local.worldYCm,
          distanceMeters: local.distanceMeters,
          durationSeconds: local.distanceMeters / 1.25,
          source: 'gate',
        }, dest, options.origin, options.originWorldY);
      }
    } catch {
      if (options.signal?.aborted) return null;
    }
  }
  if (atVenue) {
    const fromPlayer = await fetchGateWalkingPath({
      url: options.gateUrl,
      apiKey: options.gateApiKey,
      start: toGatePoint(options.origin, options.originWorldY ?? options.entrance.worldY),
      dest: destGate,
      accessibleRoute: options.accessibleRoute,
      preferElevator: Boolean(options.accessibleRoute),
      model: options.gateModel,
      destSeatId,
      signal: options.signal,
    });
    if (options.signal?.aborted) return null;
    return concatPaths(
      null,
      fromPlayer ?? straightWalkingPath(options.origin, dest),
      dest,
      options.origin,
      options.originWorldY,
    );
  }

  const startCandidates = uniqueEntranceStarts(options.entrance).map((anchor) =>
    toGatePoint({ lon: anchor.lon, lat: anchor.lat }, anchor.worldY),
  );
  if (originToDoor <= GATE_SNAP_METERS) {
    startCandidates.unshift(toGatePoint(options.origin, options.originWorldY ?? options.entrance.worldY));
  }

  const indoor =
    (await gateFromCandidates(startCandidates, destGate, { ...options, destSeatId })) ?? straightWalkingPath(door, dest);
  if (options.signal?.aborted) return null;

  const outdoor = await fetchWalkingPath({
    token: options.mapboxToken,
    from: options.origin,
    to: door,
    signal: options.signal,
  });
  if (options.signal?.aborted) return null;
  if (!outdoor) return concatPaths(null, indoor, dest, options.origin, options.originWorldY);
  return concatPaths(outdoor, indoor, dest, options.origin, options.originWorldY);
}
