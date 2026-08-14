export type VenueMapPinType = 'accessible' | 'unisex' | 'women' | 'quiet';

export type VenueMapToiletFilterKey = 'unisex' | 'men' | 'accessible' | 'women' | 'baby';

export interface VenueMapFindFilterState {
    /** Checked toilet subtypes; empty = no toilet-type filter active. */
    toiletTypes: VenueMapToiletFilterKey[];
    /** Parent toilets category selected (all restroom pins when no subtypes). */
    toilets: boolean;
    /** Quiet areas category — flat toggle, no subtypes. */
    quietAreas: boolean;
}

export interface VenueMapMarker {
    primPath: string;
    poiId: string;
    /** POI category for sheet info rows — `restroom` | `quiet_zone`. */
    poiType: string;
    pinType: VenueMapPinType;
    worldX: number;
    worldZ: number;
    metadata?: Record<string, unknown>;
}

export interface VenueMapOriginXz {
    x: number;
    z: number;
}

export interface VenueMapTransformConfig {
    mapWidthSvg: number;
    mapHeightSvg: number;
    mapCenterSvg: { x: number; y: number };
    worldOriginXz: VenueMapOriginXz;
    svgUnitsPerWorldUnit: number;
    axis: { x: number; z: number };
    /** Clockwise rotation (degrees) applied in screen space after world→SVG affine. */
    layoutRotationDeg?: number;
    /** Mirror placement horizontally in screen space (fixes left/right toilet order vs schematic). */
    layoutMirrorX?: boolean;
}

export interface VenueMapMarkersResultPayload {
    markers?: VenueMapMarker[];
    originXz?: VenueMapOriginXz;
    error?: string;
}

export interface VenueMapPinPlacement {
    marker: VenueMapMarker;
    xFrac: number;
    yFrac: number;
}
