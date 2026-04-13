import { useState, useCallback, useRef } from 'react';
import { sendMessage } from '../../messaging';
import type { PoiResult } from '../../types';

export function useRestroomNavigation() {
    const [restroomWidgetOpen, setRestroomWidgetOpen] = useState(false);
    /** When true, full-screen list/sheet is hidden so the stream tracking overlay is visible. */
    const [restroomTrackingScreen, setRestroomTrackingScreen] = useState(false);
    const [restroomResults, setRestroomResults] = useState<PoiResult[]>([]);
    const [activeRestroomRouteId, setActiveRestroomRouteId] = useState<string | null>(null);
    const [movingToRestroomId, setMovingToRestroomId] = useState<string | null>(null);
    const lastRestroomPrimPathRef = useRef<string | null>(null);
    const [activeRestroomFilters, setActiveRestroomFilters] = useState<string[]>([]);

    const enterRestroomTrackingScreen = useCallback(() => {
        setRestroomTrackingScreen(true);
    }, []);

    const handleOpenRestroomWidget = useCallback(() => {
        setRestroomWidgetOpen(true);
        setRestroomTrackingScreen(false);
        setRestroomResults([]);
        setActiveRestroomFilters([]);
        try { sendMessage('navmeshRoutesToPoisRequest', { poiType: 'restroom' }); } catch {}
    }, []);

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
            return;
        }
        setActiveRestroomRouteId(key);
        lastRestroomPrimPathRef.current = primPath;
        try {
            sendMessage('navmeshRouteCalculate', {
                routeId: 'restroom_nav', startpointPath: '/World/PlayerCharacter', endpointPath: primPath,
                drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
            });
        } catch {}
    }, [activeRestroomRouteId, movingToRestroomId]);

    const handleRestroomMoveStart = useCallback(() => {
        if (!activeRestroomRouteId) return;
        const primPath = lastRestroomPrimPathRef.current;
        if (!primPath) return;
        setMovingToRestroomId(activeRestroomRouteId);
        try {
            sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: 'restroom_nav', endpointPath: primPath, endPos: null });
        } catch {}
    }, [activeRestroomRouteId]);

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
        if (movingToRestroomId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToRestroomId(null);
        }
        if (activeRestroomRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'restroom_nav' }); } catch {}
            setActiveRestroomRouteId(null);
            lastRestroomPrimPathRef.current = null;
        }
        setRestroomWidgetOpen(false);
        setRestroomTrackingScreen(false);
    }, [movingToRestroomId, activeRestroomRouteId]);

    const handleRestroomWidgetRefresh = useCallback((filters: string[]) => {
        if (movingToRestroomId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToRestroomId(null);
        }
        if (activeRestroomRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'restroom_nav' }); } catch {}
            setActiveRestroomRouteId(null);
            lastRestroomPrimPathRef.current = null;
        }
        setRestroomResults([]);
        try {
            const payload: Record<string, any> = { poiType: 'restroom' };
            if (filters.length > 0) payload.filters = filters;
            sendMessage('navmeshRoutesToPoisRequest', payload);
        } catch {}
    }, [movingToRestroomId, activeRestroomRouteId]);

    const handleRestroomFilterChange = useCallback((filters: string[]) => {
        setActiveRestroomFilters(filters);
        if (movingToRestroomId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToRestroomId(null);
        }
        if (activeRestroomRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'restroom_nav' }); } catch {}
            setActiveRestroomRouteId(null);
            lastRestroomPrimPathRef.current = null;
        }
        setRestroomResults([]);
        try {
            const payload: Record<string, any> = { poiType: 'restroom' };
            if (filters.length > 0) payload.filters = filters;
            sendMessage('navmeshRoutesToPoisRequest', payload);
        } catch {}
    }, [movingToRestroomId, activeRestroomRouteId]);

    return {
        restroomWidgetOpen, setRestroomWidgetOpen,
        restroomTrackingScreen,
        enterRestroomTrackingScreen,
        restroomResults, setRestroomResults,
        activeRestroomRouteId, setActiveRestroomRouteId,
        movingToRestroomId, setMovingToRestroomId,
        lastRestroomPrimPathRef,
        activeRestroomFilters,
        handleOpenRestroomWidget,
        handleRestroomClick,
        handleRestroomMoveStart,
        handleRestroomMoveStop,
        handleRestroomWidgetClose,
        handleRestroomWidgetRefresh,
        handleRestroomFilterChange,
    };
}
