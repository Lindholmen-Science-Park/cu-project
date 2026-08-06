import type { VenueMapSensoryState } from './types';

type VenueMapSensoryListener = (state: VenueMapSensoryState) => void;

const listeners = new Set<VenueMapSensoryListener>();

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
