import { useCallback, useEffect, useState } from 'react';
import { sendMessage } from '../../streaming/messaging';
import { subscribeVenueMapMarkers } from './venueMapEventBus';
import type { VenueMapMarker, VenueMapOriginXz, VenueMapPinType } from './venueMapTypes';

function parseVenueMapMarker(raw: Record<string, unknown>): VenueMapMarker | null {
    const pinType: VenueMapPinType | null =
        raw.pinType === 'accessible' ||
        raw.pinType === 'unisex' ||
        raw.pinType === 'women' ||
        raw.pinType === 'quiet' ||
        raw.pinType === 'emergencyExit' ||
        raw.pinType === 'kiosk' ||
        raw.pinType === 'ticketOffice'
            ? raw.pinType
            : null;
    if (!pinType) return null;

    const poiType =
        typeof raw.poiType === 'string' && raw.poiType.trim()
            ? raw.poiType.trim()
            : pinType === 'quiet'
              ? 'quiet_zone'
              : pinType === 'emergencyExit'
                ? 'exit'
                : pinType === 'kiosk'
                  ? 'kiosk'
                  : pinType === 'ticketOffice'
                    ? 'ticket_office'
                    : 'restroom';

    const marker: VenueMapMarker = {
        primPath: String(raw.primPath ?? ''),
        poiId: String(raw.poiId ?? ''),
        poiType,
        pinType,
        worldX: Number(raw.worldX) || 0,
        worldZ: Number(raw.worldZ) || 0,
    };
    if (raw.metadata && typeof raw.metadata === 'object') {
        marker.metadata = raw.metadata as Record<string, unknown>;
    }
    return marker;
}

export interface UseVenueMapMarkersResult {
    markers: VenueMapMarker[];
    originXz: VenueMapOriginXz | null;
    loading: boolean;
    error: string | null;
    refresh: () => void;
}

function parseMarkersResult(payload: Record<string, unknown>): {
    markers: VenueMapMarker[];
    originXz: VenueMapOriginXz | null;
    error: string | null;
} {
    const rawMarkers = Array.isArray(payload.markers) ? payload.markers : [];
    const markers = rawMarkers
        .map((m) => parseVenueMapMarker(m as Record<string, unknown>))
        .filter((m): m is VenueMapMarker => m !== null);

    let originXz: VenueMapOriginXz | null = null;
    const rawOrigin = payload.originXz;
    if (rawOrigin && typeof rawOrigin === 'object') {
        const o = rawOrigin as Record<string, unknown>;
        if (Number.isFinite(Number(o.x)) && Number.isFinite(Number(o.z))) {
            originXz = { x: Number(o.x), z: Number(o.z) };
        }
    }

    const error = typeof payload.error === 'string' ? payload.error : null;
    return { markers, originXz, error };
}

export function useVenueMapMarkers(enabled: boolean): UseVenueMapMarkersResult {
    const [markers, setMarkers] = useState<VenueMapMarker[]>([]);
    const [originXz, setOriginXz] = useState<VenueMapOriginXz | null>(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const refresh = useCallback(() => {
        setLoading(true);
        setError(null);
        try {
            sendMessage('venueMapMarkersRequest', {});
        } catch (e) {
            setLoading(false);
            setError(e instanceof Error ? e.message : 'venue_map_request_failed');
        }
    }, []);

    useEffect(() => {
        if (!enabled) return undefined;

        const unsubscribe = subscribeVenueMapMarkers((payload) => {
            const parsed = parseMarkersResult(payload as Record<string, unknown>);
            setMarkers(parsed.markers);
            setOriginXz(parsed.originXz);
            setError(parsed.error);
            setLoading(false);
        });

        refresh();

        const timeoutId = window.setTimeout(() => {
            setLoading((prev) => {
                if (prev) {
                    setError('venue_map_timeout');
                    return false;
                }
                return prev;
            });
        }, 8000);

        return () => {
            unsubscribe();
            window.clearTimeout(timeoutId);
        };
    }, [enabled, refresh]);

    return { markers, originXz, loading, error, refresh };
}
