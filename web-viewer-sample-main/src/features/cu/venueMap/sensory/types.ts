/** What the sensory sheet paints on the schematic. */
export type VenueMapSensoryKind = 'crowd' | 'sound';

/** Field kinds the venue map can render. */
export type VenueMapDensityFieldKind = 'camera_crowd_density' | 'camera_sound_level';

/** One scalar grid projected onto the schematic (one camera, one kind). */
export interface VenueMapDensityField {
    layerId: string;
    kind: VenueMapDensityFieldKind;
    cameraId: string;
    bbox: [number, number, number, number];
    hullXz: [number, number][];
    gridW: number;
    gridH: number;
    /** Crowd: peak people in a 1 m cell at one moment. Sound: microphone LEQ in dB. 0 = unpainted. */
    values: number[];
}

/** In-process state for the sensory overlay toggle. */
export interface VenueMapSensoryState {
    active: boolean;
    layers: VenueMapDensityField[];
    /** First message of a Kit burst replaces layers. Later messages add by layer id. */
    reset?: boolean;
    /** Which request this burst answers — see `venueMapSensoryRequestKey`. */
    requestKey?: string;
}

export interface VenueMapSensoryEstimateHour {
    hour: number;
    /** Average people in camera view at once, across all cameras. */
    people: number | null;
    /** Energy-mean microphone LEQ across cameras, in dB. */
    soundDb: number | null;
}

/** Typical day from recent days (Live) or the chosen dates (Time period). */
export interface VenueMapSensoryEstimate {
    key: string;
    firstHour: number;
    lastHour: number;
    hours: VenueMapSensoryEstimateHour[];
}
