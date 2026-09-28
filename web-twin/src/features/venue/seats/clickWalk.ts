import { WALK_SPEED_M_PER_S } from '../../../services/mapboxDirections';
import { planGateNodeWalk, poseToTwinMeters } from '../../../services/gateLocalPath';
import { toGatePoint, type GateGraphModel } from '../../../services/gateWayfinding';
import type { PlayerPose, WalkingRoute } from '../../navigation/routeTypes';
import type { SeatWorldM } from './seatsLookup';

const MIN_WALK_M = 0.6;

/**
 * Walk only on the overlay GATE nodes. Click off-graph → stay put.
 * No RouteBar, no lemon tube.
 */
export async function planIndoorClickWalk(
  origin: PlayerPose,
  destHit: SeatWorldM,
  options: {
    gateModel?: GateGraphModel;
  },
): Promise<WalkingRoute | null> {
  const originTwin = poseToTwinMeters(origin);
  const destTwin = { x: destHit.x, y: destHit.y, z: destHit.z };
  const gap = Math.hypot(originTwin.x - destTwin.x, originTwin.y - destTwin.y, originTwin.z - destTwin.z);
  if (gap < MIN_WALK_M) return null;
  const walk = await planGateNodeWalk(originTwin, destTwin, options.gateModel ?? 'enriched');
  if (!walk || walk.coordinates.length < 2) return null;
  const originY = Number.isFinite(origin.worldY) ? Number(origin.worldY) : walk.worldYCm[0];
  const destY = walk.worldYCm[walk.worldYCm.length - 1];
  const destLl = { lon: walk.coordinates[walk.coordinates.length - 1][0], lat: walk.coordinates[walk.coordinates.length - 1][1] };
  return {
    pinId: 'click',
    indoorVenue: true,
    originWorldY: originY,
    destWorldY: destY,
    coordinates: walk.coordinates,
    worldYCm: walk.worldYCm,
    distanceMeters: walk.distanceMeters,
    durationSeconds: Math.max(1, walk.distanceMeters / WALK_SPEED_M_PER_S),
    source: 'gate',
    usesGateZ: true,
    gateDebug: {
      requestStart: toGatePoint({ lon: origin.lon, lat: origin.lat }, originY),
      requestDest: toGatePoint(destLl, destY),
      resolveStart: { node: walk.startNode, distanceM: 0, level: 0 },
      resolveDest: { node: walk.endNode, distanceM: 0, level: 0 },
      shortestByNode: true,
      waypointCount: walk.coordinates.length,
      model: options.gateModel ?? 'enriched',
      drawSource: 'shortest-path',
      startNodeUsed: walk.startNode,
      endNodeUsed: walk.endNode,
      pathNodeIds: walk.nodeIds,
    },
  };
}
