import { useEffect, useRef, useState } from 'react';
import { subscribeVenueMapSensory } from './eventBus';
import { requestVenueMapSensoryStart, requestVenueMapSensoryStop } from './kitRequests';
import type { VenueMapSensoryState } from './types';
import type { VenueMapSensoryWindow } from './kitRequests';

/** Retry once — React strict mode cleanup can race the first Kit response. */
const START_RETRY_MS = 600;
/** Live redraw. Tracker samples land at most once per person per 30 s. */
const LIVE_REFRESH_MS = 60_000;

export interface VenueMapSensoryQuery {
    enabled: boolean;
    source: VenueMapSensoryWindow;
    from: string;
    to: string;
}

/**
 * Manages Kit map_overlay lifecycle for the venue-map sensory toggle.
 * Live refreshes about once a minute. A chosen period is fetched once.
 */
export function useVenueMapSensoryOverlay({ enabled, source, from, to }: VenueMapSensoryQuery) {
    const [sensoryState, setSensoryState] = useState<VenueMapSensoryState | null>(null);
    const enabledRef = useRef(enabled);
    enabledRef.current = enabled;
    const queryKey = source === 'range' ? `${from}|${to}` : '';

    useEffect(() => {
        if (!enabled) {
            setSensoryState(null);
            return undefined;
        }

        const startOptions = {
            window: source,
            day: source === 'range' ? from : undefined,
            end: source === 'range' ? to : undefined,
        };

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

        requestVenueMapSensoryStart(startOptions);
        const retryId = window.setTimeout(() => requestVenueMapSensoryStart(startOptions), START_RETRY_MS);
        const refreshId = source === 'live'
            ? window.setInterval(
                () => requestVenueMapSensoryStart({ window: 'live', refresh: true }),
                LIVE_REFRESH_MS,
            )
            : 0;

        return () => {
            window.clearTimeout(retryId);
            if (refreshId) window.clearInterval(refreshId);
            unsubscribe();
            requestVenueMapSensoryStop();
        };
    }, [enabled, source, queryKey]);

    return { sensoryState };
}
