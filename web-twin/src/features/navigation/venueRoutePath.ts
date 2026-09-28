import { lonLatToUsdXz } from '../../services/worldToWgs84';
import { offsetLngLat } from '../map/walkGeo';
import { walkingRouteWorldMeters } from '../venue/seats/bowlRoute';
import type { SeatWorldM } from '../venue/seats/seatsLookup';
import { VENUE_MAP_CONFIG } from '../venue/venueMapConfig';
import { worldXzToMapFraction, type VenueMapTransformConfig } from '../venue/worldToVenueMap';
import type { PlayerPose, WalkingRoute } from './routeTypes';

export type VenueRoutePoint = { xFrac: number; yFrac: number };

export type VenueRouteVertex = VenueRoutePoint & { yM: number };

export type VenueRouteBand = {
  points: string;
  t: number;
};

export type VenueRoutePaint = {
  runs: { ink: string; bands: VenueRouteBand[] }[];
  end: VenueRoutePoint | null;
};

const CM_TO_M = 0.01;
/** Below this Y span the schematic line stays solid — same deck, not a fake fade. */
const SAME_DECK_M = 0.5;

function onSchematic(point: VenueRoutePoint): boolean {
  return point.xFrac > -0.08 && point.xFrac < 1.08 && point.yFrac > -0.08 && point.yFrac < 1.08;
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

function heightT(yM: number, yMin: number, yMax: number): number {
  const span = yMax - yMin;
  if (!(span > SAME_DECK_M)) return 1;
  return (yM - yMin) / span;
}

function pointsAttr(run: VenueRouteVertex[]): string {
  return run.map((v) => `${(v.xFrac * 100).toFixed(3)},${(v.yFrac * 100).toFixed(3)}`).join(' ');
}

/** Three decks along this path so the line stays continuous (no pearl-caps). */
function quantizeHeight(t: number): number {
  if (t < 1 / 3) return 0;
  if (t < 2 / 3) return 1;
  return 2;
}

function bandPolylines(run: VenueRouteVertex[], yMin: number, yMax: number): VenueRouteBand[] {
  if (run.length < 2) return [];
  const bands: VenueRouteBand[] = [];
  let current: VenueRouteVertex[] = [run[0]];
  let band = quantizeHeight(heightT(run[0].yM, yMin, yMax));
  const flush = (next?: VenueRouteVertex) => {
    if (next) current.push(next);
    if (current.length >= 2) {
      bands.push({ points: pointsAttr(current), t: band / 2 });
    }
    current = next ? [next] : [];
  };
  for (let i = 1; i < run.length; i += 1) {
    const nextBand = quantizeHeight(heightT(run[i].yM, yMin, yMax));
    if (nextBand !== band) {
      flush(run[i]);
      band = nextBand;
    } else {
      current.push(run[i]);
    }
  }
  flush();
  return bands;
}

/** Same GATE polyline as the 3D tube, in schematic fractions. Off-map hops split into runs. */
export function indoorRouteRuns(
  route: WalkingRoute | null,
  destSeat?: SeatWorldM | null,
  config: VenueMapTransformConfig = VENUE_MAP_CONFIG,
): VenueRouteVertex[][] {
  if (!route?.indoorVenue) return [];
  const world = walkingRouteWorldMeters(route, destSeat);
  const runs: VenueRouteVertex[][] = [];
  let run: VenueRouteVertex[] = [];
  for (const p of world) {
    const point = worldXzToMapFraction(p.x / CM_TO_M, p.z / CM_TO_M, config);
    if (!onSchematic(point)) {
      if (run.length >= 2) runs.push(run);
      run = [];
      continue;
    }
    run.push({ ...point, yM: p.y });
  }
  if (run.length >= 2) runs.push(run);
  return runs;
}

/** Charcoal underlay + mint segments. `t` 0 = lowest Y on this path, 1 = highest. */
export function indoorRoutePaint(
  route: WalkingRoute | null,
  destSeat?: SeatWorldM | null,
  config: VenueMapTransformConfig = VENUE_MAP_CONFIG,
): VenueRoutePaint {
  const runs = indoorRouteRuns(route, destSeat, config);
  if (runs.length === 0) return { runs: [], end: null };
  const ys = runs.flatMap((run) => run.map((v) => v.yM));
  const yMin = Math.min(...ys);
  const yMax = Math.max(...ys);
  return {
    runs: runs.map((run) => ({
      ink: pointsAttr(run),
      bands: bandPolylines(run, yMin, yMax),
    })),
    end: runs[runs.length - 1][runs[runs.length - 1].length - 1],
  };
}
