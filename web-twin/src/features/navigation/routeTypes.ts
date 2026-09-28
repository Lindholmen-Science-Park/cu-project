import type { WalkingPath } from '../../services/mapboxDirections';

export type PlayerOrigin = { lon: number; lat: number };

/** Ground pose independent of the overview camera. Bearing is Mapbox degrees CW from north. */
export type PlayerPose = PlayerOrigin & {
  bearing: number;
  /** USD centimetres, same as CMS `placement.position` Y. */
  worldY?: number;
};

export type WalkingRoute = WalkingPath & {
  pinId: string;
  /** CMS indoor amenity — follow switches to the venue schematic. */
  indoorVenue?: boolean;
  originWorldY?: number;
  destWorldY?: number;
  /** USD centimetres, one Y per coordinate (GATE z or floor drape). */
  worldYCm?: number[];
  /** Research: Y comes from GATE waypoint z, not floor drape. */
  usesGateZ?: boolean;
};

export type RouteUiStatus = 'idle' | 'loading' | 'error';
