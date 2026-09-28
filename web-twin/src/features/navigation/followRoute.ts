import { bearingTo, distanceMeters, lerpLngLat } from '../map/walkGeo';
import { WALK_SPEED_M_PER_S, type WalkingPath } from '../../services/mapboxDirections';
import type { PlayerPose } from './routeTypes';

export type SampledRoutePose = PlayerPose & {
  remainingMeters: number;
  done: boolean;
};

export type RouteSampler = {
  totalMeters: number;
  poseAt: (traveledMeters: number) => SampledRoutePose;
};

type Vertex = { lon: number; lat: number; along: number; worldY?: number };

export function routeDurationSeconds(path: Pick<WalkingPath, 'distanceMeters' | 'durationSeconds'>): number {
  if (path.durationSeconds > 0.5) return path.durationSeconds;
  return Math.max(1, path.distanceMeters / WALK_SPEED_M_PER_S);
}

export function createRouteSampler(coordinates: [number, number][], worldYCm?: number[]): RouteSampler | null {
  if (coordinates.length < 2) return null;
  const yAt = (i: number): number | undefined =>
    worldYCm && worldYCm.length === coordinates.length && Number.isFinite(worldYCm[i]) ? worldYCm[i] : undefined;
  const vertices: Vertex[] = [{ lon: coordinates[0][0], lat: coordinates[0][1], along: 0, worldY: yAt(0) }];
  for (let i = 1; i < coordinates.length; i += 1) {
    const prev = vertices[vertices.length - 1];
    const lon = coordinates[i][0];
    const lat = coordinates[i][1];
    const horiz = distanceMeters({ lng: prev.lon, lat: prev.lat }, { lng: lon, lat: lat });
    const y = yAt(i);
    const dyM =
      Number.isFinite(y) && Number.isFinite(prev.worldY)
        ? Math.abs(Number(y) - Number(prev.worldY)) * 0.01
        : 0;
    const step = Math.max(horiz, dyM >= 0.5 ? dyM : 0);
    if (step < 0.05) continue;
    vertices.push({ lon, lat, along: prev.along + step, worldY: y });
  }
  if (vertices.length < 2) return null;
  const totalMeters = vertices[vertices.length - 1].along;

  const poseAt = (traveledMeters: number): SampledRoutePose => {
    const traveled = Math.min(Math.max(0, traveledMeters), totalMeters);
    let i = 1;
    while (i < vertices.length - 1 && vertices[i].along < traveled) i += 1;
    const end = vertices[i];
    const start = vertices[i - 1];
    const span = end.along - start.along;
    const t = span > 0 ? (traveled - start.along) / span : 1;
    const lngLat = lerpLngLat({ lng: start.lon, lat: start.lat }, { lng: end.lon, lat: end.lat }, t);
    const remainingMeters = Math.max(0, totalMeters - traveled);
    const y0 = start.worldY;
    const y1 = end.worldY;
    const worldY =
      Number.isFinite(y0) && Number.isFinite(y1) ? Number(y0) + (Number(y1) - Number(y0)) * t : y1 ?? y0;
    return {
      lon: lngLat.lng,
      lat: lngLat.lat,
      bearing: bearingTo({ lng: start.lon, lat: start.lat }, { lng: end.lon, lat: end.lat }),
      remainingMeters,
      done: remainingMeters <= 0.05,
      worldY,
    };
  };

  return { totalMeters, poseAt };
}
