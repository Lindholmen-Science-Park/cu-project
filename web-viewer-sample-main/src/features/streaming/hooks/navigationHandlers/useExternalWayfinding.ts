import { useState, useCallback, useRef } from 'react';
import { sendMessage } from '../../messaging';
import type { ExternalWayfindResult } from '../../types';

const SWEREF_CRS = 'EPSG:5845';

/**
 * SWEREF 99 12 00 + RH2000 (m) — national grid E/N, not CBO tile-local offsets.
 * Start: Gate exterior ground example.
 * Dest P-35-5: E/N from seats_lookup world → Cesium lat/lon → EPSG:5845 (pyproj);
 * H = seat world Y (metres) − CU_DT bridge Y, not ellipsoid.
 */
const DEFAULT_START = { e: 320472.39, n: 6399281.95, h: 6.8 };
const DEFAULT_DEST = { e: 320443.95, n: 6399185.41, h: 20.66 }; // seat P-35-5 (seats_lookup)

function buildGeoBlock(e: number, n: number, h: number) {
    return {
        crs: SWEREF_CRS,
        axisOrder: 'eastNorthUp' as const,
        coordinates: [e, n, h],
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
    const [startE, setStartE] = useState(String(DEFAULT_START.e));
    const [startN, setStartN] = useState(String(DEFAULT_START.n));
    const [startH, setStartH] = useState(String(DEFAULT_START.h));
    const [destE, setDestE] = useState(String(DEFAULT_DEST.e));
    const [destN, setDestN] = useState(String(DEFAULT_DEST.n));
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
                parseCoord(destE, DEFAULT_DEST.e),
                parseCoord(destN, DEFAULT_DEST.n),
                parseCoord(destH, DEFAULT_DEST.h),
            ),
            options: { accessibleRoute, preferElevator },
            model,
        };

        if (usePlayerStart) {
            payload.usePlayerStart = true;
        } else {
            payload.start = buildGeoBlock(
                parseCoord(startE, DEFAULT_START.e),
                parseCoord(startN, DEFAULT_START.n),
                parseCoord(startH, DEFAULT_START.h),
            );
        }

        sendMessage('externalWayfindFetch', payload);
    }, [
        accessibleRoute,
        preferElevator,
        model,
        usePlayerStart,
        startE,
        startN,
        startH,
        destE,
        destN,
        destH,
    ]);

    const handleExternalWayfindShowNodes = useCallback(() => {
        const requestId = `ew-nodes-${Date.now()}-${++requestIdRef.current}`;
        setLoading(true);
        setError(null);
        setResult(null);
        sendMessage('externalWayfindShowNodes', { requestId, model });
    }, [model]);

    const applyExternalWayfindResult = useCallback((payload: Record<string, unknown>) => {
        setLoading(false);
        if (payload.cleared) {
            setResult(null);
            setError(null);
            return;
        }
        if (payload.success === true) {
            const kind = payload.kind === 'graph' ? 'graph' : 'route';
            setResult({
                kind,
                distanceMeters: Number(payload.distanceMeters) || 0,
                estimatedDurationSeconds: Number(payload.estimatedDurationSeconds) || 0,
                waypointCount: Number(payload.waypointCount) || 0,
                nodeCount: payload.nodeCount != null ? Number(payload.nodeCount) : undefined,
                edgeCount: payload.edgeCount != null ? Number(payload.edgeCount) : undefined,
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
        startE,
        setStartE,
        startN,
        setStartN,
        startH,
        setStartH,
        destE,
        setDestE,
        destN,
        setDestN,
        destH,
        setDestH,
        result,
        error,
        handleExternalWayfindClose,
        handleExternalWayfindClear,
        handleExternalWayfindFetch,
        handleExternalWayfindShowNodes,
        applyExternalWayfindResult,
    };
}
