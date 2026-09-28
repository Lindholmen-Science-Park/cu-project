import { SEAT_CENTER } from './seats/seatsLookup';
import type { VenueMapTransformConfig } from './worldToVenueMap';

export const VENUE_MAP_SVG_WIDTH = 390;
export const VENUE_MAP_SVG_HEIGHT = 328;

/** Seat-bbox centre in USD cm — same XZ as the 3D bowl (`SEAT_CENTER` metres × 100). */
export const VENUE_MAP_DEFAULT_ORIGIN_XZ = {
  x: SEAT_CENTER.x / 0.01,
  z: SEAT_CENTER.z / 0.01,
};

export const VENUE_MAP_CONFIG: VenueMapTransformConfig = {
  mapWidthSvg: VENUE_MAP_SVG_WIDTH,
  mapHeightSvg: VENUE_MAP_SVG_HEIGHT,
  mapCenterSvg: { x: 218, y: 167 },
  worldOriginXz: VENUE_MAP_DEFAULT_ORIGIN_XZ,
  svgUnitsPerWorldUnit: 0.0267,
  axis: { x: 1, z: -1 },
  layoutRotationDeg: 96,
  layoutMirrorX: true,
};
