export type VenueMapPinType = 'accessible' | 'unisex' | 'women' | 'quiet' | 'emergencyExit' | 'kiosk' | 'ticketOffice';

export type VenueMapToiletFilterKey = 'unisex' | 'men' | 'accessible' | 'women' | 'baby';

export type VenueMapEntranceExitFilterKey = 'emergencyExit';

export type VenueMapFoodDrinksFilterKey = 'kiosk';

export interface VenueMapFindFilterState {
    /** Checked toilet subtypes; empty = no toilet-type filter active. */
    toiletTypes: VenueMapToiletFilterKey[];
    /** Parent toilets category selected (all restroom pins when no subtypes). */
    toilets: boolean;
    /** Checked entrance/exit subtypes; empty = no subtype filter active. */
    entranceExitTypes: VenueMapEntranceExitFilterKey[];
    /** Parent entrance & exits category selected (all exit pins when no subtypes). */
    entranceExits: boolean;
    /** Checked food & drinks subtypes; empty = no subtype filter active. */
    foodDrinksTypes: VenueMapFoodDrinksFilterKey[];
    /** Parent food & drinks category selected (all kiosk pins when no subtypes). */
    foodDrinks: boolean;
    /** Quiet areas category — flat toggle, no subtypes. */
    quietAreas: boolean;
    /** Ticket office category — flat toggle, no subtypes. */
    ticketOffice: boolean;
}

export interface VenueMapMarker {
    primPath: string;
    poiId: string;
    /** POI category for sheet info rows — `restroom` | `quiet_zone` | `exit` | `kiosk` | `ticket_office`. */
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
