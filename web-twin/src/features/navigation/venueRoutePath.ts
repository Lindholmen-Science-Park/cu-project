import { lonLatToUsdXz } from '../../services/worldToWgs84';
import { offsetLngLat } from '../map/walkGeo';
import { VENUE_MAP_CONFIG } from '../venue/venueMapConfig';
import { worldXzToMapFraction, type VenueMapTransformConfig } from '../venue/worldToVenueMap';
import { crumbLngLats } from './routeTrail';
import type { PlayerPose, WalkingRoute } from './routeTypes';

export type VenueRoutePoint = { xFrac: number; yFrac: number };

function onSchematic(point: VenueRoutePoint): boolean {
  return point.xFrac > -0.08 && point.xFrac < 1.08 && point.yFrac > -0.08 && point.yFrac < 1.08;
}

function schematicCenter(config: VenueMapTransformConfig): VenueRoutePoint {
  return {
    xFrac: config.mapCenterSvg.x / (config.mapWidthSvg || 1),
    yFrac: config.mapCenterSvg.y / (config.mapHeightSvg || 1),
  };
}

function lonLatToVenuePoint(
  lon: number,
  lat: number,
  config: VenueMapTransformConfig,
): VenueRoutePoint {
  const world = lonLatToUsdXz(lon, lat);
  return worldXzToMapFraction(world.x, world.z, config);
}

/** CSS degrees: 0 points up the schematic, matching the map lemon arrow. */
export function poseToVenueHeadingDeg(
  pose: PlayerPose,
  config: VenueMapTransformConfig = VENUE_MAP_CONFIG,
): number {
  const here = lonLatToVenuePoint(pose.lon, pose.lat, config);
  const ahead = offsetLngLat({ lng: pose.lon, lat: pose.lat }, pose.bearing, 8);
  const there = lonLatToVenuePoint(ahead.lng, ahead.lat, config);
  const dx = there.xFrac - here.xFrac;
  const dy = there.yFrac - here.yFrac;
  return (Math.atan2(dx, -dy) * 180) / Math.PI;
}

export function poseToVenuePoint(
  pose: PlayerPose,
  config: VenueMapTransformConfig = VENUE_MAP_CONFIG,
): VenueRoutePoint {
  return lonLatToVenuePoint(pose.lon, pose.lat, config);
}

/** Indoor schematic crumbs — same sampling as the city Gate/OSM trail. */
export function indoorRouteCrumbs(
  route: WalkingRoute | null,
  destWorld: { worldX: number; worldZ: number },
  config: VenueMapTransformConfig = VENUE_MAP_CONFIG,
): VenueRoutePoint[] {
  const end = worldXzToMapFraction(destWorld.worldX, destWorld.worldZ, config);
  if (!onSchematic(end)) return [];
  const fromPath = crumbLngLats(route?.coordinates ?? [])
    .map(([lon, lat]) => lonLatToVenuePoint(lon, lat, config))
    .filter(onSchematic);
  if (fromPath.length >= 2) return fromPath;
  if (fromPath.length === 1) return [...fromPath, end];
  return [schematicCenter(config), end];
}
