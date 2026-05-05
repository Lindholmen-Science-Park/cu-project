import { useState, useCallback, useRef } from 'react';
import { sendMessage } from '../../messaging';
import type { PoiResult } from '../../types';

export function useQuietZoneNavigation(markRouteCalculating: (routeId: string) => void) {
    const [quietZoneWidgetOpen, setQuietZoneWidgetOpen] = useState(false);
    const [quietZoneTrackingScreen, setQuietZoneTrackingScreen] = useState(false);
    const [quietZoneResults, setQuietZoneResults] = useState<PoiResult[]>([]);
    const [activeQuietZoneRouteId, setActiveQuietZoneRouteId] = useState<string | null>(null);
    const [movingToQuietZoneId, setMovingToQuietZoneId] = useState<string | null>(null);
    const lastQuietZonePrimPathRef = useRef<string | null>(null);
    const lastQuietZoneDisplayNameRef = useRef<string | null>(null);

    const enterQuietZoneTrackingScreen = useCallback(() => {
        setQuietZoneTrackingScreen(true);
    }, []);

    const handleOpenQuietZoneWidget = useCallback(() => {
        setQuietZoneWidgetOpen(true);
        setQuietZoneTrackingScreen(false);
        setQuietZoneResults([]);
        try { sendMessage('navmeshRoutesToPoisRequest', { poiType: 'quiet_zone' }); } catch {}
    }, []);

    const handleQuietZoneClick = useCallback((primPath: string, key: string) => {
        const isSame = activeQuietZoneRouteId === key;
        if (movingToQuietZoneId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToQuietZoneId(null);
        }
        if (activeQuietZoneRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'quiet_zone_nav' }); } catch {}
        }
        if (isSame) {
            setActiveQuietZoneRouteId(null);
            lastQuietZonePrimPathRef.current = null;
            lastQuietZoneDisplayNameRef.current = null;
            setQuietZoneTrackingScreen(false);
            return;
        }
        setQuietZoneTrackingScreen(false);
        setActiveQuietZoneRouteId(key);
        lastQuietZonePrimPathRef.current = primPath;
        // Close the ready gate so the play FAB stays hidden until Kit
        // confirms the new route via `navmeshRouteReady`.
        markRouteCalculating('quiet_zone_nav');
        try {
            sendMessage('navmeshRouteCalculate', {
                routeId: 'quiet_zone_nav', startpointPath: '/World/PlayerCharacter', endpointPath: primPath,
                drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
            });
        } catch {}
    }, [activeQuietZoneRouteId, movingToQuietZoneId, markRouteCalculating]);

    const handleQuietZoneMoveStart = useCallback(() => {
        if (!activeQuietZoneRouteId) return;
        const primPath = lastQuietZonePrimPathRef.current;
        if (!primPath) return;
        setMovingToQuietZoneId(activeQuietZoneRouteId);
        try {
            sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: 'quiet_zone_nav', endpointPath: primPath, endPos: null });
        } catch {}
    }, [activeQuietZoneRouteId]);

    const handleQuietZoneMoveStop = useCallback(() => {
        if (!movingToQuietZoneId) return;
        const primPath = lastQuietZonePrimPathRef.current;
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
        if (primPath) {
            try {
                sendMessage('navmeshRouteCalculate', {
                    routeId: 'quiet_zone_nav', startpointPath: '/World/PlayerCharacter', endpointPath: primPath,
                    drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
                });
            } catch {}
        }
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
        setMovingToQuietZoneId(null);
    }, [movingToQuietZoneId]);

    const handleQuietZoneWidgetClose = useCallback(() => {
        if (movingToQuietZoneId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToQuietZoneId(null);
        }
        if (activeQuietZoneRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'quiet_zone_nav' }); } catch {}
            setActiveQuietZoneRouteId(null);
            lastQuietZonePrimPathRef.current = null;
            lastQuietZoneDisplayNameRef.current = null;
        }
        markRouteCalculating('quiet_zone_nav');
        setQuietZoneWidgetOpen(false);
        setQuietZoneTrackingScreen(false);
    }, [movingToQuietZoneId, activeQuietZoneRouteId, markRouteCalculating]);

    const handleQuietZoneWidgetRefresh = useCallback(() => {
        if (movingToQuietZoneId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToQuietZoneId(null);
        }
        if (activeQuietZoneRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'quiet_zone_nav' }); } catch {}
            setActiveQuietZoneRouteId(null);
            lastQuietZonePrimPathRef.current = null;
            lastQuietZoneDisplayNameRef.current = null;
        }
        markRouteCalculating('quiet_zone_nav');
        setQuietZoneResults([]);
        try { sendMessage('navmeshRoutesToPoisRequest', { poiType: 'quiet_zone' }); } catch {}
    }, [movingToQuietZoneId, activeQuietZoneRouteId, markRouteCalculating]);

    return {
        quietZoneWidgetOpen, setQuietZoneWidgetOpen,
        quietZoneTrackingScreen,
        setQuietZoneTrackingScreen,
        enterQuietZoneTrackingScreen,
        quietZoneResults, setQuietZoneResults,
        activeQuietZoneRouteId, setActiveQuietZoneRouteId,
        movingToQuietZoneId, setMovingToQuietZoneId,
        lastQuietZonePrimPathRef,
        lastQuietZoneDisplayNameRef,
        handleOpenQuietZoneWidget,
        handleQuietZoneClick,
        handleQuietZoneMoveStart,
        handleQuietZoneMoveStop,
        handleQuietZoneWidgetClose,
        handleQuietZoneWidgetRefresh,
    };
}
