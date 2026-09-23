import type { PoiResult } from '../types';

function positive(n: number | undefined): number | null {
    if (n != null && Number.isFinite(n) && n > 0) return n;
    return null;
}

/**
 * Metres shown on a Find toilets / Find quiet areas row.
 * Those rows stay navigation-graph (or XZ) estimates.
 * Measured fields are for lists that already ran NavMesh (exits).
 */
export function poiListDistanceMeters(r: PoiResult): number {
    if (r.listEstimateOnly) {
        return positive(r.distanceMetersGraph) ?? Number.POSITIVE_INFINITY;
    }
    if (r.success) {
        const measured = positive(r.distanceMetersActual) ?? positive(r.distanceMetersBase);
        if (measured != null) return measured;
    }
    return positive(r.distanceMetersGraph) ?? Number.POSITIVE_INFINITY;
}

/** Seconds shown on a Find toilets / Find quiet areas row. Same split as distance. */
export function poiListTimeSeconds(r: PoiResult): number {
    if (r.listEstimateOnly) {
        return positive(r.estimatedTimeSecondsGraph) ?? Number.POSITIVE_INFINITY;
    }
    if (r.success) {
        const measured = positive(r.estimatedTimeSecondsActual) ?? positive(r.estimatedTimeSecondsBase);
        if (measured != null) return measured;
    }
    return positive(r.estimatedTimeSecondsGraph) ?? Number.POSITIVE_INFINITY;
}

/** True when distance/time come from corridor graph (list or not yet measured). */
export function poiListEstimateIsApproximate(r: PoiResult): boolean {
    if (r.listEstimateOnly === true) return true;
    if (r.hasGraphEstimate !== true) return false;
    if (!r.success) return true;
    const measuredTime = r.estimatedTimeSecondsActual ?? r.estimatedTimeSecondsBase;
    return !(Number.isFinite(measuredTime) && measuredTime > 0);
}

export function comparePoiListResults(a: PoiResult, b: PoiResult): number {
    return poiListDistanceMeters(a) - poiListDistanceMeters(b);
}

export function poiListRowSelectable(r: PoiResult, primPath: string): boolean {
    if (!primPath) return false;
    return r.success || r.hasGraphEstimate === true;
}
