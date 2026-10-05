import { useState, useCallback, useRef } from 'react';
import { sendMessage } from '../../messaging';
import type { ExternalWayfindResult } from '../../types';

/**
 * Destination sample only. Start has no sample: the panel uses the live player
 * unless lat, lon, and height are typed in.
 */
const DEFAULT_DEST = {
    lat: 57.69896930403617,
    lon: 11.986902480341417,
    h: 20.48,
};

function buildGeoBlock(lon: number, lat: number, h: number) {
    return {
        crs: 'EPSG:4326',
        axisOrder: 'lonLatHeight' as const,
        coordinates: [lon, lat, h],
    };
}

function parseCoord(value: string, fallback: number): number {
    const n = Number.parseFloat(value);
    return Number.isFinite(n) ? n : fallback;
}

function parseRequiredCoord(value: string): number | null {
    const trimmed = value.trim();
    if (!trimmed) return null;
    const n = Number.parseFloat(trimmed);
    return Number.isFinite(n) ? n : null;
}

export function useExternalWayfinding() {
    const [externalWayfindOpen, setExternalWayfindOpen] = useState(false);
    const [loading, setLoading] = useState(false);
    const [usePlayerStart, setUsePlayerStart] = useState(true);
    const [accessibleRoute, setAccessibleRoute] = useState(false);
    const [preferElevator, setPreferElevator] = useState(false);
    const [model, setModel] = useState('enriched');
    const [startLat, setStartLat] = useState('');
    const [startLon, setStartLon] = useState('');
    const [startH, setStartH] = useState('');
    const [destLat, setDestLat] = useState(String(DEFAULT_DEST.lat));
    const [destLon, setDestLon] = useState(String(DEFAULT_DEST.lon));
    const [destH, setDestH] = useState(String(DEFAULT_DEST.h));
    const [result, setResult] = useState<ExternalWayfindResult | null>(null);
    const [error, setError] = useState<string | null>(null);
    const requestIdRef = useRef(0);

    const handleExternalWayfindClose = useCallback(() => {
        setExternalWayfindOpen(false);
        setLoading(false);
        setError(null);
        sendMessage('externalWayfindClear', {});
    }, []);

    const handleExternalWayfindClear = useCallback(() => {
        setResult(null);
        setError(null);
        setLoading(false);
        sendMessage('externalWayfindClear', {});
    }, []);

    const handleExternalWayfindFetch = useCallback(() => {
        const payload: Record<string, unknown> = {
            destination: buildGeoBlock(
                parseCoord(destLon, DEFAULT_DEST.lon),
                parseCoord(destLat, DEFAULT_DEST.lat),
                parseCoord(destH, DEFAULT_DEST.h),
            ),
            options: { accessibleRoute, preferElevator },
            model,
        };

        if (usePlayerStart) {
            payload.usePlayerStart = true;
        } else {
            const lat = parseRequiredCoord(startLat);
            const lon = parseRequiredCoord(startLon);
            const h = parseRequiredCoord(startH);
            if (lat == null || lon == null || h == null) {
                setError('Enter latitude, longitude, and height for the start.');
                setLoading(false);
                return;
            }
            payload.start = buildGeoBlock(lon, lat, h);
        }

        const requestId = `ew-${Date.now()}-${++requestIdRef.current}`;
        payload.requestId = requestId;
        setLoading(true);
        setError(null);
        setResult(null);

        sendMessage('externalWayfindFetch', payload);
    }, [
        accessibleRoute,
        preferElevator,
        model,
        usePlayerStart,
        startLat,
        startLon,
        startH,
        destLat,
        destLon,
        destH,
    ]);

    const applyExternalWayfindResult = useCallback((payload: Record<string, unknown>) => {
        setLoading(false);
        if (payload.cleared) {
            setResult(null);
            setError(null);
            return;
        }
        if (payload.success === true) {
            setResult({
                kind: 'route',
                distanceMeters: Number(payload.distanceMeters) || 0,
                estimatedDurationSeconds: Number(payload.estimatedDurationSeconds) || 0,
                waypointCount: Number(payload.waypointCount) || 0,
                drawnCount:
                    payload.drawnCount != null ? Number(payload.drawnCount) : undefined,
            });
            setError(null);
            return;
        }
        const msg = String(payload.error || 'Wayfinding request failed');
        setError(msg);
        setResult(null);
    }, []);

    return {
        externalWayfindOpen,
        setExternalWayfindOpen,
        loading,
        usePlayerStart,
        setUsePlayerStart,
        accessibleRoute,
        setAccessibleRoute,
        preferElevator,
        setPreferElevator,
        model,
        setModel,
        startLat,
        setStartLat,
        startLon,
        setStartLon,
        startH,
        setStartH,
        destLat,
        setDestLat,
        destLon,
        setDestLon,
        destH,
        setDestH,
        result,
        error,
        handleExternalWayfindClose,
        handleExternalWayfindClear,
        handleExternalWayfindFetch,
        applyExternalWayfindResult,
    };
}
