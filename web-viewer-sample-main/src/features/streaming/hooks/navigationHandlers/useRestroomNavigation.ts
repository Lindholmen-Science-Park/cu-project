import { useState, useCallback, useRef } from 'react';
import { sendMessage } from '../../messaging';
import type { PoiResult } from '../../types';

export type RestroomRouteSource = 'search' | 'mapMarker';

export type ForceActivateRestroomOpts = {
    source: RestroomRouteSource;
    displayLabel?: string | null;
    /** Map marker POI spawn name (e.g. `PlayerSpawnPoint_Foyer`) for bird's-eye dashed route overlay */
    birdEyeEndSpawnPoint?: string | null;
};

/** Survives transient Kit clears of `activeRestroomRouteId` so the Directions UI stays open. */
export type MapMarkerDirectionsPreview = {
    routeKey: string;
    primPath: string;
    displayLabel: string;
};

export function useRestroomNavigation() {
    const [restroomWidgetOpen, setRestroomWidgetOpen] = useState(false);
    /** When true, full-screen list/sheet is hidden so the stream tracking overlay is visible. */
    const [restroomTrackingScreen, setRestroomTrackingScreen] = useState(false);
    const [restroomResults, setRestroomResults] = useState<PoiResult[]>([]);
    const [activeRestroomRouteId, setActiveRestroomRouteId] = useState<string | null>(null);
    const [movingToRestroomId, setMovingToRestroomId] = useState<string | null>(null);
    const [restroomRouteSource, setRestroomRouteSource] = useState<RestroomRouteSource | null>(null);
    const [restroomRouteDisplayLabel, setRestroomRouteDisplayLabel] = useState<string | null>(null);
    const [mapMarkerDirectionsPreview, setMapMarkerDirectionsPreview] = useState<MapMarkerDirectionsPreview | null>(null);
    const lastRestroomPrimPathRef = useRef<string | null>(null);
    const lastRestroomDisplayNameRef = useRef<string | null>(null);

    const enterRestroomTrackingScreen = useCallback(() => {
        setRestroomTrackingScreen(true);
    }, []);

    const handleOpenRestroomWidget = useCallback(() => {
        setRestroomWidgetOpen(true);
        setRestroomTrackingScreen(false);
        setRestroomResults([]);
        try { sendMessage('navmeshRoutesToPoisRequest', { poiType: 'restroom' }); } catch {}
    }, []);

    const clearRestroomRouteState = useCallback(() => {
        if (movingToRestroomId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToRestroomId(null);
        }
        if (activeRestroomRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'restroom_nav' }); } catch {}
            setActiveRestroomRouteId(null);
            lastRestroomPrimPathRef.current = null;
        }
        lastRestroomDisplayNameRef.current = null;
        setRestroomRouteSource(null);
        setRestroomRouteDisplayLabel(null);
        setMapMarkerDirectionsPreview(null);
        try {
            sendMessage('birdEyeRouteClear');
        } catch {
            /* ignore */
        }
    }, [movingToRestroomId, activeRestroomRouteId]);

    const handleRestroomClick = useCallback((primPath: string, key: string) => {
        const isSame = activeRestroomRouteId === key;
        if (movingToRestroomId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToRestroomId(null);
        }
        if (activeRestroomRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'restroom_nav' }); } catch {}
        }
        if (isSame) {
            setActiveRestroomRouteId(null);
            lastRestroomPrimPathRef.current = null;
            lastRestroomDisplayNameRef.current = null;
            setRestroomRouteSource(null);
            setRestroomRouteDisplayLabel(null);
            setMapMarkerDirectionsPreview(null);
            return;
        }
        setActiveRestroomRouteId(key);
        lastRestroomPrimPathRef.current = primPath;
        setRestroomRouteSource('search');
        setRestroomRouteDisplayLabel(null);
        setMapMarkerDirectionsPreview(null);
        try {
            sendMessage('navmeshRouteCalculate', {
                routeId: 'restroom_nav', startpointPath: '/World/PlayerCharacter', endpointPath: primPath,
                drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
            });
        } catch {}
    }, [activeRestroomRouteId, movingToRestroomId]);

    /**
     * Activate NavMesh route to a POI without going through the restroom list (e.g. bird's-eye map marker sheet).
     * Same routeId as restroom search (`restroom_nav`).
     */
    const forceActivateRestroomRoute = useCallback((
        primPath: string,
        key: string,
        opts?: ForceActivateRestroomOpts,
    ) => {
        if (!primPath) return;
        if (movingToRestroomId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToRestroomId(null);
        }
        if (activeRestroomRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'restroom_nav' }); } catch {}
        }
        setActiveRestroomRouteId(key);
        lastRestroomPrimPathRef.current = primPath;
        const src = opts?.source ?? 'search';
        setRestroomRouteSource(src);
        setRestroomRouteDisplayLabel(opts?.displayLabel ?? null);
        if (src === 'mapMarker') {
            setMapMarkerDirectionsPreview({
                routeKey: key,
                primPath,
                displayLabel: String(opts?.displayLabel ?? ''),
            });
        } else {
            setMapMarkerDirectionsPreview(null);
        }
        try {
            sendMessage('navmeshRouteCalculate', {
                routeId: 'restroom_nav', startpointPath: '/World/PlayerCharacter', endpointPath: primPath,
                drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
            });
        } catch {}

        if (src === 'mapMarker') {
            try {
                const sp = opts?.birdEyeEndSpawnPoint?.trim();
                if (sp) {
                    sendMessage('birdEyeRouteRequest', { startPos: null, endSpawnPoint: sp });
                } else {
                    sendMessage('birdEyeRouteRequest', { startPos: null, endpointPath: primPath });
                }
            } catch {
                /* ignore */
            }
        }
    }, [activeRestroomRouteId, movingToRestroomId]);

    /** Computes path + starts auto-move in one tick (avoids stale `activeRestroomRouteId` in `handleRestroomMoveStart`). */
    const startRestroomRouteAutoMove = useCallback((primPath: string, key: string) => {
        if (!primPath) return;
        forceActivateRestroomRoute(primPath, key, { source: 'search' });
        setMovingToRestroomId(key);
        try {
            sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: 'restroom_nav', endpointPath: primPath, endPos: null });
        } catch {}
    }, [forceActivateRestroomRoute]);

    const handleRestroomMoveStart = useCallback(() => {
        let routeKey = activeRestroomRouteId;
        let primPath = lastRestroomPrimPathRef.current;
        if ((!routeKey || !primPath) && mapMarkerDirectionsPreview) {
            routeKey = mapMarkerDirectionsPreview.routeKey;
            primPath = mapMarkerDirectionsPreview.primPath;
            setActiveRestroomRouteId(routeKey);
            lastRestroomPrimPathRef.current = primPath;
            try {
                sendMessage('navmeshRouteCalculate', {
                    routeId: 'restroom_nav',
                    startpointPath: '/World/PlayerCharacter',
                    endpointPath: primPath,
                    drawPath: true,
                    enablePeriodicRecalc: true,
                    startUseGround: true,
                });
            } catch {}
        }
        if (!routeKey || !primPath) return;
        setMovingToRestroomId(routeKey);
        try {
            sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: 'restroom_nav', endpointPath: primPath, endPos: null });
        } catch {}
    }, [activeRestroomRouteId, mapMarkerDirectionsPreview]);

    const handleRestroomMoveStop = useCallback(() => {
        if (!movingToRestroomId) return;
        const primPath = lastRestroomPrimPathRef.current;
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
        if (primPath) {
            try {
                sendMessage('navmeshRouteCalculate', {
                    routeId: 'restroom_nav', startpointPath: '/World/PlayerCharacter', endpointPath: primPath,
                    drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
                });
            } catch {}
        }
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
        setMovingToRestroomId(null);
    }, [movingToRestroomId]);

    const handleRestroomWidgetClose = useCallback(() => {
        clearRestroomRouteState();
        setRestroomWidgetOpen(false);
        setRestroomTrackingScreen(false);
    }, [clearRestroomRouteState]);

    return {
        restroomWidgetOpen, setRestroomWidgetOpen,
        restroomTrackingScreen,
        enterRestroomTrackingScreen,
        restroomResults, setRestroomResults,
        activeRestroomRouteId, setActiveRestroomRouteId,
        movingToRestroomId, setMovingToRestroomId,
        lastRestroomPrimPathRef,
        lastRestroomDisplayNameRef,
        restroomRouteSource,
        restroomRouteDisplayLabel,
        mapMarkerDirectionsPreview,
        clearRestroomRouteState,
        handleOpenRestroomWidget,
        handleRestroomClick,
        handleRestroomMoveStart,
        handleRestroomMoveStop,
        handleRestroomWidgetClose,
        forceActivateRestroomRoute,
        startRestroomRouteAutoMove,
    };
}
