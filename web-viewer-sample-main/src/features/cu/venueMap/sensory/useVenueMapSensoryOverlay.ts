import { useEffect, useRef, useState } from 'react';
import { subscribeVenueMapEstimate, subscribeVenueMapSensory } from './eventBus';
import { requestVenueMapSensoryStart, requestVenueMapSensoryStop } from './kitRequests';
import { venueMapSensoryRequestKey } from './parseKitPayload';
import { ESTIMATE_LAST_HOUR } from './venueDay';
import type { VenueMapSensoryEstimate, VenueMapSensoryState } from './types';
import type { VenueMapSensoryWindow } from './kitRequests';

/** Retry once — React strict mode cleanup can race the first Kit response. */
const START_RETRY_MS = 600;
/** Live redraw. Tracker samples land at most once per person per 30 s. */
const LIVE_REFRESH_MS = 60_000;
/** Dragging the hour slider sends one request once it settles. */
const HOUR_DEBOUNCE_MS = 250;
/** Stop showing the loader if Kit never answers a request. */
const LOADING_TIMEOUT_MS = 30_000;

export interface VenueMapSensoryQuery {
    enabled: boolean;
    source: VenueMapSensoryWindow;
    from: string;
    to: string;
    /** Estimate hour. Null on Live = right now. */
    hour: number | null;
}

export function venueMapEstimateKey(source: VenueMapSensoryWindow, from: string, to: string): string {
    return source === 'range' ? `range:${from}:${to}` : 'live';
}

/**
 * Manages Kit map_overlay lifecycle for the venue-map sensory toggle.
 * Live with no hour refreshes about once a minute. An hour or a period is fetched once.
 * The hourly estimate arrives separately and is kept while the hour changes.
 */
export function useVenueMapSensoryOverlay({ enabled, source, from, to, hour }: VenueMapSensoryQuery) {
    const [sensoryState, setSensoryState] = useState<VenueMapSensoryState | null>(null);
    const [estimate, setEstimate] = useState<VenueMapSensoryEstimate | null>(null);
    const enabledRef = useRef(enabled);
    enabledRef.current = enabled;
    const estimateKey = venueMapEstimateKey(source, from, to);
    const estimateKeyRef = useRef(estimateKey);
    estimateKeyRef.current = estimateKey;
    // 00:00 is the last bar. Kit's last measured hour is 23:00, which ends at midnight.
    const mapHour = hour != null && hour > ESTIMATE_LAST_HOUR ? ESTIMATE_LAST_HOUR : hour;
    const requestKey = venueMapSensoryRequestKey(source, from, to, mapHour);
    const requestKeyRef = useRef(requestKey);
    requestKeyRef.current = requestKey;
    const [answeredKey, setAnsweredKey] = useState<string | null>(null);
    const [timedOutKey, setTimedOutKey] = useState<string | null>(null);

    useEffect(() => {
        if (!enabled) {
            setSensoryState(null);
            setEstimate(null);
            setAnsweredKey(null);
            return undefined;
        }

        const unsubscribeLayers = subscribeVenueMapSensory((state) => {
            if (!state.active) {
                if (!enabledRef.current) setSensoryState(null);
                return;
            }
            // A slower reply for an hour the user already left.
            if (state.requestKey && state.requestKey !== requestKeyRef.current) return;
            if (state.reset && state.requestKey) setAnsweredKey(state.requestKey);
            setSensoryState((current) => {
                if (state.reset || !current?.active) {
                    return { active: true, layers: state.layers };
                }
                const byId = new Map(current.layers.map((layer) => [layer.layerId, layer]));
                for (const layer of state.layers) byId.set(layer.layerId, layer);
                return { active: true, layers: [...byId.values()] };
            });
        });
        const unsubscribeEstimate = subscribeVenueMapEstimate((next) => {
            if (next.key === estimateKeyRef.current) setEstimate(next);
        });

        return () => {
            unsubscribeLayers();
            unsubscribeEstimate();
            requestVenueMapSensoryStop();
        };
    }, [enabled]);

    useEffect(() => {
        setEstimate((current) => (current && current.key === estimateKey ? current : null));
    }, [estimateKey]);

    const queryKey = `${source}|${source === 'range' ? `${from}|${to}` : ''}|${hour ?? 'now'}`;

    useEffect(() => {
        if (!enabled) return undefined;
        const startOptions = {
            window: source,
            day: source === 'range' ? from : undefined,
            end: source === 'range' ? to : undefined,
            hour: mapHour,
        };
        let retryId = 0;
        const sendId = window.setTimeout(() => {
            requestVenueMapSensoryStart(startOptions);
            retryId = window.setTimeout(() => requestVenueMapSensoryStart(startOptions), START_RETRY_MS);
        }, hour == null ? 0 : HOUR_DEBOUNCE_MS);
        const refreshId = source === 'live' && hour == null
            ? window.setInterval(
                () => requestVenueMapSensoryStart({ window: 'live', refresh: true }),
                LIVE_REFRESH_MS,
            )
            : 0;

        const timeoutId = window.setTimeout(() => setTimedOutKey(requestKey), LOADING_TIMEOUT_MS);

        return () => {
            window.clearTimeout(sendId);
            window.clearTimeout(retryId);
            window.clearTimeout(timeoutId);
            if (refreshId) window.clearInterval(refreshId);
        };
        // queryKey captures source / from / to / hour.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [enabled, queryKey]);

    const timedOut = timedOutKey === requestKey;
    const layersLoading = enabled && answeredKey !== requestKey && !timedOut;
    const estimateLoading = enabled && estimate === null && !timedOut;

    return { sensoryState, estimate, layersLoading, estimateLoading };
}
