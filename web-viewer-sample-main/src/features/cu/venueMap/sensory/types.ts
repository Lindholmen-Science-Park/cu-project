/** Field kinds the venue map can render (extend when adding sound areas, etc.). */
export type VenueMapDensityFieldKind = 'camera_crowd_density';

/** One scalar density grid projected onto the schematic (one camera or sound zone). */
export interface VenueMapDensityField {
    layerId: string;
    kind: VenueMapDensityFieldKind;
    cameraId: string;
    bbox: [number, number, number, number];
    hullXz: [number, number][];
    gridW: number;
    gridH: number;
    /** Peak people in each 1 m cell at one moment. Same meaning on every camera. */
    values: number[];
}

/** In-process state for the sensory overlay toggle. */
export interface VenueMapSensoryState {
    active: boolean;
    layers: VenueMapDensityField[];
    /** First message of a Kit burst replaces layers. Later messages add by camera id. */
    reset?: boolean;
}
