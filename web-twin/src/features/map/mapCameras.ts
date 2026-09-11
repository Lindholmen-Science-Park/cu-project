import { cuFrontSpawnPose } from '../../services/cmsEntrance';
import { SKANDINAVIUM_WGS84 } from '../../services/worldToWgs84';

const FRONT_SPAWN = cuFrontSpawnPose();

export type MapCameraId = 'city' | 'approach' | 'walk';

export type MapCameraPose = {
  center: [number, number];
  zoom: number;
  pitch: number;
  bearing: number;
  duration: number;
};

export const WALK_VIEW = {
  zoom: 20.2,
  pitch: 85,
  duration: 1400,
  minPitch: 70,
  maxPitch: 85,
  minZoom: 18.6,
  maxZoom: 22,
};

export const CITY_MAP_CAMERA: MapCameraPose = {
  center: [SKANDINAVIUM_WGS84.longitude, SKANDINAVIUM_WGS84.latitude],
  zoom: 15.35,
  pitch: 48,
  bearing: -12,
  duration: 1600,
};

/** Close, pitched look used as the landing / takeoff pose under the venue schematic. */
export const APPROACH_MAP_CAMERA: MapCameraPose = {
  center: [SKANDINAVIUM_WGS84.longitude, SKANDINAVIUM_WGS84.latitude],
  zoom: 17.75,
  pitch: 52,
  bearing: -18,
  duration: 1800,
};

export const WALK_MAP_CAMERA: MapCameraPose = {
  center: [FRONT_SPAWN.lon, FRONT_SPAWN.lat],
  zoom: WALK_VIEW.zoom,
  pitch: WALK_VIEW.pitch,
  bearing: FRONT_SPAWN.bearing,
  duration: WALK_VIEW.duration,
};

export function poseForCamera(id: MapCameraId): MapCameraPose {
  if (id === 'approach') return APPROACH_MAP_CAMERA;
  if (id === 'walk') return WALK_MAP_CAMERA;
  return CITY_MAP_CAMERA;
}
