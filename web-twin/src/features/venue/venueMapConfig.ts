import type { VenueMapTransformConfig } from './worldToVenueMap';

export const VENUE_MAP_SVG_WIDTH = 390;
export const VENUE_MAP_SVG_HEIGHT = 328;

export const VENUE_MAP_CONFIG: VenueMapTransformConfig = {
  mapWidthSvg: VENUE_MAP_SVG_WIDTH,
  mapHeightSvg: VENUE_MAP_SVG_HEIGHT,
  mapCenterSvg: { x: 218, y: 167 },
  worldOriginXz: { x: 202.5, z: 846.8 },
  svgUnitsPerWorldUnit: 0.0267,
  axis: { x: 1, z: -1 },
  layoutRotationDeg: 96,
  layoutMirrorX: true,
};
