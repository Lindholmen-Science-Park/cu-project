import { useState, useCallback, useRef, useMemo, useEffect } from 'react';
import { sendMessage, RouteMeasure, ExitResult, PoiResult, OsmRouteInfo } from '../streamConstants';
import { NavigationSpot, InteractionPointDef } from '../../ui/UIControls';
import { SeatQuery } from '../widgets/SeatNavigateWidget';
import { beginViewTransition } from '../viewTransition';

export function useNavigationHandlers(streamReady: boolean) {
    const [navmeshActive, setNavmeshActive] = useState(false);
    const [activeSpotRouteId, setActiveSpotRouteId] = useState<string | null>(null);
    const [movingToSpotId, setMovingToSpotId] = useState<string | null>(null);
    const [navmeshMode, setNavmeshMode] = useState<'wheelchair' | 'walking'>('walking');
    const [navmeshBaking, setNavmeshBaking] = useState(false);
    const [activeSeatRouteId, setActiveSeatRouteId] = useState<string | null>(null);
    const [movingToSeatId, setMovingToSeatId] = useState<string | null>(null);
    const lastSeatPositionRef = useRef<number[] | null>(null);
    const [seatingLayout, setSeatingLayout] = useState<string | null>(null);
    const [availableSeatingLayouts, setAvailableSeatingLayouts] = useState<string[]>([]);
    const [activeExitRouteId, setActiveExitRouteId] = useState<string | null>(null);
    const [movingToExitId, setMovingToExitId] = useState<string | null>(null);
    const lastExitPrimPathRef = useRef<string | null>(null);
    const [exitsWidgetOpen, setExitsWidgetOpen] = useState(false);
    const [seatWidgetOpen, setSeatWidgetOpen] = useState(false);
    const [exitsResults, setExitsResults] = useState<ExitResult[]>([]);
    const [restroomWidgetOpen, setRestroomWidgetOpen] = useState(false);
    const [restroomResults, setRestroomResults] = useState<PoiResult[]>([]);
    const [activeRestroomRouteId, setActiveRestroomRouteId] = useState<string | null>(null);
    const [movingToRestroomId, setMovingToRestroomId] = useState<string | null>(null);
    const lastRestroomPrimPathRef = useRef<string | null>(null);
    const [activeRestroomFilters, setActiveRestroomFilters] = useState<string[]>([]);
    const [quietZoneWidgetOpen, setQuietZoneWidgetOpen] = useState(false);
    const [quietZoneResults, setQuietZoneResults] = useState<PoiResult[]>([]);
    const [activeQuietZoneRouteId, setActiveQuietZoneRouteId] = useState<string | null>(null);
    const [movingToQuietZoneId, setMovingToQuietZoneId] = useState<string | null>(null);
    const lastQuietZonePrimPathRef = useRef<string | null>(null);
    const [routeMeasureByRouteId, setRouteMeasureByRouteId] = useState<Record<string, RouteMeasure>>({});
    const [routeMeasureEnabled, setRouteMeasureEnabled] = useState(true);
    const [osmNavigateOpen, setOsmNavigateOpen] = useState(false);
    const [osmSelectedPoiId, setOsmSelectedPoiId] = useState<string | null>(null);
    const [osmRouteInfo, setOsmRouteInfo] = useState<OsmRouteInfo | null>(null);
    const [osmMapVisible, setOsmMapVisible] = useState(false);
    const [avoidCrowds, setAvoidCrowds] = useState(false);
    const [avoidNoise, setAvoidNoise] = useState(false);
    const [pointClickCostsActive, setPointClickCostsActive] = useState(false);
    const [interactionPointDefs, setInteractionPointDefs] = useState<InteractionPointDef[]>([]);

    const navigationSpots: NavigationSpot[] = useMemo(() =>
        interactionPointDefs
            .filter((p) => p.category === 'navigation' && p.position?.primPath)
            .map((p) => ({
                id: p.id,
                label: p.label || p.id,
                icon: p.id.startsWith('wheelchair') ? '\u267F' : '\uD83D\uDCBA',
                primPath: p.position!.primPath!,
            })),
        [interactionPointDefs]
    );

    const navigationSpotsRef = useRef(navigationSpots);
    navigationSpotsRef.current = navigationSpots;

    // Sync route measure toggle to backend
    useEffect(() => {
        if (!streamReady) return;
        try { sendMessage('routeMeasureSet', { enabled: routeMeasureEnabled }); } catch {}
    }, [streamReady, routeMeasureEnabled]);

    const handleNavmeshToggle = useCallback((cctv1TrafficValue: number, cameraCosts: Record<string, number>, soundCosts: Record<string, number>) => {
        const newState = !navmeshActive;
        setNavmeshActive(newState);
        console.log(`NavMesh navigation ${newState ? 'starting' : 'stopping'}`);
        if (newState) {
            const allCosts: Record<string, number> = { cctv1_navmesh_area: cctv1TrafficValue, ...cameraCosts, ...soundCosts };
            sendMessage('navmeshRouteCalculate', { routeId: 'default', startpointPath: '/World/PlayerCharacter', endpointPath: '/World/EndPoint_Cube', cameraAreaCosts: allCosts });
        } else {
            sendMessage('navmeshRouteStop', { routeId: 'default' });
        }
    }, [navmeshActive]);

    const handleRouteMeasureToggle = useCallback(() => {
        setRouteMeasureEnabled((prev) => {
            const next = !prev;
            try { sendMessage('routeMeasureSet', { enabled: next }); } catch {}
            return next;
        });
    }, []);

    const handleCalculateRoutesToExits = useCallback(() => {
        setExitsWidgetOpen(true);
        setExitsResults([]);
        try { sendMessage('navmeshRoutesToExitsRequest', {}); } catch {}
    }, []);

    const handleExitClick = useCallback((exitPrimPath: string, exitKey: string) => {
        const isSameExit = activeExitRouteId === exitKey;
        if (movingToExitId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToExitId(null);
        }
        if (activeExitRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
        }
        if (isSameExit) {
            setActiveExitRouteId(null);
            lastExitPrimPathRef.current = null;
            return;
        }
        setActiveExitRouteId(exitKey);
        lastExitPrimPathRef.current = exitPrimPath;
        try {
            sendMessage('navmeshRouteCalculate', {
                routeId: 'exit_nav', startpointPath: '/World/PlayerCharacter', endpointPath: exitPrimPath,
                drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
            });
        } catch {}
    }, [activeExitRouteId, movingToExitId]);

    const handleExitMoveStart = useCallback(() => {
        if (!activeExitRouteId) return;
        const primPath = lastExitPrimPathRef.current;
        if (!primPath) return;
        setMovingToExitId(activeExitRouteId);
        try {
            sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: 'exit_nav', endpointPath: primPath, endPos: null });
        } catch {}
    }, [activeExitRouteId]);

    const handleExitMoveStop = useCallback(() => {
        if (!movingToExitId) return;
        const primPath = lastExitPrimPathRef.current;
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
        if (primPath) {
            try {
                sendMessage('navmeshRouteCalculate', {
                    routeId: 'exit_nav', startpointPath: '/World/PlayerCharacter', endpointPath: primPath,
                    drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
                });
            } catch {}
        }
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
        setMovingToExitId(null);
    }, [movingToExitId]);

    const handleExitsWidgetClose = useCallback(() => {
        if (movingToExitId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToExitId(null);
        }
        if (activeExitRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
            setActiveExitRouteId(null);
            lastExitPrimPathRef.current = null;
        }
        setExitsWidgetOpen(false);
    }, [movingToExitId, activeExitRouteId]);

    const handleExitsWidgetRefresh = useCallback(() => {
        if (movingToExitId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToExitId(null);
        }
        if (activeExitRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
            setActiveExitRouteId(null);
            lastExitPrimPathRef.current = null;
        }
        setExitsResults([]);
        try { sendMessage('navmeshRoutesToExitsRequest', {}); } catch {}
    }, [movingToExitId, activeExitRouteId]);

    const handleOpenRestroomWidget = useCallback(() => {
        setRestroomWidgetOpen(true);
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

    const handleOpenQuietZoneWidget = useCallback(() => {
        setQuietZoneWidgetOpen(true);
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
            return;
        }
        setActiveQuietZoneRouteId(key);
        lastQuietZonePrimPathRef.current = primPath;
        try {
            sendMessage('navmeshRouteCalculate', {
                routeId: 'quiet_zone_nav', startpointPath: '/World/PlayerCharacter', endpointPath: primPath,
                drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
            });
        } catch {}
    }, [activeQuietZoneRouteId, movingToQuietZoneId]);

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
        }
        setQuietZoneWidgetOpen(false);
    }, [movingToQuietZoneId, activeQuietZoneRouteId]);

    const handleQuietZoneWidgetRefresh = useCallback(() => {
        if (movingToQuietZoneId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToQuietZoneId(null);
        }
        if (activeQuietZoneRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: 'quiet_zone_nav' }); } catch {}
            setActiveQuietZoneRouteId(null);
            lastQuietZonePrimPathRef.current = null;
        }
        setQuietZoneResults([]);
        try { sendMessage('navmeshRoutesToPoisRequest', { poiType: 'quiet_zone' }); } catch {}
    }, [movingToQuietZoneId, activeQuietZoneRouteId]);

    const handleSpotNavigate = useCallback((spot: NavigationSpot) => {
        const isSameSpot = activeSpotRouteId === spot.id;
        if (movingToSpotId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: 'player' }); } catch {}
            setMovingToSpotId(null);
        }
        if (activeSpotRouteId) {
            try { sendMessage('navmeshRouteStop', { routeId: activeSpotRouteId }); } catch {}
            try { sendMessage('interactionPointDeactivate', { pointId: activeSpotRouteId }); } catch {}
            console.log(`Spot route stopped: ${activeSpotRouteId}`);
        }
        if (isSameSpot) { setActiveSpotRouteId(null); return; }
        setActiveSpotRouteId(spot.id);
        try {
            sendMessage('navmeshRouteCalculate', {
                routeId: spot.id, startpointPath: '/World/PlayerCharacter', endpointPath: spot.primPath,
                drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
            });
        } catch {}
        try { sendMessage('interactionPointActivate', { pointId: spot.id }); } catch {}
        console.log(`Spot route started: ${spot.id} -> ${spot.primPath}`);
    }, [activeSpotRouteId, movingToSpotId]);

    const handleRefreshRouteMeasure = useCallback(() => {
        if (!activeSpotRouteId) return;
        const spot = navigationSpots.find((s) => s.id === activeSpotRouteId);
        if (!spot) return;
        try {
            sendMessage('navmeshRouteCalculate', {
                routeId: spot.id, startpointPath: '/World/PlayerCharacter', endpointPath: spot.primPath,
                drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
            });
        } catch {}
    }, [activeSpotRouteId, navigationSpots]);

    const handleSpotMoveStart = useCallback((spot: NavigationSpot) => {
        if (!activeSpotRouteId || activeSpotRouteId !== spot.id) return;
        setMovingToSpotId(spot.id);
        try {
            sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: spot.id, endpointPath: spot.primPath, endPos: null });
        } catch {}
        console.log(`Spot auto-move started: ${spot.id}`);
    }, [activeSpotRouteId]);

    const handleSpotMoveStop = useCallback(() => {
        const rid = movingToSpotId;
        if (!rid) return;
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
        const spot = navigationSpotsRef.current.find((s) => s.id === rid);
        if (spot) {
            try {
                sendMessage('navmeshRouteCalculate', {
                    routeId: rid, startpointPath: '/World/PlayerCharacter', endpointPath: spot.primPath,
                    drawPath: true, enablePeriodicRecalc: true, startUseGround: true,
                });
            } catch {}
        }
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
        setMovingToSpotId(null);
        console.log(`Spot auto-move stopped: ${rid}`);
    }, [movingToSpotId]);

    const revertWheelchairMode = useCallback(() => {
        if (navmeshMode !== 'wheelchair') return;
        setNavmeshMode('walking');
        try { sendMessage('navmeshModeSet', { mode: 'walking' }); } catch {}
    }, [navmeshMode]);

    const handleSeatNavigate = useCallback((query: SeatQuery) => {
        const seatPayload: Record<string, any> = { section: query.section, row: query.row, seat: query.seat };
        if (query.useWaypoints === false) seatPayload.useWaypoints = false;
        const seatKey = `${query.section}-${query.row}-${query.seat}`;
        if (activeSeatRouteId === seatKey) {
            if (movingToSeatId) {
                try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
                setMovingToSeatId(null);
            }
            try { sendMessage('seatNavigate', { ...seatPayload, action: 'stop' }); } catch {}
            try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch {}
            setActiveSeatRouteId(null);
            lastSeatPositionRef.current = null;
            revertWheelchairMode();
            console.log(`Seat route stopped: ${seatKey}`);
            return;
        }
        if (movingToSeatId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            setMovingToSeatId(null);
        }
        if (activeSeatRouteId && !activeSeatRouteId.startsWith('not_found:') && !activeSeatRouteId.startsWith('not_available:')) {
            try { sendMessage('seatNavigate', { section: activeSeatRouteId.split('-')[0], row: activeSeatRouteId.split('-')[1], seat: activeSeatRouteId.split('-').slice(2).join('-'), action: 'stop' }); } catch {}
        }
        lastSeatPositionRef.current = null;
        setActiveSeatRouteId(seatKey);
        try { sendMessage('seatNavigate', seatPayload); } catch {}
        console.log(`Seat navigate request sent: ${seatKey}`);
    }, [activeSeatRouteId, movingToSeatId, revertWheelchairMode]);

    const handleSeatMoveStart = useCallback(() => {
        if (!activeSeatRouteId || activeSeatRouteId.includes(':')) return;
        const pos = lastSeatPositionRef.current;
        if (!pos || pos.length < 3) return;
        setMovingToSeatId(activeSeatRouteId);
        try {
            sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: 'seat_nav', endPos: pos, endpointPath: null });
        } catch {}
        console.log(`Seat auto-move started: seat ${activeSeatRouteId}`);
    }, [activeSeatRouteId]);

    const handleSeatMoveStop = useCallback(() => {
        if (!movingToSeatId) return;
        const seatNum = movingToSeatId;
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
        setMovingToSeatId(null);
        console.log(`Seat auto-move stopped: seat ${seatNum}`);
    }, [movingToSeatId]);

    const handleSeatRouteDismiss = useCallback(() => {
        if (movingToSeatId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            setMovingToSeatId(null);
        }
        const rid = activeSeatRouteId;
        if (!rid) return;
        if (!rid.includes(':')) {
            const parts = rid.split('-');
            if (parts.length >= 3) {
                try {
                    sendMessage('seatNavigate', {
                        section: parts[0],
                        row: parts[1],
                        seat: parts.slice(2).join('-'),
                        action: 'stop',
                    });
                } catch {}
            }
        }
        try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch {}
        setActiveSeatRouteId(null);
        lastSeatPositionRef.current = null;
        revertWheelchairMode();
        setRouteMeasureByRouteId((prev) => {
            const next = { ...prev };
            delete next['seat_nav'];
            return next;
        });
    }, [activeSeatRouteId, movingToSeatId, revertWheelchairMode]);

    const handleSeatTeleport = useCallback((query: SeatQuery) => {
        if (!query.section || !query.row || !query.seat) return;
        if (movingToSeatId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            setMovingToSeatId(null);
        }
        if (activeSeatRouteId && !activeSeatRouteId.includes(':')) {
            try { sendMessage('seatNavigate', { section: activeSeatRouteId.split('-')[0], row: activeSeatRouteId.split('-')[1], seat: activeSeatRouteId.split('-').slice(2).join('-'), action: 'stop' }); } catch {}
            setActiveSeatRouteId(null);
            lastSeatPositionRef.current = null;
        }
        // Keep Find my seat visible until Kit confirms success/failure.
        try { sendMessage('seatTeleport', { section: query.section, row: query.row, seat: query.seat }); } catch {}
        console.log(`Seat teleport request sent: ${query.section}-${query.row}-${query.seat}`);
    }, [activeSeatRouteId, movingToSeatId]);

    const handleRefreshSeatRouteMeasure = useCallback(() => {
        if (!activeSeatRouteId || activeSeatRouteId.includes(':')) return;
        const parts = activeSeatRouteId.split('-');
        if (parts.length < 3) return;
        try { sendMessage('seatNavigate', { section: parts[0], row: parts[1], seat: parts.slice(2).join('-') }); } catch {}
    }, [activeSeatRouteId]);

    const handlePoiTeleport = useCallback((primPath: string) => {
        if (!primPath) return;
        beginViewTransition({
            target: 'firstPerson',
            message: 'Teleporting\u2026',
            onFadeOutComplete: () => {
                try { sendMessage('poiTeleport', { primPath }); } catch {}
                console.log(`POI teleport request sent: ${primPath}`);
            },
        });
    }, []);

    const handleSeatingLayoutChange = useCallback((variant: string) => {
        try { sendMessage('seatLayoutChange', { variant }); } catch {}
        console.log(`Seating layout change request sent: ${variant}`);
    }, []);

    const handleNavmeshModeChange = useCallback((mode: 'wheelchair' | 'walking') => {
        if (navmeshBaking) return;
        setNavmeshMode(mode);
        try { sendMessage('navmeshModeSet', { mode }); } catch {}
    }, [navmeshBaking]);

    const handleAvoidCrowdsToggle = useCallback(() => {
        const next = !avoidCrowds;
        setAvoidCrowds(next);
        sendMessage('navmeshCostCategoryToggle', { category: 'crowd', active: next });
    }, [avoidCrowds]);

    const handleAvoidNoiseToggle = useCallback(() => {
        const next = !avoidNoise;
        setAvoidNoise(next);
        sendMessage('navmeshCostCategoryToggle', { category: 'sound', active: next });
    }, [avoidNoise]);

    /** CU search chip — prefer quieter routes (sound cost on); idempotent if already on */
    const handlePreferQuietAreas = useCallback(() => {
        setAvoidNoise((prev) => {
            if (prev) return prev;
            try {
                sendMessage('navmeshCostCategoryToggle', { category: 'sound', active: true });
            } catch {
                /* ignore */
            }
            return true;
        });
    }, []);

    const handlePointClickCostsToggle = useCallback(() => {
        const next = !pointClickCostsActive;
        setPointClickCostsActive(next);
        sendMessage('navmeshCostCategoryToggle', { category: 'player', active: next });
    }, [pointClickCostsActive]);

    const handleOsmPoiSelect = useCallback((poiId: string) => {
        setOsmSelectedPoiId(poiId);
        setOsmRouteInfo(null);
        sendMessage('osmNavigateSetPoi', { poiId });
    }, []);

    const handleOsmClear = useCallback(() => {
        setOsmSelectedPoiId(null);
        setOsmRouteInfo(null);
        setOsmMapVisible(false);
        sendMessage('osmNavigateClear', {});
    }, []);

    const handleOsmNavigateClose = useCallback(() => {
        setOsmNavigateOpen(false);
        setOsmSelectedPoiId(null);
        setOsmRouteInfo(null);
        setOsmMapVisible(false);
        sendMessage('osmNavigateClear', {});
    }, []);

    const handleOsmToggleMap = useCallback(() => {
        const next = !osmMapVisible;
        setOsmMapVisible(next);
        sendMessage('osmNavigateToggleMap', { visible: next });
    }, [osmMapVisible]);

    return {
        // State
        navmeshActive, setNavmeshActive,
        activeSpotRouteId, setActiveSpotRouteId,
        movingToSpotId, setMovingToSpotId,
        navmeshMode, setNavmeshMode,
        navmeshBaking, setNavmeshBaking,
        activeSeatRouteId, setActiveSeatRouteId,
        movingToSeatId, setMovingToSeatId,
        lastSeatPositionRef,
        seatingLayout, setSeatingLayout,
        availableSeatingLayouts, setAvailableSeatingLayouts,
        activeExitRouteId, setActiveExitRouteId,
        movingToExitId, setMovingToExitId,
        lastExitPrimPathRef,
        exitsWidgetOpen, setExitsWidgetOpen,
        seatWidgetOpen, setSeatWidgetOpen,
        exitsResults, setExitsResults,
        restroomWidgetOpen, setRestroomWidgetOpen,
        restroomResults, setRestroomResults,
        activeRestroomRouteId, setActiveRestroomRouteId,
        movingToRestroomId, setMovingToRestroomId,
        lastRestroomPrimPathRef,
        activeRestroomFilters,
        quietZoneWidgetOpen, setQuietZoneWidgetOpen,
        quietZoneResults, setQuietZoneResults,
        activeQuietZoneRouteId, setActiveQuietZoneRouteId,
        movingToQuietZoneId, setMovingToQuietZoneId,
        lastQuietZonePrimPathRef,
        routeMeasureByRouteId, setRouteMeasureByRouteId,
        routeMeasureEnabled,
        avoidCrowds, avoidNoise,
        pointClickCostsActive,
        interactionPointDefs, setInteractionPointDefs,
        navigationSpots, navigationSpotsRef,
        // Handlers
        handleNavmeshToggle,
        handleRouteMeasureToggle,
        handleCalculateRoutesToExits,
        handleExitClick, handleExitMoveStart, handleExitMoveStop,
        handleExitsWidgetClose, handleExitsWidgetRefresh,
        handleOpenRestroomWidget, handleRestroomClick,
        handleRestroomMoveStart, handleRestroomMoveStop,
        handleRestroomWidgetClose, handleRestroomWidgetRefresh,
        handleRestroomFilterChange,
        handleOpenQuietZoneWidget, handleQuietZoneClick,
        handleQuietZoneMoveStart, handleQuietZoneMoveStop,
        handleQuietZoneWidgetClose, handleQuietZoneWidgetRefresh,
        handleSpotNavigate, handleRefreshRouteMeasure,
        handleSpotMoveStart, handleSpotMoveStop,
        handleSeatNavigate, handleSeatRouteDismiss, handleSeatMoveStart, handleSeatMoveStop, handleSeatTeleport,
        handleRefreshSeatRouteMeasure, handleSeatingLayoutChange, handlePoiTeleport,
        handleNavmeshModeChange,
        handleAvoidCrowdsToggle, handleAvoidNoiseToggle, handlePreferQuietAreas, handlePointClickCostsToggle,
        // OSM city navigation
        osmNavigateOpen, setOsmNavigateOpen,
        osmSelectedPoiId, setOsmSelectedPoiId,
        osmRouteInfo, setOsmRouteInfo,
        osmMapVisible,
        handleOsmPoiSelect, handleOsmClear, handleOsmNavigateClose, handleOsmToggleMap,
    };
}
