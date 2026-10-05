import type { VenueMapSensoryEstimate, VenueMapSensoryState } from './types';

type VenueMapSensoryListener = (state: VenueMapSensoryState) => void;
type VenueMapEstimateListener = (estimate: VenueMapSensoryEstimate) => void;

const listeners = new Set<VenueMapSensoryListener>();
const estimateListeners = new Set<VenueMapEstimateListener>();

export function subscribeVenueMapSensory(listener: VenueMapSensoryListener): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
}

export function dispatchVenueMapSensory(state: VenueMapSensoryState): void {
    listeners.forEach((listener) => {
        try {
            listener(state);
        } catch {
            // Swallow — sensory overlay is non-critical; avoid console noise in CU.
        }
    });
}

export function subscribeVenueMapEstimate(listener: VenueMapEstimateListener): () => void {
    estimateListeners.add(listener);
    return () => estimateListeners.delete(listener);
}

export function dispatchVenueMapEstimate(estimate: VenueMapSensoryEstimate): void {
    estimateListeners.forEach((listener) => {
        try {
            listener(estimate);
        } catch {
            // Swallow — same as the overlay bus.
        }
    });
}
