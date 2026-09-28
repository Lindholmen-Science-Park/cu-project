import { VENUE_CAMERAS } from '../features/venue/venueCameras';
import { fetchCctvSnapshot } from './cctvEvents';
import type { GateAvoidanceArea } from './gateLocalPath';

export type RouteAvoidancePreferences = {
  crowd: boolean;
  sound: boolean;
};

export const NO_ROUTE_AVOIDANCE: RouteAvoidancePreferences = {
  crowd: false,
  sound: false,
};

const CROWD_REFERENCE_PEOPLE = 12;
const SOUND_MIN_DB = 45;
const SOUND_MAX_DB = 85;
const CAMERA_RADIUS_M = 14;
const CAMERA_VERTICAL_RADIUS_M = 6;
const MAX_MULTIPLIER = 9;

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

export async function fetchGateAvoidanceAreas(
  preferences: RouteAvoidancePreferences,
  signal?: AbortSignal,
): Promise<GateAvoidanceArea[]> {
  if (!preferences.crowd && !preferences.sound) return [];
  const serials = VENUE_CAMERAS.map((camera) => camera.serial);
  const snapshot = await fetchCctvSnapshot(signal, serials);
  const insights = new Map(snapshot.cameras.map((camera) => [camera.serial, camera]));
  return VENUE_CAMERAS.flatMap((camera) => {
    const insight = insights.get(camera.serial);
    if (!insight) return [];
    const crowdLevel = preferences.crowd ? clamp01(insight.people / CROWD_REFERENCE_PEOPLE) : 0;
    const soundLevel =
      preferences.sound && insight.leq !== null
        ? clamp01((insight.leq - SOUND_MIN_DB) / (SOUND_MAX_DB - SOUND_MIN_DB))
        : 0;
    const level = Math.max(crowdLevel, soundLevel);
    if (level <= 0) return [];
    return [{
      x: camera.worldX * 0.01,
      y: camera.worldY * 0.01,
      z: camera.worldZ * 0.01,
      radiusM: CAMERA_RADIUS_M,
      verticalRadiusM: CAMERA_VERTICAL_RADIUS_M,
      multiplier: 1 + (MAX_MULTIPLIER - 1) * level,
    }];
  });
}
