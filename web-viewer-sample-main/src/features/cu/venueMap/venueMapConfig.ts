/**
 * Tunable world XZ → venue map schematic (features/cu/venueMap/assets/venue_map.svg) pixel mapping.
 *
 * Stadium plan origin is **Kit seat-bbox centre** (`originXz` on `venueMapMarkersResult`).
 * Do not keep a hardcoded world origin here — a stale cm-era number silently
 * shifts every pin.
 *
 * Calibration knobs:
 * - mapCenterSvg: anchor on the schematic (white field centre ≈ viewBox centre).
 * - svgUnitsPerWorldUnit: scale (SVG px per USD metre). **Lower** = pull pins toward centre (less “stretched”).
 * - axis.z: flip world +Z onto screen Y (−1 = north/up on the map).
 * - layoutRotationDeg: extra CW rotation in screen space (90° aligns schematic left entrance with world).
 * - layoutMirrorX: horizontal mirror after rotation (accessible/unisex order vs Figma top row).
 *
 * Pin anchor: world coord = tip of the triangular pointer (see venue_map_pin_*.svg viewBox).
 */
import type { VenueMapTransformConfig } from './venueMapTypes';

/** Pointer tip Y / viewBox height in venue_map_pin_*.svg (anchor in VenueMapPanel.css). */
export const VENUE_MAP_PIN_TIP_Y_FRAC = 49 / 57;

export const VENUE_MAP_SVG_WIDTH = 390;
export const VENUE_MAP_SVG_HEIGHT = 328;

export const VENUE_MAP_CONFIG: VenueMapTransformConfig = {
    mapWidthSvg: VENUE_MAP_SVG_WIDTH,
    mapHeightSvg: VENUE_MAP_SVG_HEIGHT,
    mapCenterSvg: { x: 218, y: 167 },
    svgUnitsPerWorldUnit: 2.67,
    axis: { x: 1, z: -1 },
    layoutRotationDeg: 96,
    layoutMirrorX: true,
};

/**
 * Crowd patches use the schematic anchors only.
 * 90° is the plan's square alignment. 96° is the extra turn used to seat the pins.
 */
export const VENUE_MAP_DENSITY_CONFIG: VenueMapTransformConfig = {
    ...VENUE_MAP_CONFIG,
    layoutRotationDeg: 90,
};

/** useMemo revision when tunable fields change via HMR (config object identity is stable). */
export function venueMapTransformRevision(config: VenueMapTransformConfig): string {
    return JSON.stringify({
        layoutRotationDeg: config.layoutRotationDeg,
        layoutMirrorX: config.layoutMirrorX,
        svgUnitsPerWorldUnit: config.svgUnitsPerWorldUnit,
        mapCenterSvg: config.mapCenterSvg,
        axis: config.axis,
    });
}
