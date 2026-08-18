import type { PoiResult } from '../types';

/** NavMesh-measured distance when available; otherwise corridor graph estimate. */
export function poiListDistanceMeters(r: PoiResult): number {
    if (r.listEstimateOnly) {
        if (Number.isFinite(r.distanceMetersGraph) && (r.distanceMetersGraph ?? 0) > 0) {
            return r.distanceMetersGraph as number;
        }
        if (r.success) {
            const measured = r.distanceMetersActual ?? r.distanceMetersBase;
            if (Number.isFinite(measured) && measured > 0) return measured;
        }
    }
    if (r.success) {
        const measured = r.distanceMetersActual ?? r.distanceMetersBase;
        if (Number.isFinite(measured) && measured > 0) return measured;
    }
    if (Number.isFinite(r.distanceMetersGraph) && (r.distanceMetersGraph ?? 0) > 0) {
        return r.distanceMetersGraph as number;
    }
    return Number.POSITIVE_INFINITY;
}

/** NavMesh-measured time when available; otherwise corridor graph estimate (seconds). */
export function poiListTimeSeconds(r: PoiResult): number {
    if (r.listEstimateOnly) {
        if (Number.isFinite(r.estimatedTimeSecondsGraph) && (r.estimatedTimeSecondsGraph ?? 0) > 0) {
            return r.estimatedTimeSecondsGraph as number;
        }
        if (r.success) {
            const measured = r.estimatedTimeSecondsActual ?? r.estimatedTimeSecondsBase;
            if (Number.isFinite(measured) && measured > 0) return measured;
        }
    }
    if (r.success) {
        const measured = r.estimatedTimeSecondsActual ?? r.estimatedTimeSecondsBase;
        if (Number.isFinite(measured) && measured > 0) return measured;
    }
    if (Number.isFinite(r.estimatedTimeSecondsGraph) && (r.estimatedTimeSecondsGraph ?? 0) > 0) {
        return r.estimatedTimeSecondsGraph as number;
    }
    return Number.POSITIVE_INFINITY;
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
