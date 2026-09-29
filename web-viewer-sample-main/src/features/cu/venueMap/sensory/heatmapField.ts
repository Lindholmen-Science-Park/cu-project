/**
 * Same people-per-square-metre bands on every camera.
 * Low is 1 or fewer (normal circulation). Medium is 2 or 3.
 * High starts at 4, where people can barely move on their own.
 */
export const CROWD_LOW_MAX = 1;
export const CROWD_HIGH_MIN = 4;

const LOW = 'rgba(133, 184, 168, 0.78)';
const MID = 'rgba(46, 128, 112, 0.82)';
const HIGH = 'rgba(8, 41, 33, 0.88)';

/** Null when the cell is empty, so it is left unpainted. */
export function peoplePerM2ToRgba(density: number): string | null {
    if (density <= 0) return null;
    if (density <= CROWD_LOW_MAX) return LOW;
    if (density < CROWD_HIGH_MIN) return MID;
    return HIGH;
}
