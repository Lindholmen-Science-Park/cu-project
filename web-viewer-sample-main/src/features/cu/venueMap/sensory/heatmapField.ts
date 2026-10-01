import type { VenueMapDensityFieldKind } from './types';

/**
 * Same people-per-square-metre bands on every camera.
 * Low is 1 or fewer (normal circulation). Medium is 2 or 3.
 * High starts at 4, where people can barely move on their own.
 */
export const CROWD_LOW_MAX = 1;
export const CROWD_HIGH_MIN = 4;

/**
 * Same microphone bands on every camera (LEQ, dB).
 * Low is a quiet foyer, medium is normal conversation, high is a loud crowd.
 */
export const SOUND_LOW_MAX_DB = 55;
export const SOUND_HIGH_MIN_DB = 70;

export type SensoryBand = 'low' | 'medium' | 'high';

const CROWD_FILL: Record<SensoryBand, string> = {
    low: 'rgba(133, 184, 168, 0.78)',
    medium: 'rgba(46, 128, 112, 0.82)',
    high: 'rgba(8, 41, 33, 0.88)',
};

const SOUND_FILL: Record<SensoryBand, string> = {
    low: 'rgba(250, 196, 160, 0.78)',
    medium: 'rgba(242, 133, 74, 0.82)',
    high: 'rgba(196, 64, 12, 0.88)',
};

export function crowdBand(peoplePerM2: number): SensoryBand {
    if (peoplePerM2 <= CROWD_LOW_MAX) return 'low';
    if (peoplePerM2 < CROWD_HIGH_MIN) return 'medium';
    return 'high';
}

export function soundBand(db: number): SensoryBand {
    if (db < SOUND_LOW_MAX_DB) return 'low';
    if (db < SOUND_HIGH_MIN_DB) return 'medium';
    return 'high';
}

/** Null when the cell is empty, so it is left unpainted. */
export function fieldValueToRgba(kind: VenueMapDensityFieldKind, value: number): string | null {
    if (value <= 0) return null;
    return kind === 'camera_sound_level' ? SOUND_FILL[soundBand(value)] : CROWD_FILL[crowdBand(value)];
}
