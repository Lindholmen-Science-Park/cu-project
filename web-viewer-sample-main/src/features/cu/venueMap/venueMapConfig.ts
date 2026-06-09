/**
 * Tunable world XZ → venue map schematic (features/cu/venueMap/assets/venue_map.svg) pixel mapping.
 *
 * Calibration knobs:
 * - mapCenterSvg: anchor on the schematic (white field centre ≈ viewBox centre).
 * - worldOriginXz: stadium plan origin (Kit returns seat-bbox centre; fallback below).
 * - svgUnitsPerWorldUnit: scale (SVG px per USD cm). **Lower** = pull pins toward centre (less “stretched”).
 * - axis.z: flip world +Z onto screen Y (−1 = north/up on the map).
 * - layoutRotationDeg: extra CW rotation in screen space (90° aligns schematic left entrance with world).
 * - layoutMirrorX: horizontal mirror after rotation (accessible/unisex order vs Figma top row).
 * - pinOffsetSvg / playerOffsetSvg: global screen nudges (not per-pin).
 *
 * Pin anchor: world coord = tip of the triangular pointer (see venue_map_toilet_*.svg viewBox).
 */
import type { VenueMapTransformConfig } from './venueMapTypes';

/** Pointer tip Y / viewBox height in venue_map_toilet_*.svg (anchor in VenueMapPanel.css). */
export const VENUE_MAP_PIN_TIP_Y_FRAC = 49 / 57;

export const VENUE_MAP_SVG_WIDTH = 390;
export const VENUE_MAP_SVG_HEIGHT = 328;

/** Seat-bbox centre from seats_lookup.json (fallback when Kit origin unavailable). */
export const VENUE_MAP_DEFAULT_ORIGIN_XZ = { x: 202.5, z: 846.8 };

export const VENUE_MAP_CONFIG: VenueMapTransformConfig = {
    mapWidthSvg: VENUE_MAP_SVG_WIDTH,
    mapHeightSvg: VENUE_MAP_SVG_HEIGHT,
    mapCenterSvg: { x: 196, y: 165 },
    worldOriginXz: VENUE_MAP_DEFAULT_ORIGIN_XZ,
    svgUnitsPerWorldUnit: 0.0267,
    axis: { x: 1, z: -1 },
    layoutRotationDeg: 96,
    layoutMirrorX: true,
    pinOffsetSvg: { x: 22, y: 2 },
    playerOffsetSvg: { x: 22, y: 2 },
};

/** useMemo revision when tunable fields change via HMR (config object identity is stable). */
export function venueMapTransformRevision(config: VenueMapTransformConfig): string {
    return JSON.stringify({
        layoutRotationDeg: config.layoutRotationDeg,
        layoutMirrorX: config.layoutMirrorX,
        svgUnitsPerWorldUnit: config.svgUnitsPerWorldUnit,
        mapCenterSvg: config.mapCenterSvg,
        axis: config.axis,
        pinOffsetSvg: config.pinOffsetSvg,
        playerOffsetSvg: config.playerOffsetSvg,
    });
}
