import { useState, useCallback, useRef } from 'react';
import { sendMessage } from '../../messaging';
import type { ExternalWayfindResult } from '../../types';

/**
 * WGS84 longitude, latitude, and RH2000 height (m). Same numbers Gate `/route`
 * accepts as `{ x: lon, y: lat, z }`. Taken from a successful seat P-35-5 call.
 */
const DEFAULT_START = {
    lat: 57.69998628814208,
    lon: 11.987341180940827,
    h: 4.55,
};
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

export function useExternalWayfinding() {
    const [externalWayfindOpen, setExternalWayfindOpen] = useState(false);
    const [loading, setLoading] = useState(false);
    const [usePlayerStart, setUsePlayerStart] = useState(false);
    const [accessibleRoute, setAccessibleRoute] = useState(false);
    const [preferElevator, setPreferElevator] = useState(false);
    const [model, setModel] = useState('enriched');
    const [startLat, setStartLat] = useState(String(DEFAULT_START.lat));
    const [startLon, setStartLon] = useState(String(DEFAULT_START.lon));
    const [startH, setStartH] = useState(String(DEFAULT_START.h));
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
        const requestId = `ew-${Date.now()}-${++requestIdRef.current}`;
        setLoading(true);
        setError(null);
        setResult(null);

        const payload: Record<string, unknown> = {
            requestId,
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
            payload.start = buildGeoBlock(
                parseCoord(startLon, DEFAULT_START.lon),
                parseCoord(startLat, DEFAULT_START.lat),
                parseCoord(startH, DEFAULT_START.h),
            );
        }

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
