import { useEffect, useRef, useState } from 'react';
import { subscribeVenueMapSensory } from './eventBus';
import { requestVenueMapSensoryStart, requestVenueMapSensoryStop } from './kitRequests';
import type { VenueMapSensoryState } from './types';

/** Retry once — React strict mode cleanup can race the first Kit response. */
const START_RETRY_MS = 600;

/**
 * Manages Kit map_overlay lifecycle for the venue-map sensory toggle.
 * Returns layered state so multiple cameras / zones can render without panel changes.
 */
export function useVenueMapSensoryOverlay(enabled: boolean) {
    const [sensoryState, setSensoryState] = useState<VenueMapSensoryState | null>(null);
    const enabledRef = useRef(enabled);
    enabledRef.current = enabled;

    useEffect(() => {
        if (!enabled) {
            setSensoryState(null);
            return undefined;
        }

        const unsubscribe = subscribeVenueMapSensory((state) => {
            if (!state.active) {
                if (!enabledRef.current) setSensoryState(null);
                return;
            }
            setSensoryState((current) => {
                if (state.reset || !current?.active) {
                    return { active: true, layers: state.layers };
                }
                const byId = new Map(current.layers.map((layer) => [layer.layerId, layer]));
                for (const layer of state.layers) byId.set(layer.layerId, layer);
                return { active: true, layers: [...byId.values()] };
            });
        });

        requestVenueMapSensoryStart();
        const retryId = window.setTimeout(requestVenueMapSensoryStart, START_RETRY_MS);

        return () => {
            window.clearTimeout(retryId);
            unsubscribe();
            requestVenueMapSensoryStop();
        };
    }, [enabled]);

    return { sensoryState };
}
