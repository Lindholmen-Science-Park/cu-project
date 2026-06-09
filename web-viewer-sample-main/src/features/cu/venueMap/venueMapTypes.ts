export type VenueMapPinType = 'accessible' | 'unisex';

export interface VenueMapMarker {
    primPath: string;
    poiId: string;
    /** POI category for sheet info rows — `restroom` today; future amenity types extend Kit collection. */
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
