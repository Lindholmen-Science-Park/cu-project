import type { VenueMapMarkersResultPayload } from './venueMapTypes';

type VenueMapMarkersListener = (payload: VenueMapMarkersResultPayload) => void;

const listeners = new Set<VenueMapMarkersListener>();

export function subscribeVenueMapMarkers(listener: VenueMapMarkersListener): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
}

export function dispatchVenueMapMarkers(payload: VenueMapMarkersResultPayload): void {
    listeners.forEach((listener) => {
        try {
            listener(payload);
        } catch (e) {
            console.warn('[venueMap] listener error:', e);
        }
    });
}
