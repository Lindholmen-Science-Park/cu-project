import { VENUE_MAP_SVG_HEIGHT, VENUE_MAP_SVG_WIDTH } from './venueMapConfig';

export type VenueMapTransformConfig = {
  mapWidthSvg: number;
  mapHeightSvg: number;
  mapCenterSvg: { x: number; y: number };
  worldOriginXz: { x: number; z: number };
  svgUnitsPerWorldUnit: number;
  axis: { x: number; z: number };
  layoutRotationDeg: number;
  layoutMirrorX: boolean;
};

function worldDeltaToSvgOffset(
  deltaX: number,
  deltaZ: number,
  config: VenueMapTransformConfig,
): { offsetX: number; offsetY: number } {
  let offsetX = deltaX * config.svgUnitsPerWorldUnit * config.axis.x;
  let offsetY = deltaZ * config.svgUnitsPerWorldUnit * config.axis.z;

  const rotationDeg = config.layoutRotationDeg ?? 0;
  if (rotationDeg !== 0) {
    const rad = (rotationDeg * Math.PI) / 180;
    const cos = Math.cos(rad);
    const sin = Math.sin(rad);
    const rotatedX = offsetX * cos + offsetY * sin;
    const rotatedY = -offsetX * sin + offsetY * cos;
    offsetX = rotatedX;
    offsetY = rotatedY;
  }

  if (config.layoutMirrorX) {
    offsetX = -offsetX;
  }

  return { offsetX, offsetY };
}

export function worldXzToMapFraction(
  worldX: number,
  worldZ: number,
  config: VenueMapTransformConfig,
): { xFrac: number; yFrac: number } {
  const origin = config.worldOriginXz;
  const { offsetX, offsetY } = worldDeltaToSvgOffset(worldX - origin.x, worldZ - origin.z, config);
  const svgX = config.mapCenterSvg.x + offsetX;
  const svgY = config.mapCenterSvg.y + offsetY;
  return {
    xFrac: svgX / (config.mapWidthSvg || VENUE_MAP_SVG_WIDTH),
    yFrac: svgY / (config.mapHeightSvg || VENUE_MAP_SVG_HEIGHT),
  };
}
